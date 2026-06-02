from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .cleaner import light_clean_text
from .core import extract
from .models import ExtractionResult
from .utils import read_inputs, timestamp


@dataclass
class JobState:
    id: str
    status: str = "queued"
    progress: int = 0
    message: str = "排队中"
    result: dict | None = None
    error: str | None = None
    warnings: list[str] = field(default_factory=list)


def create_app(downloader_path: Path | None = None) -> FastAPI:
    app = FastAPI(title="XHS Image OCR")
    package_root = files("xhs_image_ocr")
    templates = Jinja2Templates(directory=str(package_root / "templates"))
    app.mount("/static", StaticFiles(directory=str(package_root / "static")), name="static")
    app.state.downloader_path = downloader_path or Path("tools") / "XHS-Downloader"
    app.state.jobs: dict[str, JobState] = {}
    app.state.jobs_lock = Lock()
    app.state.executor = ThreadPoolExecutor(max_workers=2)

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request=request, name="index.html")

    @app.post("/api/jobs")
    async def create_job(
        links: str = Form(""),
        files: list[UploadFile] | None = File(default=None),
    ) -> JSONResponse:
        run_dir = Path("outputs") / timestamp()
        items = await _save_inputs(run_dir, links, files)
        if not items:
            return JSONResponse({"error": "请粘贴链接或上传图片。"}, status_code=400)

        job_id = uuid4().hex
        job = JobState(id=job_id)
        with app.state.jobs_lock:
            app.state.jobs[job_id] = job

        app.state.executor.submit(_run_job, app, job_id, items, run_dir)
        return JSONResponse({"job_id": job_id})

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str) -> JSONResponse:
        with app.state.jobs_lock:
            job = app.state.jobs.get(job_id)
            if not job:
                return JSONResponse({"error": "任务不存在。"}, status_code=404)
            return JSONResponse(
                {
                    "job_id": job.id,
                    "status": job.status,
                    "progress": job.progress,
                    "message": job.message,
                    "result": job.result,
                    "error": job.error,
                    "warnings": job.warnings,
                }
            )

    @app.get("/api/jobs/{job_id}/download/{kind}")
    async def download_result(job_id: str, kind: str):
        path_keys = {
            "md": "markdown_path",
            "txt": "txt_path",
            "docx": "docx_path",
            "json": "json_path",
        }
        key = path_keys.get(kind)
        if not key:
            return JSONResponse({"error": "不支持的导出格式。"}, status_code=404)
        with app.state.jobs_lock:
            job = app.state.jobs.get(job_id)
            path_value = job.result.get(key) if job and job.result else None
        if not path_value:
            return JSONResponse({"error": "导出文件还没准备好。"}, status_code=404)
        path = Path(path_value)
        if not path.exists():
            return JSONResponse({"error": "导出文件不存在。"}, status_code=404)
        return FileResponse(path, filename=path.name)

    @app.post("/api/extract")
    async def api_extract(
        links: str = Form(""),
        files: list[UploadFile] | None = File(default=None),
    ) -> JSONResponse:
        run_dir = Path("outputs") / timestamp()
        items = await _save_inputs(run_dir, links, files)
        if not items:
            return JSONResponse({"error": "请粘贴链接或上传图片。"}, status_code=400)

        result = extract(
            inputs=items,
            output_dir=run_dir,
            downloader_path=app.state.downloader_path,
            install_downloader=False,
        )
        return JSONResponse(_serialize_result(result))

    @app.post("/api/clean")
    async def api_clean(text: str = Form("")) -> JSONResponse:
        if not text.strip():
            return JSONResponse({"error": "请粘贴需要清洗的文字。"}, status_code=400)
        cleaned = light_clean_text(text)
        return JSONResponse({"text": cleaned})

    return app


async def _save_inputs(
    run_dir: Path,
    links: str,
    files: list[UploadFile] | None,
) -> list[str]:
    upload_dir = run_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    items = read_inputs([links], None) if links.strip() else []
    for upload in files or []:
        if not upload.filename:
            continue
        target = upload_dir / Path(upload.filename).name
        target.write_bytes(await upload.read())
        items.append(str(target))
    return items


def _run_job(
    app: FastAPI,
    job_id: str,
    items: list[str],
    run_dir: Path,
) -> None:
    def update(progress: int, message: str) -> None:
        with app.state.jobs_lock:
            job = app.state.jobs[job_id]
            job.status = "running"
            job.progress = progress
            job.message = message

    try:
        update(1, "任务已开始")
        result = extract(
            inputs=items,
            output_dir=run_dir,
            downloader_path=app.state.downloader_path,
            install_downloader=False,
            progress=update,
        )
        with app.state.jobs_lock:
            job = app.state.jobs[job_id]
            job.status = "completed"
            job.progress = 100
            job.message = "完成"
            job.result = _serialize_result(result)
            job.warnings = result.warnings
    except Exception as exc:
        with app.state.jobs_lock:
            job = app.state.jobs[job_id]
            job.status = "failed"
            job.progress = max(job.progress, 100)
            job.message = "处理失败"
            job.error = str(exc)


def _serialize_result(result: ExtractionResult) -> dict:
    return {
        "markdown_path": str(result.markdown_path.resolve()),
        "txt_path": str(result.txt_path.resolve()),
        "docx_path": str(result.docx_path.resolve()),
        "json_path": str(result.json_path.resolve()),
        "warnings": result.warnings,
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
            for post in result.posts
        ],
        "items": [
            {
                "index": item.index,
                "image_path": str(item.image_path.resolve()),
                "source": item.source,
                "text": item.text,
                "raw_text": item.raw_text,
            }
            for item in result.images
        ],
        "videos": [
            {
                "index": item.index,
                "video_path": str(item.video_path.resolve()),
                "source": item.source,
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
            for item in result.videos
        ],
    }


def run_web(host: str, port: int, downloader_path: Path) -> None:
    import uvicorn

    app = create_app(downloader_path=downloader_path)
    uvicorn.run(app, host=host, port=port)
