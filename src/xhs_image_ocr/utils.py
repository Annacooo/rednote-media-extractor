from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".avif"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def is_url(value: str) -> bool:
    return value.startswith(("http://", "https://"))


def is_image_path(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_SUFFIXES


def is_video_path(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_SUFFIXES


def is_xhs_url(value: str) -> bool:
    host = urlparse(value).netloc.lower()
    return any(part in host for part in ("xiaohongshu.com", "xhslink.com"))


def is_direct_image_url(value: str) -> bool:
    parsed = urlparse(value)
    return Path(parsed.path).suffix.lower() in IMAGE_SUFFIXES


def is_direct_video_url(value: str) -> bool:
    parsed = urlparse(value)
    return Path(parsed.path).suffix.lower() in VIDEO_SUFFIXES


def clean_filename(value: str, fallback: str = "item") -> str:
    value = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "_", value).strip(" ._")
    return value[:120] or fallback


def read_inputs(raw_items: list[str], input_file: str | None) -> list[str]:
    items: list[str] = []
    items.extend(raw_items)
    if input_file:
        text = Path(input_file).read_text(encoding="utf-8-sig")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                items.append(stripped)
    expanded: list[str] = []
    for item in items:
        urls = URL_RE.findall(item)
        if urls:
            expanded.extend(urls)
        else:
            expanded.append(item)
    return list(dict.fromkeys(expanded))
