"""Local matching, screenshot recognition, safeguards, embedding and sizing tests."""
import os, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch
if os.name!='nt':os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import studio as S,review as R,alignment as A,engine as E
from PySide6.QtCore import Qt,QTimer
from PIL import Image,ImageDraw,ImageFont
app=S.create();w=S.Studio();w.show()
w.ask=lambda s:True
errors=[];w.error=lambda s:errors.append(s)
def tick():
    for _ in range(5):app.processEvents();time.sleep(.01)
def wait(d):
    start=time.monotonic()
    while d.running and time.monotonic()-start<90:tick()
    assert not d.running and not d.worker.error,d.worker.error
    tick()
tick()
src=['Where is the nearest train station?','Please close the window.','I love you.','What time is it now?','Thank you for your help!','내일 학교에서 만나요.','お腹が空きました。','How much is this?','Really?']
zh=['我爱你。','明天在学校见吧！','这东西多少钱？','我肚子饿了。','谢谢你的帮助！','快把窗户关上吧。','最近的火车站在哪儿？','现在几点了？','真的？','这本书的作者是李明。']
rows={(1,i+1):{'src':s,'zh':''} for i,s in enumerate(src)}
parsed=A.parse('以下是中文译文：\n**1.** 甲：最近的火车站在哪儿？\n- [P001-07] 我肚子饿了。\n「真的？」')
assert parsed==[(zh[6],None),(zh[3],(1,7)),(zh[8],None)],parsed
pred=A.match(rows,parsed)
assert pred[0][0]==(1,1) and pred[1][0]==(1,7) and not pred[2][1]
dup=A.match(rows,[(zh[0],None),(zh[0],None),('再见！',(33,4))])
assert not any(x[1] for x in dup)
d=R.Review(w,rows);d.show();tick()
im=Image.new('RGB',(670,610),'white')
p=ImageDraw.Draw(im);font=ImageFont.truetype(str(E.FONT),32)
for i,z in enumerate(zh):p.text((46,i*58+18),z,font=font,fill='#21212a')
app.clipboard().setImage(S.rgbpix(im).toImage());d.paste();wait(d)
assert '火车站' in d.inp.toPlainText()
d.runbtn.click();wait(d)
assert list(d.values)==[(1,i) for i in [3,6,8,7,5,2,1,4]],d.values
assert not d.mapping[8][1] and d.mapping[9][0] is None
d.grid.cellWidget(9,2).setCurrentIndex(3)
assert not d.commit.isEnabled() and '重复' in d.err.text()
d.grid.cellWidget(9,2).setCurrentIndex(0)
assert d.commit.isEnabled()
rows[(1,3)]['zh']='先前的译文'
d.suggest();assert (1,3) not in d.values
d.replace.setChecked(True);assert (1,3) in d.values
d.grid.item(0,1).setText('我喜欢你。');assert d.values[(1,3)]=='我喜欢你。'
d.reject();tick();assert rows[(1,3)]['zh']=='先前的译文'
print('Clipboard OCR, reordered text, missing lines, repeats, reassignment and overwrite guard passed',flush=True)
with tempfile.TemporaryDirectory() as td:
    folder=Path(td)
    c=Image.new('RGB',(780,620),'#b5b3c7');draw=ImageDraw.Draw(c)
    for i,t in enumerate(['明天在学校见吧！','我肚子饿了。']):
        x,y=[(210,155),(565,448)][i]
        draw.ellipse((x-190,y-135,x+190,y+135),fill='white',outline='black',width=4)
        draw.text((x,y),t,font=font,fill='#21212a',anchor='mm')
    path=folder/'page.png';c.save(path)
    w.add([path]);tick()
    w.p['blocks']=[E.block([24,24,372,262],src[5]),E.block([379,317,372,262],src[6])]
    w.sel=0;w.refresh()
    d=R.Review(w,w.targets());d.show();d.kind.setCurrentIndex(1);d.load(path);wait(d)
    assert len(d.coords)==2,(d.coords,d.inp.toPlainText())
    d.match();wait(d);assert len(d.values)==2,d.values
    print('Layout OCR',d.values,flush=True)
    d.close()
    def enter():
        dialog=app.activeModalWidget()
        def finish():
            if dialog.running:QTimer.singleShot(40,finish);return
            if len(dialog.values)==2:dialog.commit.click()
            else:errors.append(dialog.err.text());dialog.reject()
        dialog.inp.setPlainText('我肚子饿了。\n明天在学校见吧！')
        dialog.match();QTimer.singleShot(50,finish)
    QTimer.singleShot(40,enter);w.semantic();tick()
    assert [b['zh'] for b in w.p['blocks']]==[zh[1],zh[3]]
    w.select(0);w.fontsize.setValue(22);w.preview();assert w.sizes[0]==22
    w.shift_size(1);w.preview();assert w.sizes[0]==23
    w.undo();assert w.sizes[0]==22
    w.sizeslider.setValue(28);w.preview();assert w.sizes[0]==28
    w.batch_size(False);assert w.sizes=={0:28,1:28}
    w.undo_size();assert w.p['blocks'][1]['size']==0
    w.fontsize.setValue(215);w.preview();assert 10<w.sizes[0]<215 and '缩小' in w.actual.text()
    w.undo_paste();assert all(not b['zh'] for b in w.p['blocks'])
    w.add([path]);tick();w.p['blocks']=[E.block([24,24,372,262],src[0],zh[6])];w.sel=0;w.refresh()
    w.fontsize.setValue(26);w.batch_size(True)
    assert all(b['size']==26 for page in w.pages for b in page['blocks'])
    fn=folder/'test.inkleaf'
    with patch.object(S.QFileDialog,'getSaveFileName',return_value=(str(fn),'')):w.save_project()
    w.clear()
    with patch.object(S.QFileDialog,'getOpenFileName',return_value=(str(fn),'')):w.open_project()
    assert all(b['size']==26 for page in w.pages for b in page['blocks'])
    w.pageslist.setCurrentRow(1);tick();assert w.sizes[0]==26
    assert E.export(w.im,w.p,folder,'result')[0].is_file()
    assert not errors,errors
print('Dialogue commit, font slider, individual/page/all sizes, containment, undo, project reload and export passed.')
app.clipboard().clear();w.dirty=False;w.close()
