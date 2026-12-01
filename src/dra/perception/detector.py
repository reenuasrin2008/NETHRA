"""Real Ultralytics YOLO + ByteTrack detection and tracking pipeline.

Class-mapping note:
- Standard COCO-pretrained YOLO weights (e.g., yolov8n.pt) detect person and vehicle classes.
- Custom aerial disaster weights (RescueNet/VisDrone) additionally expose building classes.
- Never fabricates detections: raises FileNotFoundError if data/raw/drone.mp4 is missing.
"""

from __future__ import annotations

import argparse
import csv
import logging
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from dra.common.schemas import BBox, DetectionRecord

logger = logging.getLogger(__name__)

COCO_CLASS_MAP: dict[str, str] = {
    "person": "person",
    "bicycle": "vehicle",
    "car": "vehicle",
    "motorcycle": "vehicle",
    "airplane": "vehicle",
    "bus": "vehicle",
    "train": "vehicle",
    "truck": "vehicle",
    "boat": "vehicle",
}

VISDRONE_CLASS_MAP: dict[str, str] = {
    "pedestrian": "person",
    "people": "person",
    "person": "person",
    "bicycle": "vehicle",
    "car": "vehicle",
    "van": "vehicle",
    "truck": "vehicle",
    "tricycle": "vehicle",
    "awning-tricycle": "vehicle",
    "bus": "vehicle",
    "motor": "vehicle",
    "motorcycle": "vehicle",
    "boat": "vehicle",
    "vehicle": "vehicle",
    "building": "building",
    "building-no-damage": "building",
    "building-minor-damage": "building",
    "building-major-damage": "building",
    "building-destroyed": "building",
    "building-total-destruction": "building",
    "house": "building",
    "roof": "building",
    "structure": "building",
}

COMBINED_CLASS_MAP: dict[str, str] = {**COCO_CLASS_MAP, **VISDRONE_CLASS_MAP}

CLASS_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "person": (60, 220, 60),
    "vehicle": (255, 165, 0),
    "building": (60, 100, 255),
}

DETECTION_CSV_COLUMNS: list[str] = [
    "id",
    "source_file",
    "frame",
    "timestamp",
    "model",
    "track_id",
    "class_name",
    "raw_class_name",
    "confidence",
    "x1",
    "y1",
    "x2",
    "y2",
    "img_width",
    "img_height",
]

MAX_ANNOTATED_VIDEO_BYTES = 30 * 1024 * 1024  # 30 MB


@dataclass(frozen=True)
class DetectorRunSummary:
    source_file: str
    model_name: str
    edge_mode: bool
    frames_read: int
    frames_processed: int
    detections_count: int
    annotated_video_path: Path
    detections_csv_path: Path
    video_size_bytes: int
    ffmpeg_reencoded: bool


def map_class_name(raw_label: str) -> str | None:
    """Map raw COCO/VisDrone/RescueNet class label to person, vehicle, building, or None."""
    normalized = raw_label.strip().lower().replace("_", "-")
    if normalized in COMBINED_CLASS_MAP:
        return COMBINED_CLASS_MAP[normalized]
    if "building" in normalized:
        return "building"
    if normalized in {"human", "survivor", "swimmer"}:
        return "person"
    if normalized in {"pickup", "suv", "ambulance", "firetruck", "rescue-boat"}:
        return "vehicle"
    return None


def _require_video_file(video_path: Path) -> None:
    if not video_path.exists() or not video_path.is_file():
        raise FileNotFoundError(
            f"Input drone video not found at '{video_path}'. "
            "No synthetic or fabricated detections will be generated. "
            "Download a real VisDrone/RescueNet MP4 clip and save it to "
            f"'{video_path}' (see data/README.md)."
        )


def _cuda_available() -> bool:
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _draw_annotations(
    frame_bgr: np.ndarray,
    frame_detections: list[dict[str, Any]],
    frame_idx: int,
    timestamp_s: float,
    model_label: str,
    edge_mode: bool,
) -> np.ndarray:
    annotated = frame_bgr.copy()
    for det in frame_detections:
        cls_name = det["class_name"]
        color = CLASS_COLORS_BGR.get(cls_name, (200, 200, 200))
        x1, y1, x2, y2 = (
            int(round(det["x1"])),
            int(round(det["y1"])),
            int(round(det["x2"])),
            int(round(det["y2"])),
        )
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        track_str = f"#{det['track_id']}" if det["track_id"] >= 0 else ""
        label = f"{cls_name}{track_str} {det['confidence']:.2f}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        y_top = max(y1 - th - baseline - 4, 0)
        cv2.rectangle(annotated, (x1, y_top), (x1 + tw + 6, y_top + th + baseline + 4), color, cv2.FILLED)
        cv2.putText(annotated, label, (x1 + 3, y_top + th + 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)

    mode_tag = "EDGE" if edge_mode else "STD"
    hud = f"Frame {frame_idx} | t={timestamp_s:.2f}s | {model_label} [{mode_tag}] | dets={len(frame_detections)}"
    cv2.rectangle(annotated, (8, 8), (min(annotated.shape[1] - 8, 640), 34), (0, 0, 0), cv2.FILLED)
    cv2.putText(annotated, hud, (14, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return annotated


def _reencode_h264_under_limit(
    raw_mp4_path: Path,
    final_mp4_path: Path,
    duration_s: float,
    max_bytes: int = MAX_ANNOTATED_VIDEO_BYTES,
) -> bool:
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin is None:
        if raw_mp4_path != final_mp4_path and raw_mp4_path.exists():
            shutil.move(str(raw_mp4_path), str(final_mp4_path))
        return False

    safe_duration = max(duration_s, 1.0)
    target_bps = int((max_bytes * 8 * 0.85) / safe_duration)
    max_bitrate_kbps = max(300, min(4000, target_bps // 1000))

    for crf in (23, 28, 32):
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(raw_mp4_path),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            str(crf),
            "-maxrate",
            f"{max_bitrate_kbps}k",
            "-bufsize",
            f"{max_bitrate_kbps * 2}k",
            "-movflags",
            "+faststart",
            "-an",
            str(final_mp4_path),
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode == 0 and final_mp4_path.exists():
            if final_mp4_path.stat().st_size <= max_bytes or crf == 32:
                if raw_mp4_path.exists() and raw_mp4_path != final_mp4_path:
                    raw_mp4_path.unlink()
                return True

    if raw_mp4_path != final_mp4_path and raw_mp4_path.exists():
        shutil.move(str(raw_mp4_path), str(final_mp4_path))
    return False


def run_detection_and_tracking(
    video_path: Path | str = Path("data/raw/drone.mp4"),
    output_video_path: Path | str = Path("artifacts/annotated.mp4"),
    output_csv_path: Path | str = Path("artifacts/detections_pixels.csv"),
    model_weights: str = "yolov8n.pt",
    conf_threshold: float = 0.25,
    iou_threshold: float = 0.45,
    edge: bool = False,
    max_frames: int | None = None,
) -> DetectorRunSummary:
    """Run real Ultralytics YOLO + ByteTrack on a real drone video."""
    src_path = Path(video_path)
    _require_video_file(src_path)

    out_video = Path(output_video_path)
    out_csv = Path(output_csv_path)
    out_video.parent.mkdir(parents=True, exist_ok=True)
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    from ultralytics import YOLO

    imgsz = 416 if edge else 640
    frame_stride = 2 if edge else 1
    use_half = bool(edge and _cuda_available())
    device = 0 if _cuda_available() else "cpu"

    model = YOLO(model_weights)
    cap = cv2.VideoCapture(str(src_path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV failed to open video file: {src_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    if fps <= 0.0:
        fps = 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    out_fps = fps / float(frame_stride)

    tmp_video_path = out_video.with_suffix(".opencv_tmp.mp4")
    writer = cv2.VideoWriter(str(tmp_video_path), cv2.VideoWriter_fourcc(*"mp4v"), out_fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise RuntimeError(f"OpenCV VideoWriter failed for {tmp_video_path}")

    all_rows: list[dict[str, Any]] = []
    frames_read = 0
    frames_processed = 0
    det_counter = 0

    try:
        while True:
            ok, frame_bgr = cap.read()
            if not ok:
                break
            frame_idx = frames_read
            frames_read += 1
            if max_frames is not None and frames_read > max_frames:
                break
            if frame_idx % frame_stride != 0:
                continue

            timestamp_s = frame_idx / fps
            results = model.track(
                source=frame_bgr,
                persist=True,
                tracker="bytetrack.yaml",
                imgsz=imgsz,
                conf=conf_threshold,
                iou=iou_threshold,
                half=use_half,
                device=device,
                verbose=False,
            )

            frame_detections: list[dict[str, Any]] = []
            if results:
                res = results[0]
                names_map: dict[int, str] = getattr(res, "names", {}) or {}
                boxes = res.boxes
                if boxes is not None and len(boxes) > 0:
                    xyxy_arr = boxes.xyxy.cpu().numpy()
                    conf_arr = boxes.conf.cpu().numpy()
                    cls_arr = boxes.cls.cpu().numpy().astype(int)
                    id_arr = (
                        boxes.id.cpu().numpy().astype(int)
                        if boxes.id is not None
                        else np.full(len(cls_arr), -1, dtype=int)
                    )
                    for xyxy, conf_val, cls_id, track_id in zip(xyxy_arr, conf_arr, cls_arr, id_arr):
                        raw_label = str(names_map.get(int(cls_id), str(cls_id)))
                        canonical = map_class_name(raw_label)
                        if canonical is None:
                            continue
                        det_counter += 1
                        det_id = f"det_{det_counter:06d}"
                        row = {
                            "id": det_id,
                            "source_file": str(src_path),
                            "frame": int(frame_idx),
                            "timestamp": round(float(timestamp_s), 6),
                            "model": str(model_weights),
                            "track_id": int(track_id),
                            "class_name": canonical,
                            "raw_class_name": raw_label,
                            "confidence": round(float(conf_val), 6),
                            "x1": round(float(xyxy[0]), 3),
                            "y1": round(float(xyxy[1]), 3),
                            "x2": round(float(xyxy[2]), 3),
                            "y2": round(float(xyxy[3]), 3),
                            "img_width": int(width),
                            "img_height": int(height),
                        }
                        # Validate against canonical Pydantic schema
                        DetectionRecord(
                            id=det_id,
                            track_id=int(track_id),
                            class_name=canonical,
                            confidence=float(conf_val),
                            bbox=BBox(x1=row["x1"], y1=row["y1"], x2=row["x2"], y2=row["y2"]),
                            frame=int(frame_idx),
                            timestamp=row["timestamp"],
                            model=str(model_weights),
                            source_file=str(src_path),
                        )
                        frame_detections.append(row)
                        all_rows.append(row)

            annotated_frame = _draw_annotations(
                frame_bgr, frame_detections, frame_idx, timestamp_s, Path(model_weights).name, edge
            )
            writer.write(annotated_frame)
            frames_processed += 1
    finally:
        cap.release()
        writer.release()

    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        csv_writer = csv.DictWriter(fh, fieldnames=DETECTION_CSV_COLUMNS)
        csv_writer.writeheader()
        csv_writer.writerows(all_rows)

    duration_s = frames_processed / max(out_fps, 1e-6)
    ffmpeg_ok = _reencode_h264_under_limit(tmp_video_path, out_video, duration_s)
    video_size = out_video.stat().st_size if out_video.exists() else 0

    return DetectorRunSummary(
        source_file=str(src_path),
        model_name=str(model_weights),
        edge_mode=edge,
        frames_read=frames_read,
        frames_processed=frames_processed,
        detections_count=len(all_rows),
        annotated_video_path=out_video,
        detections_csv_path=out_csv,
        video_size_bytes=video_size,
        ffmpeg_reencoded=ffmpeg_ok,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run YOLO + ByteTrack on drone video.")
    parser.add_argument("--video", type=Path, default=Path("data/raw/drone.mp4"))
    parser.add_argument("--output-video", type=Path, default=Path("artifacts/annotated.mp4"))
    parser.add_argument("--output-csv", type=Path, default=Path("artifacts/detections_pixels.csv"))
    parser.add_argument("--model", type=str, default="yolov8n.pt")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--edge", action="store_true")
    parser.add_argument("--max-frames", type=int, default=None)
    args = parser.parse_args(argv)
    run_detection_and_tracking(
        video_path=args.video,
        output_video_path=args.output_video,
        output_csv_path=args.output_csv,
        model_weights=args.model,
        conf_threshold=args.conf,
        edge=args.edge,
        max_frames=args.max_frames,
    )


if __name__ == "__main__":
    main()
