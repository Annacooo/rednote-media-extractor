# RedNote Media Extractor

本地运行的小红书 / RedNote 图文视频文稿提取工具。粘贴帖子链接或上传本地文件后，可以提取图片里的文字、视频里的语音文字稿，并导出为 Word、TXT、Markdown 和 JSON。

## 功能特性

- [x] 支持小红书图文帖子：下载图片并批量 OCR
- [x] 支持小红书视频帖子：下载视频并转写语音文字稿
- [x] 支持本地图片、视频、文件夹批量处理
- [x] 支持多链接批量输入：每行一个链接，也可以直接粘贴分享文案
- [x] 自动解析帖子标题、正文、作者和标签
- [x] 支持 PaddleOCR 准确模式和 RapidOCR 快速模式
- [x] 智能整理 OCR 换行，输出更自然的段落
- [x] 视频文字稿自动转为简体中文，并进行基础标点和分段整理
- [x] 支持 Web 界面和命令行
- [x] 支持导出 `docx`、`txt`、`md`、`json`

## 工作方式

项目把下载、识别和导出拆成独立流程：

1. 使用 [XHS-Downloader](https://github.com/JoeanAmier/XHS-Downloader) 解析小红书帖子并下载媒体文件
2. 默认使用 PaddleOCR / PP-OCRv5 识别图片中的中文文字，也可切换 RapidOCR 快速模式
3. 使用 faster-whisper 转写视频中的语音
4. 生成结构化结果和可阅读文档

## 配置要求

- Windows 10/11、macOS 或 Linux
- Python 3.10 到 3.12
- 推荐使用 [uv](https://docs.astral.sh/uv/) 管理环境
- 首次视频转写需要下载 Whisper 模型，请保持网络可用

| 项目 | 最低配置 | 推荐配置 |
| --- | --- | --- |
| CPU | 4 核 | 6 核及以上 |
| RAM | 4 GB | 8 GB 及以上 |
| GPU | 非必须 | 有独显会更快 |

## 快速开始

### 1. 安装依赖

```powershell
uv sync
```

### 2. 安装小红书下载器

```powershell
uv run rednote-extractor setup-downloader
```

### 3. 启动 Web 界面

```powershell
uv run rednote-extractor web
```

打开浏览器访问：

```text
http://127.0.0.1:8787
```

## 批量输入

在 Web 输入框中，每行粘贴一个帖子链接：

```text
https://www.xiaohongshu.com/explore/...
https://xhslink.com/...
https://www.xiaohongshu.com/discovery/item/...
```

也可以直接粘贴多段分享文案，程序会自动提取其中的链接。

## 命令行用法

处理单个帖子链接：

```powershell
uv run rednote-extractor extract "https://www.xiaohongshu.com/explore/..."
```

批量处理链接文件：

```powershell
uv run rednote-extractor extract --input-file links.txt
```

处理本地图片或视频：

```powershell
uv run rednote-extractor extract "D:\images\one.png" "D:\videos\one.mp4"
```

选择视频转写模型：

```powershell
uv run rednote-extractor extract "视频链接或路径" --whisper-model tiny
uv run rednote-extractor extract "视频链接或路径" --whisper-model small
```

模型越大，转写质量通常越好，但速度更慢、占用更高。默认使用 `tiny`。

选择图片 OCR 引擎：

```powershell
uv run rednote-extractor extract "图片或帖子链接" --ocr-engine paddle
uv run rednote-extractor extract "图片或帖子链接" --ocr-engine rapid
```

`paddle` 更适合中文长图和截图，准确率更高但第一次会下载模型；`rapid` 更轻、更快。

## 输出文件

结果默认保存在 `outputs/<时间>/`：

- `result.docx`：Word 文档
- `result.txt`：纯文本
- `result.md`：Markdown
- `result.json`：结构化数据，包含原始 OCR 行和视频分段
- `images/`：下载或上传的图片
- `videos/`：下载或上传的视频

## Cookie 和风控

小红书链接能否成功解析，取决于帖子是否可访问以及平台风控。遇到失败时，可以：

- 确认链接能在浏览器里打开
- 配置自己的 `XHS_COOKIE`
- 先手动保存图片或视频，再上传本地文件处理

本项目不会绕验证码，不做高频抓取，不长期保存别人的媒体文件。

## 常见问题

### OCR 第一次很慢

默认的 PaddleOCR 首次运行会下载 PP-OCRv5 模型，后续会直接使用本地缓存。若只想快速粗提取，可以在网页里选择 RapidOCR 快速模式。

### 视频转写第一次很慢

faster-whisper 首次运行会下载模型。默认模型是 `tiny`；如果下载卡住，通常是 HuggingFace 网络访问较慢，可以配置代理后重试。

### 小红书链接解析失败

通常是链接不可访问、Cookie 缺失、风控或网络问题。可以先把媒体文件保存到本地，再用本工具处理。

### 可以处理博主页吗

当前不支持自动抓取博主页全部帖子。请使用帖子链接批量处理，每行一个链接。

## 免责声明

本项目仅用于个人学习、整理自己可正常访问的内容。请遵守平台规则、版权要求和当地法律法规。

## 许可证

MIT License
