from PySide6.QtCore import Qt,QPointF,QRectF,QSize,QTimer,QThread,Signal,QStandardPaths
from PySide6.QtGui import QImage,QPixmap,QPainter,QPen,QColor,QFont,QShortcut,QKeySequence,QIcon,QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QScrollArea,QHBoxLayout,QVBoxLayout,QGridLayout,
    QLabel,QPushButton,QComboBox,QListWidget,QFileDialog,QMessageBox,QPlainTextEdit,QSpinBox,QCheckBox,QColorDialog,
    QButtonGroup,QDialog,QFrame,QSplitter,QSizePolicy,QTabWidget,QProgressBar,QMenu,QSlider,QLineEdit)
import engine as E
import ink as Ink
import region as R
import translate_local as T
import threading
from PySide6.QtGui import QTextCursor
from design import Board, MagicPanel, GlowButton, PageRow, Drop, Number, glyph, Navigator
import exchange as X
from pathlib import Path
from copy import deepcopy
import tempfile,sys,os,shutil,json,zipfile,traceback
ROOT=E.ROOT
EXT={'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}
def button(s,fn,kind='',ico='',tip=''):
    w=GlowButton(s) if kind in ('dark','main') else QPushButton(s)
    if ico:
        w.setIcon(glyph(ico,'#ffffff' if kind in ('dark','main') else '#5143ac' if ico=='region' else '#515568'))
        w.setIconSize(QSize(16,16))
    if tip:w.setToolTip(tip);w.setAccessibleName(tip)
    w.clicked.connect(lambda checked=False:fn());w.setObjectName(kind)
    w.setCursor(Qt.PointingHandCursor)
    return w
def combo(items):
    c=Drop();c.addItems(items);return c
def layout(parent,vertical=True,margin=0,gap=7):
    l=(QVBoxLayout if vertical else QHBoxLayout)(parent);l.setContentsMargins(*([margin]*4));l.setSpacing(gap);return l
def row(*widgets):
    h=layout(None,False)
    for w in widgets:
        if w==None:h.addStretch()
        else:h.addWidget(QLabel(w) if isinstance(w,str) else w)
    return h
def spin(low,high,step=1):
    s=Number();s.setRange(low,high);s.setSingleStep(step);s.setKeyboardTracking(False);return s
def label(text,kind='caption'):
    w=QLabel(text);w.setObjectName(kind);w.setWordWrap(True);return w
def page(name,path):
    return {'name':name,'file':str(path),'cuts':[],'blocks':[],'protect':True}
def rgbpix(im):
    raw=im.tobytes()
    return QPixmap.fromImage(QImage(raw,im.width,im.height,3*im.width,QImage.Format_RGB888).copy())

class Worker(QThread):
    progress=Signal(str)
    def __init__(self,task):
        super().__init__();self.task=task;self.error=None
    def run(self):
        try:self.result=self.task(self.progress.emit)
        except Exception as exc:self.error=str(exc) or traceback.format_exc()[-500:]

class Paper(Ink.CanvasInk,QWidget):
    def __init__(self,win):
        super().__init__();self.win=win;self.zoom=1.;self.action=None;self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus);self.setFixedSize(10,10);self.init_ink()
    def posim(self,e):
        return (max(0,min(self.win.im.width,round(e.position().x()/self.zoom))),
                max(0,min(self.win.im.height,round(e.position().y()/self.zoom))))
    def paintEvent(self,event):
        w=self.win
        if w.p is None:return
        p=QPainter(self);p.setRenderHint(QPainter.SmoothPixmapTransform)
        if w.mode=='sample':
            p.drawPixmap(self.rect(),w.orig);p.end();return
        p.drawPixmap(self.rect(),w.orig if w.original.isChecked() else w.pix)
        if self.stroke and self.stroke.get('base') and getattr(self,'tempbase',None) is not None:
            p.drawImage(self.rect(),self.tempbase)
        if self.layer is not None and w.p.get('showink',True) and not w.original.isChecked():
            dx,dy=self.delta if self.pointer=='moving' else (0,0)
            if self.seltool.piece:self.seltool.preview(p)
            else:p.drawImage(self.rect().translated(round(dx*self.zoom),round(dy*self.zoom)),self.layer)
            if self.seltool.active():self.seltool.handles(p)
        if w.guides.isChecked() or self.action:
            z=self.zoom
            p.setRenderHint(QPainter.Antialiasing);p.setFont(QFont('Arial',9,600))
            for i,b in enumerate(w.p['blocks']):
                r=QRectF(*[v*z for v in b['rect']]);active=i==w.sel
                color=QColor('#6c50ec' if active else '#7d8099')
                p.setPen(QPen(color,2 if active else 1,Qt.SolidLine if active else Qt.DashLine))
                if b['shape']=='oval':p.drawEllipse(r)
                else:p.drawRect(r)
                badge=QRectF(max(0,r.x()-4),max(0,r.y()-5),22,18)
                p.setPen(Qt.NoPen);p.setBrush(color);p.drawRoundedRect(badge,5,5);p.setBrush(Qt.NoBrush);p.setPen(Qt.white);p.drawText(badge,Qt.AlignCenter,str(i+1))
                if active:
                    p.fillRect(QRectF(r.right()-6,r.bottom()-6,10,10),color)
                    if w.mode=='erase':
                        p.setPen(QPen(QColor('#d95d53'),1,Qt.DashLine))
                        for a in b['areas']:p.drawRect(QRectF(*[v*z for v in a]))
            for i,y in enumerate(w.p['cuts']):
                pen=QPen(QColor('#ec7336'),2,Qt.DashLine);p.setPen(pen)
                p.drawLine(QPointF(0,y*z),QPointF(self.width(),y*z))
                r=QRectF(self.width()-73,y*z-11,73,22);p.fillRect(r,pen.color());p.setPen(Qt.white)
                p.drawText(r,Qt.AlignCenter,f'{i+1}  /  {y}')
            if self.action in ['draw','erase']:
                p.setPen(QPen(QColor('#008675' if self.action=='draw' else '#df5746'),2))
                p.drawRect(QRectF(*[n*z for n in self.draft]))
        if self.action=='ocr' or w.scanbox:
            z=self.zoom;rect=QRectF(*[v*z for v in (w.scanbox or self.draft)])
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(rect,QColor(107,85,251,30))
            p.setPen(QPen(QColor('#7255eb'),2,Qt.DashLine));p.drawRect(rect)
            p.setPen(QPen(QColor('#5032d0'),3,Qt.SolidLine,Qt.RoundCap))
            for pt,dx,dy in [(rect.topLeft(),1,1),(rect.bottomLeft(),1,-1),(rect.topRight(),-1,1),(rect.bottomRight(),-1,-1)]:
                p.drawLine(pt,pt+QPointF(dx*min(11,rect.width()/2),0))
                p.drawLine(pt,pt+QPointF(0,dy*min(11,rect.height()/2)))
            if w.scanbox:
                sy=rect.top()+w.scanphase*rect.height()
                p.setPen(QPen(QColor('#6445ff'),2));p.drawLine(QPointF(rect.left(),sy),QPointF(rect.right(),sy))
            badge=QRectF(max(0,min(rect.left(),self.width()-95)),max(0,rect.top()-26),94,22)
            p.setPen(Qt.NoPen);p.setBrush(QColor('#5233ce'));p.drawRoundedRect(badge,5,5)
            p.setPen(Qt.white);p.drawText(badge,Qt.AlignCenter,'正在识别…' if w.scanbox else f'{self.draft[2]} × {self.draft[3]}')
        self.ink_cursor(p)
        p.end()
    def mousePressEvent(self,e):
        w=self.win
        if w.p is None or w.busy:return
        if w.mode=="ink":self.ink_mouse(e);return
        self.setFocus();x,y=self.posim(e);self.start=(x,y)
        if w.mode=='sample':
            if e.button()==Qt.LeftButton:
                val='#%02x%02x%02x'%w.im.getpixel((min(w.im.width-1,int(x)),min(w.im.height-1,int(y))))
                w.set_color(val)
            elif e.button()==Qt.RightButton:w.toolmap['select'].click()
            return
        near=next((i for i,c in enumerate(w.p['cuts']) if abs(c-y)<7/self.zoom),-1)
        if e.button()==Qt.RightButton:
            if w.mode=='ocr':w.modes[0].click();return
            if near>=0:w.snapshot();w.p['cuts'].pop(near);w.refresh()
            return
        if e.button()!=Qt.LeftButton:return
        w.guides.setChecked(True)
        if w.mode=='cut' or (w.mode=='select' and near>=0):
            w.snapshot();self.action='cut'
            if near<0:w.p['cuts'].append(max(1,min(w.im.height-1,y)));near=len(w.p['cuts'])-1
            self.index=near;self.update();return
        if w.mode=='ocr':
            self.action='ocr';self.draft=[x,y,1,1];self.update();return
        if w.mode in ['draw','erase']:
            if w.mode=='erase' and w.current() is None:w.msg('请先在右侧选中一条对白');return
            w.snapshot();self.action=w.mode;self.draft=[x,y,1,1];return
        for i in reversed(range(len(w.p['blocks']))):
            a,b,c,d=w.p['blocks'][i]['rect'];tol=10/self.zoom
            scale=abs(a+c-x)<tol and abs(b+d-y)<tol
            if scale or (a<=x<=a+c and b<=y<=b+d):
                w.tabs.setCurrentIndex(0);w.select(i);w.snapshot();self.before=[a,b,c,d]
                self.action='resize' if scale else 'move';return
        w.select(-1)
    def mouseMoveEvent(self,e):
        w=self.win
        if w.mode=="ink" and w.p and not w.busy:self.ink_mouse(e);return
        if w.mode=='sample' and w.p and not w.busy:
            x,y=self.posim(e)
            c='#%02X%02X%02X'%w.im.getpixel((min(w.im.width-1,int(x)),min(w.im.height-1,int(y))))
            w.msg('原图取色   '+c+'     ·   左键应用，右键或 Esc 取消');return
        if not self.action or w.p is None:return
        x,y=self.posim(e);u,v=self.start;W,H=w.im.size
        if self.action in ['draw','erase','ocr']:self.draft=E.box(min(x,u),min(y,v),max(x,u),max(y,v),W,H)
        elif self.action=='cut':w.p['cuts'][self.index]=min(H-1,max(1,y))
        else:
            a,b,c,d=self.before
            if self.action=='resize':r=[a,b,min(W-a,max(12,c+x-u)),min(H-b,max(12,d+y-v))]
            else:r=[min(W-c,max(0,a+x-u)),min(H-d,max(0,b+y-v)),c,d]
            w.current()['rect']=r
        self.update()
    def mouseReleaseEvent(self,e):
        w=self.win
        if w.mode=="ink" and w.p and not w.busy:self.ink_mouse(e);return
        if not self.action:return
        self.mouseMoveEvent(e)
        if self.action=='ocr':
            self.action=None;self.update();w.start_region(self.draft.copy());return
        if self.action in ('draw','erase') and min(self.draft[2:])>=5:
            if self.action=='draw':
                w.p['blocks'].append(E.block(self.draft,shape='rect'));w.sel=len(w.p['blocks'])-1
            else:
                w.current()['areas']=[self.draft.copy()]
                w.current().pop('bubble',None);w.current().pop('rebuild',None)
            w.modes[0].click()
        if self.action=='cut':w.p['cuts']=sorted(set(w.p['cuts']))
        self.action=None;w.refresh()
    def wheelEvent(self,e):
        if self.stroke or self.pointer=='moving':e.accept();return
        if e.modifiers() & Qt.ControlModifier:
            self.win.scale(1.15 if e.angleDelta().y()>0 else 1/1.15);e.accept()
        else:e.ignore()

class Studio(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('漫匠');self.resize(1350,880)
        self.setMinimumSize(1040,660);self.setAcceptDrops(True)
        self.lastpaste=[];self.pages=[];self.p=None;self.sel=-1;self.busy=False;self.sync=False;self.dirty=False;self.history=[];self.future=[]
        self.temp=tempfile.TemporaryDirectory();self.cache=Path(self.temp.name);self.font=E.FONT
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.preview)
        self.editing=None
        self.setWindowIcon(glyph('logo'))
        root=QWidget();self.setCentralWidget(root);body=layout(root,gap=0)
        top=QFrame();top.setObjectName('bar');bar=layout(top,False,0,6);bar.setContentsMargins(13,11,13,11)
        logo=QLabel();logo.setPixmap(glyph('logo').pixmap(32,32));bar.addWidget(logo)
        bar.addWidget(label('漫匠','brand'));bar.addSpacing(6)
        for name,fn,ic in [('导入图片',self.images,'image'),('文件夹',self.folder,'folder'),('打开工程',self.open_project,'open'),('保存工程',self.save_project,'save')]:
            bar.addWidget(button(name,fn,'flat',ic))
        bar.addStretch()
        self.lang=combo(['英文识别','日文识别','韩文识别']);bar.addWidget(self.lang)
        bar.addWidget(button('整页识别',lambda:self.process('read'),'','scan'))
        self.autobutton=button('一键汉化',lambda:self.translate('auto'),'main','chat','识别空白页并翻译空框，按左侧范围处理  ·  F5')
        bar.addWidget(self.autobutton)
        bar.addSpacing(3);self.export_btn=button('导出本页',lambda:self.output('page'),'dark','export')
        bar.addWidget(self.export_btn)
        body.addWidget(top)
        self.topbar=top
        split=QSplitter();self.mainpane=split;split.setChildrenCollapsible(False);body.addWidget(split,1)
        left=QFrame();left.setObjectName('side');v=layout(left,True,13,7);left.setMinimumWidth(192);left.setMaximumWidth(304)
        self.count=label('页面','title');v.addLayout(row(self.count,None,button('',self.images,'small','add','添加页面')))
        self.pageslist=QListWidget();self.pageslist.setObjectName('pages');self.pageslist.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pageslist.setItemDelegate(PageRow(self.pageslist));self.pageslist.setMinimumHeight(75)
        self.pageslist.currentRowChanged.connect(self.switch);v.addWidget(self.pageslist,1);self.sidebar=v
        v.addWidget(button('批量识别空白页',lambda:self.process('all'),'','scan'))
        v.addLayout(row(button('移除',self.remove,'flat','trash'),None,button('清空',self.clear,'flat')))
        v.addSpacing(4)
        panel=MagicPanel();z=layout(panel,True,10,6)
        z.addWidget(label('翻译范围','title'))
        self.scope=combo(['当前页','全部页面']);z.addWidget(self.scope)
        self.fillmt=button('翻译空框',self.translate,'dark','chat','翻译选定范围内有原文、没有译文的框')
        self.onlinebtn=button('在线翻译  F7',lambda:self.semantic(cloud=True),'main','chat')
        z.addWidget(self.onlinebtn)
        z.addWidget(self.fillmt)
        self.aibtn=button('AI 译文匹配',self.semantic,'small','region','粘贴 ChatGPT、Gemini 的中文对白或截图  ·  F6')
        z.addWidget(self.aibtn)
        self.prompt=QCheckBox('附带翻译提示词');self.prompt.setChecked(True);z.addWidget(self.prompt)
        z.addLayout(row(button('复制原文',self.copytext,'small'),button('粘贴译文',self.paste,'small')))
        z.addLayout(row(button('导出 TXT',lambda:self.copytext(True),'small'),button('撤回回填',self.undo_paste,'small')))
        v.addWidget(panel)
        self.install=button('导入模型',self.setupmodel,'small')
        self.model_status()
        v.addLayout(row(self.install,button('打开示例',self.example,'small')))
        split.addWidget(left)
        center=QFrame();center.setObjectName('middle');v=layout(center,True,0,0)
        tool=QFrame();tool.setObjectName('tool');t=layout(tool,False,8,3)
        self.mode='select';self.modes=[];self.group=QButtonGroup(self);self.toolmap={}
        for txt,code,ico,tip in [('选择','select','select','移动和缩放文本框  ·  Esc'),('框选识别','ocr','region','拖选漏识别的对白  ·  F2'),('文本框','draw','draw','手动画框嵌字'),('手写','ink','pen','压感画笔 B，橡皮 E'),('擦字区','erase','erase','重设当前框的擦字范围'),('分割线','cut','cut','单击添加，拖动调整，右键删除')]:
            b=button(txt,lambda c=code:self.setmode(c),'dock',ico,tip);b.setCheckable(True);self.group.addButton(b);self.modes.append(b);self.toolmap[code]=b;t.addWidget(b)
        self.modes[0].setChecked(True);t.addStretch()
        self.original=button('',lambda:self.paper.update(),'flat','eye','显示原图');self.original.setCheckable(True);t.addWidget(self.original)
        self.guides=button('',lambda:self.paper.update(),'flat','layers','显示或隐藏辅助线');self.guides.setCheckable(True);self.guides.setChecked(True);t.addWidget(self.guides)
        v.addWidget(tool)
        self.scroll=Board();self.paper=Paper(self);self.scroll.setWidget(self.paper);v.addWidget(self.scroll,1)
        self.map=Navigator(self);self.sidebar.insertWidget(2,self.map,2)
        foot=QFrame();foot.setObjectName('foot');h=layout(foot,False,7,3)
        self.scaleLabel=label('100%','title');self.scaleLabel.setMinimumWidth(45);self.scaleLabel.setAlignment(Qt.AlignCenter)
        self.dims=label('')
        for w in [button('撤销',self.undo,'flat','undo'),self.dims,None,button('',lambda:self.scale(.84),'flat','minus','缩小'),self.scaleLabel,
                  button('',lambda:self.scale(1.2),'flat','add','放大'),None,button('适宽',lambda:self.scale('width'),'flat','fit'),button('整页',lambda:self.scale('fit'),'flat','box')]:
            if w is None:h.addStretch()
            else:h.addWidget(w)
        v.addWidget(foot);split.addWidget(center)
        self.tabs=QTabWidget();self.tabs.setMinimumWidth(321);self.tabs.setMaximumWidth(470)
        self.tabs.setDocumentMode(True);self.tabs.tabBar().setExpanding(True)
        def tab(name):
            scroll=QScrollArea();scroll.setFrameShape(QFrame.NoFrame);scroll.setWidgetResizable(True)
            w=QWidget();w.setObjectName('right');scroll.setWidget(w);self.tabs.addTab(scroll,name)
            return layout(w,True,15,10)
        v=tab('对白与排版')
        self.bcount=label('对白','title');self.filled=label('','badge')
        v.addLayout(row(self.bcount,self.filled,None,button('',self.delete,'small','trash','删除当前文本框')))
        self.lst=QListWidget();self.lst.setMinimumHeight(80);self.lst.setMaximumHeight(202);self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lst.currentRowChanged.connect(lambda i:self.select(i,True));v.addWidget(self.lst,1)
        self.editor=QWidget();g=layout(self.editor,True,0,7)
        self.again=button('重识别此框',self.retry,'small','restore','只更新本框原文，不改译文  ·  F3')
        self.one=button('翻译此框',lambda:self.translate('one'),'small','chat','只翻译当前原文  ·  F4')
        g.addLayout(row(label('原文','title'),None,self.again,self.one))
        self.src=QPlainTextEdit();self.src.setFixedHeight(66);self.src.setPlaceholderText('框选文字或在此输入原文');g.addWidget(self.src)
        self.actual=label('');self.actual.setWordWrap(False);g.addLayout(row(label('中文译文','title'),None,self.actual))
        self.zh=QPlainTextEdit();self.zh.setObjectName('zh');self.zh.setMinimumHeight(84);self.zh.setMaximumHeight(140);self.zh.setPlaceholderText('输入译文，回车可换行');g.addWidget(self.zh,1)
        g.addSpacing(5);g.addWidget(label('嵌字设置','title'))
        self.shape=combo(['椭圆气泡','矩形框']);self.erase=combo(['智能擦字','填白','修复背景','保留原文'])
        g.addLayout(row(self.shape,self.erase))
        self.fontsize=spin(0,320);self.fontsize.setSpecialValueText('自动');self.fontsize.setSuffix(' px')
        self.stroke=spin(0,12);self.gap=spin(0,100,5);self.gap.setSuffix('%')
        self.swatch=button('',self.choose_color,'small','','自选译文字色');self.swatch.setFixedSize(27,27)
        self.sizeslider=QSlider(Qt.Horizontal);self.sizeslider.setRange(6,320);self.sizeslider.setPageStep(2)
        self.sizeslider.setToolTip('目标字号 6–320 px。气泡空间不足时自动缩小。')
        self.sizeslider.valueChanged.connect(lambda n:None if self.sync else self.fontsize.setValue(n))
        self.fontsize.valueChanged.connect(self.set_size)
        g.addLayout(row('字号',button('−',lambda:self.shift_size(-1),'small'),self.fontsize,button('＋',lambda:self.shift_size(1),'small'),None,button('自动',lambda:self.fontsize.setValue(0),'small')))
        g.addWidget(self.sizeslider)
        self.sizebackup=[];self.sizeback=button('撤回同步',self.undo_size,'small');self.sizeback.setEnabled(False)
        g.addLayout(row(button('同步本页',lambda:self.batch_size(False),'small'),button('同步全部页',lambda:self.batch_size(True),'small'),self.sizeback))
        self.gap.setFixedWidth(71);self.stroke.setFixedWidth(57)
        g.addLayout(row('行距',self.gap,None,'白色描边',self.stroke))
        self.hexedit=QLineEdit();self.hexedit.setMaxLength(9);self.hexedit.setFixedWidth(83)
        self.hexedit.setStyleSheet('QLineEdit{background:#fff;border:1px solid #dddfea;border-radius:7px;padding:5px 3px;}QLineEdit:focus{border-color:#8060ec;}')
        self.hexedit.setAlignment(Qt.AlignCenter);self.hexedit.setToolTip('输入 #RRGGBB，回车应用')
        self.hexedit.editingFinished.connect(self.color_hex)
        self.eyebtn=button('吸色',self.start_sample,'small','','从原图取色，按 Esc 取消')
        self.restorebtn=button('原色',self.restore_color,'small','','恢复本框第一次调色前的颜色')
        g.addLayout(row(label('字色','title'),self.swatch,self.hexedit,None,self.eyebtn,self.restorebtn))
        palette=row();self.colors=[]
        for color in ['#000000','#ffffff','#474857','#ce2356','#ed6934','#ce8c01','#16836a','#2374df','#714dc9']:
            b=button('',lambda c=color:self.set_color(c))
            b.setFixedSize(22,22);b.setToolTip(color.upper());b.setAccessibleName('字色 '+color)
            b.setStyleSheet(f'QPushButton{{background:{color};border:1px solid #d0d0dc;border-radius:11px;padding:0;min-height:0;}} QPushButton:hover{{border:2px solid #9878ff;}}')
            self.colors.append(b);palette.addWidget(b)
        g.addLayout(palette)
        self.colorbackup=[];self.colorback=button('撤回调色',self.undo_color,'small');self.colorback.setEnabled(False)
        g.addLayout(row(button('本页同色',lambda:self.batch_color(False),'small'),button('全部同色',lambda:self.batch_color(True),'small'),self.colorback))
        v.addWidget(self.editor)
        self.fontbutton=button('寒蝉半圆体 M',self.choose_font)
        v.addLayout(row('字体',self.fontbutton,button('还原',lambda:self.setfont(E.FONT),'flat')))
        self.warning=label('','warning');v.addWidget(self.warning)
        v=tab('分割与导出');self.parts=label('分段','title')
        v.addLayout(row(self.parts,None,button('清线',lambda:self.setcuts([]),'small')))
        v.addLayout(row(button('手动分割',lambda:self.toolmap['cut'].click(),'','cut'),button('找白边',self.detect_cuts,'','scan')))
        v.addWidget(label('单击画面添加分割线，拖动调整，右键删除。'))
        self.num=spin(1,999);self.num.setValue(3)
        v.addLayout(row('等分',self.num,button('应用',self.even),None,button('删末线',self.lastcut)))
        self.protect=QCheckBox('跨线气泡保留完整副本（局部重叠）');self.protect.toggled.connect(self.change_protect);v.addWidget(self.protect)
        self.cutnote=label('','warning');v.addWidget(self.cutnote)
        self.segments=QListWidget();self.segments.setMinimumHeight(110);self.segments.setMaximumHeight(250)
        self.segments.itemClicked.connect(self.show_segment);v.addWidget(self.segments)
        v.addSpacing(8);self.format=combo(['PNG','JPG']);v.addLayout(row(label('导出格式','title'),None,self.format))
        v.addWidget(button('按分段导出本页',lambda:self.output('page'),'dark','export'))
        v.addWidget(button('导出本页整图',lambda:self.output('full')))
        v.addWidget(button('按各页分段批量导出',lambda:self.output('all')))
        v.addStretch()
        v=tab('手写')
        self.inkcolor='#202036';self.pen=button('画笔  B',lambda:self.pick_ink(False),'','pen')
        self.eraser=button('擦笔迹  E',lambda:self.pick_ink(True),'','erase')
        self.inkgroup=QButtonGroup(self)
        for ctrl in (self.pen,self.eraser):ctrl.setCheckable(True);self.inkgroup.addButton(ctrl)
        self.pen.setChecked(True)
        v.addLayout(row(self.pen,self.eraser))
        self.sample=Ink.Sample(self);v.addWidget(self.sample)
        self.baseerase=button('擦原画 · 填白',lambda:self.special_tool(False))
        self.moveink=button('移动手写层',lambda:self.special_tool(True))
        for b in [self.baseerase,self.moveink]:
            b.setCheckable(True);self.inkgroup.addButton(b)
        v.addLayout(row(self.baseerase,self.moveink))
        tool=self.paper.seltool
        self.lassobtn=button('自由套索  L',self.pick_lasso,'','region')
        self.lassobtn.setCheckable(True);self.inkgroup.addButton(self.lassobtn)
        self.lassobtn.toggled.connect(tool.toggle)
        self.applysel=button('应用',tool.commit,'main');self.applysel.setEnabled(False)
        v.addLayout(row(self.lassobtn,self.applysel,button('取消',tool.reset,'small')))
        self.options=QWidget();bar2=layout(self.options,True,0,4)
        bar2.addLayout(row(button('缩小',lambda:tool.step(.9),'small'),button('放大',lambda:tool.step(1/.9),'small'),button('−15°',lambda:tool.step(angle=-15),'small'),button('＋15°',lambda:tool.step(angle=15),'small')))
        bar2.addWidget(label('拖动框内移动，拖四角缩放，拖圆点旋转。Enter 应用，Esc 取消。'))
        v.addWidget(self.options);self.options.hide();self.lassobtn.toggled.connect(self.options.setVisible)
        v.addLayout(row(label('擦原画会刷白底图，保留译文与手写。'),button('恢复原画',self.restore_base,'small')))
        palette=row()
        for color in ['#202036','#ffffff','#cb385e','#e57038','#6452d6','#168274']:
            b=button('',lambda c=color:self.ink_color(c))
            b.setFixedSize(26,26);b.setToolTip(color)
            b.setStyleSheet(f'QPushButton{{background:{color};border:1px solid #cbc9dc;border-radius:13px;padding:0;min-height:0;}} QPushButton:hover{{border:2px solid #ac94fc;}}')
            palette.addWidget(b)
        self.inkswatch=button('自选',lambda:self.ink_color(None),'small')
        palette.addWidget(self.inkswatch);v.addLayout(palette)
        self.brushsize=Ink.slider(v,'画笔直径',1,180,12,' px')
        self.rubber=Ink.slider(v,'橡皮直径',1,260,35,' px')
        self.smoothing=Ink.slider(v,'平滑',0,85,20,'%')
        self.pressure=QCheckBox('用笔压控制直径');self.pressure.setChecked(True)
        self.curve=combo(['线性','轻压灵敏','重压加粗'])
        v.addLayout(row(self.pressure,None,self.curve))
        self.minsize=Ink.slider(v,'最小直径',0,100,10,'%')
        self.meter=QProgressBar();self.meter.setRange(0,100);self.meter.setValue(0)
        self.meter.setFormat('等待落笔');self.meter.setAlignment(Qt.AlignCenter);self.meter.setFixedHeight(24);v.addWidget(self.meter)
        for s in (self.brushsize,self.minsize):s.valueChanged.connect(self.sample.update)
        self.curve.currentIndexChanged.connect(self.sample.update)
        self.pressure.toggled.connect(self.sample.update);self.pressure.toggled.connect(self.curve.setEnabled);self.pressure.toggled.connect(self.minsize.setEnabled)
        self.inkvisible=QCheckBox('显示并导出本页笔迹');self.inkvisible.setChecked(True)
        self.inkvisible.toggled.connect(self.visibility)
        self.inkcount=label('0 笔','badge')
        v.addLayout(row(self.inkvisible,None,self.inkcount))
        v.addLayout(row(button('撤销',self.undo,'small','undo'),button('重做',self.redo,'small','restore'),button('清空笔迹',self.clear_ink,'small')))
        self.blankbtn=button('擦除选框原字',self.toggle_blank,'','chat')
        v.addWidget(self.blankbtn)
        v.addWidget(button('单独保存透明笔迹 PNG',self.save_layer,'','export'))
        v.addWidget(label('右键只擦手写笔迹。擦原画会涂白，可按 Ctrl+Z 撤销。移动手写层后按 B 继续写。'))
        v.addStretch()
        self.tabs.currentChanged.connect(self.on_tab)
        split.addWidget(self.tabs);split.setSizes([222,784,344]);split.setStretchFactor(1,1)
        statusbox=QFrame();statusbox.setObjectName('progress');sb=layout(statusbox,False,0,12);sb.setContentsMargins(14,5,14,5)
        self.status=label('','status');self.status.setMinimumWidth(1)
        self.local=label('●   本地编辑','live')
        self.stopflag=threading.Event()
        self.cancel=button('取消',self.request_stop,'small');self.cancel.hide()
        sb.addWidget(self.status,1);sb.addWidget(self.cancel);sb.addWidget(self.local);sb.addWidget(label('漫匠  1.7','caption'));body.addWidget(statusbox)
        self.scanbox=None;self.scanphase=0
        self.scanclock=QTimer(self);self.scanclock.setInterval(33);self.scanclock.timeout.connect(self.sweep)
        self.src.textChanged.connect(lambda:self.updateblock('src',self.src.toPlainText()))
        self.zh.textChanged.connect(lambda:self.updateblock('zh',self.zh.toPlainText()))
        for key,widget in [('stroke',self.stroke),('gap',self.gap)]:
            widget.valueChanged.connect(lambda n,k=key:self.updateblock(k,n))
        self.shape.currentIndexChanged.connect(lambda i:self.updateblock('shape',['oval','rect'][i]))
        self.erase.currentIndexChanged.connect(lambda i:self.updateblock('erase',['smart','white','repair','none'][i]))
        for key,fn in [('F7',lambda:self.semantic(cloud=True)),('F6',self.semantic),('F2',lambda:self.toolmap['ocr'].click()),('F3',self.retry),('F4',lambda:self.one.click()),('F5',lambda:self.autobutton.click()),('Ctrl+S',self.save_project),('Ctrl+O',self.images),('Ctrl+E',lambda:self.output('page')),('Esc',self.escape)]:
            QShortcut(QKeySequence(key),self,activated=fn)
        QShortcut(QKeySequence('Ctrl+Z'),self.paper,activated=self.undo,context=Qt.WidgetShortcut)
        for k,fn in [('L',self.pick_lasso),('Return',self.paper.seltool.commit),('Enter',self.paper.seltool.commit),('B',lambda:self.pick_ink(False)),('E',lambda:self.pick_ink(True)),('[',lambda:self.change_size(-1)),(']',lambda:self.change_size(1)),('Ctrl+Shift+Z',self.redo),('Ctrl+Y',self.redo)]:
            QShortcut(QKeySequence(k),self.paper,activated=fn,context=Qt.WidgetShortcut)
        self.example();self.dirty=False
        self.paper.setFocus()
    def msg(self,t):self.status.setText(t)
    def error(self,t):QMessageBox.warning(self,'漫匠',str(t))
    def ask(self,t):return QMessageBox.question(self,'漫匠',t)==QMessageBox.Yes
    def show_segment(self,item):
        if not self.p:return
        y=item.data(Qt.UserRole)
        if y is not None:self.scroll.verticalScrollBar().setValue(round(self.paper.zoom*y))
    def segment_list(self):
        self.segments.clear()
        if not self.p:return
        for i,(a,b) in enumerate(E.ranges(self.im,self.p)):
            self.segments.addItem(f'{i+1:02d}      {self.im.width} × {b-a} px       {a} – {b}')
            self.segments.item(i).setData(Qt.UserRole,a)
    def show_count(self):
        bs=self.p['blocks'] if self.p else []
        n=sum(bool(b['zh'].strip()) for b in bs)
        self.filled.setText(f'{n} / {len(bs)} 已填')
        if self.p:
            item=self.pageslist.currentItem()
            if item:item.setData(Qt.UserRole+1,f"{len(bs)} 框  ·  {len(self.p['cuts'])+1} 段")
    def sweep(self):
        self.scanphase=(self.scanphase+0.035)%1
        self.paper.update()
    def setmode(self,c):
        if self.busy:return
        if self.paper.stroke:self.paper.ink_finish()
        if self.paper.pointer=='moving':self.paper.pointer=None;self.paper.limits=None
        if c!='ink' and self.lassobtn.isChecked():self.pen.setChecked(True)
        self.mode=c;self.guides.setChecked(c!='ink');self.paper.action=None;self.paper.update()
        if c=='ink':
            self.tabs.setCurrentIndex(2);self.original.setChecked(False);self.paper.setFocus();self.inkinfo()
        elif self.tabs.currentIndex()==2:self.tabs.setCurrentIndex(0)
        if c=='cut':self.tabs.setCurrentIndex(1)
        if c in ('draw','ocr','erase'):self.tabs.setCurrentIndex(0)
        self.msg({'ink':'压感手写   ·   B 画笔   E 橡皮   [ ] 笔径   Ctrl+Z 撤销   Esc 退出','select':'拖动文字框移动译文，拖右下角缩放。擦字区保持原位。','draw':'拖出文字框，在右侧输入译文。','erase':'框选要擦除的原文区域。','cut':'单击添加分割线，拖动调整，右键删除。','ocr':'拖选一个气泡内的所有文字，松开识别。可连续框选，按 Esc 退出。'}[c])
        self.paper.setCursor(Qt.ArrowCursor if c=='select' else Qt.BlankCursor if c=='ink' else Qt.CrossCursor)
    def retry(self):
        b=self.current()
        if b and not self.busy:
            self.start_region(b.get('origin',b['rect']).copy(),self.sel)
        elif not b:self.msg('请先选中要重新识别的对白。')
    def start_region(self,rect,index=None):
        if self.busy or not self.p:return
        if min(rect[2:])<6:self.msg('选区过小，请拖出完整的文字范围。');return
        if index is None:
            scores=[R.overlaps(rect,b['rect']) for b in self.p['blocks']]
            if scores and max(scores)>.65:
                i=scores.index(max(scores))
                if self.ask(f'选区和第 {i+1} 框重叠。只更新它的原文吗？\n选“否”会新建一个独立框。'):
                    index=i
        lang=T.LANG[self.lang.currentIndex()]
        self.tabs.setCurrentIndex(0)
        im=self.im;self.scanbox=rect;self.scanphase=0;self.scanclock.start()
        def done(result):
            obj,quality=result
            if index is None:
                obj['manual']=True
                self.snapshot();self.p['blocks'].append(obj);self.sel=len(self.p['blocks'])-1
            elif obj['src']:
                self.snapshot();b=self.p['blocks'][index]
                b['src']=obj['src'];b['lang']=lang;b.pop('effect',None);self.sel=index
            else:
                self.msg('未识别出文字，保留原有内容。可缩紧选区或手动修改原文。');return
            self.refresh();self.src.moveCursor(QTextCursor.End)
            if obj['src']:
                head='新增' if index is None else '已更新'
                self.msg(f'{head}第 {self.sel+1} 框原文。'+('识别把握较低，请核对。' if quality<.74 else '请核对右侧原文。')+('  可继续框选，Esc 退出。' if self.mode=='ocr' else ''))
            else:self.msg('未读到文字，已保留一个空框。可点「重识别此框」或直接输入原文。')
        self.work(lambda log:R.scan(im,rect,lang),done,'正在从原图识别选区…')
    def model_status(self):
        self.install.setText('模型已就绪' if T.ready() else '导入模型')
        self.install.setToolTip('本地翻译模型已安装，点击可重新导入。' if T.ready() else '可选中 InkLeaf-Model.zip 或 model.end，首次翻译也会自动查找。')
    def pickmodel(self):
        return QFileDialog.getOpenFileName(self,'选择离线翻译模型包','','模型文件 (*.zip model.end)')[0]
    def setupmodel(self):
        if self.busy:return
        f=self.pickmodel()
        if not f:return
        self.work(lambda log:T.prepare(f,log,self.stopflag),lambda result:self.msg('离线翻译模型已就绪。请选择原文语言。'),'正在校验模型包…',True)
    def request_stop(self):
        if self.busy:
            self.stopflag.set();self.cancel.setEnabled(False);self.msg('正在取消，请等当前小批次完成。')
    def translate(self,mode='missing'):
        if self.busy or self.p is None:return
        lang=T.LANG[self.lang.currentIndex()]
        selected=self.current()
        single=mode=='one'
        if single:
            if not selected or not selected['src'].strip():
                self.msg('请先选中有原文的对白。');return
            if selected['zh'].strip() and not self.ask('重新翻译会替换此框的中文，继续吗？'):return
        pages=[self.p] if single or self.scope.currentIndex()==0 else list(self.pages)
        missing=[p for p in pages if not p['blocks']] if mode=='auto' else []
        if not single and not missing and not any(b['src'].strip() and not b['zh'].strip() and not b.get('effect') and not b.get('blank') for p in pages for b in p['blocks']):
            self.msg('没有待翻译的空框。重新翻译单条时请点「翻译此框」。');return
        pack=None
        if not T.ready() and not T.find_pack():
            pack=self.pickmodel()
            if not pack:self.msg('未选择模型包。仍可使用原文识别和外部 AI 回填。');return
        def task(log):
            fresh=[]
            if missing:
                reader=R.reader(lang)
                for i,p in enumerate(missing):
                    T.check(self.stopflag)
                    log(f'正在识别   {i+1} / {len(missing)}   ·   {p["name"]}')
                    fresh.append((p,reader(E.load(p['file']))))
            groups={id(p):bs for p,bs in fresh}
            items=[selected] if single else [b for p in pages for b in groups.get(id(p),p['blocks'])
                    if b['src'].strip() and not b['zh'].strip() and not b.get('effect') and not b.get('blank')]
            inputs=[(b['src'],b.get('lang',lang)) for b in items]
            try:
                texts=T.translate(inputs,log,self.stopflag,pack)
                T.check(self.stopflag)
            except T.Cancelled:raise
            except Exception as exc:
                return fresh,[],str(exc),len(items)
            return fresh,[(b,t) for b,t in zip(items,texts) if t.strip()],'',len(items)
        def done(result):
            fresh,pairs,error,requested=result
            if pairs or fresh:
                if single:self.snapshot()
                else:self.dirty=True;self.history=[];self.future=[];self.editing=None
                for p,bs in fresh:p['blocks']=bs
                self.lastpaste=[(b,b['zh']) for b,t in pairs]
                for b,t in pairs:b['zh']=t
                for i,p in enumerate(self.pages):
                    self.pageslist.item(i).setData(Qt.UserRole+1,f"{len(p['blocks'])} 框  ·  {len(p['cuts'])+1} 段")
                if self.sel<0 and self.p['blocks']:self.sel=0
                self.refresh();self.tabs.setCurrentIndex(0)
            if error:
                self.msg('原文已保留。');self.error('离线翻译未完成。\n'+error);return
            if not requested:
                self.msg('未找到需要翻译的文字，请按 F2 补录。');return
            self.msg(f'已翻译 {len(pairs)} / {requested} 条对白。请核对人名和语气。'+('' if single else ' 可用「撤回回填」恢复。'))
        self.work(task,done,'正在准备离线翻译…',True)
    def work(self,fn,done,msg,cancellable=False):
        if self.busy:return
        if self.paper.stroke:self.paper.ink_finish()
        self.busy=True;self.stopflag.clear()
        self.mainpane.setEnabled(False);self.topbar.setEnabled(False)
        self.cancel.setEnabled(True);self.cancel.setVisible(cancellable);self.msg(msg)
        self.worker=Worker(fn);self.worker.progress.connect(self.msg)
        def complete():
            self.scanclock.stop();self.scanbox=None;self.paper.update();self.busy=False
            self.mainpane.setEnabled(True);self.topbar.setEnabled(True);self.cancel.hide();self.model_status()
            if self.stopflag.is_set():self.msg('已取消，没有改动现有对白。');return
            if self.worker.error:self.msg('操作未完成');self.error(self.worker.error)
            else:done(self.worker.result)
        self.worker.finished.connect(complete);self.worker.start()
    def process(self,kind):
        if self.p is None or self.busy:return
        if kind=='read' and self.p['blocks'] and not self.ask('重新识别会替换本页已有对白，分割线会保留。继续吗？'):return
        todo=[p for p in self.pages if not p['blocks']] if kind=='all' else [self.p]
        if not todo:self.msg('所有页面都已有文本框。');return
        lang=T.LANG[self.lang.currentIndex()]
        def task(log):
            ocr=R.reader(lang);data=[]
            for i,p in enumerate(todo):
                log(f'正在识别 {i+1} / {len(todo)}   ·   {p["name"]}')
                data.append(ocr(E.load(p['file'])))
            return data
        def done(data):
            self.snapshot()
            for p,bs in zip(todo,data):p['blocks']=bs
            for i,p in enumerate(self.pages):
                self.pageslist.item(i).setData(Qt.UserRole+1,f"{len(p['blocks'])} 框  ·  {len(p['cuts'])+1} 段")
            self.lastpaste=[];self.sel=0 if self.p['blocks'] else -1
            self.refresh();self.msg(f'已识别 {len(todo)} 页，共 {sum(map(len,data))} 个框。请核对原文，再点「翻译空框」或复制给外部 AI。')
        self.work(task,done,'正在载入本地识别模型…')
    def semantic(self,scan=True,cloud=False):
        if self.busy or self.p is None:return
        if self.paper.stroke:self.paper.ink_finish()
        pages=self.pages if self.scope.currentIndex() else [self.p]
        pending=[p for p in pages if not p['blocks']]
        if scan and pending and self.ask(f'有 {len(pending)} 页没有文本框，是否先用「{self.lang.currentText()}」提取原文？'):
            lang=T.LANG[self.lang.currentIndex()]
            def task(log):
                out=[];reader=R.reader(lang)
                for i,p in enumerate(pending):
                    T.check(self.stopflag);log(f'正在识别原文 {i+1} / {len(pending)}')
                    out.append(reader(E.load(p['file'])))
                return out
            def done(data):
                for p,blocks in zip(pending,data):p['blocks']=blocks
                self.dirty=True
                if self.p['blocks'] and self.sel<0:self.sel=0
                for i,p in enumerate(self.pages):
                    self.pageslist.item(i).setData(Qt.UserRole+1,f"{len(p['blocks'])} 框  ·  {len(p['cuts'])+1} 段")
                self.refresh();self.msg('识别完成，请核对原文。')
                QTimer.singleShot(0,lambda:self.semantic(False,cloud))
            self.work(task,done,'正在识别原文…',True);return
        rows={k:b for k,b in self.targets().items() if not b.get('blank')}
        if cloud:
            from online import Cloud
            dia=Cloud(self,rows)
            accepted=dia.exec();results=dia.values;dia.deleteLater()
            if not accepted or not results:return
            from review import Review
            d=Review(self,rows);d.heading.setText('在线译文校对')
            import exchange as ex
            d.inp.setPlainText('\n'.join(ex.key(k)+' '+v.replace('\n','\\n') for k,v in results.items()))
            d.show_rows([(v,k) for k,v in results.items()],[(k,True,'按编号',None) for k in results])
            d.hint.setText('已按编号定位。替换原有机翻时请勾选「允许覆盖已有译文」。')
            if d.exec():self.apply_ai(rows,d.values)
            d.deleteLater();return
        if not rows:self.msg('没有可匹配的原文。请先整页识别或按 F2 补框。');return
        from review import Review
        d=Review(self,rows)
        if d.exec():self.apply_ai(rows,d.values)
        d.deleteLater()
    def apply_ai(self,rows,values):
        if not values:return
        self.history=[];self.future=[];self.editing=None;self.dirty=True
        self.lastpaste=[(rows[k],rows[k]['zh']) for k in values]
        for k,t in values.items():rows[k]['zh']=t
        self.tabs.setCurrentIndex(0);self.original.setChecked(False)
        self.sel=next((j-1 for i,j in values if i-1==self.pageslist.currentRow()),self.sel)
        self.refresh()
        self.msg(f'已按确认结果嵌入 {len(values)} 条译文，其余框保持原样。可点「撤回回填」。')
    def size_info(self):
        sz=self.sizes.get(self.sel);b=self.current()
        if not sz:return '未嵌字'
        return f'实排 {sz} px'+(' · 已缩小以适配' if b and b['size']>sz else '')
    def shift_size(self,direction):
        if not self.current():return
        self.preview()
        cur=self.current()['size'] or self.sizes.get(self.sel) or max(16,round(self.im.width*.029))
        if direction<0:cur=min(cur,self.sizes.get(self.sel,cur))
        self.fontsize.setValue(max(6,min(320,cur+direction)))
    def set_size(self,value):
        if self.sync or not self.current():return
        if 0<value<6:self.fontsize.setValue(6);return
        self.sizeslider.blockSignals(True)
        self.sizeslider.setValue(value or max(16,round(self.im.width*.029)))
        self.sizeslider.blockSignals(False)
        self.original.setChecked(False)
        self.updateblock('size',value)
    def batch_size(self,all_pages):
        if not self.current():return
        px=self.current()['size']
        pages=self.pages if all_pages else [self.p]
        changes=[(b,b['size']) for p in pages for b in p['blocks'] if b['size']!=px and not b.get('blank') and (not b.get('effect') or b['zh'])]
        if not changes:self.msg('所选范围内的目标字号已经一致。');return
        if all_pages and len(pages)>1 and not self.ask(f'将把 {len(pages)} 页中的 {len(changes)} 个框调为'+(f' {px} px' if px else '自动字号')+'，继续吗？'):return
        self.sizebackup=changes
        self.history=[];self.future=[];self.editing=None;self.dirty=True
        for b,old in changes:b['size']=px
        self.sizeback.setEnabled(True);self.refresh()
        self.msg(f'已同步 {len(changes)} 框的目标字号。放不下的对白会自动缩小。')
    def undo_size(self):
        ids={id(b) for p in self.pages for b in p['blocks']}
        done=0
        for b,old in self.sizebackup:
            if id(b) in ids:b['size']=old;done+=1
        self.sizebackup=[];self.sizeback.setEnabled(False)
        self.history=[];self.future=[];self.editing=None
        if done:self.dirty=True;self.refresh()
        self.msg(f'已还原 {done} 框的字号。')
    def targets(self):
        if not self.p:return {}
        return X.targets(self.pages,self.p if self.scope.currentIndex()==0 else None)
    def copytext(self,save=False):
        rows=self.targets()
        if not rows:self.msg('当前范围没有原文。请先识别，或在右侧填入原文。');return
        text=X.source(rows,self.prompt.isChecked())
        if save:
            f=QFileDialog.getSaveFileName(self,'导出原文','对白原文.txt','文本 (*.txt)')[0]
            if not f:return
            try:Path(f).write_text(text,encoding='utf-8-sig')
            except OSError as ex:self.error(ex);return
        else:QApplication.clipboard().setText(text)
        self.msg(('已导出' if save else '已复制')+f' {len(rows)} 条原文。请保留编号，回填前不要增删页面和对白框。')
    def paste(self):
        rows=self.targets()
        if not rows:self.msg('请先识别文字或填入原文。单个无原文的框可直接写译文。');return
        dlg=QDialog(self);dlg.setWindowTitle('批量回填译文   /   漫匠');dlg.resize(720,550)
        v=layout(dlg,True,18,10)
        v.addWidget(label(f'{self.scope.currentText()}   ·   等待 {len(rows)} 条译文','title'))
        v.addWidget(label('每行保留原编号，如 '+X.key(next(iter(rows)))+' 你好。需要强制换行时输入 \\n 。漏号、重号或未知编号会阻止写入。'))
        edit=QPlainTextEdit();edit.setPlaceholderText('粘贴外部 AI 的完整回复，或读取 TXT 文件…')
        v.addWidget(edit,1)
        plain=QCheckBox('没有编号，按顺序逐行写入（请先核对顺序）');v.addWidget(plain)
        status=label('','warning');v.addWidget(status)
        def check():
            try:
                data,shuffled=X.parse(edit.toPlainText(),rows,plain.isChecked())
                count=sum(bool(b['zh'].strip()) for b in rows.values())
                status.setText(('顺序已打乱，将按编号还原。' if shuffled else '')+f'校验通过，将写入 {len(data)} 条，覆盖 {count} 条已有译文。')
                apply.setEnabled(True)
            except ValueError as e:status.setText(str(e));apply.setEnabled(False)
        def readfile():
            f=QFileDialog.getOpenFileName(dlg,'读取译文','','UTF-8 文本 (*.txt *.md)')[0]
            if f:
                try:edit.setPlainText(Path(f).read_text(encoding='utf-8-sig'))
                except Exception as ex:self.error(ex)
        apply=button('确认回填',dlg.accept,'main')
        v.addLayout(row(button('从剪贴板粘贴',lambda:edit.setPlainText(QApplication.clipboard().text())),button('读取 TXT',readfile),None,button('取消',dlg.reject),apply))
        edit.textChanged.connect(check);plain.toggled.connect(check)
        check()
        if not dlg.exec():return
        values,_=X.parse(edit.toPlainText(),rows,plain.isChecked())
        self.dirty=True;self.history=[];self.future=[];self.editing=None
        self.lastpaste=[(rows[k],rows[k]['zh']) for k in values]
        for k,val in values.items():rows[k]['zh']=val
        self.refresh();self.msg(f'已按框号填入 {len(values)} 条译文。可点击左侧「撤回回填」还原本次操作。')
    def undo_paste(self):
        if not self.lastpaste:self.msg('当前没有可撤回的批量回填。');return
        if not self.ask('还原上次批量回填前的译文？此后手改的译文也会被还原。'):return
        active={id(x) for p in self.pages for x in p['blocks']}
        for b,old in self.lastpaste:
            if id(b) in active:b['zh']=old
        self.lastpaste=[];self.dirty=True;self.history=[];self.future=[];self.refresh();self.msg('已还原上次回填前的译文。')
    def example(self):
        if any(p.get('example') for p in self.pages):
            self.pageslist.setCurrentRow(next(i for i,p in enumerate(self.pages) if p.get('example')));return
        if not (ROOT/'sample/page.json').is_file() or not (ROOT/'sample/original.webp').is_file():
            f=self.cache/'blank.png';blank=QImage(1000,740,QImage.Format_RGB32);blank.fill(Qt.white);blank.save(str(f))
            p=page('空白画布',f);p['example']=True;self.pages.append(p);self.relist(len(self.pages)-1)
            self.msg('拖入漫画开始编辑，或按 L 选择手写笔迹。');return
        p=json.loads((ROOT/'sample/page.json').read_text(encoding='utf8'));p.update(file=str(ROOT/'sample/original.webp'),example=True)
        self.pages.append(p);self.relist(len(self.pages)-1)
        self.msg('示例已排版   ·   点击「导出本页」获得三张图，或拖入自己的图片。')
    def dragEnterEvent(self,e):
        if not self.busy and e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        if not self.busy:self.add([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
    def images(self):
        self.add(QFileDialog.getOpenFileNames(self,'导入图片','','图片 (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')[0])
    def folder(self):
        d=QFileDialog.getExistingDirectory(self,'导入文件夹')
        if d:self.add([d])
    def add(self,paths):
        entries=[];failed=[]
        for f in paths:
            path=Path(f)
            for f in (sorted(path.iterdir()) if path.is_dir() else [path]):
                if f.suffix.lower() not in EXT:continue
                try:
                    with E.Image.open(f) as im:im.verify()
                    entries.append(page(f.name,f.resolve()))
                except Exception:failed.append(f.name)
        if not entries:
            if paths:self.error('未找到可读取的图片。')
            return
        if len(self.pages)==1 and self.pages[0].get('example') and not self.dirty:self.pages.clear()
        i=len(self.pages);self.pages.extend(entries);self.dirty=True;self.relist(i)
        self.msg(f'已导入 {len(entries)} 张图片。请选择原文语言，点击「一键汉化」或按 F2 框选。')
        if failed:self.error('未能打开：'+'、'.join(failed))
    def remove(self):
        if self.p is None or not self.ask('仅从工程中移除当前页，继续吗？'):return
        i=self.pageslist.currentRow();self.pages.pop(i);self.dirty=True;self.relist(min(i,len(self.pages)-1))
    def clear(self):
        if self.pages and self.ask('清空当前工程？未保存的修改将丢失。'):
            self.colorbackup=[];self.colorback.setEnabled(False)
            self.sizebackup=[];self.sizeback.setEnabled(False)
            self.lastpaste=[];self.pages=[];self.dirty=False;self.relist(-1)
    def relist(self,i):
        self.pageslist.blockSignals(True);self.pageslist.clear()
        for k,p in enumerate(self.pages):
            self.pageslist.addItem(f'{k+1:02}   '+('示例漫画' if p.get('example') and p['name']!='空白画布' else p['name']))
            item=self.pageslist.item(k);item.setToolTip(p['name'])
            item.setData(Qt.UserRole+1,f"{len(p['blocks'])} 框  ·  {len(p['cuts'])+1} 段")
            try:
                with E.Image.open(p['file']) as thumb:
                    thumb.thumbnail((96,130));item.setData(Qt.UserRole,rgbpix(thumb.convert('RGB')))
            except OSError:pass
        self.pageslist.setCurrentRow(i);self.pageslist.blockSignals(False)
        self.count.setText(f'页面    {len(self.pages)}');self.switch(i)
    def switch(self,i):
        if self.mode=='sample':self.toolmap['select'].click()
        if self.paper.stroke:self.paper.ink_finish()
        self.timer.stop();self.history=[];self.future=[];self.editing=None;self.paper.action=None;self.sel=-1;self.p=None
        if 0<=i<len(self.pages):
            try:
                self.im=E.load(self.pages[i]['file']);self.orig=rgbpix(self.im);self.p=self.pages[i]
                self.dims.setText(f'{self.im.width} × {self.im.height}');self.sel=0 if self.p['blocks'] else -1
            except Exception as e:self.error(e)
        if self.p is None:self.paper.setFixedSize(5,5);self.dims.setText('')
        self.original.setChecked(False);self.paper.reload_ink();self.map.load();self.toggle_map();self.refresh();QTimer.singleShot(1,lambda:self.scale('width'))
        self.scroll.verticalScrollBar().setValue(0)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'map'):self.toggle_map()
    def toggle_map(self):
        shown=len(self.pages)==1 and self.height()>=795 and bool(self.p)
        self.map.setVisible(shown)
        self.pageslist.setMaximumHeight(92 if shown else 16777215)
    def current(self):
        if self.p is not None and 0<=self.sel<len(self.p['blocks']):return self.p['blocks'][self.sel]
    def select(self,i,scroll=False):
        if self.sync:return
        if self.mode=='sample':self.toolmap['select'].click()
        self.sync=True;self.sel=i;self.lst.setCurrentRow(i);self.editing=None
        b=self.current();self.editor.setEnabled(b is not None)
        self.src.setPlainText(b['src'] if b else '');self.zh.setPlainText(b['zh'] if b else '')
        if b:
            self.shape.setCurrentIndex(int(b['shape']=='rect'));self.erase.setCurrentIndex(['smart','white','repair','none'].index(b['erase']))
            self.sizeslider.setValue(b['size'] or max(16,round(self.im.width*.029)))
            self.fontsize.setValue(b['size']);self.gap.setValue(b['gap']);self.stroke.setValue(b['stroke'])
            self.color_ui(b['color'])
            self.actual.setText(self.size_info())
            if scroll:
                x,y,w,h=b['rect'];z=self.paper.zoom
                self.scroll.ensureVisible(round((x+w/2)*z),round((y+h/2)*z),round(w*z/2+20),round(h*z/2+20))
        self.sync=False;self.inkinfo();self.paper.update()
    def itemtext(self,i):
        b=self.p['blocks'][i];s=(('手写 · ' if b.get('blank') else '')+(b['zh'] or b['src'] or '新建对白')).replace('\n',' ')
        return f'{i+1:02}    '+('框外 · ' if b.get('effect') else '补录 · ' if b.get('manual') else '')+s[:24]
    def refresh(self):
        self.sync=True;self.lst.clear()
        n=len(self.p['blocks']) if self.p else 0
        self.bcount.setText('对白列表')
        for i in range(n):self.lst.addItem(self.itemtext(i))
        self.protect.setChecked(bool(self.p and self.p.get('protect',True)))
        self.parts.setText(f"分段    {len(self.p['cuts'])+1 if self.p else 0} 张")
        self.sync=False;self.preview();self.select(self.sel);self.show_count();self.segment_list()
    def preview(self):
        self.timer.stop();self.sizes={}
        if self.p is None:self.paper.update();self.warning.hide();self.cutnote.hide();return
        try:out,notes,self.sizes=E.render(self.im,self.p,self.font)
        except Exception as e:self.error(e);out=self.im;notes=['预览失败，请检查字体']
        self.pix=rgbpix(out);self.paper.update()
        if any(y<c<y+h for c in self.p['cuts'] for x,y,w,h in [b['rect'] for b in self.p['blocks']]):
            notes.append('切线穿过对白，导出会重叠保留。' if self.protect.isChecked() else '切线将切开对白，请检查。')
        self.cutnote.setText('  '.join(notes[:2]));self.cutnote.setVisible(bool(notes))
        self.warning.setText('  '.join(notes[:2]));self.warning.setVisible(bool(notes))
        self.actual.setText(self.size_info())
    def on_tab(self,index):
        if not hasattr(self,'toolmap') or self.busy:return
        if index==2 and self.mode!='ink':self.toolmap['ink'].click()
        elif index!=2 and self.mode=='ink':self.toolmap['select'].click()
    def special_tool(self,move):
        self.paper.setFocus();self.paper.update()
        self.msg('拖动画布即可移动本页全部手写笔迹，松开确认。' if move else '左键涂白原画，保留手写和译文。Ctrl+Z 撤销。')
    def restore_base(self):
        if not self.p or not self.p.get('basewipe'):self.msg('本页没有原画擦除笔迹。');return
        self.snapshot();self.p['basewipe']=[];self.preview();self.msg('已恢复本页手动擦除的原画。')
    def escape(self):
        t=self.paper.seltool
        if t.piece or t.path:t.reset();self.msg('已取消选区。')
        else:self.modes[0].click()
    def pick_lasso(self):
        if not self.p or self.busy:return
        if self.mode!='ink':self.toolmap['ink'].click()
        self.lassobtn.setChecked(True);self.paper.setFocus()
    def pick_ink(self,erase=False):
        if self.busy:return
        if self.mode!='ink':self.toolmap['ink'].click()
        (self.eraser if erase else self.pen).setChecked(True)
        self.paper.setFocus();self.paper.update()
    def change_size(self,direction):
        if self.busy or self.mode!='ink':return
        slider=self.rubber if self.eraser.isChecked() or self.baseerase.isChecked() else self.brushsize
        slider.setValue(slider.value()+direction*max(1,round(slider.value()/10)))
        self.paper.update()
    def ink_color(self,value):
        if not value:
            c=QColorDialog.getColor(QColor(self.inkcolor),self)
            if not c.isValid():return
            value=c.name()
        self.inkcolor=value
        self.inkswatch.setStyleSheet('border-bottom:4px solid '+value+';')
        self.sample.update();self.pick_ink()
    def inkinfo(self):
        b=self.current()
        self.blankbtn.setEnabled(b is not None)
        self.blankbtn.setText(('恢复第 ' if b and b.get('blank') else '擦除第 ')+str(self.sel+1)+' 框文字' if b else '请先选中一个文字框')
        self.inkcount.setText(str(sum('op' not in s for s in self.p.get('ink',[])) if self.p else 0)+' 笔')
        self.inkvisible.blockSignals(True)
        self.inkvisible.setChecked(bool(self.p and self.p.get('showink',True)))
        self.inkvisible.blockSignals(False)
    def toggle_blank(self):
        b=self.current()
        if not b:return
        self.snapshot();b['blank']=not b.get('blank',False)
        if b['blank'] and b['erase']=='none':
            b['restore_erase']=True;b['erase']='smart'
        if not b['blank'] and b.pop('restore_erase',False):b['erase']='none'
        self.refresh();self.inkinfo()
        self.msg('已保留原文和译文，画面留白供手写。' if b['blank'] else '已恢复原有文字，手写层保持不变。')
    def visibility(self,value):
        if not value:self.paper.seltool.reset()
        if self.p and not self.sync:
            self.snapshot();self.p['showink']=value;self.paper.update()
    def clear_ink(self):
        if self.p and self.p.get('ink') and self.ask('清空本页的手写笔迹？原图、对白和切线会保留。'):
            self.snapshot();self.p['ink']=[];self.paper.reload_ink()
    def save_layer(self):
        if not self.paper.seltool.commit():return
        if not self.p or not self.p.get('ink') or self.paper.layer is None:self.msg('本页没有笔迹。');return
        f=QFileDialog.getSaveFileName(self,'导出透明手写层','笔迹.png','PNG (*.png)')[0]
        if not f:return
        if not f.lower().endswith('.png'):f+='.png'
        if self.paper.layer.save(f,'PNG'):self.msg('透明手写层已导出。')
        else:self.error('笔迹保存失败，请检查目标目录。')
    def state(self):
        import uuid
        for b in self.p['blocks']:
            if not b.get('_ref'):b['_ref']=uuid.uuid4().hex
        # Completed stroke records are immutable. Share them across undo states.
        state=deepcopy({k:v for k,v in self.p.items() if k not in ('ink','basewipe')})
        if self.p.get('basewipe'):state['basewipe']=list(self.p['basewipe'])
        state['ink']=list(self.p.get('ink',[]))
        return (state,self.sel)
    def snapshot(self):
        if self.p is None:return
        self.dirty=True;self.editing=None;self.future.clear()
        self.history=(self.history+[self.state()])[-60:]
    def travel(self,src,dst):
        if self.busy or not self.p or not src or self.paper.stroke:return
        dst.append(self.state());old,self.sel=src.pop()
        for tag in ('lastpaste','sizebackup','colorbackup'):
            remap={b.get('_ref'):b for b in old['blocks'] if b.get('_ref')}
            setattr(self,tag,[(remap.get(b.get('_ref'),b),v) for b,v in getattr(self,tag)])
        self.p.clear();self.p.update(old);self.editing=None;self.dirty=True
        self.paper.reload_ink();self.refresh()
    def undo(self):self.travel(self.history,self.future)
    def redo(self):self.travel(self.future,self.history)
    def updateblock(self,key,v):
        if self.sync or not self.current() or self.current()[key]==v:return
        if self.editing!=(self.sel,key) or key not in ('src','zh') and not (key=='size' and self.sizeslider.isSliderDown()):self.snapshot()
        self.editing=(self.sel,key);self.current()[key]=v
        self.lst.item(self.sel).setText(self.itemtext(self.sel));self.timer.start(135);self.show_count()
    def delete(self):
        if not self.current():return
        self.snapshot();self.p['blocks'].pop(self.sel);self.sel=min(self.sel,len(self.p['blocks'])-1);self.refresh()
    def color_ui(self,color):
        value=QColor(color).name()
        self.hexedit.setText(value.upper())
        self.swatch.setStyleSheet(f'QPushButton{{background:{value};border:1px solid #babac7;border-radius:7px;min-height:0;padding:0;}} QPushButton:hover{{border:2px solid #9275ff;}}')
    def color_hex(self):
        if self.sync or not self.current():return
        s=self.hexedit.text().strip().lstrip('#')
        if len(s)==3:s=''.join(c+c for c in s)
        if len(s)!=6 or any(c not in '0123456789ABCDEFabcdef' for c in s):
            self.color_ui(self.current()['color']);self.msg('请输入六位色值，例如 #CC3355。原字色已保留。');return
        self.set_color('#'+s)
    def set_color(self,value):
        b=self.current()
        if not b or self.sync or self.busy:return
        c=QColor(value)
        if not c.isValid():return
        if self.mode=='sample':self.toolmap['select'].click()
        value=c.name();self.color_ui(value)
        if value==b['color']:return
        self.original.setChecked(False)
        b.setdefault('initial_color',b['color'])
        self.updateblock('color',value);self.preview()
        self.msg('本框字色已改为 '+value.upper()+'。')
    def choose_color(self):
        if self.current():
            c=QColorDialog.getColor(QColor(self.current()['color']),self,'选择译文字色')
            if c.isValid():self.set_color(c.name())
    def start_sample(self):
        if self.busy or not self.current():return
        self.toolmap['select'].click()
        self.paper.setFocus();self.mode='sample';self.paper.setCursor(Qt.CrossCursor);self.paper.update()
        self.msg('从原图取色   ·   左键点选像素，右键或 Esc 取消')
    def restore_color(self):
        b=self.current()
        if b:self.set_color(b.get('initial_color',b['color']))
    def batch_color(self,all_pages):
        if not self.current():return
        c=self.current()['color']
        pages=self.pages if all_pages else [self.p]
        changes=[(b,b['color']) for p in pages for b in p['blocks'] if b['color']!=c and not b.get('blank') and (not b.get('effect') or b['zh'])]
        if not changes:self.msg('所选范围内的字色已一致。');return
        if all_pages and len(pages)>1 and not self.ask(f'将把 {len(pages)} 页中 {len(changes)} 个框的字色改为 {c.upper()}，继续吗？'):return
        self.colorbackup=changes
        self.history=[];self.future=[];self.editing=None;self.dirty=True
        for b,old in changes:
            b.setdefault('initial_color',old);b['color']=c
        self.colorback.setEnabled(True);self.original.setChecked(False);self.refresh()
        self.msg(f'已将 {len(changes)} 框的字色改为 {c.upper()}。')
    def undo_color(self):
        active={id(b) for p in self.pages for b in p['blocks']}
        n=0
        for b,c in self.colorbackup:
            if id(b) in active:b['color']=c;n+=1
        self.colorbackup=[];self.colorback.setEnabled(False)
        self.history=[];self.future=[];self.editing=None
        if n:self.dirty=True;self.refresh()
        self.msg(f'已还原 {n} 框的字色。')
    def setfont(self,path):
        try:E.font(str(path),18)
        except Exception:self.error('字体无法读取。');return
        self.font=path;self.dirty=True;self.fontbutton.setText('寒蝉半圆体 M' if path==E.FONT else Path(path).stem[:15]);self.preview()
    def choose_font(self):
        f=QFileDialog.getOpenFileName(self,'选择字体','','字体 (*.ttf *.otf *.ttc)')[0]
        if f:self.setfont(f)
    def scale(self,how):
        if self.p is None:return
        w,h=self.im.size;v=self.scroll.viewport()
        z=self.paper.zoom;sbar=self.scroll.verticalScrollBar()
        center=(sbar.value()+v.height()/2)/z
        new=(v.width()-64)/w if how in ('width','fit') else z*how
        if how=='fit':new=min(new,(v.height()-32)/h)
        z=max(.01,min(new,6.));self.paper.zoom=z;self.scaleLabel.setText(f'{round(z*100)}%')
        self.paper.setFixedSize(max(1,round(w*z)),max(1,round(h*z)))
        if how not in ('width','fit'):sbar.setValue(round(center*z-v.height()/2))
        self.paper.update();self.map.update()
    def change_protect(self,on):
        if not self.sync and self.p:
            self.snapshot();self.p['protect']=on;self.preview()
    def setcuts(self,c):
        if self.p:
            self.snapshot();self.p['cuts']=sorted(set(c));self.guides.setChecked(True);self.refresh()
    def detect_cuts(self):
        if self.p:
            c=E.cuts(self.im)
            if c:self.setcuts(c);self.msg(f'找到 {len(c)} 条横向分隔，可拖动或右键删除。')
            else:self.msg('没有明显贯通的横向留白，已保留现有切线。')
    def even(self):
        if self.p:
            n=min(self.im.height,self.num.value());self.setcuts([round(self.im.height*i/n) for i in range(1,n)])
    def lastcut(self):
        if self.p:self.setcuts(self.p['cuts'][:-1])
    def output(self,which):
        if not self.paper.seltool.commit():return
        if self.paper.stroke:self.paper.ink_finish()
        if not self.p or self.busy:return
        d=QFileDialog.getExistingDirectory(self,'选择导出目录')
        if not d:return
        todo=self.pages if which=='all' else [self.p];fmt=self.format.currentText()
        def task(log):
            files=[]
            for j,p in enumerate(todo):
                log(f'正在导出 {j+1} / {len(todo)} 页')
                stem=Path(p['name']).stem
                if sys.platform=='win32':
                    import re
                    stem=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',stem)[:90]
                files+=E.export(E.load(p['file']),p,d,(f'{j+1:03}_' if which=='all' else '')+stem,fmt,self.font,which=='full')
            return len(files)
        self.work(task,lambda n:self.msg(f'已导出 {n} 张图片    ·    {d}'),'正在导出…')
    def save_project(self):
        if not self.paper.seltool.commit():return
        if self.paper.stroke:self.paper.ink_finish()
        if not self.pages or self.busy:return
        f=QFileDialog.getSaveFileName(self,'另存工程','漫画.inkleaf','漫匠工程 (*.inkleaf)')[0]
        if not f:return
        if not f.lower().endswith('.inkleaf'):f+='.inkleaf'
        temp=None
        try:
            data={'version':4 if any('op' in s for p in self.pages for s in p.get('ink',[])) else 3 if any(p.get('basewipe') or p.get('movedink') for p in self.pages) else 2 if any(p.get('ink') or any(b.get('blank') for b in p['blocks']) for p in self.pages) else 1,'lang':self.lang.currentIndex(),'pages':[],'font':None if self.font==E.FONT else str(self.font)}
            with tempfile.NamedTemporaryFile(dir=Path(f).parent,delete=False) as temp:pass
            with zipfile.ZipFile(temp.name,'w') as z:
                for i,p in enumerate(self.pages):
                    z.write(p['file'],f'{i}.img');data['pages'].append({k:v for k,v in p.items() if k not in ['file','example']})
                z.writestr('project.json',json.dumps(data,ensure_ascii=False,separators=(',',':')),compress_type=zipfile.ZIP_DEFLATED)
            os.replace(temp.name,f);self.msg('已保存工程，包含每页原图    ·    '+f);self.dirty=False
        except Exception as e:self.error(e)
        finally:
            if temp:Path(temp.name).unlink(missing_ok=True)
    def open_project(self):
        if self.busy:return
        f=QFileDialog.getOpenFileName(self,'打开工程','','漫匠工程 (*.inkleaf)')[0]
        if not f or (self.dirty and not self.ask('打开工程会关闭当前未保存的编辑，继续吗？')):return
        try:
            pages=[];dest=Path(tempfile.mkdtemp(dir=self.cache))
            with zipfile.ZipFile(f) as z:
                if z.getinfo('project.json').file_size>128*1024**2:raise ValueError('工程信息过大')
                data=json.loads(z.read('project.json'))
                if data['version'] not in [1,2,3,4]:raise ValueError('不支持的工程版本。')
                for i,p in enumerate(data['pages']):
                    a=dest/f'{i}.img'
                    if z.getinfo(a.name).file_size>256*1024**2:raise ValueError('单页文件过大')
                    with z.open(a.name) as src,a.open('wb') as out:shutil.copyfileobj(src,out)
                    im=E.load(a);p['file']=str(a);Ink.verify(p,im.size)
                    for b in p['blocks']:
                        for x,y,w,h in [b['rect']]+b['areas']+([b['bubble']] if b.get('bubble') else []):
                            if not (0<=x<x+w<=im.width and 0<=y<y+h<=im.height):raise ValueError('文字区域超出原图')
                        E.ImageColor.getrgb(b['color'])
                        if 'initial_color' in b:E.ImageColor.getrgb(b['initial_color'])
                        if not(0<=b['size']<=320 and 0<=b['stroke']<=12 and 0<=b['gap']<=100):raise ValueError('排版参数无效')
                    pages.append(p)
            self.colorbackup=[];self.colorback.setEnabled(False)
            self.sizebackup=[];self.sizeback.setEnabled(False)
            self.lastpaste=[];self.pages=pages;self.font=E.FONT;self.lang.setCurrentIndex(data.get('lang',0) if data.get('lang',0) in (0,1,2) else 0)
            self.relist(0);self.setfont(E.FONT);self.dirty=False;self.msg('已载入工程。')
            if data.get('font'):self.msg('此工程使用自选字体，请重新选择本机字体：'+Path(data['font']).name)
        except Exception as e:self.error(e)
    def closeEvent(self,event):
        if self.busy:self.msg('正在处理，请稍后再关闭窗口。');event.ignore();return
        if self.dirty:
            ans=QMessageBox.question(self,'漫匠','保存工程后再退出吗？',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
            if ans==QMessageBox.Save:self.save_project()
            if self.dirty and ans!=QMessageBox.Discard:event.ignore();return
        event.accept()

def create():
    if not QApplication.instance():QApplication.setAttribute(Qt.ApplicationAttribute.AA_CompressTabletEvents,False)
    app=QApplication.instance() or QApplication(sys.argv)
    from PySide6.QtGui import QFontDatabase
    app.setApplicationName('漫匠');app.setApplicationDisplayName('漫匠')
    app.setStyle('Fusion')
    face='Microsoft YaHei UI' if sys.platform=='win32' else 'Noto Sans CJK SC'
    fid=QFontDatabase.addApplicationFont(str(ROOT/'fonts/InkLeafHangul.otf'))
    ui=QFont(face,10)
    if fid>=0:ui.setFamilies([face]+QFontDatabase.applicationFontFamilies(fid))
    app.setFont(ui)
    app.setStyleSheet((ROOT/'style.qss').read_text(encoding='utf8'))
    return app
def run():
    app=create();win=Studio();win.showMaximized();sys.exit(app.exec())
