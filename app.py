import os, sys, traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
if sys.platform=='win32':
    import ctypes
    if sys.stderr is None:
        sys.stderr=sys.stdout=open(os.devnull,'w',encoding='utf8')
    site=ROOT/'runtime/Lib/site-packages'
    if site.exists():
        os.environ['QT_QPA_PLATFORM_PLUGIN_PATH']=str(site/'PySide6/plugins/platforms')
        dll_handles=[os.add_dll_directory(str(site/p)) for p in ('PySide6','shiboken6','onnxruntime/capi','ctranslate2')]
def report(typ,val,tb):
    msg=''.join(traceback.format_exception(typ,val,tb))
    print(msg,file=sys.stderr)
    if sys.platform=='win32':
        ctypes.windll.user32.MessageBoxW(None,msg[-1600:],'漫匠 • 启动或运行错误',16)
sys.excepthook=report
from studio import run
if __name__=='__main__':run()
