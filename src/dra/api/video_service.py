"""Video upload validation, HTTP Range byte-range parser, and background YOLO processing service."""

from __future__ import annotations

import csv
import json
import logging
import shutil
import threading
import time
from pathlib import Path
from typing import Callable

from fastapi import HTTPException, UploadFile

from dra.agents.orchestrator import Orchestrator
from dra.agents.tools import ArtifactToolkit
from dra.api.state import RuntimeState
from dra.common.schemas import AgentStateRecord, VideoStatusResponse

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".avi", ".mkv"})
MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # 200 MB safety ceiling


def parse_byte_range(range_header: str, file_size: int) -> tuple[int, int]:
    """Parse an HTTP `Range: bytes=start-end` header into inclusive (start, end) offsets."""
    if file_size <= 0:
        raise HTTPException(status_code=416, detail="Cannot satisfy range on empty file.")
    try:
        unit, spec = range_header.strip().split("=", 1)
        if unit.lower() != "bytes" or "-" not in spec:
            raise ValueError("Unsupported range format")
        start_str, end_str = spec.split("-", 1)
        if not start_str and not end_str:
            raise ValueError("Empty range bounds")
        if start_str:
            start = int(start_str)
            end = int(end_str) if end_str else file_size - 1
        else:
            suffix_len = int(end_str)
            start = max(0, file_size - suffix_len)
            end = file_size - 1
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid Range header: {exc}") from exc

    if start < 0 or start >= file_size or end < start:
        raise HTTPException(status_code=416, detail="Requested byte range not satisfiable.")
    return start, min(end, file_size - 1)


class VideoProcessingService:
    """Manages validated UAV video uploads and real YOLO + ByteTrack background execution."""

    def __init__(
        self,
        artifacts_dir: Path,
        toolkit: ArtifactToolkit,
        state: RuntimeState,
        on_agent_states: Callable[[list[AgentStateRecord]], None],
    ) -> None:
        self.artifacts_dir = artifacts_dir
        self.toolkit = toolkit
        self.state = state
        self.on_agent_states = on_agent_states

    def accept_upload(self, upload: UploadFile) -> VideoStatusResponse:
        filename = Path(upload.filename or "uploaded_uav.mp4").name
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported video format '{suffix}'. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}",
            )

        uploads_dir = self.artifacts_dir / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        dest = uploads_dir / filename

        bytes_written = 0
        with dest.open("wb") as out_fh:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                bytes_written += len(chunk)
                if bytes_written > MAX_UPLOAD_BYTES:
                    out_fh.close()
                    dest.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail="Uploaded video exceeds 200 MB limit.")
                out_fh.write(chunk)

        status = VideoStatusResponse(status="PROCESSING", source_file=str(dest), progress_pct=5.0)
        self.state.set_video_status(status)
        threading.Thread(target=self._run_yolo_job, args=(dest,), daemon=True).start()
        return status

    def _run_yolo_job(self, video_path: Path) -> None:
        t0 = time.perf_counter()
        try:
            from dra.perception.detector import run_detection_and_tracking

            summary = run_detection_and_tracking(
                video_path=video_path,
                output_video_path=self.artifacts_dir / "annotated.mp4",
                output_csv_path=self.artifacts_dir / "detections_pixels.csv",
                edge=True,
                max_frames=180,
            )
            elapsed = max(time.perf_counter() - t0, 1e-3)
            detections_out = self._load_ungeoreferenced_detections(summary.detections_csv_path)
            (self.artifacts_dir / "detections.json").write_text(
                json.dumps(detections_out, indent=2), encoding="utf-8"
            )

            self.state.set_video_status(
                VideoStatusResponse(
                    status="COMPLETED",
                    source_file=str(video_path),
                    frames_processed=summary.frames_processed,
                    total_frames=summary.frames_read,
                    processing_fps=round(summary.frames_processed / elapsed, 2),
                    detections_count=summary.detections_count,
                    progress_pct=100.0,
                )
            )
            Orchestrator(self.toolkit, on_state_change=self.on_agent_states).run()
        except Exception as exc:
            logger.exception("UAV video processing job failed for %s", video_path)
            self.state.set_video_status(
                VideoStatusResponse(
                    status="FAILED",
                    source_file=str(video_path),
                    error=f"Real YOLO inference requires requirements-pipeline.txt installed locally: {exc}",
                )
            )

    @staticmethod
    def _load_ungeoreferenced_detections(csv_path: Path) -> list[dict[str, object]]:
        """Convert pixel detections without fabricating GNSS coordinates (lat/lon = None)."""
        records: list[dict[str, object]] = []
        with csv_path.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                records.append(
                    {
                        "id": row["id"],
                        "track_id": int(row["track_id"]),
                        "class_name": row["class_name"],
                        "confidence": float(row["confidence"]),
                        "bbox": {
                            "x1": float(row["x1"]),
                            "y1": float(row["y1"]),
                            "x2": float(row["x2"]),
                            "y2": float(row["y2"]),
                        },
                        "frame": int(row["frame"]),
                        "timestamp": float(row["timestamp"]),
                        "lat": None,
                        "lon": None,
                        "alt_est": None,
                        "uncertainty_m": None,
                        "metadata_source": "UNAVAILABLE",
                        "model": row["model"],
                        "source_file": row["source_file"],
                        "verification_status": "VERIFIED",
                    }
                )
        return records
