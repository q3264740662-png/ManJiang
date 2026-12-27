"""Simulated Qt tablet stream smoke test, independent of a physical tablet."""
import os,sys,tempfile,time,math
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen' if os.name!='nt' else 'windows')
import studio as S,ink,engine as E
from PySide6.QtCore import QEvent,Qt,QPointF
from PySide6.QtGui import QTabletEvent,QPointingDevice,QInputDevice
from unittest.mock import patch
import numpy as np
os.chdir(E.ROOT)
app=S.create();w=S.Studio();w.show()
def tick():
    for _ in range(5):app.processEvents();time.sleep(.01)
tick()
errors=[]
w.error=lambda m:errors.append(m)
w.ask=lambda text:True
def makepen(pt,number):
    return QPointingDevice('Ink test',number,QInputDevice.DeviceType.Stylus,pt,QInputDevice.Capability.Position|QInputDevice.Capability.Pressure,1,3)
pen=makepen(QPointingDevice.PointerType.Pen,83004);eraser=makepen(QPointingDevice.PointerType.Eraser,83005)
def evt(kind,x,y,p,dev):
    pos=QPointF(x*w.paper.zoom,y*w.paper.zoom)
    e=QTabletEvent(kind,dev,pos,w.paper.mapToGlobal(pos),p,0,0,0,0,0,Qt.NoModifier,
                   Qt.NoButton if kind==QEvent.TabletMove else Qt.LeftButton,
                   Qt.NoButton if kind==QEvent.TabletRelease else Qt.LeftButton)
    app.sendEvent(w.paper,e)
    assert e.isAccepted()
def stroke(coords,dev=pen):
    evt(QEvent.TabletPress,*coords[0],dev)
    for x,y,p in coords[1:]:evt(QEvent.TabletMove,x,y,p,dev)
    evt(QEvent.TabletRelease,*coords[-1][:2],0.,dev)
    tick()
with tempfile.TemporaryDirectory() as td:
    td=Path(td);img=td/'test.png'
    E.Image.new('RGB',(600,320),'#fbfbfb').save(img)
    w.add([img]);tick()
    w.pick_ink();w.smoothing.setValue(0);w.minsize.setValue(10);w.brushsize.setValue(40)
    assert w.mode=='ink'
    stroke([(50,80,.1),(150,80,.1),(240,80,.5),(315,80,.5),(415,80,1),(530,80,1)])
    assert len(w.p['ink'])==1,w.p
    layer=ink.overlay(w.p,w.im.size)
    arr=np.asarray(layer)
    widths=[int((arr[:,x,3]>127).sum()) for x in (100,275,470)]
    print('Widths at 10%, 50%, 100% pressure:',widths,flush=True)
    assert 6<=widths[0]<=9 and 21<=widths[1]<=23 and widths[2]==40
    assert 0<ink.diameter(.3,40,10,2)<ink.diameter(.3,40,10,0)<ink.diameter(.3,40,10,1)
    w.rubber.setValue(30)
    stroke([(275,40,1),(275,130,1)],eraser)
    assert ink.overlay(w.p,w.im.size).getpixel((275,80))[3]==0
    w.undo();assert ink.overlay(w.p,w.im.size).getpixel((275,80))[3]==255
    w.redo();assert ink.overlay(w.p,w.im.size).getpixel((275,80))[3]==0
    w.pressure.setChecked(False)
    stroke([(100,195,.01),(400,195,1.)])
    assert all(pt[2]==40 for pt in w.p['ink'][-1]['points'])
    w.setcuts([180])
    files=E.export(w.im,w.p,td,'canvas')
    rgb=np.concatenate([np.array(E.load(f)) for f in files],axis=0)
    assert list(rgb[80,275])==[251]*3 and list(rgb[195,275])==[32,32,54]
    w.inkvisible.setChecked(False)
    assert ink.overlay(w.p,w.im.size) is None
    w.inkvisible.setChecked(True)
    target=td/'project.inkleaf';transparent=td/'ink.png'
    with patch.object(S.QFileDialog,'getSaveFileName',return_value=(str(transparent),'')):w.save_layer()
    assert E.Image.open(transparent).getpixel((275,80))[3]==0
    with patch.object(S.QFileDialog,'getSaveFileName',return_value=(str(target),'')):w.save_project()
    assert not errors,errors
    w.clear()
    with patch.object(S.QFileDialog,'getOpenFileName',return_value=(str(target),'')):w.open_project()
    tick();assert not errors,errors
    assert len(w.p['ink'])==3 and np.array_equal(np.asarray(ink.overlay(w.p,w.im.size)),np.asarray(E.Image.open(transparent)))
    w.clear_ink();assert len(w.p['ink'])==0;w.undo();assert len(w.p['ink'])==3
    w.p['blocks']=[E.block([20,20,100,70],'Hello','你好')];w.sel=0;w.refresh();tick();old=w.current()['zh'];w.toggle_blank();assert w.current()['blank'] and w.current()['zh']==old
    w.toggle_blank();assert not w.current()['blank'] and w.current()['zh']==old
    print('Eraser, long-stroke interpolation, undo/redo, segmented export, original pixels, transparent PNG and save/reopen passed.')
w.dirty=False;w.close()
