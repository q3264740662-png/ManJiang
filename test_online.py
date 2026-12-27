"""Synthetic UI and wire-format tests. Never sends a real request."""
import os,tempfile,sys
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import studio as S,online as O,providers as P,chatlogin as A
from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
from unittest.mock import patch
from pathlib import Path
import time
app=S.create();w=S.Studio();w.show();app.processEvents()
w.p['blocks']=[S.E.block([10,12,300,90],'Is this your umbrella?'),S.E.block([10,180,320,90],'You left it at the station.')]
w.sel=0;w.refresh()
rows=w.targets();ans='[P001-02] 你把它落在车站了。\n[P001-01] 这是你的伞吗？'
calls=[]
def mock(url,body=None,headers=None,**kwargs):
    calls.append((url,body,headers,kwargs))
    if 'deepseek' in url:return {'choices':[{'message':{'content':ans}}]}
    if 'googleapis' in url:return {'candidates':[{'content':{'parts':[{'text':ans}]}}]}
    if url.endswith('/models'):return {'models':[{'display_name':'Mock','slug':'test','visibility':'list'}]}
    assert body['stream'] and body['store']==False
    return ans
def wait(d):
    now=time.time()
    while d.busy and time.time()-now<15:app.processEvents();time.sleep(.02)
    assert not d.busy
with tempfile.TemporaryDirectory() as tmp,patch.object(A,'ROOT',Path(tmp)),patch.object(A,'request',mock),patch.object(A,'access',lambda:'testing'),patch.object(QMessageBox,'question',return_value=QMessageBox.Yes),patch.object(O.webbrowser,'open',return_value=True):
    for idx,k in enumerate(O.OPTIONS):
        d=O.Cloud(w,rows);d.provider.setCurrentIndex(idx);d.show();app.processEvents()
        if k in O.DEFAULT:d.key.setText('fake')
        if k=='ds':
            d.key.clear();d.gloss.setPlainText('先生 → 老师\nYuki → 小雪');d.twice.setChecked(True)
            if '--preview' in sys.argv:d.grab().save('../../ManJiang-1.7-Preview.png')
            d.key.setText('fake')
        if k=='plan':d.get_models();wait(d)
        if k in O.WEB:
            d.run();assert '本次对白' in app.clipboard().text()
            app.clipboard().setText(ans);d.paste()
        else:
            calls.clear();d.image.setChecked(True);d.twice.setChecked(True);d.run();wait(d)
            assert len(calls)==2 and '初稿' in str(calls[-1][1])
            assert 'jpeg' in str(calls[0][1])
        assert len(d.values)==2,(k,d.info.text())
        assert not w.p['blocks'][0]['zh']
        print(k,'passed')
    def inspect():
        d=app.activeModalWidget()
        if isinstance(d,O.Cloud):
            d.provider.setCurrentIndex(2);d.run();app.clipboard().setText(ans);d.paste()
            QTimer.singleShot(100,inspect)
        else:d.commit.click()
    QTimer.singleShot(100,inspect);w.semantic(cloud=True)
    assert w.p['blocks'][0]['zh']=='这是你的伞吗？'
    w.undo_paste();assert w.p['blocks'][0]['zh']==''
    app.clipboard().clear()
w.dirty=False;w.close();print('Review and undo passed')
