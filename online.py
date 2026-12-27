import os,threading,webbrowser
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QApplication,QDialog,QLineEdit,QCheckBox,QPlainTextEdit,QMessageBox,QFrame,QWidget
from studio import layout,row,label,combo,button,Worker
import providers as P,chatlogin as auth,exchange as X
OPTIONS={'ds':'DeepSeek  ·  API','plan':'ChatGPT  ·  订阅授权','webgem':'Gemini  ·  网页订阅','webgpt':'ChatGPT  ·  网页订阅','gem':'Gemini  ·  API','gpt':'OpenAI GPT  ·  API'}
DEFAULT={'ds':'deepseek-flash','gem':'gemini-3.5-flash-lite','gpt':'gpt-5-mini'}
WEB={'webgem':'https://gemini.google.com/app','webgpt':'https://chatgpt.com/'}
SESSION={}
class Cloud(QDialog):
    def __init__(self,w,rows):
        super().__init__(w);self.win=w;self.rows=rows;self.values={};self.stop=threading.Event()
        self.kind=None;self.busy=False;self.sent=None;self.watching=False
        self.setWindowTitle('在线翻译   /   漫匠');self.resize(670,614)
        outer=layout(self,True,20,10)
        outer.addLayout(row(label('在线翻译','brand'),label('专业漫画翻译','badge'),None,label(f'{len(rows)} 框  ·  {len(set(k[0] for k in rows))} 页','step')))
        self.form=QWidget();outer.addWidget(self.form,1);v=layout(self.form,True,0,9)
        self.setStyleSheet('QLineEdit{background:white;border:1px solid #dddfea;border-radius:7px;padding:7px;}QLineEdit:focus{border-color:#7b63ea;}')
        self.provider=combo(list(OPTIONS.values()));self.provider.setCurrentIndex(SESSION.get('index',0))
        self.model=QLineEdit();self.model.setPlaceholderText('模型名称，可编辑')
        self.catalog=combo([])
        v.addLayout(row('翻译引擎',self.provider,self.model,self.catalog))
        self.keys=QWidget();a=layout(self.keys,True,0,6)
        self.key=QLineEdit();self.key.setEchoMode(QLineEdit.Password);self.key.setPlaceholderText('在此输入 API Key')
        self.remember=QCheckBox('Windows 加密保存');self.remember.setVisible(os.name=='nt')
        a.addLayout(row(self.key,self.remember,button('保存设置',self.persist,'small'),button('清除密钥',self.forget,'small')))
        v.addWidget(self.keys)
        self.oauth=QWidget();b=layout(self.oauth,True,0,5)
        self.login=button('Continue with ChatGPT',self.signin,'dark')
        self.refresh=button('读取模型',self.get_models,'small')
        self.logout=button('退出授权',self.disconnect_account,'small')
        b.addLayout(row(self.login,self.refresh,self.logout,None,button('管理用量',lambda:webbrowser.open('https://chatgpt.com/settings/usage'),'flat')))
        v.addWidget(self.oauth)
        self.desc=label('','status');self.desc.setMinimumHeight(43);v.addWidget(self.desc)
        v.addLayout(row(label('漫画翻译 Skill','title'),None,button('查看翻译规则',self.view_skill,'flat')))
        self.style=combo(['自然口语','忠实直译','轻小说风格','简短有力','克制正式'])
        self.style.setCurrentIndex(SESSION.get('style',0))
        self.twice=QCheckBox('二次审校（双倍请求数）')
        self.image=QCheckBox('附上对应页原图')
        v.addLayout(row(self.style,self.twice,self.image,None))
        self.gloss=QPlainTextEdit();self.gloss.setMaximumHeight(85)
        self.gloss.setPlaceholderText('术语表与角色语气，可留空。每行一条，例如 先生 → 老师')
        self.gloss.setPlainText(SESSION.get('gloss',''));v.addWidget(self.gloss)
        self.heading=label('待翻译对白','title')
        self.only=QCheckBox('仅翻译空框');self.only.setChecked(any(not b['zh'].strip() for b in rows.values()))
        self.only.toggled.connect(self.update_preview)
        v.addLayout(row(self.heading,None,self.only))
        self.sample=QPlainTextEdit();self.sample.setReadOnly(True);self.sample.setMinimumHeight(76)
        v.addWidget(self.sample,1)
        self.info=label('','step');self.info.setTextFormat(Qt.PlainText);self.info.setMinimumHeight(35);outer.addWidget(self.info)
        self.cancel=button('取消',self.reject)
        self.go=button('翻译并校对',self.run,'main')
        self.back=button('导入剪贴板译文',self.paste)
        outer.addLayout(row(self.cancel,None,self.back,self.go))
        self.provider.currentIndexChanged.connect(self.change);self.change()
        for b in self.findChildren(type(self.cancel)):b.setAutoDefault(False)
    def selected(self):
        return {k:b for k,b in self.rows.items() if not self.only.isChecked() or not b['zh'].strip()}
    def update_preview(self):
        items=self.selected();self.heading.setText(f'待翻译对白   ·   {len(items)} 条')
        self.sample.setPlainText(X.source(items,False) if items else '未找到可翻译的对白，请先识别原图或取消仅翻译空框。')
        self.go.setEnabled(bool(items));self.watching=False;self.sent=None
    def view_skill(self):QMessageBox.information(self,'漫画翻译 Skill',P.SKILL)
    def change(self,*args):
        if self.kind in DEFAULT:SESSION[self.kind]=(self.key.text().strip(),self.model.text().strip(),self.remember.isChecked())
        i=self.provider.currentIndex();SESSION['index']=i;self.kind=k=list(OPTIONS)[i]
        self.key.clear();self.model.clear();self.catalog.clear()
        self.keys.setVisible(k in DEFAULT);self.model.setVisible(k in DEFAULT)
        self.oauth.setVisible(k=='plan');self.catalog.setVisible(k=='plan')
        web=k in WEB;self.back.setVisible(web);self.go.setText('复制任务并打开网页' if web else '翻译并校对')
        self.image.setVisible(not web);self.image.setChecked(False);self.twice.setVisible(not web)
        self.update_preview();self.info.setText('确认前不会写入工程。')
        if web:
            self.desc.setText('免密钥 · 使用浏览器已登录的订阅。把任务粘贴到网页并发送，复制完整回复后切回本窗口，自动核对编号。漫匠不读取网页账号或 Cookie。')
        elif k=='plan':
            self.desc.setText('由 OpenAI 确认账户是否支持套餐用量。登录后读取可用模型，翻译会消耗 ChatGPT 套餐或额度。')
            try:
                if auth.read('chatgpt').get('access_token'):self.info.setText('已登录 ChatGPT，请点「读取模型」。')
            except Exception:self.info.setText('无法读取本地授权。')
        else:
            try:rec=auth.read(k)
            except Exception:rec={};self.info.setText('无法解密已保存的密钥，请重新填写。')
            key,model,keep=SESSION.get(k,(rec.get('key',''),rec.get('model',DEFAULT[k]),bool(rec)))
            self.key.setText(key);self.model.setText(model);self.remember.setChecked(keep)
            self.desc.setText('使用官方 API，按服务商规则计费。密钥只用于所选服务，不写入工程。'+(' 附图请选择 deepseek-flash。' if k=='ds' else ' 附图需所选模型支持视觉。'))
    def persist(self):
        k=self.kind
        if k not in DEFAULT:return True
        key=self.key.text().strip();model=self.model.text().strip();keep=self.remember.isChecked() and os.name=='nt'
        if not key or not model:self.info.setText('请填写 API Key 和模型名。');return False
        try:auth.save(k,{'key':key,'model':model} if keep else {})
        except Exception:self.info.setText('保存失败，未发送请求。请检查 Windows 用户权限。');return False
        SESSION[k]=(key,model,keep);self.info.setText('已加密保存。' if keep else '仅在本次运行中保留，关闭程序后清除。')
        return True
    def forget(self):
        try:auth.save(self.kind,{})
        except Exception:self.info.setText('删除失败，请检查写入权限。');return
        SESSION.pop(self.kind,None);self.key.clear();self.remember.setChecked(False);self.info.setText('本机密钥已清除。')
    def task(self,fn,done,status):
        if self.busy:return
        self.busy=True;self.stop.clear();self.info.setText(status)
        self.form.setEnabled(False);self.go.setEnabled(False);self.cancel.setText('停止')
        self.worker=Worker(fn);self.worker.progress.connect(self.info.setText)
        def end():
            self.busy=False;self.form.setEnabled(True);self.go.setEnabled(bool(self.selected()));self.cancel.setText('取消')
            if self.stop.is_set():self.info.setText('已停止。没有写入译文。');return
            if self.worker.error:self.info.setText(self.worker.error[:165]);return
            done(self.worker.result)
        self.worker.finished.connect(end);self.worker.start()
    def reject(self):
        if self.busy:self.stop.set();self.info.setText('正在等待当前请求结束…');return
        self.watching=False;super().reject()
    def closeEvent(self,e):
        if self.busy:self.reject();e.ignore();return
        super().closeEvent(e)
    def signin(self):
        self.catalog.clear()
        def signed(_):
            if not auth.read('welcomed'):
                QMessageBox.information(self,'ChatGPT 已连接','符合条件的翻译将使用 ChatGPT 套餐或可用额度。可通过「管理用量」查看和调整。')
                auth.save('welcomed',{'done':True})
            self.get_models()
        self.task(lambda log:auth.sign_in(self.stop.is_set),signed,'请在系统浏览器里完成登录并允许套餐用量。')
    def get_models(self):
        self.catalog.clear()
        def done(items):
            for name,slug in items:self.catalog.addItem(name,slug)
            self.info.setText('正在使用 ChatGPT 套餐。可通过「管理用量」查看额度。')
        self.task(lambda log:auth.catalog(),done,'正在读取账号可用模型…')
    def disconnect_account(self):
        self.catalog.clear()
        self.task(lambda log:auth.logout(),lambda _:self.info.setText('已退出 ChatGPT 授权。'),'正在撤销授权…')
    def run(self):
        if self.busy:return
        items=self.selected();k=self.kind
        if not items:return
        style=self.style.currentText();terms=self.gloss.toPlainText().strip()
        SESSION.update(style=self.style.currentIndex(),gloss=terms)
        if k in WEB:
            self.sent=P.prompt(terms,style)+'\n\n本次对白：\n'+X.source(items,False)
            QApplication.clipboard().setText(self.sent)
            self.watching=True
            self.info.setText('在网页粘贴并发送 → 复制完整回复 → 切回此窗口。也可点「导入剪贴板译文」。')
            webbrowser.open(WEB[k]);return
        if not self.persist():return
        model=self.catalog.currentData() if k=='plan' else self.model.text().strip()
        if not model:self.info.setText('请登录后读取模型。');return
        key=self.key.text().strip();images=self.image.isChecked();review=self.twice.isChecked()
        if images and k=='ds' and model=='deepseek-v4-pro':self.info.setText('附图请改用 deepseek-flash。');return
        total=len(P.chunks(items))*(1+int(review))
        note=f'将向 {OPTIONS[k]} 发送 {len(items)} 条对白、术语表和翻译指令，预计 {total} 次请求。'+('同时发送对应整页原图（含非对白区域，可能缩放）。' if images else '不发送图片。')+'可能产生费用或消耗额度。继续吗？'
        if QMessageBox.question(self,'确认发送',note)!=QMessageBox.Yes:return
        self.task(lambda log:P.translate(items,self.win.pages,k,key,model,terms,style,review,images,log,self.stop.is_set),self.finish,'正在准备翻译…')
    def focus_return(self):
        if self.watching and self.isVisible() and self.isActiveWindow():
            text=QApplication.clipboard().text()
            if text!=self.sent and X.key(next(iter(self.selected()))) in text:self.paste()
    def event(self,e):
        from PySide6.QtCore import QEvent
        if e.type()==QEvent.WindowActivate and getattr(self,'watching',False):QTimer.singleShot(180,self.focus_return)
        return super().event(e)
    def paste(self):
        text=QApplication.clipboard().text()
        if not text or text==self.sent:self.info.setText('请先复制网页返回的编号译文。');return
        try:values,_=X.parse(text,self.selected())
        except ValueError:
            self.info.setText('编号不完整，未写入。复制带编号的完整回答，或用 F6 处理无编号文本。');return
        self.finish(values)
    def finish(self,values):
        self.watching=False;self.values=values;self.accept()
