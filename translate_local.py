"""Offline NLLB-200 int8 translation. No network downloads or API keys."""
from pathlib import Path
import zipfile
import hashlib
import os
import re
import tempfile
import unicodedata
import threading

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'models'/'nllb'
SIZE=622595991
START_SIZE=230686720
DIGEST='ed1beaf75134de7505315a5223162f56acff397eff6b50638a500d3936fe707b'
LANG=('en','ja','ko')
CODES={'en':'eng_Latn','ja':'jpn_Jpan','ko':'kor_Hang'}
TARGET='zho_Hans'
class Cancelled(Exception):pass

def check(stop):
    if stop and stop.is_set():raise Cancelled('已取消，保留原有内容。')

def ready():
    dst=DATA/'model.bin'
    return dst.is_file() and dst.stat().st_size==SIZE

def find_pack():
    for folder in dict.fromkeys((ROOT,ROOT.parent,ROOT.parent.parent,Path.home()/'Downloads',Path.home()/'Desktop')):
        for name in ('InkLeaf-Model.zip','InkLeaf-Model/model.end','model.end'):
            candidate=folder/name
            if candidate.is_file():return candidate
    return None

def prepare(source=None,log=lambda text:None,stop=None):
    if ready() and not source:return
    pack=Path(source) if source else find_pack()
    if not pack or not pack.is_file():
        raise FileNotFoundError('找不到 InkLeaf-Model.zip。请点击左侧「导入模型」选择模型包，无需解压。')
    head=DATA/'model.start'
    if not head.is_file() or head.stat().st_size!=START_SIZE:
        raise ValueError('翻译组件缺失，请完整解压 1.2 程序包或更新包。')
    sha=hashlib.sha256()
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=DATA,delete=False,suffix='.partial') as out:
            tmp=Path(out.name)
            def append(f):
                prev=-1
                while buf:=f.read(2**20):
                    check(stop)
                    if out.tell()+len(buf)>SIZE:raise ValueError('模型文件长度错误。')
                    out.write(buf);sha.update(buf)
                    pct=out.tell()*100//SIZE
                    if prev!=pct:
                        log(f'正在本地组装并校验翻译模型   {pct}%');prev=pct
            with head.open('rb') as f:append(f)
            if pack.suffix.lower()=='.zip':
                with zipfile.ZipFile(pack) as z:
                    if 'model.end' not in z.namelist() or z.getinfo('model.end').file_size!=SIZE-START_SIZE:
                        raise ValueError('请选择 InkLeaf-Model.zip 翻译模型包。')
                    with z.open('model.end') as f:append(f)
            else:
                with pack.open('rb') as f:append(f)
        if sha.hexdigest()!=DIGEST:raise ValueError('模型校验失败。请检查下载是否完整。')
        check(stop)
        tmp.replace(DATA/'model.bin')
    except PermissionError as exc:
        raise PermissionError('请将程序解压到可写目录，关闭其他漫匠窗口后重试。') from exc
    finally:
        if tmp:tmp.unlink(missing_ok=True)

def source_code(text,default):
    if re.search('[가-힣ㄱ-ㅎㅏ-ㅣ]',text):return 'ko'
    if re.search('[ぁ-ゟァ-ヿ]',text):return 'ja'
    if re.search('[a-zA-Z]',text) and not re.search('[一-鿿]',text):return 'en'
    return default if default in CODES else 'en'

def tidy(text):
    t=text.replace('⁇','').strip().replace('...','……')
    t=re.sub(r'(?<!\d)\.|\.(?!\d)','。',t)
    t=re.sub(r'(?<!\d),|,(?!\d)','，',t)
    t=t.translate(str.maketrans('?!:;','？！：；'))
    t=re.sub(r'(?<=[一-鿿，。？！])\s+(?=[一-鿿，。？！])','',t)
    return t.strip()

def translate(items,log=lambda line:None,stop=None,source=None):
    """Translate (text, source-language) pairs while preserving order and repeats."""
    check(stop)
    if not items:return []
    prepare(source,log,stop)
    import sentencepiece as sp
    import ctranslate2 as ct
    keys=[]
    for raw,lang in items:
        text=unicodedata.normalize('NFC',' '.join(raw.split()))
        lang=source_code(text,lang)
        # Short exclamations can disappear when two sentences are decoded as one.
        parts=re.split(r'(?<=[?!？！。])\s*(?=[^?!？！。\s])',text)
        keys.append([(part,lang) for part in parts if part])
    def hesitation(text,lang):
        return lang=='en' and re.fullmatch(r'h+m+[.!?…]*',text.lower())
    result={pair:'嗯'+('？' if '?' in pair[0] else '……') for sentence in keys for pair in sentence if hesitation(*pair)}
    todo=list(dict.fromkeys(pair for sentence in keys for pair in sentence if pair not in result))
    log('正在载入本地翻译模型…')
    tok=sp.SentencePieceProcessor(model_proto=(DATA/'sentencepiece.bpe.model').read_bytes())
    path=os.path.relpath(DATA) if ROOT==Path.cwd() else str(DATA)
    model=ct.Translator(path,device='cpu',compute_type='int8',intra_threads=min(5,os.cpu_count() or 2),inter_threads=1)
    try:
        for i in range(0,len(todo),4):
            check(stop)
            batch=todo[i:i+4]
            log(f'正在翻译   {i+1} – {i+len(batch)} / {len(todo)}   ·   简体中文')
            inputs=[[CODES[lang]]+tok.encode(text,out_type=str)+['</s>'] for text,lang in batch]
            if any(len(ids)>510 for ids in inputs):raise ValueError('单个文本框太长，请将长段原文分成多个框。')
            values=model.translate_batch(inputs,target_prefix=[[TARGET] for _ in inputs],beam_size=3,
                                          max_decoding_length=220,no_repeat_ngram_size=4)
            for key,v in zip(batch,values):
                tokens=v.hypotheses[0]
                if tokens and tokens[0]==TARGET:tokens=tokens[1:]
                result[key]=tidy(tok.decode(tokens))
        check(stop)
        return [''.join(result.get(k,'') for k in sentence) for sentence in keys]
    finally:
        model.unload_model()
