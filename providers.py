import re,base64,io
from pathlib import Path
import chatlogin as auth
import exchange as X
SKILL=Path(__file__).with_name('SKILL.md').read_text(encoding='utf8').split('---',2)[-1].strip()
def prompt(glossary='',style='',refine=False):
    return SKILL+'\n译风：'+(style or '自然口语')+'\n术语表与补充要求：\n'+glossary+('\n这是独立审校轮。将初稿与每个编号的原文逐句核对，纠正错译和漏译，统一称呼并润色，只输出最终编号译文。' if refine else '')
def call(provider,key,model,system,user,picture=None,stop=lambda:False):
    model=model.strip()
    if not re.fullmatch('[A-Za-z0-9_.:-]{1,120}',model):raise ValueError('请检查模型名称。')
    if provider=='plan':key=auth.access()
    if not key or not key.isascii() or any(c.isspace() for c in key):raise ValueError('请填写有效密钥。')
    bearer={'Authorization':'Bearer '+key}
    image='data:image/jpeg;base64,'+picture if picture else None
    try:
        if provider=='ds':
            content=[dict(type='text',text=user)]
            if picture:content.append(dict(type='image_url',image_url={'url':image}))
            data=dict(model=model,messages=[dict(role='system',content=system),dict(role='user',content=content if picture else user)],stream=False,thinking={'type':'disabled'})
            out=auth.request('https://api.deepseek.com/chat/completions',data,bearer)['choices'][0]['message']['content']
        elif provider=='gem':
            parts=[{'text':user}]
            if picture:parts.append({'inline_data':{'mime_type':'image/jpeg','data':picture}})
            data={'system_instruction':{'parts':[{'text':system}]},'contents':[{'role':'user','parts':parts}]}
            r=auth.request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',data,{'x-goog-api-key':key})
            out=''.join(p.get('text','') for p in r['candidates'][0]['content']['parts'] if not p.get('thought'))
        elif provider in ('gpt','plan'):
            content=[dict(type='input_text',text=user)]
            if picture:content.append(dict(type='input_image',image_url=image))
            body=dict(model=model,instructions=system,input=[dict(role='user',content=content)],store=False,stream=True)
            out=auth.request(auth.API+'/responses',body,bearer,stream=True,stop=stop)
        else:raise ValueError('未知引擎。')
    except (KeyError,IndexError,TypeError):raise ValueError('模型没有返回可用译文。请检查模型与内容限制。') from None
    if not out:raise ValueError('模型返回空文本。')
    return out
def chunks(rows):
    groups=[]
    for k,b in rows.items():
        if not groups or k[0]!=next(iter(groups[-1]))[0] or len(groups[-1])>=40:groups.append({})
        groups[-1][k]=b
    return groups
def translate(rows,pages,provider,key,model,glossary,style,review,images,log,stop):
    groups=chunks(rows);values={};context=''
    for i,batch in enumerate(groups,1):
        if stop():raise InterruptedError()
        img=None
        if images:
            import engine as E
            page=E.load(pages[next(iter(batch))[0]-1]['file'])
            page.thumbnail((2000,2800));buf=io.BytesIO();page.save(buf,'JPEG',quality=88)
            img=base64.b64encode(buf.getvalue()).decode()
        source=X.source(batch,False)
        msg=('前文译文供参考，请勿输出：\n'+context+'\n' if context else '')+'本批原文：\n'+source
        for n in range(2 if review else 1):
            if stop():raise InterruptedError()
            log(f'第 {i}/{len(groups)} 批 · '+('审校与润色' if n else '整页翻译'))
            ans=call(provider,key,model,prompt(glossary,style,n),msg,img,stop)
            parsed,_=X.parse(ans,batch)
            if stop():raise InterruptedError()
            msg+='\n初稿：\n'+ans
        context=' '.join(parsed.values())[-350:]
        values.update(parsed)
    return values
