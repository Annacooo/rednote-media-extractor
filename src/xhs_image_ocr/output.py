from __future__ import annotations

import json
from pathlib import Path

from .models import ExtractionResult, ImageOCRResult, PostInfo, VideoTranscriptResult


def write_outputs(
    output_dir: Path,
    results: list[ImageOCRResult],
    warnings: list[str],
    posts: list[PostInfo] | None = None,
    videos: list[VideoTranscriptResult] | None = None,
) -> ExtractionResult:
    posts = posts or []
    videos = videos or []
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / "result.md"
    txt_path = output_dir / "result.txt"
    docx_path = output_dir / "result.docx"
    json_path = output_dir / "result.json"

    markdown_path.write_text(_to_markdown(results, warnings, posts, videos), encoding="utf-8")
    txt_path.write_text(_to_text(results, warnings, posts, videos), encoding="utf-8")
    _write_docx(docx_path, results, warnings, posts, videos)
    json_path.write_text(
        json.dumps(_to_json(results, warnings, posts, videos), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return ExtractionResult(
        output_dir=output_dir,
        markdown_path=markdown_path,
        txt_path=txt_path,
        docx_path=docx_path,
        json_path=json_path,
        images=results,
        videos=videos,
        posts=posts,
        warnings=warnings,
    )


def _to_markdown(
    results: list[ImageOCRResult],
    warnings: list[str],
    posts: list[PostInfo],
    videos: list[VideoTranscriptResult],
) -> str:
    parts = ["# 小红书图片 OCR 结果", ""]
    if warnings:
        parts.extend(["## 提醒", ""])
        parts.extend(f"- {warning}" for warning in warnings)
        parts.append("")

    if posts:
        parts.extend(["## 帖子原文", ""])
        for index, post in enumerate(posts, start=1):
            if len(posts) > 1:
                parts.extend([f"### 帖子 {index}", ""])
            if post.title:
                parts.extend([f"**标题**：{post.title}", ""])
            if post.description:
                parts.extend([post.description, ""])
            meta = []
            if post.author:
                meta.append(f"作者：{post.author}")
            if post.tags:
                meta.append(f"标签：{post.tags}")
            if post.link:
                meta.append(f"链接：{post.link}")
            if meta:
                parts.extend(meta)
                parts.append("")

    if not results and not videos:
        parts.extend(["没有识别到图片或视频文字稿。", ""])
        return "\n".join(parts)

    for index, item in enumerate(results, start=1):
        display_index = item.index or index
        parts.extend([f"## 图片 {display_index}", ""])
        parts.append(f"- 来源：`{item.source}`")
        parts.append(f"- 文件：`{item.image_path}`")
        parts.append("")
        text = item.text.strip()
        parts.append(text if text else "未识别到文字。")
        parts.append("")

    for index, item in enumerate(videos, start=1):
        display_index = item.index or index
        parts.extend([f"## 视频 {display_index} 文字稿", ""])
        parts.append(f"- 来源：`{item.source}`")
        parts.append(f"- 文件：`{item.video_path}`")
        parts.append("")
        parts.append(item.text.strip() or "未识别到语音文字。")
        parts.append("")

    parts.extend(["## 合并文本", ""])
    combined = _combined_text(results, videos)
    parts.append(combined or "未识别到文字。")
    parts.append("")
    return "\n".join(parts)


def _to_json(
    results: list[ImageOCRResult],
    warnings: list[str],
    posts: list[PostInfo],
    videos: list[VideoTranscriptResult],
) -> dict:
    return {
        "warnings": warnings,
        "posts": [
            {
                "source": post.source,
                "title": post.title,
                "description": post.description,
                "author": post.author,
                "link": post.link,
                "tags": post.tags,
                "text": post.text,
            }
            for post in posts
        ],
        "images": [
            {
                "index": item.index,
                "post_source": item.post_source,
                "source": item.source,
                "image_path": str(item.image_path),
                "text": item.text,
                "raw_text": item.raw_text,
                "lines": [
                    {
                        "text": line.text,
                        "score": line.score,
                        "box": line.box,
                    }
                    for line in item.lines
                ],
            }
            for item in results
        ],
        "videos": [
            {
                "index": item.index,
                "post_source": item.post_source,
                "source": item.source,
                "video_path": str(item.video_path),
                "text": item.text,
                "segments": [
                    {
                        "start": segment.start,
                        "end": segment.end,
                        "text": segment.text,
                    }
                    for segment in item.segments
                ],
            }
            for item in videos
        ],
    }


def _to_text(
    results: list[ImageOCRResult],
    warnings: list[str],
    posts: list[PostInfo],
    videos: list[VideoTranscriptResult],
) -> str:
    parts: list[str] = ["小红书图片 OCR 结果", ""]
    if warnings:
        parts.extend(["提醒", ""])
        parts.extend(f"- {warning}" for warning in warnings)
        parts.append("")

    if posts:
        parts.extend(["帖子原文", ""])
        for index, post in enumerate(posts, start=1):
            if len(posts) > 1:
                parts.extend([f"帖子 {index}", ""])
            if post.title:
                parts.extend([f"标题：{post.title}", ""])
            if post.description:
                parts.extend([post.description, ""])
            if post.author:
                parts.append(f"作者：{post.author}")
            if post.tags:
                parts.append(f"标签：{post.tags}")
            if post.link:
                parts.append(f"链接：{post.link}")
            parts.append("")

    for index, item in enumerate(results, start=1):
        display_index = item.index or index
        parts.extend([f"图片 {display_index}", ""])
        parts.append(item.text.strip() or "未识别到文字。")
        parts.append("")

    for index, item in enumerate(videos, start=1):
        display_index = item.index or index
        parts.extend([f"视频 {display_index} 文字稿", ""])
        parts.append(item.text.strip() or "未识别到语音文字。")
        parts.append("")

    parts.extend(["合并文本", ""])
    combined = _combined_text(results, videos)
    parts.append(combined or "未识别到文字。")
    parts.append("")
    return "\n".join(parts)


def _write_docx(
    path: Path,
    results: list[ImageOCRResult],
    warnings: list[str],
    posts: list[PostInfo],
    videos: list[VideoTranscriptResult],
) -> None:
    from docx import Document
    from docx.oxml.ns import qn

    document = Document()
    styles = document.styles
    styles["Normal"].font.name = "Microsoft YaHei"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    document.add_heading("小红书图片 OCR 结果", level=1)
    if warnings:
        document.add_heading("提醒", level=2)
        for warning in warnings:
            document.add_paragraph(warning, style="List Bullet")

    if posts:
        document.add_heading("帖子原文", level=2)
        for index, post in enumerate(posts, start=1):
            if len(posts) > 1:
                document.add_heading(f"帖子 {index}", level=3)
            if post.title:
                document.add_paragraph(f"标题：{post.title}")
            if post.description:
                document.add_paragraph(post.description)
            if post.author:
                document.add_paragraph(f"作者：{post.author}")
            if post.tags:
                document.add_paragraph(f"标签：{post.tags}")
            if post.link:
                document.add_paragraph(f"链接：{post.link}")

    for index, item in enumerate(results, start=1):
        display_index = item.index or index
        document.add_heading(f"图片 {display_index}", level=2)
        document.add_paragraph(item.text.strip() or "未识别到文字。")

    for index, item in enumerate(videos, start=1):
        display_index = item.index or index
        document.add_heading(f"视频 {display_index} 文字稿", level=2)
        document.add_paragraph(item.text.strip() or "未识别到语音文字。")

    document.add_heading("合并文本", level=2)
    combined = _combined_text(results, videos)
    document.add_paragraph(combined or "未识别到文字。")
    document.save(path)


def _combined_text(results: list[ImageOCRResult], videos: list[VideoTranscriptResult]) -> str:
    return "\n\n".join(
        text
        for text in [
            *(item.text.strip() for item in results),
            *(item.text.strip() for item in videos),
        ]
        if text
    )
