from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import ImageOCRResult, OCRLine


class RapidOCREngine:
    def __init__(self, min_score: float = 0.3) -> None:
        from rapidocr import RapidOCR

        self.min_score = min_score
        self.engine = RapidOCR()

    def recognize(self, image_path: Path, source: str) -> ImageOCRResult:
        raw = self.engine(str(image_path))
        lines = self._extract_lines(raw)
        lines = [line for line in lines if line.text.strip()]
        if self.min_score is not None:
            lines = [
                line
                for line in lines
                if line.score is None or line.score >= self.min_score
            ]
        return ImageOCRResult(image_path=image_path, source=source, lines=lines)

    def _extract_lines(self, raw: Any) -> list[OCRLine]:
        if hasattr(raw, "txts"):
            texts = _as_list(getattr(raw, "txts", None))
            scores = _as_list(getattr(raw, "scores", None))
            boxes = _as_list(getattr(raw, "boxes", None))
            rows = [
                OCRLine(
                    text=str(text),
                    score=_safe_float(scores[index]) if index < len(scores) else None,
                    box=_to_plain(boxes[index]) if index < len(boxes) else None,
                )
                for index, text in enumerate(texts)
            ]
            return _sort_lines(rows)

        if isinstance(raw, tuple) and raw:
            return self._extract_lines(raw[0])

        if isinstance(raw, list):
            rows: list[OCRLine] = []
            for item in raw:
                if isinstance(item, (list, tuple)) and len(item) >= 3:
                    rows.append(
                        OCRLine(
                            box=_to_plain(item[0]),
                            text=str(item[1]),
                            score=_safe_float(item[2]),
                        )
                    )
                elif isinstance(item, dict):
                    rows.append(
                        OCRLine(
                            text=str(item.get("text", "")),
                            score=_safe_float(item.get("score")),
                            box=_to_plain(item.get("box") or item.get("bbox")),
                        )
                    )
            return _sort_lines(rows)

        return []


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if hasattr(value, "tolist"):
        return value.tolist()
    return list(value)


def _to_plain(value: Any) -> list | None:
    if value is None:
        return None
    if hasattr(value, "tolist"):
        return value.tolist()
    if isinstance(value, tuple):
        return [_to_plain(item) if not isinstance(item, (str, int, float)) else item for item in value]
    if isinstance(value, list):
        return [_to_plain(item) if not isinstance(item, (str, int, float)) else item for item in value]
    return None


def _sort_lines(lines: list[OCRLine]) -> list[OCRLine]:
    positioned = [(line, _line_geometry(line)) for line in lines]
    if not any(geometry for _, geometry in positioned):
        return lines

    heights = sorted(
        geometry[3]
        for _, geometry in positioned
        if geometry and geometry[3] > 0
    )
    median_height = heights[len(heights) // 2] if heights else 16.0
    row_tolerance = max(10.0, median_height * 0.65)

    rows: list[dict] = []
    for line, geometry in sorted(
        positioned,
        key=lambda item: (
            item[1][1] if item[1] else 0.0,
            item[1][0] if item[1] else 0.0,
        ),
    ):
        if geometry is None:
            rows.append({"center": 0.0, "items": [(line, geometry)]})
            continue
        x_min, y_center, _, _ = geometry
        target = None
        for row in rows:
            if abs(row["center"] - y_center) <= row_tolerance:
                target = row
                break
        if target is None:
            rows.append({"center": y_center, "items": [(line, geometry)]})
        else:
            target["items"].append((line, geometry))
            count = len(target["items"])
            target["center"] = ((target["center"] * (count - 1)) + y_center) / count

    ordered: list[OCRLine] = []
    for row in sorted(rows, key=lambda item: item["center"]):
        ordered.extend(
            line
            for line, _ in sorted(
                row["items"],
                key=lambda item: item[1][0] if item[1] else 0.0,
            )
        )
    return ordered


def _line_geometry(line: OCRLine) -> tuple[float, float, float, float] | None:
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
    x_min = min(xs)
    return (x_min, (y_min + y_max) / 2, y_min, y_max - y_min)
