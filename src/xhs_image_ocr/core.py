from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from .models import ExtractionResult, PostInfo
from .ocr import RapidOCREngine, create_ocr_engine, ocr_engine_label
from .output import write_outputs
from .utils import (
    IMAGE_SUFFIXES,
    VIDEO_SUFFIXES,
    clean_filename,
    is_direct_image_url,
    is_direct_video_url,
    is_image_path,
    is_video_path,
    is_url,
    is_xhs_url,
    timestamp,
)
from .transcribe import transcribe_with_subprocess
from .xhs_downloader import DownloaderMissingError, XHSDownloaderClient, download_image_urls, download_media_urls

ProgressCallback = Callable[[int, str], None]


def extract(
    inputs: list[str],
    output_dir: Path | None = None,
    downloader_path: Path | None = None,
    install_downloader: bool = False,
    cookie: str | None = None,
    proxy: str | None = None,
    min_score: float = 0.3,
    progress: ProgressCallback | None = None,
    whisper_model: str = "tiny",
    ocr_engine: str = "paddle",
) -> ExtractionResult:
    def report(percent: int, message: str) -> None:
        if progress:
            progress(max(0, min(100, percent)), message)

    base_output = output_dir or Path("outputs") / timestamp()
    image_dir = base_output / "images"
    video_dir = base_output / "videos"
    image_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    posts: list[PostInfo] = []
    image_sources: list[tuple[Path, str, int, str | None]] = []
    video_sources: list[tuple[Path, str, int, str | None]] = []

    report(2, "准备处理输入")
    downloader = XHSDownloaderClient(
        repo_path=downloader_path or Path("tools") / "XHS-Downloader",
        cookie=cookie,
        proxy=proxy,
    )
    try:
        total_inputs = max(len(inputs), 1)
        for input_index, item in enumerate(inputs, start=1):
            report(5 + int((input_index - 1) / total_inputs * 30), f"解析输入 {input_index}/{total_inputs}")
            _collect_item(
                item=item,
                image_dir=image_dir,
                video_dir=video_dir,
                downloader=downloader,
                install_downloader=install_downloader,
                warnings=warnings,
                posts=posts,
                report=report,
                image_sources=image_sources,
                video_sources=video_sources,
            )
    finally:
        downloader.close()

    if not image_sources and not video_sources:
        report(95, "没有找到可处理的图片或视频，正在写出结果")
        return write_outputs(base_output, [], warnings, posts)

    ocr_results = []
    if image_sources:
        report(38, f"找到 {len(image_sources)} 张图片，正在加载 {ocr_engine_label(ocr_engine)}")
        using_paddle = ocr_engine.strip().lower() not in {"rapid", "rapidocr", "fast"}
        try:
            engine = create_ocr_engine(ocr_engine, min_score=min_score)
        except Exception as exc:
            if ocr_engine.strip().lower() in {"rapid", "rapidocr", "fast"}:
                raise
            warnings.append(f"PaddleOCR 加载失败，已改用 RapidOCR 快速模式：{exc}")
            engine = RapidOCREngine(min_score=min_score)
            using_paddle = False
        fallback_engine: RapidOCREngine | None = None
        total_images = len(image_sources)
        for image_index, (path, source, source_index, post_source) in enumerate(image_sources, start=1):
            report(40 + int((image_index - 1) / total_images * 30), f"OCR 识别 {image_index}/{total_images}")
            try:
                result = engine.recognize(path, source=source)
            except Exception as exc:
                if not using_paddle:
                    warnings.append(f"OCR 识别失败：{source}；原因：{exc}")
                    continue
                warnings.append(f"PaddleOCR 识别失败，已对这张图片改用 RapidOCR：{source}；原因：{exc}")
                fallback_engine = fallback_engine or RapidOCREngine(min_score=min_score)
                result = fallback_engine.recognize(path, source=source)
            result.index = source_index
            result.post_source = post_source
            ocr_results.append(result)

    video_results = []
    if video_sources:
        try:
            report(72, f"找到 {len(video_sources)} 个视频，正在加载转写模型")
            total_videos = len(video_sources)
            for video_index, (path, source, source_index, post_source) in enumerate(video_sources, start=1):
                report(75 + int((video_index - 1) / total_videos * 20), f"视频转文字 {video_index}/{total_videos}")
                result = transcribe_with_subprocess(path, source=source, model_size=whisper_model)
                result.index = source_index
                result.post_source = post_source
                video_results.append(result)
        except Exception as exc:
            warnings.append(f"视频转文字失败：{exc}")

    report(98, "正在写出 Markdown、TXT、Word 和 JSON")
    result = write_outputs(base_output, ocr_results, warnings, posts, video_results)
    report(100, "完成")
    return result


def _collect_item(
    item: str,
    image_dir: Path,
    video_dir: Path,
    downloader: XHSDownloaderClient,
    install_downloader: bool,
    warnings: list[str],
    posts: list[PostInfo],
    report: ProgressCallback,
    image_sources: list[tuple[Path, str, int, str | None]],
    video_sources: list[tuple[Path, str, int, str | None]],
) -> None:
    path = Path(item)
    if path.exists():
        local_images, local_videos = _collect_path(path, image_dir, video_dir)
        image_sources.extend(local_images)
        video_sources.extend(local_videos)
        return

    if is_url(item) and is_xhs_url(item):
        target_dir = image_dir / clean_filename(item[-48:], "xhs")
        try:
            report(10, "正在解析小红书链接，首次或遇到风控时会比较慢")
            images, videos, post, local_warnings = downloader.fetch_media(item, target_dir, install=install_downloader)
            warnings.extend(local_warnings)
            if post:
                posts.append(post)
            if not images and not videos:
                warnings.append(f"没有从这个小红书链接拿到图片或视频：{item}")
            image_sources.extend(
                (path, item, index, post.source if post else item)
                for index, path in enumerate(images, start=1)
            )
            video_sources.extend(
                (path, item, index, post.source if post else item)
                for index, path in enumerate(videos, start=1)
            )
            return
        except DownloaderMissingError as exc:
            warnings.append(str(exc))
            return
        except Exception as exc:
            warnings.append(f"小红书链接处理失败：{item}；原因：{exc}")
            return

    if is_url(item) and is_direct_image_url(item):
        images = download_image_urls([item], image_dir / "direct-urls")
        if not images:
            warnings.append(f"图片 URL 下载失败：{item}")
        image_sources.extend((path, item, index, None) for index, path in enumerate(images, start=1))
        return

    if is_url(item) and is_direct_video_url(item):
        videos = download_media_urls([item], video_dir / "direct-urls", prefix="video", default_suffix=".mp4")
        if not videos:
            warnings.append(f"视频 URL 下载失败：{item}")
        video_sources.extend((path, item, index, None) for index, path in enumerate(videos, start=1))
        return

    warnings.append(f"无法识别输入：{item}")


def _collect_path(
    path: Path,
    image_dir: Path,
    video_dir: Path,
) -> tuple[list[tuple[Path, str, int, str | None]], list[tuple[Path, str, int, str | None]]]:
    if path.is_file() and is_image_path(path):
        target = _copy_image(path, image_dir)
        return [(target, str(path), 1, None)], []
    if path.is_file() and is_video_path(path):
        target = _copy_image(path, video_dir)
        return [], [(target, str(path), 1, None)]
    if path.is_dir():
        image_results: list[tuple[Path, str, int, str | None]] = []
        video_results: list[tuple[Path, str, int, str | None]] = []
        image_paths = [
            source
            for source in path.rglob("*")
            if source.is_file() and source.suffix.lower() in IMAGE_SUFFIXES
        ]
        for index, source in enumerate(sorted(image_paths, key=_natural_path_key), start=1):
            if source.is_file() and source.suffix.lower() in IMAGE_SUFFIXES:
                target = _copy_image(source, image_dir)
                image_results.append((target, str(source), index, None))
        video_paths = [
            source
            for source in path.rglob("*")
            if source.is_file() and source.suffix.lower() in VIDEO_SUFFIXES
        ]
        for index, source in enumerate(sorted(video_paths, key=_natural_path_key), start=1):
            target = _copy_image(source, video_dir)
            video_results.append((target, str(source), index, None))
        return image_results, video_results
    return [], []


def _copy_image(source: Path, image_dir: Path) -> Path:
    image_dir.mkdir(parents=True, exist_ok=True)
    stem = clean_filename(source.stem, "image")
    target = image_dir / f"{stem}{source.suffix.lower()}"
    counter = 2
    while target.exists():
        target = image_dir / f"{stem}-{counter}{source.suffix.lower()}"
        counter += 1
    shutil.copy2(source, target)
    return target


def _natural_path_key(path: Path) -> list[int | str]:
    import re

    return [
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", str(path))
    ]
