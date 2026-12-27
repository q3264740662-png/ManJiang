"""Optional local weights. Only this explicitly launched program uses the network."""
import argparse,hashlib,os,shutil
from pathlib import Path
from urllib.request import urlopen
spec={
 'match':('match.onnx','https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/onnx/model_quint8_avx2.onnx','98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f'),
 'translation':('nllb/model.bin','https://huggingface.co/JustFrederik/nllb-200-distilled-600M-ct2-int8/resolve/302d78f00e6fdb50a1064059df7c392b735e9d05/model.bin','ed1beaf75134de7505315a5223162f56acff397eff6b50638a500d3936fe707b')}
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def install(kind,folder=None):
    name,url,sha=spec[kind]
    dst=Path(__file__).resolve().parent/'models'/name
    if dst.exists():
        if digest(dst)!=sha:raise RuntimeError(f'已有文件与目标版本不符，请先备份并移走 {dst}')
        print('已校验',dst);return
    temp=dst.with_suffix('.part')
    if kind=='translation':print('NLLB 仅限非商业用途，详见 licenses/NLLB.txt')
    print('正在准备',name,flush=True)
    with ((folder/name).open('rb') if folder else urlopen(url,timeout=120)) as src,temp.open('wb') as f:
        shutil.copyfileobj(src,f,1024*1024)
    if digest(temp)!=sha:raise ValueError('校验失败，未安装')
    os.replace(temp,dst);print('已安装',dst)
for file,sha in {'shared_vocabulary.txt': 'a132a83330f45514c2476eb81d1d69b3c41762264d16ce0a7ea982e5d6c728e5', 'config.json': '0c2f6fa2057c7264d052fb4a62ba3476eeae70487acddfa8e779a53a00cbf44c', 'sentencepiece.bpe.model': '14bb8dfb35c0ffdea7bc01e56cea38b9e3d5efcdcb9c251d6b40538e1aab555a'}.items():
    spec[file]=('nllb/'+file,spec['translation'][1].rsplit('/',1)[0]+'/'+file,sha)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('kind',choices=['match','translation']);p.add_argument('--from-models',type=Path)
    a=p.parse_args()
    if a.kind=='translation':
        (Path(__file__).resolve().parent/'models/nllb').mkdir(parents=True,exist_ok=True)
        for name in list(spec)[2:]:install(name,a.from_models)
    install(a.kind,a.from_models)
