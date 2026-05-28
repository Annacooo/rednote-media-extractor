from __future__ import annotations

import os
from pathlib import Path

from .models import TranscriptSegment, VideoTranscriptResult


class FasterWhisperTranscriber:
    def __init__(self, model_size: str | None = None) -> None:
        from faster_whisper import WhisperModel

        self.model_size = model_size or os.getenv("XHS_WHISPER_MODEL", "base")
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
