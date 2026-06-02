# RedNote Media Extractor

本地运行的小红书 / RedNote 图文与视频文字提取工具。粘贴帖子链接或上传本地图片、视频后，可以批量提取图片里的文字、帖子原文、视频语音文字稿，并导出为 Word、TXT、Markdown 和 JSON。

> 适合个人整理自己可正常访问的内容。不绕过验证码，不做高频抓取，不支持博主主页全量采集。

## 功能特性

- [x] 支持小红书 / RedNote 帖子链接解析
- [x] 支持多链接批量输入：每行一个链接，也可以直接粘贴分享文案
- [x] 支持图片 OCR，提取图片里的文字
- [x] 支持自动解析帖子标题、正文、作者和标签
- [x] 支持视频语音转文字稿
- [x] 支持本地图片、视频、文件夹批量处理
- [x] 支持智能整理 OCR 换行，输出更自然的段落
- [x] 支持视频文字稿简体中文整理、基础标点和分段
- [x] 支持广告与口语轻度清洗，可用于提取结果或单独粘贴文本
- [x] 支持进度条、批量任务状态和下载结果
- [x] 支持导出 `docx`、`txt`、`md`、`json`

## 工作方式

项目把下载、识别、整理和导出拆成独立流程：

1. 使用 [XHS-Downloader](https://github.com/JoeanAmier/XHS-Downloader) 解析帖子并下载媒体文件
2. 使用 RapidOCR 识别图片中的中文文字
3. 使用 faster-whisper 转写视频中的语音
4. 对 OCR 与转写结果做基础排版整理
5. 可选进行广告、口语词和无意义重复的轻度清洗
6. 生成可阅读文档和结构化结果

## 环境要求

- Windows 10/11、macOS 或 Linux
- Python 3.10 到 3.12
- 推荐使用 [uv](https://docs.astral.sh/uv/) 管理环境
- 首次视频转写需要下载 Whisper 模型，请保持网络可用

| 项目 | 最低配置 | 推荐配置 |
| --- | --- | --- |
| CPU | 4 核 | 6 核及以上 |
| RAM | 4 GB | 8 GB 及以上 |
| GPU | 非必需 | 有独显会更快 |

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

轻度清洗粘贴文本：

```powershell
uv run rednote-extractor clean "家人们这个真的真的很好用，链接在评论区哈哈哈"
```

也可以处理文本文件：

```powershell
uv run rednote-extractor clean --input-file raw.txt --output-file clean.txt
```

## 输出文件

结果默认保存在 `outputs/<时间>/`：

- `result.docx`：Word 文档
- `result.txt`：纯文本
- `result.md`：Markdown
- `result.json`：结构化数据，包含原始 OCR 行、帖子信息和视频分段
- `images/`：下载或上传的图片
- `videos/`：下载或上传的视频

## Cookie 和访问限制

小红书链接能否成功解析，取决于帖子是否可访问以及平台风控。遇到失败时，可以：

- 确认链接能在浏览器里打开
- 配置自己的 `XHS_COOKIE`
- 先手动保存图片或视频，再上传本地文件处理

项目不会绕过验证码，不会进行高频抓取，也不会长期保存别人的媒体文件。

## 常见问题

### OCR 识别不准怎么办？

OCR 准确率取决于图片清晰度、字体、压缩程度和排版。建议优先使用清晰原图；如果截图压缩严重、字很小或背景复杂，任何本地 OCR 都可能出现错字。

### 轻度清洗会改写原意吗？

不会主动重写内容。它主要删除明显广告引导、链接、重复语气词、表情符号和过度口语填充，尽量保留原句含义。

### OCR 第一次很慢

RapidOCR 首次运行会准备模型，后续会快很多。

### 视频转写第一次很慢

faster-whisper 首次运行会下载 Whisper 模型。默认模型是 `tiny`；如果下载卡住，通常是 HuggingFace 网络访问较慢，可以配置代理后重试。

### 小红书链接解析失败

通常是链接不可访问、Cookie 缺失、风控或网络问题。可以先把媒体文件保存到本地，再用本工具处理。


## 项目结构

```text
src/xhs_image_ocr/
  cli.py          命令行入口
  webapp.py       本地 Web 服务
  core.py         提取流程编排
  ocr.py          图片 OCR
  transcribe.py   视频转写
  output.py       Word/TXT/Markdown/JSON 导出
  xhs_downloader.py
                 小红书帖子解析与媒体下载
```

## 免责声明

本项目仅用于个人学习、研究和整理自己可正常访问的内容。请遵守平台规则、版权要求和当地法律法规。使用本项目产生的风险由使用者自行承担。

## 许可证

MIT License
