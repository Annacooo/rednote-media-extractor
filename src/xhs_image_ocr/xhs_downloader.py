from __future__ import annotations

import os
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import urlparse

import httpx

from .models import PostInfo
from .utils import IMAGE_SUFFIXES, VIDEO_SUFFIXES, is_url


DEFAULT_REPO_URL = "https://github.com/JoeanAmier/XHS-Downloader.git"
DEFAULT_API_URL = "http://127.0.0.1:5556"
_DOWNLOADER_API_LOCK = Lock()


class DownloaderMissingError(RuntimeError):
    pass


@contextmanager
def downloader_api_lock():
    with _DOWNLOADER_API_LOCK:
        yield


class XHSDownloaderClient:
    def __init__(
        self,
        repo_path: Path,
        api_url: str = DEFAULT_API_URL,
        cookie: str | None = None,
        proxy: str | None = None,
    ) -> None:
        self.repo_path = repo_path
        self.api_url = api_url.rstrip("/")
        self.cookie = cookie or os.getenv("XHS_COOKIE")
        self.proxy = proxy or os.getenv("XHS_PROXY")
        self._process: subprocess.Popen | None = None

    @property
    def download_root(self) -> Path:
        return self.repo_path / "Volume" / "Download"

    def ensure_installed(self, install: bool = False) -> None:
        if self.repo_path.exists():
            return
        if not install:
            raise DownloaderMissingError(
                "小红书下载器还没有安装。请先运行：uv run xhs-image-ocr setup-downloader"
            )
        setup_downloader(self.repo_path)

    def fetch_images(
        self,
        url: str,
        dest_dir: Path,
        install: bool = False,
    ) -> tuple[list[Path], PostInfo | None, list[str]]:
        images, _, post, warnings = self.fetch_media(url, dest_dir, install=install)
        return images, post, warnings

    def fetch_media(
        self,
        url: str,
        dest_dir: Path,
        install: bool = False,
    ) -> tuple[list[Path], list[Path], PostInfo | None, list[str]]:
        self.ensure_installed(install=install)
        self.start_server()
        warnings: list[str] = []

        detail = self._request_detail(url, download=False, timeout=75)
        post = extract_post_info(detail, url)
        image_urls, video_urls = extract_preferred_media_urls(detail)
        if not image_urls and not video_urls:
            image_urls = extract_image_urls(detail)
        images = download_media_urls(image_urls, dest_dir / "images", referer=url, prefix="xhs-image")
        videos = download_media_urls(video_urls, dest_dir / "videos", referer=url, prefix="xhs-video", default_suffix=".mp4")

        if images or videos:
            return images, videos, post, warnings

        warnings.append("没有从作品信息里直接找到媒体地址，已尝试让下载器落盘后再处理。")
        before = _existing_images(self.download_root)
        before_videos = _existing_videos(self.download_root)
        start_time = time.time()
        detail = self._request_detail(url, download=True, timeout=150)
        post = post or extract_post_info(detail, url)
        image_urls, video_urls = extract_preferred_media_urls(detail)
        if not image_urls and not video_urls:
            image_urls = extract_image_urls(detail)
        images = download_media_urls(image_urls, dest_dir / "images", referer=url, prefix="xhs-image")
        videos = download_media_urls(video_urls, dest_dir / "videos", referer=url, prefix="xhs-video", default_suffix=".mp4")
        if images or videos:
            return images, videos, post, warnings

        fallback_files = [
            path for path in _existing_images(self.download_root)
            if path not in before and path.stat().st_mtime >= start_time - 2
        ]
        copied: list[Path] = []
        for index, source in enumerate(fallback_files, start=1):
            target = dest_dir / "images" / f"xhs-downloaded-{index:03d}{source.suffix.lower()}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            copied.append(target)

        fallback_videos = [
            path for path in _existing_videos(self.download_root)
            if path not in before_videos and path.stat().st_mtime >= start_time - 2
        ]
        copied_videos: list[Path] = []
        for index, source in enumerate(fallback_videos, start=1):
            target = dest_dir / "videos" / f"xhs-video-{index:03d}{source.suffix.lower()}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            copied_videos.append(target)

        return copied, copied_videos, post, warnings

    def start_server(self) -> None:
        if self._is_server_ready():
            return
        command = _server_command(self.repo_path)
        self._process = subprocess.Popen(
            command,
            cwd=self.repo_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=_creation_flags(),
        )
        deadline = time.time() + 60
        while time.time() < deadline:
            if self._process.poll() is not None:
                output = ""
                if self._process.stdout:
                    output = self._process.stdout.read()[-2000:]
                raise RuntimeError(f"XHS-Downloader API 启动失败：{output}")
            if self._is_server_ready():
                return
            time.sleep(1)
        raise RuntimeError("XHS-Downloader API 启动超时。")

    def _is_server_ready(self) -> bool:
        try:
            response = httpx.get(f"{self.api_url}/docs", timeout=2)
            return response.status_code < 500
        except httpx.HTTPError:
            return False

    def _request_detail(self, url: str, download: bool, timeout: int) -> Any:
        try:
            return self._request_detail_once(url, download=download, timeout=timeout)
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status < 500:
                raise
            self.restart_server()
            return self._request_detail_once(url, download=download, timeout=timeout)

    def _request_detail_once(self, url: str, download: bool, timeout: int) -> Any:
        payload: dict[str, Any] = {
            "url": url,
            "download": download,
            "skip": False,
        }
        if self.cookie:
            payload["cookie"] = self.cookie
        if self.proxy:
            payload["proxy"] = self.proxy
        response = httpx.post(f"{self.api_url}/xhs/detail", json=payload, timeout=timeout)
        response.raise_for_status()
        return response.json()

    def restart_server(self) -> None:
        self.close()
        _stop_listening_processes(self.api_url)
        time.sleep(1)
        self.start_server()

    def close(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None


def setup_downloader(repo_path: Path, repo_url: str = DEFAULT_REPO_URL) -> None:
    repo_path.parent.mkdir(parents=True, exist_ok=True)
    if not repo_path.exists():
        git = shutil.which("git")
        if not git:
            raise RuntimeError("没有找到 git，无法安装 XHS-Downloader。")
        subprocess.run([git, "clone", repo_url, str(repo_path)], check=True)
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("没有找到 uv，无法安装 XHS-Downloader 依赖。")
    subprocess.run([uv, "sync", "--no-dev"], cwd=repo_path, check=True)


def extract_image_urls(data: Any) -> list[str]:
    found: list[str] = []

    def walk(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                walk(child, (*path, str(key).lower()))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, (*path, str(index)))
        elif isinstance(value, str) and is_url(value):
            if _looks_like_note_image(value, path):
                found.append(value)

    walk(data, ())
    unique: list[str] = []
    seen: set[str] = set()
    for url in found:
        cleaned = url.strip()
        if cleaned not in seen:
            seen.add(cleaned)
            unique.append(cleaned)
    return unique


def extract_preferred_media_urls(data: Any) -> tuple[list[str], list[str]]:
    payload = _payload_data(data)
    if isinstance(payload, dict):
        work_type = str(payload.get("作品类型") or payload.get("type") or "").lower()
        urls = _coerce_urls(payload.get("下载地址"))
        if urls:
            if "视频" in work_type or "video" in work_type:
                return [], urls
            return urls, []

        images = payload.get("imageList") or payload.get("image_list")
        if isinstance(images, list):
            ordered: list[str] = []
            for image in images:
                if not isinstance(image, dict):
                    continue
                ordered.extend(
                    _coerce_urls(
                        image.get("urlDefault")
                        or image.get("url")
                        or image.get("urlPre")
                        or image.get("url_default")
                    )
                )
            if ordered:
                return list(dict.fromkeys(ordered)), []
    return [], []


def extract_post_info(data: Any, source: str) -> PostInfo | None:
    payload = _payload_data(data)
    if not isinstance(payload, dict):
        return None
    return PostInfo(
        source=source,
        title=str(payload.get("作品标题") or payload.get("title") or "").strip(),
        description=str(payload.get("作品描述") or payload.get("desc") or "").strip(),
        author=str(payload.get("作者昵称") or payload.get("nickname") or "").strip(),
        link=str(payload.get("作品链接") or source).strip(),
        tags=str(payload.get("作品标签") or "").strip(),
    )


def download_image_urls(urls: list[str], dest_dir: Path, referer: str | None = None) -> list[Path]:
    return download_media_urls(urls, dest_dir, referer=referer, prefix="xhs-image")


def download_media_urls(
    urls: list[str],
    dest_dir: Path,
    referer: str | None = None,
    prefix: str = "xhs-media",
    default_suffix: str = ".jpg",
) -> list[Path]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: list[Path] = []
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        ),
    }
    if referer:
        headers["Referer"] = referer

    with httpx.Client(headers=headers, follow_redirects=True, timeout=60) as client:
        for index, url in enumerate(urls, start=1):
            try:
                response = client.get(url)
                response.raise_for_status()
            except httpx.HTTPError:
                continue
            suffix = _suffix_from_response(url, response, default=default_suffix)
            target = dest_dir / f"{prefix}-{index:03d}{suffix}"
            target.write_bytes(response.content)
            results.append(target)
    return results


def _looks_like_note_image(value: str, path: tuple[str, ...]) -> bool:
    joined = ".".join(path)
    if any(word in joined for word in ("avatar", "profile", "user")):
        return False
    parsed = urlparse(value)
    suffix = Path(parsed.path).suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return True
    host = parsed.netloc.lower()
    if any(token in host for token in ("xhscdn", "sns-webpic", "sns-img")):
        return True
    if any(word in joined for word in ("image", "images", "image_list", "url_pre", "url_default")):
        return True
    return False


def _payload_data(data: Any) -> Any:
    if isinstance(data, dict) and isinstance(data.get("data"), dict):
        return data["data"]
    return data


def _coerce_urls(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [part for part in value.split() if is_url(part)]
    if isinstance(value, list):
        urls: list[str] = []
        for item in value:
            urls.extend(_coerce_urls(item))
        return list(dict.fromkeys(urls))
    return []


def _suffix_from_response(url: str, response: httpx.Response, default: str = ".jpg") -> str:
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in IMAGE_SUFFIXES or suffix in VIDEO_SUFFIXES:
        return suffix
    content_type = response.headers.get("content-type", "").split(";")[0].lower()
    mapping = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/bmp": ".bmp",
        "image/tiff": ".tiff",
        "image/avif": ".avif",
        "image/heic": ".heic",
        "video/mp4": ".mp4",
        "video/quicktime": ".mov",
        "video/webm": ".webm",
    }
    return mapping.get(content_type, default)


def _existing_images(root: Path) -> set[Path]:
    if not root.exists():
        return set()
    return {
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    }


def _existing_videos(root: Path) -> set[Path]:
    if not root.exists():
        return set()
    return {
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES
    }


def _creation_flags() -> int:
    if os.name == "nt":
        return subprocess.CREATE_NO_WINDOW
    return 0


def _stop_listening_processes(api_url: str) -> None:
    parsed = urlparse(api_url)
    host = parsed.hostname or ""
    if host not in {"127.0.0.1", "localhost", "0.0.0.0"}:
        return
    port = parsed.port
    if not port:
        return
    for pid in _listening_pids(port):
        if pid == os.getpid():
            continue
        _kill_process_tree(pid)


def _listening_pids(port: int) -> set[int]:
    if os.name == "nt":
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True,
            text=True,
            check=False,
            creationflags=_creation_flags(),
        )
        pids: set[int] = set()
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            local_address = parts[1]
            state = parts[3].upper()
            if state == "LISTENING" and _address_uses_port(local_address, port):
                try:
                    pids.add(int(parts[-1]))
                except ValueError:
                    continue
        return pids
    lsof = shutil.which("lsof")
    if not lsof:
        return set()
    result = subprocess.run(
        [lsof, "-ti", f"tcp:{port}", "-sTCP:LISTEN"],
        capture_output=True,
        text=True,
        check=False,
    )
    return {int(line) for line in result.stdout.splitlines() if line.strip().isdigit()}


def _address_uses_port(address: str, port: int) -> bool:
    return address.endswith(f":{port}") or address.endswith(f".{port}")


def _kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F", "/T"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            creationflags=_creation_flags(),
        )
        return
    subprocess.run(
        ["kill", "-TERM", str(pid)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def _server_command(repo_path: Path) -> list[str]:
    if os.name == "nt":
        python_path = repo_path / ".venv" / "Scripts" / "python.exe"
    else:
        python_path = repo_path / ".venv" / "bin" / "python"
    if python_path.exists():
        return [str(python_path), "main.py", "api"]
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("没有找到 uv，无法启动 XHS-Downloader API。")
    return [uv, "run", "main.py", "api"]
