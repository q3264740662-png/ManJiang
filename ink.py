import lasso
"""Pressure-sensitive, editable page ink. All samples use unscaled source pixels."""
import math
import re
from PySide6.QtCore import Qt,QPointF,QRectF,QEvent
from PySide6.QtGui import QImage,QPainter,QPolygonF,QColor,QPen,QPointingDevice,QInputDevice
from PySide6.QtWidgets import QWidget,QSlider,QHBoxLayout,QLabel
from PIL import Image

CURVES=(1.0,.55,1.8)
def diameter(pressure,maximum,minimum=10,curve=0):
    p=max(0.,min(float(pressure),1.))
    floor=max(0.,min(minimum/100.,1.))
    return max(.35,maximum*(floor+(1-floor)*p**CURVES[curve]))

def segment(p,prev,pt):
    """Union of two round stamps and the band between their exterior tangents."""
    x,y,d=pt; r=d*.5
    if prev:
        a,b,u=prev;u*=.5
        dx,dy=x-a,y-b
        length=math.hypot(dx,dy)
        if length>abs(r-u)+1e-6:
            dx,dy=dx/length,dy/length
            q=(u-r)/length
            h=math.sqrt(max(0.,1-q*q))
            lx,ly=dx*q-dy*h,dy*q+dx*h
            rx,ry=dx*q+dy*h,dy*q-dx*h
            p.drawPolygon(QPolygonF([QPointF(a+lx*u,b+ly*u),QPointF(x+lx*r,y+ly*r),
                                      QPointF(x+rx*r,y+ry*r),QPointF(a+rx*u,b+ry*u)]))
    p.drawEllipse(QPointF(x,y),r,r)

def paint(image,stroke,start=0):
    points=stroke['points']
    p=QPainter(image)
    try:
        p.setRenderHint(QPainter.Antialiasing);p.setPen(Qt.NoPen)
        p.setBrush(QColor(stroke['color']))
        if stroke['erase']:p.setCompositionMode(QPainter.CompositionMode_Clear)
        for i in range(start,len(points)):segment(p,points[i-1] if i else None,points[i])
    finally:p.end()

def bitmap(size,strokes):
    img=QImage(*size,QImage.Format_ARGB32_Premultiplied)
    if img.isNull():raise MemoryError('手写图层太大，请先分割图片。')
    img.fill(Qt.transparent)
    for stroke in strokes:
        if 'op' in stroke:lasso.replay(img,stroke)
        else:paint(img,stroke)
    return img

def overlay(page,size):
    if not page.get('ink') or not page.get('showink',True):return None
    img=bitmap(size,page['ink']).convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes('RGBA',size,bytes(img.constBits()))

def verify(page,size):
    w,h=size
    if 'basewipe' in page:
        verify({'ink':page['basewipe']},size)
        if any(s['erase'] or s['color']!='#ffffff' for s in page['basewipe']):raise ValueError('擦除数据异常')
    strokes=page.get('ink',[])
    if not isinstance(strokes,list) or len(strokes)>100000:raise ValueError('手写笔画数据无效。')
    for s in strokes:
        if "op" in s:lasso.verify(s,w,h);continue
        if not isinstance(s.get('erase'),bool) or not re.fullmatch(r'#[0-9A-Fa-f]{6}',s['color']):raise ValueError('画笔参数无效。')
        if not isinstance(s['points'],list):raise ValueError('笔迹格式无效。')
        for x,y,d in s['points']:
            if not ((0<=x<=w and 0<=y<=h or s['erase'] and -w<=x<=2*w and -h<=y<=2*h) and 0<d<=512):raise ValueError('笔画超出画布。')

class Sample(QWidget):
    def __init__(self,win):
        super().__init__();self.w=win;self.setFixedHeight(88)
    def paintEvent(self,event):
        w=self.w;p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r=QRectF(self.rect()).adjusted(1,1,-1,-1)
        p.setPen(QColor('#dedcf5'));p.setBrush(QColor('#f6f5ff'));p.drawRoundedRect(r,9,9)
        p.setPen(QPen(QColor('#dcd9eb'),1,Qt.DotLine))
        for y in [23,44,65]:p.drawLine(9,y,self.width()-9,y)
        p.setPen(Qt.NoPen);p.setBrush(QColor(w.inkcolor));last=None
        for k in range(121):
            t=k/120
            x=19+(self.width()-38)*t;y=44+14*math.sin(t*math.pi*2)
            pressure=math.sin(t*math.pi)**1.6 if w.pressure.isChecked() else 1.
            width=diameter(pressure,min(34,w.brushsize.value()),w.minsize.value(),w.curve.currentIndex())
            pt=(x,y,width);segment(p,last,pt);last=pt
        p.end()

def slider(container,name,lo,hi,value,unit):
    row=QHBoxLayout();row.setSpacing(8)
    l=QLabel(name);l.setFixedWidth(70);row.addWidget(l)
    sl=QSlider(Qt.Horizontal);sl.setRange(lo,hi);sl.setValue(value)
    row.addWidget(sl,1);readout=QLabel();readout.setAlignment(Qt.AlignRight|Qt.AlignVCenter);readout.setFixedWidth(53)
    row.addWidget(readout)
    def display(n):readout.setText(f'{n}{unit}')
    display(value);sl.valueChanged.connect(display);container.addLayout(row)
    return sl

class CanvasInk:
    def init_ink(self):
        self.seltool=lasso.Selection(self)
        self.setAttribute(Qt.WA_TabletTracking,True)
        self.layer=None;self.stroke=None;self.pointer=None;self.cursor_at=None
    def reload_ink(self):
        self.seltool.reset()
        self.stroke=None;self.pointer=None;self.cursor_at=None
        w=self.win
        self.layer=bitmap(w.im.size,w.p['ink']) if w.p and w.p.get('ink') else None
        w.inkinfo();self.update()
    def ink_cursor(self,p):
        w=self.win
        if w.mode!='ink' or not self.cursor_at or self.stroke:return
        if self.seltool.active():return
        center=self.cursor_at
        if w.moveink.isChecked():
            p.setPen(QPen(QColor('#6b52ee'),2));p.drawLine(center-QPointF(9,0),center+QPointF(9,0));p.drawLine(center-QPointF(0,9),center+QPointF(0,9));return
        width=w.rubber.value() if w.eraser.isChecked() or w.baseerase.isChecked() else w.brushsize.value()
        radius=max(2,width*self.zoom/2)
        p.setRenderHint(QPainter.Antialiasing);p.setBrush(Qt.NoBrush)
        for color,weight in [('#ffffff',2.6),('#40375b',1.1)]:
            p.setPen(QPen(QColor(color),weight));p.drawEllipse(center,radius,radius)
    def leaveEvent(self,event):
        self.cursor_at=None;self.update();super().leaveEvent(event)
    def special(self):
        return self.win.moveink.isChecked() or self.win.baseerase.isChecked()
    def start_special(self,e,kind,p):
        w=self.win;self.setFocus();w.original.setChecked(False)
        if w.moveink.isChecked():
            if not w.p.get('ink'):w.msg('本页没有可移动的笔迹。');return
            if not w.inkvisible.isChecked():w.inkvisible.setChecked(True)
            self.mover=kind;self.limits=None;self.anchor=e.position();self.delta=(0,0);self.pointer='moving';self.update();return
        w.snapshot()
        self.pointer=kind
        self.stroke={'erase':False,'color':'#ffffff','points':[],'base':True}
        self.tempbase=bitmap(w.im.size,[])
        self.ink_add(e,p)
    def moving(self,e,end=False):
        w=self.win
        self.cursor_at=e.position();v=e.position()-self.anchor
        dx,dy=round(v.x()/self.zoom),round(v.y()/self.zoom)
        if not hasattr(self,'limits') or self.limits is None:
            box=lasso.bounds(self.layer)
            if box.isEmpty():self.pointer=None;return
            self.limits=[(-box.x(),w.im.width-box.right()-1),(-box.y(),w.im.height-box.bottom()-1)]
        dx,dy=self.delta=tuple(max(a,min(b,val)) for val,(a,b) in zip((dx,dy),self.limits))
        w.msg(f'整层移动    X {dx:+d} px    Y {dy:+d} px   ·   松开确认')
        if end:
            self.pointer=None;self.limits=None
            if dx or dy:
                w.snapshot()
                w.p['movedink']=True
                w.p['ink'].append(dict(op='shift',dx=dx,dy=dy))
                self.reload_ink()
            w.msg('本页手写层已移动，可按 Ctrl+Z 撤销。')
        self.update()
    def ink_begin(self,e,kind,pressure,erase):
        if self.special() and not erase:return self.start_special(e,kind,pressure)
        w=self.win
        if self.stroke:self.ink_finish()
        self.setFocus();w.original.setChecked(False)
        if self.layer is None:self.layer=bitmap(w.im.size,[])
        if not w.p.get('showink',True):w.inkvisible.setChecked(True)
        self.pointer=kind;self.update()
        self.stroke={'erase':bool(erase or w.eraser.isChecked()),'color':w.inkcolor,'points':[]}
        w.p.setdefault('ink',[])
        w.snapshot()
        self.ink_add(e,pressure)
    def ink_add(self,e,pressure,closing=False):
        w=self.win;stroke=self.stroke
        if not stroke:return
        pts=stroke['points'];prev=pts[-1] if pts else None
        pos=e.position();self.cursor_at=pos
        x=max(0.,min(w.im.width,pos.x()/self.zoom));y=max(0.,min(w.im.height,pos.y()/self.zoom))
        size=w.rubber.value() if stroke['erase'] or stroke.get('base') else w.brushsize.value()
        use=self.pointer=='pen' and w.pressure.isChecked()
        d=diameter(pressure if use else 1.,size,w.minsize.value(),w.curve.currentIndex())
        if prev:
            a,b,old=prev
            if closing and pressure==0:d=old
            if not closing:
                # Small low-pass filter, reduced for long fast strokes.
                lag=(w.smoothing.value()/100.)*min(1.,9/max(1.,math.hypot(x-a,y-b)))
                x+=(a-x)*lag;y+=(b-y)*lag
                d+=(old-d)*lag*.48
            if math.hypot(x-a,y-b)<.10 and abs(d-old)<.05:return
        pt=[round(x,3),round(y,3),round(d,3)]
        pts.append(pt);paint(self.tempbase if stroke.get("base") else self.layer,stroke,len(pts)-1)
        w.meter.setValue(round(pressure*100) if self.pointer=='pen' else 100)
        w.meter.setFormat(('压感 %p%' if self.pointer=='pen' else '鼠标 · 固定')+f'   {d:.1f} px')
        # Repaint the small dirty area for each pen sample, not the whole page.
        a,b,old=prev or pt
        margin=(max(old,d)*.5+3)*self.zoom+3
        self.update(QRectF(min(a,x)*self.zoom-margin,min(b,y)*self.zoom-margin,
                           abs(a-x)*self.zoom+2*margin,abs(b-y)*self.zoom+2*margin).toAlignedRect())
    def ink_finish(self):
        w=self.win
        if self.stroke is not None and self.stroke['points'] and w.p:
            if self.stroke.get('base'):
                w.p.setdefault('basewipe',[]).append(self.stroke);self.tempbase=None;w.preview()
            else:w.p.setdefault('ink',[]).append(self.stroke);w.inkinfo()
        self.pointer=None;self.stroke=None;self.update()
    def tabletEvent(self,e):
        w=self.win
        if w.mode!='ink' or not w.p or w.busy:
            e.ignore();return
        e.accept()
        if self.seltool.active():return self.seltool.input(e)
        t=e.type()
        dev=e.pointingDevice()
        erasing=(dev.pointerType()==QPointingDevice.PointerType.Eraser or e.button()==Qt.RightButton)
        pressure=max(0.,min(1.,float(e.pressure())))
        if self.pointer=='moving':
            if self.mover!='pen':return
            self.moving(e,t==QEvent.TabletRelease);return
        if t==QEvent.TabletPress:
            self.ink_begin(e,'pen',pressure,erasing)
        elif t==QEvent.TabletMove:
            if self.pointer=='pen':self.ink_add(e,pressure)
            else:self.cursor_at=e.position();self.update()
        elif t==QEvent.TabletRelease and self.pointer=='pen':
            self.ink_add(e,pressure,True);self.ink_finish()
    def ink_mouse(self,e):
        if self.seltool.active():return self.seltool.input(e)
        # Qt synthesizes a mouse event for an unhandled tablet event. Accepted
        # tablet strokes must never be overwritten by the fixed-width path.
        e.accept()
        if self.pointer=='moving':
            if self.mover!='mouse':return
            self.moving(e,e.type()==QEvent.MouseButtonRelease);return
        if self.pointer=='pen':return
        kind=e.type()
        if kind==QEvent.MouseButtonPress and e.button() in (Qt.LeftButton,Qt.RightButton):
            self.ink_begin(e,'mouse',1.,e.button()==Qt.RightButton)
        elif kind==QEvent.MouseMove:
            if self.pointer=='mouse' and e.buttons()&(Qt.LeftButton|Qt.RightButton):self.ink_add(e,1.)
            else:self.cursor_at=e.position();self.update()
        elif kind==QEvent.MouseButtonRelease and self.pointer=='mouse':
            self.ink_add(e,1.,True);self.ink_finish()
