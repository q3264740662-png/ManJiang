"""Linked, read-only original-page viewer for translation review."""
from PySide6.QtCore import Qt,QRectF,QTimer
from PySide6.QtGui import QPainter,QColor,QPen,QFont
from PySide6.QtWidgets import QWidget,QScrollArea,QVBoxLayout,QSizePolicy
from studio import label,row,button,combo,rgbpix
import engine as E

class Canvas(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.setCursor(Qt.PointingHandCursor)
    def paintEvent(self,e):
        o=self.owner
        if not o.pic:return
        p=QPainter(self);p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(self.rect(),o.pic)
        p.setRenderHint(QPainter.Antialiasing)
        font=QFont();font.setPixelSize(12);font.setBold(True);p.setFont(font)
        for k,r in o.rects():
            active=k==o.active
            c=QColor('#de3a52' if active else '#6554da')
            p.setPen(QPen(c,3 if active else 1.4));p.setBrush(QColor(255,88,64,23) if active else Qt.NoBrush)
            p.drawRoundedRect(r,5,5)
            tag=QRectF(max(0,r.left()-1),max(0,r.top()-20),max(26,10*len(str(k[1]))+7),20)
            p.setPen(Qt.NoPen);p.setBrush(c);p.drawRoundedRect(tag,4,4)
            p.setPen(Qt.white);p.drawText(tag,Qt.AlignCenter,str(k[1]))
        p.end()
    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        o=self.owner
        hit=[(r.width()*r.height(),k) for k,r in o.rects() if r.contains(e.position())]
        if hit:o.pick(min(hit)[1])
    def wheelEvent(self,e):
        if e.modifiers()&Qt.ControlModifier:
            self.owner.scale(1.25 if e.angleDelta().y()>0 else .8);e.accept()
        else:e.ignore()

class Locator(QWidget):
    def __init__(self,d):
        super().__init__();self.d=d;self.pic=None;self.page=None;self.active=None;self.zoom=1
        self.setMinimumWidth(255)
        self.pages=sorted({k[0] for k in d.keys})
        v=QVBoxLayout(self);v.setContentsMargins(0,0,6,0)
        self.nav=combo([f'第 {i} 页' for i in self.pages])
        v.addLayout(row(self.nav,None,button('−',lambda:self.scale(.8),'small'),button('＋',lambda:self.scale(1.25),'small'),button('适宽',lambda:self.scale(0),'small')))
        self.title=label('原图定位','title')
        self.reassign=button('点图改配',lambda:None,'small')
        self.reassign.setCheckable(True)
        self.reassign.setToolTip('开启后，点选气泡可重新指定当前行的目标')
        v.addLayout(row(self.title,None,self.reassign))
        self.view=QScrollArea();self.view.setAlignment(Qt.AlignHCenter|Qt.AlignTop)
        self.view.setStyleSheet('QScrollArea{background:#eeeff6;border:1px solid #dedeea;border-radius:7px;}')
        self.canvas=Canvas(self);self.view.setWidget(self.canvas);v.addWidget(self.view,1)
        self.crop=label('选中译文后显示气泡原文');self.crop.setFixedHeight(126)
        self.crop.setAlignment(Qt.AlignCenter);self.crop.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.crop.setStyleSheet('background:#f3f3fc;border:1px solid #e4e3f1;border-radius:7px')
        v.addWidget(self.crop)
        v.addWidget(label('红框对应当前译文。点击气泡查找译文。开启「点图改配」可改目标。Ctrl + 滚轮缩放。'))
        self.nav.currentIndexChanged.connect(lambda i:self.load(self.pages[i]))
        n=d.win.pageslist.currentRow()+1
        self.load(n if n in self.pages else self.pages[0])
        QTimer.singleShot(0,lambda:self.scale(0))
    def rects(self):
        for k,b in self.d.rows.items():
            if k[0]==self.page and 'rect' in b:
                yield k,QRectF(*(x*self.zoom for x in b.get('origin',b['rect'])))
    def load(self,n):
        if n==self.page:return
        self.nav.blockSignals(True);self.nav.setCurrentIndex(self.pages.index(n));self.nav.blockSignals(False)
        self.active=None;self.crop.clear();self.page=n;self.title.setText('原图定位')
        try:self.pic=rgbpix(E.load(self.d.win.pages[n-1]['file']))
        except Exception:
            self.pic=None;self.title.setText('原图无法读取');self.canvas.update();return
        self.scale(0);self.view.verticalScrollBar().setValue(0)
    def scale(self,factor):
        if not self.pic:return
        self.zoom=max(.005,min(8,self.zoom*factor if factor else max(1,self.view.width()-20)/self.pic.width()))
        self.canvas.setFixedSize(max(1,round(self.pic.width()*self.zoom)),max(1,round(self.pic.height()*self.zoom)))
        self.focus_box()
    def focus_box(self):
        self.canvas.update()
        for k,r in self.rects():
            if k==self.active:
                for bar,val,span in [(self.view.horizontalScrollBar(),r.center().x(),self.view.viewport().width()),(self.view.verticalScrollBar(),r.center().y(),self.view.viewport().height())]:
                    bar.setValue(round(val-span/2))
    def locate(self,k):
        if k:self.load(k[0])
        self.active=k
        if k and self.pic and 'rect' in self.d.rows[k]:
            b=self.d.rows[k];x,y,w,h=b.get('origin',b['rect'])
            cut=self.pic.copy(x,y,w,h)
            self.crop.setPixmap(cut.scaled(max(100,self.view.width()-14),118,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        else:self.crop.setText('选中译文后显示气泡原文')
        self.title.setText(f'原图  ·  第 {k[0]} 页   /   气泡 {k[1]}' if k else '未指定气泡')
        self.focus_box()
    def pick(self,k):
        d=self.d;i=d.grid.currentRow()
        if not self.reassign.isChecked():
            found=next((j for j in range(len(d.mapping)) if d.dest(j)==k),None)
            if found is not None:
                d.grid.setCurrentCell(found,1);d.grid.scrollToItem(d.grid.item(found,1));d.detail(found)
            else:
                d.grid.setCurrentCell(-1,-1);self.locate(k);d.info.setText('这个气泡没有匹配到译文。先选表格行，再开启「点图改配」。')
            return
        if i<0 or not d.mapping:self.locate(k);return
        self.reassign.setChecked(False)
        pick=d.grid.cellWidget(i,2)
        pick.setCurrentIndex(d.keys.index(k)+1);self.locate(k)
