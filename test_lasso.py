import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from test_pen import app,w,stroke,tick,Path,tempfile,patch,np,ink,S,Qt,E
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
w.show();w.clear();w.example();tick();w.resize(1420,956);tick();w.scale('fit');w.pick_ink()
assert w.windowTitle()=='漫匠'
w.brushsize.setValue(16);w.smoothing.setValue(0)
stroke([(120,180,1),(760,180,1)])
c=w.paper;t=c.seltool
def drag(points):
    pts=[QPoint(round(x*c.zoom),round(y*c.zoom)) for x,y in points]
    QTest.mousePress(c,Qt.LeftButton,pos=pts[0])
    for p in pts[1:]:QTest.mouseMove(c,p)
    QTest.mouseRelease(c,Qt.LeftButton,pos=pts[-1]);tick()
def alpha(x,y):return c.layer.pixelColor(x,y).alpha()
QTest.keyClick(c,Qt.Key_L);tick();assert t.active()
drag([(280,100),(550,100),(550,240),(280,240),(280,100)])
assert t.piece
drag([(400,180),(400,390)])
pts,up,rot=t.geometry()
def handle(p,a,b):
    x,y=p.x()/c.zoom,p.y()/c.zoom
    drag([(x,y),(a,b)])
handle(pts[2],610,399)
assert t.scale>1.2,t.scale
handle(t.geometry()[2],460,390)
assert abs(t.angle-90)<5,t.angle
QTest.keyClick(c,Qt.Key_Return);tick()
assert alpha(200,180)>0 and alpha(380,180)==0 and alpha(415,390)>0
w.undo();assert alpha(380,180)>0 and alpha(415,390)==0
w.redo();assert alpha(415,390)>0
stroke([(80,100,1),(250,110,1),(240,245,1),(90,240,1),(80,100,1)])
assert t.piece
w.escape();assert not t.piece and alpha(180,180)
w.moveink.click();drag([(150,180),(160,190)])
assert alpha(425,400)
with tempfile.TemporaryDirectory() as td:
    td=Path(td)
    for method,f in [(w.save_layer,td/'a.png'),(w.save_project,td/'a.inkleaf')]:
        with patch.object(S.QFileDialog,'getSaveFileName',return_value=(str(f),'')):method()
    w.clear()
    with patch.object(S.QFileDialog,'getOpenFileName',return_value=(str(f),'')):w.open_project()
    assert np.array_equal(np.array(E.Image.open(td/'a.png')),np.array(ink.overlay(w.p,w.im.size)))
    assert alpha(425,400)
print('Lasso passed')
w.dirty=False;w.close()
