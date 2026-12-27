# 漫匠

一款本地漫画汉化与手写编辑器。支持英语、日语、韩语识别、中文对白排版、外部译文匹配、压感书写和分段导出。

![漫匠自由套索](preview.png)

## 从源码启动

建议使用 Python 3.11 或 3.12（64 位）。在源码目录中执行以下命令。

```sh
python -m venv .venv
```

Windows 命令提示符运行 `.venv\Scripts\activate.bat`，Linux 运行 `source .venv/bin/activate`。然后执行

```sh
python -m pip install -r requirements.txt
python app.py
```

启动后可在空白画布上试写，或直接拖入图片。源码包包含 OCR 识别文件和字体。默认在本地编辑，使用在线翻译时可向所选服务发送内容。

## 1.7 在线翻译

![在线翻译](online-preview.png)

按 F7 打开在线翻译。F5 仍为本地翻译，F6 仍可导入无编号的外部译文或截图。

- DeepSeek、Gemini、OpenAI GPT 可分别填写 API Key 和模型名。默认仅当前会话使用。Windows 可选加密记住，授权令牌也使用当前用户的 DPAPI 保护，保存在 %LOCALAPPDATA%\ManJiang，不写入工程。请勿分享凭据目录。
- ChatGPT 订阅授权会打开系统浏览器。授权后读取可用模型。账号权限以服务方为准，若不支持可改用网页订阅。
- Gemini 和 ChatGPT 网页订阅无需 API Key。点击「复制任务并打开网页」，在网页粘贴、发送，复制完整编号回复后切回漫匠。也可点「导入剪贴板译文」。仅在等待网页回复且窗口重新激活时尝试自动读取剪贴板。网页模式需要手动发送和复制，不读取 Cookie，不导入登录令牌。注意系统剪贴板历史可能保留对白。
- 默认仅翻译空框。先检查原文和编号，再填写人名表与译风。直连接口按页分批发送对白、少量前文译文与规则，每批最多 40 框。勾选附图才发送缩放后的整页，二次审校会增加一轮请求。请留意服务用量与费用。校对窗口确认后才嵌字。
- 内置 SKILL.md 为漫画对白独立编写，参考 https://github.com/JimLiu/baoyu-skills/tree/main/skills/baoyu-translate 的术语管理、翻译与审校流程。修改规则后重启生效。

## 可选模型

使用下列命令从 Hugging Face 下载对应权重。下载工具会核对 SHA-256。安装后可以离线使用。

```sh
python fetch_models.py match
python fetch_models.py translation
```

第一条启用 F6 跨语言匹配，第二条启用 F4、F5 本地翻译。NLLB 模型限非商业使用，详见 [模型说明](licenses/NLLB.txt)。已有相同版本的模型可以在命令末尾添加 `--from-models "D:\ManJiang\models"` 从本机导入。仅使用手写、手动嵌字和编号译文回填时无需下载以上权重。

## 编辑

- **L** 开启自由套索。圈住笔迹后拖动框内移动，四角等比缩放，拖圆点旋转。按住 Shift 以 15° 为单位旋转。按 Enter 应用，按 Esc 取消。切换页面或工具前请先确认。
- **B / E** 切换画笔和手写橡皮。支持设备压感。「擦原画」会涂白底图，可恢复。
- **F2 / F3** 补录或重新识别单框。**F4 / F5** 翻译当前框或批量补齐译文。
- **F6** 导入中文对话或截图，检查推荐的气泡匹配，点击原图与表格交叉定位。
- **Ctrl+S** 保存工程。支持读取早期 .inkleaf 工程，使用变换后请用 1.6 或以上版本打开。**Ctrl+E** 导出本页。

## 测试

运行 `python test_online.py` 用模拟回复测试六个入口和校对撤销，不调用在线服务。

`python test_lasso.py` 检查模拟数位笔、局部变换、撤销与项目重载。安装匹配模型后可运行 `python test_match.py` 检查匹配和嵌字。测试会操作 Qt 剪贴板，建议在独立环境运行。

## 第三方组件

见 [组件及来源](licenses/Components.txt) 和 licenses 中的各项声明。第三方字体、模型和依赖分别适用其原有许可。源码包不含私人漫画、工程文件、嵌入式 Windows 运行时或 API 密钥。
