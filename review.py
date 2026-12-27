"""Review external translations before touching the document."""
from pathlib import Path
import io, threading
from PySide6.QtCore import Qt,QBuffer,QIODevice,QTimer
from PySide6.QtGui import QKeySequence,QShortcut,QColor
from PySide6.QtWidgets import (QDialog,QApplication,QPlainTextEdit,QTableWidget,QTableWidgetItem,
    QHeaderView,QAbstractItemView,QCheckBox,QFileDialog,QLabel,QSizePolicy,QMessageBox)
from studio import button,combo,layout,row,label,Worker
import alignment as A
import exchange as X
import engine as E

class Input(QPlainTextEdit):
    def canInsertFromMimeData(self,data):
        return data.hasImage() or data.hasUrls() or super().canInsertFromMimeData(data)
    def insertFromMimeData(self,data):
        if data.hasUrls() and data.urls() and data.urls()[0].isLocalFile():
            self.dialog.load(data.urls()[0].toLocalFile());return
        if data.hasImage():self.dialog.clip_image(data.imageData());return
        super().insertFromMimeData(data)

class Review(QDialog):
    def __init__(self,win,rows):
        super().__init__(win)
        self.rows=rows;self.keys=list(rows);self.win=win;self.values={}
        self.stop=threading.Event();self.running=False;self.sync=False;self.mapping=[];self.coords=None
        self.setWindowTitle('AI 译文匹配   /   漫匠');self.resize(1380,800)
        self.setMinimumSize(1020,570)
        from PySide6.QtWidgets import QSplitter,QWidget
        from locator import Locator
        outer=layout(self,True,10,6);split=QSplitter();split.setChildrenCollapsible(False);outer.addWidget(split)
        self.locator=Locator(self);split.addWidget(self.locator)
        right=QWidget();split.addWidget(right);split.setSizes([410,940])
        v=layout(right,True,6,8)
        badge=label('本地处理','live')
        self.heading=label('AI 译文匹配','title')
        v.addLayout(row(self.heading,badge,None,label(f'{win.scope.currentText()}   ·   {len(rows)} 条原文','step')))
        self.kind=combo(['对话截图 · 按行识别','同版漫画 · 按气泡识别'])
        self.kind.setToolTip('图片导入前选择。原图与译图构图相同时可结合气泡位置。')
        self.clip=button('粘贴文本或图片',self.paste,'','chat')
        self.openbtn=button('导入图片 / TXT',self.open,'','open')
        self.prompt=button('复制 AI 提示词',self.copy_prompt,'flat')
        v.addLayout(row(self.clip,self.openbtn,self.kind,None,self.prompt))
        self.inp=Input();self.inp.dialog=self;self.inp.setMinimumHeight(74);self.inp.setMaximumHeight(136)
        self.inp.setPlaceholderText('把 ChatGPT 或 Gemini 给出的中文对白粘贴到这里，每个气泡一行。顺序可打乱，无需编号。\n也可以直接粘贴截图。先整理识别结果，再开始匹配。')
        self.inp.textChanged.connect(self.reset)
        v.addWidget(self.inp,1)
        self.hint=label('不用安装翻译包。英文、日文、韩文原文可直接与中文匹配。')
        self.hint.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.runbtn=button('开始匹配',self.match,'main','region')
        v.addLayout(row(self.hint,self.runbtn))
        self.grid=QTableWidget(0,4);g=self.grid
        g.setHorizontalHeaderLabels(['写入','中文译文   ·   双击编辑','目标气泡   ·   可改选','匹配依据'])
        g.setShowGrid(False);g.setAlternatingRowColors(True);g.setSelectionBehavior(QAbstractItemView.SelectRows)
        g.setSelectionMode(QAbstractItemView.SingleSelection)
        g.verticalHeader().hide();g.verticalHeader().setDefaultSectionSize(43)
        hdr=g.horizontalHeader();hdr.setHighlightSections(False)
        g.setColumnWidth(0,52);g.setColumnWidth(3,151)
        hdr.setSectionResizeMode(1,QHeaderView.Stretch);hdr.setSectionResizeMode(2,QHeaderView.Stretch)
        g.setStyleSheet('QTableWidget {background:white; alternate-background-color:#f9f9fe;border:1px solid #e3e3f0;border-radius:9px;selection-background-color:#edeaff;selection-color:#362770;} QTableWidget::item{padding:4px 7px;} QHeaderView::section{background:#f0effb;color:#524584;font-weight:600;border:none;padding:8px;text-align:left;} QComboBox{padding:4px 20px 4px 7px;margin:2px;font-size:12px;}')
        g.cellClicked.connect(self.detail);g.itemChanged.connect(self.changed);g.currentCellChanged.connect(self.detail)
        v.addWidget(g,3)
        self.info=label('点选一行可查看原文和已有译文。相似度不代表翻译正确率。','status')
        self.info.setTextFormat(Qt.PlainText);self.info.setMinimumHeight(30);self.info.setMaximumHeight(65);v.addWidget(self.info)
        self.replace=QCheckBox('允许覆盖已有译文');self.replace.toggled.connect(self.change_replace)
        self.smart=button('勾选推荐项',self.suggest,'small')
        self.clearbtn=button('全不选',self.uncheck,'small')
        self.count=label('','step')
        v.addLayout(row(self.replace,self.smart,self.clearbtn,None,self.count))
        self.err=label('','warning');self.err.hide();self.err.setTextFormat(Qt.PlainText)
        self.cancel=button('取消',self.reject)
        self.commit=button('确认嵌字',self.accept,'main')
        v.addLayout(row(self.err,None,self.cancel,self.commit))
        self.reset()
        self.inp.setFocus()
        for b in [self.runbtn,self.commit,self.cancel,self.openbtn,self.clip,self.prompt,self.smart,self.clearbtn]:
            b.setAutoDefault(False)
    def reset(self):
        self.locator.reassign.setChecked(False);self.locator.locate(None);self.sync=True;self.grid.setRowCount(0);self.mapping=[];self.coords=None;self.sync=False
        self.info.setText('匹配前请删除无关说明，合并同一气泡的换行。相似度不代表翻译正确率。')
        self.hint.setText('每个气泡一行，支持无序译文。导入截图后可以先修正文字。')
        self.err.hide();self.runbtn.setEnabled(bool(self.inp.toPlainText().strip()))
        self.validate()
    def note(self,s):
        self.err.setText(str(s)[:150]);self.err.setVisible(bool(s))
    def paste(self):
        m=QApplication.clipboard().mimeData()
        if not m:return
        if m.hasUrls() and m.urls() and m.urls()[0].isLocalFile():self.load(m.urls()[0].toLocalFile())
        elif m.hasImage():self.clip_image(m.imageData())
        elif m.hasText():self.inp.setPlainText(m.text())
        else:self.note('剪贴板里没有文字或图片。')
    def copy_prompt(self):
        prompt='请将下面的漫画对白翻成自然的简体中文，结合上下文统一称呼和语气。每个气泡单独一行，只输出译文，不加说明或角色标签，不合并或省略对白。\n\n'
        QApplication.clipboard().setText(prompt+'\n'.join(' '.join(b['src'].split()) for b in self.rows.values()))
        self.hint.setText('已复制提示词和原文。由你选择是否粘贴到外部 AI。')
    def open(self):
        f=QFileDialog.getOpenFileName(self,'导入外部译文','','图片或文本 (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.txt *.md)')[0]
        if f:self.load(f)
    def load(self,f):
        if self.running:return
        try:
            if Path(f).suffix.lower() in ('.txt','.md'):self.inp.setPlainText(Path(f).read_text(encoding='utf-8-sig'))
            else:self.read_image(E.load(f))
        except Exception as ex:self.note(ex)
    def clip_image(self,img):
        try:
            buf=QBuffer();buf.open(QIODevice.WriteOnly)
            if not img.save(buf,'PNG'):raise ValueError('无法读取此剪贴板图片。')
            self.read_image(E.load(io.BytesIO(bytes(buf.data()))))
        except Exception as e:self.note(e)
    def read_image(self,img):
        comic=bool(self.kind.currentIndex())
        def done(items):
            if not items:self.note('未识别到对白，请裁去周边界面，或改为粘贴文字。');return
            self.inp.setPlainText('\n'.join(t for t,pos in items))
            if comic and len(set(k[0] for k in self.keys))==1:self.coords=[pos for t,pos in items]
            self.hint.setText(f'已读取 {len(items)} 条。'+('将参考同版位置，修改文字后只用语义。' if self.coords else '请合并换行，删掉界面按钮等无关文字。'))
        self.task(lambda log:A.ocr(img,comic),done,'正在本地识别图片中的中文…')
    def task(self,fn,done,msg):
        if self.running:return
        self.running=True;self.stop.clear();self.note('');self.hint.setText(msg)
        controls=[self.locator,self.inp,self.kind,self.clip,self.openbtn,self.runbtn,self.grid,self.replace,self.prompt,self.commit,self.smart,self.clearbtn]
        for b in controls:b.setEnabled(False)
        self.cancel.setText('停止')
        self.worker=Worker(fn);self.worker.progress.connect(self.hint.setText)
        def complete():
            self.running=False
            for b in controls:b.setEnabled(True)
            self.cancel.setText('取消');self.runbtn.setEnabled(bool(self.inp.toPlainText().strip()))
            self.validate()
            if self.stop.is_set():self.hint.setText('操作已停止，尚未写入。');return
            if self.worker.error:self.hint.setText('请检查输入。');self.note(self.worker.error);return
            done(self.worker.result)
        self.worker.finished.connect(complete);self.worker.start()
    def reject(self):
        if self.running:self.stop.set();self.hint.setText('正在停止…');return
        super().reject()
    def closeEvent(self,e):
        if self.running:self.reject();e.ignore();return
        super().closeEvent(e)
    def match(self):
        if self.running:return
        try:items=A.parse(self.inp.toPlainText())
        except Exception as e:self.note(e);return
        coords=self.coords if self.coords and len(self.coords)==len(items) else None
        loc=None
        if coords:
            W,H=self.win.im.size
            loc=[((x+w/2)/W,(y+h/2)/H) for b in self.rows.values() for x,y,w,h in [b['rect']]]
        self.task(lambda log:A.match(self.rows,items,coords,loc,log,self.stop.is_set),lambda res:self.show_rows(items,res),'正在匹配…')
    def show_rows(self,items,matched):
        self.sync=True;self.grid.setRowCount(0);self.mapping=matched;self.grid.setRowCount(len(items))
        names=['不匹配，跳过']+[X.key(k)+'  '+('● ' if self.rows[k]['zh'].strip() else '')+' '.join(self.rows[k]['src'].split())[:62] for k in self.keys]
        for i,((text,_),(key,ok,reason,value)) in enumerate(zip(items,matched)):
            mark=QTableWidgetItem();mark.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable|Qt.ItemIsUserCheckable);mark.setCheckState(Qt.Unchecked)
            self.grid.setItem(i,0,mark)
            val=QTableWidgetItem(text.replace('\n','\\n'));val.setToolTip(text);self.grid.setItem(i,1,val)
            pick=combo(names);pick.setMaxVisibleItems(14);pick.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed);pick.setMinimumWidth(50)
            pick.setCurrentIndex(self.keys.index(key)+1 if key else 0)
            self.grid.setCellWidget(i,2,pick)
            pick.setProperty('reviewRow',i);pick.installEventFilter(self)
            pick.currentIndexChanged.connect(lambda idx,i=i:self.adjust(i))
            why=QTableWidgetItem(reason+('  ·  %.2f'%value if value is not None and reason!='按编号' else ''))
            why.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable);why.setForeground(QColor('#167a62' if ok else '#b16420'))
            self.grid.setItem(i,3,why)
        self.sync=False;self.suggest()
        self.hint.setText(f'已分析 {len(items)} 条译文   ·   短句和不确定项请手动勾选   ·   ● 已有译文')
        if items:self.grid.setCurrentCell(0,1);self.detail(0)
    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.MouseButtonPress and not self.sync:
            i=obj.property('reviewRow')
            if i is not None and 0<=i<len(self.mapping):
                self.grid.setCurrentCell(i,2);self.detail(i)
        return super().eventFilter(obj,event)
    def dest(self,i):
        j=self.grid.cellWidget(i,2).currentIndex()
        return self.keys[j-1] if j>0 else None
    def detail(self,i,*args):
        if self.sync or not 0<=i<len(self.mapping):return
        k=self.dest(i);b=self.rows.get(k);self.locator.locate(k)
        s=(X.key(k)+'  '+b['src']+'    ｜    原译文  '+(b['zh'] or '空')) if b else '当前无目标气泡。可在下拉框中手动指定。'
        self.info.setText(' '.join(s.split()));self.info.setToolTip(s)
    def adjust(self,i):
        if self.sync:return
        self.grid.setCurrentCell(i,1)
        self.sync=True;self.mapping[i]=(self.dest(i),False,'手动',None)
        self.grid.item(i,3).setText('手动指定' if self.dest(i) else '跳过')
        self.grid.item(i,0).setCheckState(Qt.Checked if self.dest(i) and (self.replace.isChecked() or not self.rows[self.dest(i)]['zh'].strip()) else Qt.Unchecked)
        self.sync=False;self.detail(i);self.validate()
    def changed(self,item):
        if not self.sync:self.validate()
    def uncheck(self):
        self.sync=True
        for i in range(len(self.mapping)):self.grid.item(i,0).setCheckState(Qt.Unchecked)
        self.sync=False;self.validate()
    def change_replace(self,enabled):
        self.sync=True
        for i,(k,ok,_,_) in enumerate(self.mapping):
            if k and self.rows[k]['zh'].strip():
                self.grid.item(i,0).setCheckState(Qt.Checked if enabled and ok else Qt.Unchecked)
        self.sync=False;self.validate()
    def suggest(self):
        self.sync=True
        for i,(k,ok,why,val) in enumerate(self.mapping):
            can=ok and k and (self.replace.isChecked() or not self.rows[k]['zh'].strip())
            self.grid.item(i,0).setCheckState(Qt.Checked if can else Qt.Unchecked)
        self.sync=False;self.validate()
    def validate(self):
        if self.sync or self.running:return
        vals={};err='';existing=0
        for i in range(len(self.mapping)):
            if self.grid.item(i,0).checkState()!=Qt.Checked:continue
            k=self.dest(i);v=self.grid.item(i,1).text().strip().replace('\\n','\n')
            if not k:err='有勾选行没有指定气泡。';break
            if k in vals:err=X.key(k)+' 被重复指定，请取消其中一行。';break
            if not v.strip() or len(v)>500:err='请将勾选的译文调整到 1～500 字。';break
            if self.rows[k]['zh'].strip():
                existing+=1
                if not self.replace.isChecked():err='已选气泡含译文，请先允许覆盖或取消勾选。';break
            vals[k]=v
        self.note(err);self.values=vals if not err else {};self.commit.setEnabled(bool(self.values))
        self.count.setText(f'将写入 {len(self.values)} 框   ·   覆盖 {existing} 框   ·   保留 {len(self.rows)-len(self.values)} 框')
    def accept(self):
        if self.running:return
        self.validate()
        if not self.values:return
        n=sum(bool(self.rows[k]['zh'].strip()) for k in self.values)
        if n and QMessageBox.question(self,'确认覆盖',f'将替换 {n} 条已有译文。继续嵌字吗？')!=QMessageBox.Yes:return
        super().accept()
