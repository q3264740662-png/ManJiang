"""Interactive sign-in for a local client. No browser cookies or third-party tokens."""
import os,uuid,json,base64,hashlib,secrets,time,tempfile,webbrowser,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,urlencode
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from http.server import HTTPServer,BaseHTTPRequestHandler
AUTH='https://auth.openai.com'
API='https://api.openai.com/v1'
SCOPE='chatgpt.tokens.use.direct'
ROOT=Path(os.getenv('LOCALAPPDATA') or Path.home()/'.config')/'ManJiang'
memo={}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request(url,body=None,headers=None,form=False,stream=False,stop=lambda:False):
    hdr={'Accept':'text/event-stream' if stream else 'application/json',**(headers or {})}
    data=None
    if body is not None:
        data=(urlencode(body) if form else json.dumps(body,ensure_ascii=False)).encode()
        hdr['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
    try:
        req=Request(url,data,headers=hdr)
        with build_opener(NoRedirect).open(req,timeout=120) as r:
            if not stream:
                raw=r.read(12*1024*1024)
                return json.loads(raw) if raw.strip() else {}
            chunks=[]
            for line in r:
                if stop():raise InterruptedError()
                if not line.startswith(b'data:'):continue
                data=line[5:].strip()
                if data==b'[DONE]':break
                ev=json.loads(data)
                if ev.get('type')=='response.output_text.delta':chunks.append(ev['delta'])
                if ev.get('type')=='response.completed':return ''.join(chunks)
                if ev.get('type') in ('response.failed','error','response.incomplete'):break
            raise ValueError('生成未完成，请减少对白数量或重新选择模型。')
    except HTTPError as e:
        msg={400:'请求未获接受，请核对模型、图像支持及授权状态。',401:'密钥或登录已失效。',402:'余额不足。',403:'当前账户或地区无权使用，请核对权限。',404:'未找到模型，请修改模型名。',429:'额度不足或请求过于频繁，请检查用量。'}.get(e.code,'服务暂时不可用。')
        raise ValueError(f'{urlsplit(url).hostname} · HTTP {e.code}  {msg}') from None
    except (OSError,UnicodeError,json.JSONDecodeError):raise ValueError('网络连接失败、操作取消或服务返回异常。') from None

def protect(data,encrypt):
    import ctypes as C
    class Blob(C.Structure):_fields_=[('size',C.c_uint32),('ptr',C.c_void_p)]
    buf=C.create_string_buffer(data);src=Blob(len(data),C.addressof(buf));dst=Blob()
    fn=C.windll.crypt32.CryptProtectData if encrypt else C.windll.crypt32.CryptUnprotectData
    if not fn(C.byref(src),None,None,None,None,1,C.byref(dst)):raise ValueError('Windows 凭据保护失败，请使用原 Windows 用户。')
    try:return C.string_at(dst.ptr,dst.size)
    finally:C.windll.kernel32.LocalFree(C.c_void_p(dst.ptr))
def save(name,val):
    if os.name=='nt':
        ROOT.mkdir(parents=True,exist_ok=True)
        dst=ROOT/(name+'.dat')
        if not val:dst.unlink(missing_ok=True)
        else:
            blob=protect(json.dumps(val).encode(),True)
            with tempfile.NamedTemporaryFile(dir=ROOT,delete=False) as f:f.write(blob)
            os.replace(f.name,dst)
    memo[name]=val
def read(name):
    if name not in memo:
        p=ROOT/(name+'.dat')
        memo[name]=json.loads(protect(p.read_bytes(),False)) if os.name=='nt' and p.exists() else {}
    return memo[name]
def host():
    ROOT.mkdir(parents=True,exist_ok=True)
    p=ROOT/'host.txt'
    if not p.exists():p.write_text(uuid.uuid4().urn,encoding='ascii')
    return uuid.UUID(p.read_text(encoding='ascii').strip()).urn
def validate(token,client,nonce):
    import sys
    libs=Path(__file__).resolve().parent/'oauth_lib'
    if libs.is_dir() and str(libs) not in sys.path:sys.path.insert(0,str(libs))
    import jwt
    try:
        head=jwt.get_unverified_header(token)
        jwk=next(k for k in request(AUTH+'/.well-known/jwks.json')['keys'] if k['kid']==head['kid'] and k['kty']=='RSA')
        claims=jwt.decode(token,jwt.PyJWK.from_dict(jwk).key,algorithms=['RS256'],issuer=AUTH,audience=client,options={'require':['sub','exp','nonce','aud','iss']})
        if not secrets.compare_digest(claims['nonce'],nonce):raise ValueError()
        return claims['sub']
    except Exception:raise ValueError('ChatGPT 身份验证未通过，请重新登录。') from None
def store_tokens(session,t):
    scope=t.get('scope',session.get('scope',''))
    if SCOPE not in scope.split():raise ValueError('未获得 ChatGPT 套餐调用权限。可选择网页或 API。')
    new={**session,'access_token':t['access_token'],'expires':time.time()+int(t.get('expires_in',3600)),'scope':scope}
    for k in ['refresh_token','id_token']:
        if t.get(k):new[k]=t[k]
    save('chatgpt',new)
    return new
def sign_in(stop):
    prev=read('chatgpt');cid=prev.get('client_id','dynamic_agent_client')
    state,nonce,verifier=[secrets.token_urlsafe(48) for _ in range(3)]
    reply={}
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            u=urlsplit(self.path);params={k:v[0] for k,v in parse_qs(u.query).items() if len(v)==1}
            if self.headers.get('Host')!=f'127.0.0.1:{srv.server_port}' or u.path!='/auth/callback' or params.get('state')!=state:
                self.send_error(400);return
            reply.update(params);self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Cache-Control','no-store');self.end_headers()
            self.wfile.write('请返回漫匠查看授权结果。可以关闭此窗口。'.encode())
    with HTTPServer(('127.0.0.1',0),Callback) as srv:
        uri=f'http://127.0.0.1:{srv.server_port}/auth/callback'
        params=dict(client_id=cid,ext_agent_host_id=host(),response_type='code',redirect_uri=uri,scope='openid profile email offline_access resource.invoke '+SCOPE,resource=API,state=state,nonce=nonce,code_challenge_method='S256',code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('='))
        if cid=='dynamic_agent_client':params['agent_name_hint']='漫匠'
        elif prev.get('id_token'):params['id_token_hint']=prev['id_token']
        if not webbrowser.open(AUTH+'/api/accounts/authorize?'+urlencode(params)):raise ValueError('无法打开系统浏览器。')
        deadline=time.monotonic()+180;srv.timeout=.3
        while not reply and not stop() and time.monotonic()<deadline:srv.handle_request()
    if stop() or reply.get('error') or not reply.get('code'):raise ValueError('授权取消、被拒绝或超时。')
    client=reply.get('client_id',cid)
    if client=='dynamic_agent_client' or (cid!='dynamic_agent_client' and cid!=client):raise ValueError('未取得有效客户端注册。')
    t=request(AUTH+'/api/accounts/oauth/token',dict(grant_type='authorization_code',client_id=client,code=reply['code'],redirect_uri=uri,code_verifier=verifier,resource=API),form=True)
    sub=validate(t['id_token'],client,nonce)
    if prev.get('sub',sub)!=sub or stop():raise ValueError('账号与原授权不一致或已取消。')
    save('chatgpt',{'client_id':client,'sub':sub})
    store_tokens({'client_id':client,'sub':sub},t)
def access():
    s=read('chatgpt')
    if not s.get('access_token'):raise ValueError('请先登录 ChatGPT 并授权套餐用量。')
    if s['expires']<time.time()+90:
        if not s.get('refresh_token'):raise ValueError('请重新登录 ChatGPT。')
        t=request(AUTH+'/api/accounts/oauth/token',dict(grant_type='refresh_token',client_id=s['client_id'],refresh_token=s['refresh_token'],resource=API),form=True)
        s=store_tokens(s,t)
    return s['access_token']
def logout():
    s=read('chatgpt')
    if s.get('refresh_token'):request(AUTH+'/api/accounts/oauth/revoke',dict(client_id=s['client_id'],token_type_hint='refresh_token',token=s['refresh_token']),form=True)
    save('chatgpt',{})
def catalog():
    d=request(API+'/models',headers={'Authorization':'Bearer '+access()})
    result=[(m.get('display_name') or m['slug'],m['slug']) for m in d.get('models',[]) if m.get('visibility')=='list']
    if not result:raise ValueError('账号没有可用的订阅模型。可改用网页导入。')
    return result
