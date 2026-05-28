from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .models import TranscriptSegment, VideoTranscriptResult


class FasterWhisperTranscriber:
    def __init__(self, model_size: str | None = None) -> None:
        from faster_whisper import WhisperModel

        self.model_size = model_size or os.getenv("XHS_WHISPER_MODEL", "tiny")
        self.model = WhisperModel(
            self.model_size,
            device="cpu",
            compute_type="int8",
        )

    def transcribe(self, video_path: Path, source: str) -> VideoTranscriptResult:
        segments, _ = self.model.transcribe(
            str(video_path),
            vad_filter=True,
            beam_size=5,
            language="zh",
            task="transcribe",
            initial_prompt="以下是普通话内容，请使用简体中文输出，并补全自然的中文标点。",
        )
        rows = [
            TranscriptSegment(
                start=float(segment.start),
                end=float(segment.end),
                text=segment.text.strip(),
            )
            for segment in segments
            if segment.text.strip()
        ]
        return VideoTranscriptResult(video_path=video_path, source=source, segments=rows)


def transcribe_with_subprocess(
    video_path: Path,
    source: str,
    model_size: str = "tiny",
    timeout_seconds: int | None = None,
) -> VideoTranscriptResult:
    timeout = timeout_seconds or int(os.getenv("XHS_TRANSCRIBE_TIMEOUT", "600"))
    fd, output_name = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    output_path = Path(output_name)
    command = [
        sys.executable,
        "-m",
        "xhs_image_ocr.transcribe",
        "--video",
        str(video_path),
        "--source",
        source,
        "--model",
        model_size,
        "--output",
        str(output_path),
    ]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError(detail or "视频转文字子进程失败。")
        data = json.loads(output_path.read_text(encoding="utf-8"))
        return _result_from_json(data)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "视频转文字超时。首次运行需要下载 Whisper 模型；如果网络较慢，请配置代理后重试。"
        ) from exc
    finally:
        output_path.unlink(missing_ok=True)


def _result_from_json(data: dict) -> VideoTranscriptResult:
    return VideoTranscriptResult(
        video_path=Path(data["video_path"]),
        source=data["source"],
        segments=[
            TranscriptSegment(
                start=float(segment["start"]),
                end=float(segment["end"]),
                text=str(segment["text"]),
            )
            for segment in data.get("segments", [])
        ],
    )


def _result_to_json(result: VideoTranscriptResult) -> dict:
    return {
        "video_path": str(result.video_path),
        "source": result.source,
        "segments": [
            {
                "start": segment.start,
                "end": segment.end,
                "text": segment.text,
            }
            for segment in result.segments
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--model", default="tiny")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    result = FasterWhisperTranscriber(model_size=args.model).transcribe(
        Path(args.video),
        source=args.source,
    )
    Path(args.output).write_text(
        json.dumps(_result_to_json(result), ensure_ascii=False),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
