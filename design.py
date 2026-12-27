"""Qt-native editor visuals. No browser or external resources."""
from PySide6.QtCore import Qt, QRectF, QPointF, QSize, QVariantAnimation, QEasingCurve, QEvent
from PySide6.QtWidgets import (QPushButton, QFrame, QLabel,QScrollArea,QComboBox,QStyledItemDelegate,
    QStyle,QWidget,QHBoxLayout,QSpinBox,QAbstractSpinBox,QStyleOptionSpinBox,QApplication)
from PySide6.QtGui import (QColor,QIcon,QPainter,QPainterPath,QPen,QPixmap,QLinearGradient,
    QRadialGradient,QBrush,QPalette,QFont,QPolygonF,QFontMetrics,QCursor)
from functools import lru_cache

# Stroked glyphs, in the same 24 unit coordinate space.
paths={
 'pen':['3 21 5 15 17 3 21 7 9 19 3 21','14 6 18 10','5 15 9 19'],
 'scan':['8 3 4 3 3 4 3 8','16 3 20 3 21 4 21 8','3 16 3 20 4 21 8 21','16 21 20 21 21 20 21 16','7 9 17 9','7 12 17 12','7 15 13 15'],
 'region':['3 8 3 3 8 3','16 3 21 3 21 8','3 16 3 21 8 21','16 21 21 21 21 16','8 8 16 8','12 8 12 16','10 16 14 16'],
 'add':['5 12 19 12','12 5 12 19'],
 'select':['4 3 20 11 13 13 11 20 4 3','13 13 20 20'],
 'folder':['2 6 3 4 10 4 12 7 21 7 22 8 22 18 21 20 3 20 2 19 2 6','2 10 22 10'],
 'open':['2 17 2 5 3 4 9 4 12 7 20 7 20 10','2 19 6 11 22 11 19 20 3 20 2 19'],
 'save':['4 3 16 3 21 8 21 20 20 21 4 21 3 20 3 4 4 3','7 3 7 9 16 9 16 3','7 21 7 14 17 14 17 21'],
 'image':['4 3 20 3 21 4 21 20 20 21 4 21 3 20 3 4 4 3','3 18 9 12 13 16 16 13 21 18','8 7 9 7 9 8 8 8 8 7'],
 'copy':['7 7 20 7 21 8 21 20 20 21 8 21 7 20 7 7','3 16 3 4 4 3 16 3'],
 'paste':['8 5 5 5 4 6 4 20 5 21 19 21 20 20 20 6 19 5 16 5','8 7 8 3 16 3 16 7 8 7','8 12 16 12','8 16 14 16'],
 'export':['3 15 3 20 4 21 20 21 21 20 21 15','12 3 12 16','7 11 12 16 17 11'],
 'draw':['4 8 4 5 20 5 20 8','12 5 12 20','8 20 16 20'],
 'undo':['8 4 3 9 8 14','3 9 15 9 19 11 20 14 19 17 16 19 11 19'],
 'erase':['3 13 14 2 22 10 11 21 8 21 3 16 3 13','7 9 15 17','10 21 22 21'],
 'cut':['3 4 21 4','3 20 21 20','2 12 5 12','10 12 14 12','19 12 22 12'],
 'trash':['3 6 21 6','9 6 9 3 15 3 15 6','6 6 7 21 17 21 18 6','10 10 10 17','14 10 14 17'],
 'restore':['4 11 5 7 9 4 15 4 19 7 20 12 19 16 16 19 12 20 7 19 4 16','4 4 4 11 10 11'],
 'layers':['2 8 12 3 22 8 12 13 2 8','2 12 12 17 22 12','2 16 12 21 22 16'],
 'eye':['2 12 6 7 10 5 14 5 18 7 22 12 18 17 14 19 10 19 6 17 2 12'],
 'minus':['5 12 19 12'],
 'fit':['3 4 3 20','21 4 21 20','6 12 18 12','9 9 6 12 9 15','15 9 18 12 15 15'],
 'page':['5 2 15 2 20 7 20 22 5 22 5 2','14 2 14 8 20 8','9 12 16 12','9 16 14 16'],
 'box':['3 9 3 4 9 4','15 4 21 4 21 9','3 15 3 20 9 20','15 20 21 20 21 15','8 8 16 8 16 16 8 16 8 8'],
 'chat':['4 4 20 4 21 6 21 16 20 18 10 18 5 22 5 18 3 17 3 5 4 4','7 9 17 9','7 13 14 13']
}
@lru_cache(120)
def glyph(name,color='#4d5062'):
    pm=QPixmap(48,48);pm.fill(Qt.transparent);p=QPainter(pm);p.setRenderHint(QPainter.Antialiasing);p.scale(2,2)
    p.setPen(QPen(QColor(color),1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    for text in paths.get(name,[]):
        pts=list(map(int,text.split()))
        p.drawPolyline(QPolygonF([QPointF(a,b) for a,b in zip(pts[::2],pts[1::2])]))
    if name=='eye':p.drawEllipse(QPointF(12,12),3,3)
    if name=='logo':
        g=QLinearGradient(0,1,24,24);g.setColorAt(0,QColor('#9174ff'));g.setColorAt(1,QColor('#4931d6'))
        p.setPen(Qt.NoPen);p.setBrush(g);p.drawRoundedRect(QRectF(0,0,24,24),6,6)
        p.setBrush(QColor('#ffffff'));path=QPainterPath(QPointF(5,17))
        path.cubicTo(5,8,13,5,19,5);path.cubicTo(18,14,15,19,7,18)
        path.lineTo(15,9);path.closeSubpath();p.drawPath(path)
    p.end();pm.setDevicePixelRatio(2);return QIcon(pm)

class GlowButton(QPushButton):
    """One restrained sweep on hover. No continuously running animation."""
    def __init__(self,text):
        super().__init__(text)
        self.alpha=-1
        self.fx=QVariantAnimation(self);self.fx.setDuration(590);self.fx.setStartValue(-.45);self.fx.setEndValue(1.45)
        self.fx.valueChanged.connect(self.move_light)
    def move_light(self,x):self.alpha=x;self.update()
    def enterEvent(self,e):
        if self.isEnabled():self.fx.start()
        super().enterEvent(e)
    def paintEvent(self,e):
        super().paintEvent(e)
        if not self.fx.state():return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w=self.width();g=QLinearGradient(self.alpha*w-30,0,self.alpha*w+22,14)
        g.setColorAt(0,QColor(255,255,255,0));g.setColorAt(.5,QColor(255,255,255,60));g.setColorAt(1,QColor(255,255,255,0))
        p.setBrush(g);p.setPen(Qt.NoPen);p.drawRoundedRect(QRectF(self.rect()),8,8);p.end()

class MagicPanel(QWidget):
    def __init__(self):
        super().__init__();self.setAttribute(Qt.WA_Hover);self.setMouseTracking(True);self.hot=None
    def event(self,e):
        if e.type()==QEvent.HoverMove:self.hot=e.position();self.update()
        if e.type()==QEvent.Leave:self.hot=None;self.update()
        return super().event(e)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        r=QRectF(self.rect()).adjusted(1,1,-1,-1)
        g=QLinearGradient(0,0,self.width(),self.height())
        g.setColorAt(0,QColor('#f1efff'));g.setColorAt(1,QColor('#fafbff'))
        p.setPen(QColor('#e3dffd'));p.setBrush(g);p.drawRoundedRect(r,12,12)
        if self.hot is not None:
            g=QRadialGradient(self.hot,120);g.setColorAt(0,QColor(120,87,253,35));g.setColorAt(1,QColor(100,100,255,0))
            p.setPen(Qt.NoPen);p.setBrush(g);p.drawRoundedRect(r,12,12)
        p.end()

class Board(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setAlignment(Qt.AlignCenter)
        dot=QPixmap(18,18);dot.fill(QColor('#f0f1f7'))
        p=QPainter(dot);p.setRenderHint(QPainter.Antialiasing);p.setPen(Qt.NoPen);p.setBrush(QColor('#c9ccda'))
        p.drawEllipse(QPointF(9,9),.87,.87);p.end()
        self.dot=dot
        palette=self.viewport().palette()
        for role in (QPalette.Base,QPalette.Window):palette.setBrush(role,QBrush(dot))
        self.viewport().setPalette(palette);self.viewport().setAutoFillBackground(True)

    def paintEvent(self,event):
        p=QPainter(self.viewport());p.drawTiledPixmap(self.viewport().rect(),self.dot);p.end()

class Navigator(QWidget):
    def __init__(self,window):
        super().__init__()
        self.editor=window;self.pic=None;self.target=None
        self.setToolTip('在缩略图中点击或拖动，跳到对应位置')
        self.setCursor(Qt.PointingHandCursor);self.setMinimumHeight(80)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(),self.sizePolicy().Policy.Expanding)
        for bar in (window.scroll.horizontalScrollBar(), window.scroll.verticalScrollBar()):
            bar.valueChanged.connect(self.update);bar.rangeChanged.connect(self.update)
    def load(self):
        self.pic=self.editor.orig.scaled(260,750,Qt.KeepAspectRatio,Qt.SmoothTransformation) if self.editor.p else None
        self.update()
    def paintEvent(self,e):
        w=self.editor
        if not self.pic or not w.p:return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setBrush(QColor('#f8f9fd'));p.setPen(QColor('#e9eaf4'));p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),10,10)
        size=self.pic.size().scaled(max(1,self.width()-18),max(1,self.height()-18),Qt.KeepAspectRatio)
        a,b=size.width(),size.height();x=(self.width()-a)/2;y=(self.height()-b)/2
        self.target=QRectF(x,y,a,b);p.drawPixmap(self.target,self.pic,QRectF(self.pic.rect()))
        sx=w.scroll.horizontalScrollBar();sy=w.scroll.verticalScrollBar()
        r=QRectF(x+a*sx.value()/w.paper.width(),y+b*sy.value()/w.paper.height(),
                 min(a,a*w.scroll.viewport().width()/w.paper.width()),min(b,b*w.scroll.viewport().height()/w.paper.height()))
        p.fillRect(QRectF(x,y,a,r.top()-y),QColor(24,17,60,49))
        p.fillRect(QRectF(x,r.bottom(),a,max(0,y+b-r.bottom())),QColor(24,17,60,49))
        p.setBrush(QColor(124,90,255,28));p.setPen(QPen(QColor('#674aea'),2));p.drawRoundedRect(r,3,3);p.end()
    def mousePressEvent(self,e):
        if self.target and self.editor.p and e.buttons()&Qt.LeftButton:
            w=self.editor
            for val,start,span,bar,full,visible in [
                (e.position().x(),self.target.x(),self.target.width(),w.scroll.horizontalScrollBar(),w.paper.width(),w.scroll.viewport().width()),
                (e.position().y(),self.target.y(),self.target.height(),w.scroll.verticalScrollBar(),w.paper.height(),w.scroll.viewport().height())]:
                bar.setValue(round((val-start)*full/max(1,span)-visible/2))
    mouseMoveEvent=mousePressEvent

class Drop(QComboBox):
    def paintEvent(self,e):
        super().paintEvent(e)
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setPen(QPen(QColor('#55576d'),1.5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x=self.width()-14;y=self.height()/2
        p.drawPolyline(QPolygonF([QPointF(x-3,y-1),QPointF(x,y+2),QPointF(x+3,y-1)]));p.end()

class Number(QSpinBox):
    def paintEvent(self,e):
        super().paintEvent(e)
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setPen(QPen(QColor('#656780'),1.3,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x=self.width()-10
        for y,d in [(self.height()/2-4,-1),(self.height()/2+4,1)]:
            p.drawPolyline(QPolygonF([QPointF(x-2.5,y),QPointF(x,y+2*d),QPointF(x+2.5,y)]))
        p.end()

class PageRow(QStyledItemDelegate):
    def sizeHint(self,o,index):return QSize(145,82)
    def paint(self,p,o,index):
        p.save();p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform)
        r=QRectF(o.rect).adjusted(1,2,-1,-2);sel=bool(o.state&QStyle.State_Selected)
        p.setPen(QColor('#c6baff' if sel else '#e5e6ef'));p.setBrush(QColor('#f2efff' if sel else '#fafbfe'))
        p.drawRoundedRect(r,10,10)
        pm=index.data(Qt.UserRole)
        if pm and not pm.isNull():
            dest=QRectF(r.x()+9,r.y()+8,45,61)
            clip=QPainterPath();clip.addRoundedRect(dest,5,5)
            p.save();p.setClipPath(clip);p.fillRect(dest,Qt.white)
            q=min(45/pm.width(),61/pm.height())
            p.drawPixmap(QRectF(dest.center().x()-q*pm.width()/2,dest.center().y()-q*pm.height()/2,q*pm.width(),q*pm.height()),pm,QRectF(pm.rect()));p.restore()
        f=o.font;f.setPixelSize(13);f.setWeight(QFont.DemiBold);p.setFont(f)
        p.setPen(QColor('#292942'));txt=index.data(Qt.DisplayRole)
        p.drawText(QRectF(r.x()+64,r.y()+15,r.width()-69,21),Qt.AlignVCenter|Qt.AlignLeft,QFontMetrics(f).elidedText(txt,Qt.ElideMiddle,max(14,int(r.width()-70))))
        f.setPixelSize(11);f.setWeight(QFont.Normal);p.setFont(f);p.setPen(QColor('#6b638e' if sel else '#838599'))
        p.drawText(QRectF(r.x()+64,r.y()+40,r.width()-67,18),Qt.AlignVCenter|Qt.AlignLeft,index.data(Qt.UserRole+1) or '')
        p.restore()
