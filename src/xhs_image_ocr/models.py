from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


@dataclass
class OCRLine:
    text: str
    score: float | None = None
    box: list | None = None


@dataclass
class ImageOCRResult:
    image_path: Path
    source: str
    index: int = 0
    post_source: str | None = None
    lines: list[OCRLine] = field(default_factory=list)

    @property
    def raw_text(self) -> str:
        return "\n".join(line.text for line in self.lines if line.text.strip())

    @property
    def text(self) -> str:
        return smart_reflow(self.lines)


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass
class VideoTranscriptResult:
    video_path: Path
    source: str
    index: int = 0
    post_source: str | None = None
    segments: list[TranscriptSegment] = field(default_factory=list)

    @property
    def text(self) -> str:
        return smart_join_sentences([segment.text for segment in self.segments])


@dataclass
class ExtractionResult:
    output_dir: Path
    markdown_path: Path
    txt_path: Path
    docx_path: Path
    json_path: Path
    images: list[ImageOCRResult]
    videos: list[VideoTranscriptResult] = field(default_factory=list)
    posts: list["PostInfo"] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class PostInfo:
    source: str
    title: str = ""
    description: str = ""
    author: str = ""
    link: str = ""
    tags: str = ""

    @property
    def text(self) -> str:
        parts = [self.title.strip(), self.description.strip()]
        return "\n\n".join(part for part in parts if part)


def smart_reflow(lines: list[OCRLine]) -> str:
    items = [(_clean_line(line.text), _line_geometry(line)) for line in lines]
    items = [(text, geometry) for text, geometry in items if text]
    if not items:
        return ""

    heights = sorted(geometry[4] for _, geometry in items if geometry)
    median_height = heights[len(heights) // 2] if heights else 18.0
    gap_threshold = max(14.0, median_height * 0.85)

    paragraphs: list[str] = []
    current = items[0][0]
    previous_geometry = items[0][1]
    previous_text = items[0][0]

    for text, geometry in items[1:]:
        if _should_break(previous_text, text, previous_geometry, geometry, gap_threshold):
            paragraphs.append(current.strip())
            current = text
        else:
            current = _join_text(current, text)
        previous_text = text
        previous_geometry = geometry

    paragraphs.append(current.strip())
    return "\n\n".join(paragraph for paragraph in paragraphs if paragraph)


def smart_join_sentences(parts: list[str]) -> str:
    text = ""
    for part in parts:
        cleaned = part.strip()
        if cleaned:
            text = _join_text(text, cleaned)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"([。！？!?])\s*", r"\1\n\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clean_line(text: str) -> str:
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    return text


def _should_break(
    previous_text: str,
    next_text: str,
    previous_geometry: tuple[float, float, float, float, float] | None,
    next_geometry: tuple[float, float, float, float, float] | None,
    gap_threshold: float,
) -> bool:
    if _looks_like_list_item(next_text):
        return True
    if _looks_like_heading(previous_text, next_text):
        return True
    if previous_geometry and next_geometry:
        gap = next_geometry[2] - previous_geometry[3]
        if gap > gap_threshold:
            return True
    return False


def _looks_like_list_item(text: str) -> bool:
    return bool(re.match(r"^([\-*•·]|[0-9]{1,2}[.、)]|[一二三四五六七八九十]+[、.])\s*", text))


def _looks_like_heading(previous_text: str, next_text: str) -> bool:
    if len(previous_text) > 18:
        return False
    if previous_text.endswith(("。", "！", "？", "!", "?", "；", ";", "，", ",")):
        return False
    if next_text.startswith(("，", "。", "、", "：", "；")):
        return False
    return len(next_text) >= len(previous_text) + 8


def _join_text(left: str, right: str) -> str:
    left = left.rstrip()
    right = right.lstrip()
    if not left:
        return right
    if not right:
        return left
    if left.endswith("-") and right[:1].isascii() and right[:1].isalnum():
        return left[:-1] + right
    if _needs_space(left[-1], right[0]):
        return f"{left} {right}"
    return f"{left}{right}"


def _needs_space(left: str, right: str) -> bool:
    if _is_cjk(left) or _is_cjk(right):
        return False
    if left in "([{《“‘" or right in ")]}》”’.,;:!?，。；：！？、":
        return False
    return left.isalnum() and right.isalnum()


def _is_cjk(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff"


def _line_geometry(line: OCRLine) -> tuple[float, float, float, float, float] | None:
    box = line.box
    if not box:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for point in box:
        if isinstance(point, list) and len(point) >= 2:
            xs.append(float(point[0]))
            ys.append(float(point[1]))
    if not xs or not ys:
        return None
    y_min = min(ys)
    y_max = max(ys)
    return (min(xs), (y_min + y_max) / 2, y_min, y_max, y_max - y_min)
