"""Pixel selection of the transparent ink layer. Store transforms, not rendered pages."""
import math
import numpy as np
from PySide6.QtCore import Qt,QPointF,QRectF,QRect,QEvent
from PySide6.QtGui import QPainter,QPolygonF,QColor,QPen,QTransform,QImage

def bounds(img):
    a=np.frombuffer(img.constBits(),np.uint8).reshape(img.height(),img.bytesPerLine())[:,3:img.width()*4:4]
    ys=np.flatnonzero(a.any(1));xs=np.flatnonzero(a.any(0))
    if not len(xs):return QRect()
    return QRect(int(xs[0]),int(ys[0]),int(xs[-1]-xs[0]+1),int(ys[-1]-ys[0]+1))

def lift(img,path):
    poly=QPolygonF([QPointF(*p) for p in path])
    roi=poly.boundingRect().toAlignedRect().intersected(img.rect())
    if roi.isEmpty():return None
    piece=img.copy(roi)
    mask=QImage(roi.size(),img.format());mask.fill(Qt.transparent)
    p=QPainter(mask);p.translate(-roi.topLeft());p.setPen(Qt.NoPen);p.setBrush(Qt.white);p.drawPolygon(poly);p.end()
    p=QPainter(piece);p.setCompositionMode(QPainter.CompositionMode_DestinationIn);p.drawImage(0,0,mask);p.end()
    box=bounds(piece)
    if box.isEmpty():return None
    p=QPainter(img);p.setCompositionMode(QPainter.CompositionMode_DestinationOut);p.drawImage(roi.topLeft(),mask);p.end()
    return piece.copy(box),QRectF(box.translated(roi.topLeft())).center()

def matrix(pos,scale,angle):
    return QTransform().translate(pos.x(),pos.y()).rotate(angle).scale(scale,scale)
def target(pic):
    return QRectF(-pic.width()/2,-pic.height()/2,pic.width(),pic.height())
def draw(p,pic,pos,scale,angle):
    p.save();p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(pos);p.rotate(angle);p.scale(scale,scale)
    p.drawImage(target(pic),pic);p.restore()

def replay(img,s):
    if s['op']=='shift':
        prev=img.copy();img.fill(Qt.transparent)
        p=QPainter(img);p.drawImage(int(s['dx']),int(s['dy']),prev);p.end();return
    result=lift(img,s['path'])
    if result:
        piece,center=result
        p=QPainter(img);draw(p,piece,center+QPointF(s['dx'],s['dy']),s['scale'],s['angle']);p.end()
def verify(s,w,h):
    if not(abs(s['dx'])<=w and abs(s['dy'])<=h):raise ValueError('移动距离无效')
    if s['op']=='shift':return
    if s['op']!='lasso' or not .05<=s['scale']<=8 or not -360<=s['angle']<=360:raise ValueError('套索参数无效')
    if not 3<=len(s['path'])<=200000 or not all(0<=x<=w and 0<=y<=h for x,y in s['path']):raise ValueError('选区无效')

class Selection:
    def __init__(self,c):
        self.c=c;self.w=c.win;self.piece=None;self.path=[];self.drag=None;self.rest=None
    def reset(self):
        self.piece=self.rest=self.drag=None;self.path=[]
        if hasattr(self.w,'applysel'):self.w.applysel.setEnabled(False)
        self.c.update()
    def toggle(self,on):
        self.reset()
        if self.w.mode=='ink':self.c.setCursor(Qt.CrossCursor if on else Qt.BlankCursor)
        if on:
            self.w.original.setChecked(False);self.w.inkvisible.setChecked(True);self.c.setFocus()
            self.w.msg('套索  ·  围住笔迹，松开闭合。拖动选区，四角缩放，圆点旋转。')
    def active(self):
        return self.w.mode=='ink' and self.w.lassobtn.isChecked()
    def geometry(self):
        z=self.c.zoom;tr=matrix(self.pos,self.scale,self.angle);r=target(self.piece)
        pts=[tr.map(q)*z for q in [r.topLeft(),r.topRight(),r.bottomRight(),r.bottomLeft()]]
        up=(pts[0]+pts[1])/2;v=up-self.pos*z
        rot=up+v*(30/max(.001,math.hypot(v.x(),v.y())))
        if not self.c.rect().adjusted(8,8,-8,-8).contains(rot.toPoint()):
            up=(pts[2]+pts[3])/2;rot=up-v*(30/max(.001,math.hypot(v.x(),v.y())))
        return pts,up,rot
    def handles(self,p):
        z=self.c.zoom
        p.save();p.setRenderHint(QPainter.Antialiasing)
        if self.piece:
            pts,up,rot=self.geometry()
            p.setBrush(Qt.NoBrush)
            for col,width in [('#ffffff',3),('#6440e8',1.6)]:
                p.setPen(QPen(QColor(col),width));p.drawPolygon(QPolygonF(pts));p.drawLine(up,rot)
            p.setBrush(Qt.white)
            for v in pts:p.drawRect(QRectF(v.x()-4,v.y()-4,8,8))
            p.setBrush(QColor('#6546ea'));p.setPen(QPen(Qt.white,2));p.drawEllipse(rot,6,6)
        elif self.path:
            poly=QPolygonF([QPointF(*q)*z for q in self.path])
            p.setBrush(QColor(100,65,235,25));p.setPen(QPen(Qt.white,3));p.drawPolygon(poly)
            p.setPen(QPen(QColor('#5037d3'),1.6,Qt.DashLine));p.drawPolygon(poly)
        p.restore()
    def preview(self,p):
        p.save();p.scale(self.c.zoom,self.c.zoom)
        p.drawImage(0,0,self.rest);draw(p,self.piece,self.pos,self.scale,self.angle);p.restore()
    def input(self,e):
        e.accept();t=e.type();v=e.position();q=v/self.c.zoom
        if t in (QEvent.MouseButtonPress,QEvent.TabletPress):
            self.c.setFocus()
            if e.button()==Qt.RightButton:self.reset();return
            self.w.original.setChecked(False)
            if self.drag:return
            if not self.piece:
                if self.c.layer is None or not self.w.inkvisible.isChecked():self.w.msg('请先显示本页手写笔迹。');return
                self.drag='trace';self.path=[]
            else:
                pts,up,rot=self.geometry()
                near=lambda x:(x-v).manhattanLength()<16
                if not (near(rot) or any(map(near,pts)) or QPolygonF(pts).containsPoint(v,Qt.OddEvenFill)):
                    self.w.msg('请在框内拖动。按 Esc 取消，Enter 应用。');return
                self.drag='rotate' if near(rot) else 'scale' if any(map(near,pts)) else 'move'
                self.start=q;self.before=QPointF(self.pos);self.factor=self.scale;self.initial=self.angle
        if not self.drag:return
        end=t in (QEvent.MouseButtonRelease,QEvent.TabletRelease)
        if self.drag=='trace':
            pt=list(self.c.posim(e))
            if not self.path or pt!=self.path[-1]:self.path.append(pt)
            if end:
                self.rest=self.c.layer.copy()
                got=lift(self.rest,self.path) if len(self.path)>=3 else None
                if not got:self.reset();self.w.msg('没有圈到笔迹，请重新圈选。');return
                self.piece,self.center=got;self.pos=QPointF(self.center);self.scale=1.;self.angle=0.
                self.w.applysel.setEnabled(True)
        elif self.drag=='move':self.pos=self.before+q-self.start
        else:
            a=self.start-self.before;b=q-self.before
            if self.drag=='scale':
                self.scale=max(.05,min(8,self.factor*math.hypot(b.x(),b.y())/max(.001,math.hypot(a.x(),a.y()))))
            else:
                u=self.initial+math.degrees(math.atan2(b.y(),b.x())-math.atan2(a.y(),a.x()))
                self.angle=((round(u/15)*15 if e.modifiers()&Qt.ShiftModifier else u)+180)%360-180
        if end:self.drag=None
        self.c.update()
        if self.piece:self.info()
    def info(self):
        self.w.msg(f'选区   {self.scale:.0%}   {self.angle:+.1f}°   ·   Enter 应用   Esc 取消   Shift 旋转吸附 15°')
    def step(self,scale=1,angle=0):
        if self.piece:
            self.scale=max(.05,min(8,self.scale*scale));self.angle=(self.angle+angle+180)%360-180
            self.info();self.c.update();self.c.setFocus()
    def commit(self):
        if not self.piece:return True
        r=matrix(self.pos,self.scale,self.angle).mapRect(target(self.piece))
        if not QRectF(self.c.layer.rect()).adjusted(-.01,-.01,.01,.01).contains(r) or min(r.width(),r.height())<1:
            self.w.msg('变换超出画布或尺寸过小，请移回画布或调整比例。');return False
        delta=self.pos-self.center
        if abs(self.scale-1)>1e-7 or self.angle or delta.manhattanLength()>.001:
            self.w.snapshot()
            self.w.p['ink'].append(dict(op='lasso',path=self.path,dx=delta.x(),dy=delta.y(),scale=self.scale,angle=self.angle))
            self.c.reload_ink()
        self.reset();self.w.msg('已结束套索变换。按 L 继续圈选，B 返回画笔。');return True
