"""ONNX export and PyTorch vs ONNX Runtime edge inference benchmark."""

from __future__ import annotations

import argparse
import json
import platform
import time
import tracemalloc
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from dra.common.schemas import EdgeBenchmarkResult


def _load_benchmark_frames(video_path: Path | None, imgsz: int, n_frames: int) -> tuple[list[np.ndarray], str]:
    if video_path is not None and video_path.exists():
        cap = cv2.VideoCapture(str(video_path))
        frames: list[np.ndarray] = []
        try:
            while len(frames) < n_frames:
                ok, frame = cap.read()
                if not ok:
                    break
                frames.append(cv2.resize(frame, (imgsz, imgsz)))
        finally:
            cap.release()
        if frames:
            return frames, f"real_video:{video_path}"
    rng = np.random.default_rng(42)
    return [rng.integers(0, 256, size=(imgsz, imgsz, 3), dtype=np.uint8) for _ in range(max(1, min(n_frames, 8)))], "benchmark_tensor"


def _frame_to_nchw(frame_bgr: np.ndarray) -> np.ndarray:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    return np.expand_dims(np.transpose(rgb, (2, 0, 1)).astype(np.float32) / 255.0, axis=0)


def _peak_memory_mb() -> float:
    _, peak = tracemalloc.get_traced_memory()
    peak_mb = peak / (1024.0 * 1024.0)
    try:
        import resource

        ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_mb = ru / (1024.0 * 1024.0) if platform.system() == "Darwin" else ru / 1024.0
        return round(max(peak_mb, rss_mb), 2)
    except Exception:
        return round(peak_mb, 2)


def export_yolo_to_onnx(
    model_weights: str = "yolov8n.pt",
    imgsz: int = 416,
    output_dir: Path | str = Path("artifacts/models"),
) -> Path:
    from ultralytics import YOLO

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    model = YOLO(model_weights)
    exported = Path(str(model.export(format="onnx", imgsz=imgsz, simplify=False)))
    target = out_dir / f"{Path(model_weights).stem}_{imgsz}.onnx"
    if exported.resolve() != target.resolve():
        target.write_bytes(exported.read_bytes())
    return target


def run_edge_benchmark(
    model_weights: str = "yolov8n.pt",
    video_path: Path | str | None = Path("data/raw/drone.mp4"),
    output_json: Path | str = Path("artifacts/edge_benchmark.json"),
    imgsz: int = 416,
    num_warmup: int = 3,
    num_runs: int = 20,
) -> dict[str, Any]:
    """Export YOLO to ONNX and benchmark PyTorch vs ONNX Runtime."""
    import onnxruntime as ort
    import torch
    from ultralytics import YOLO

    frames, input_source = _load_benchmark_frames(Path(video_path) if video_path else None, imgsz, num_runs)
    onnx_path = export_yolo_to_onnx(model_weights, imgsz=imgsz)

    results: list[EdgeBenchmarkResult] = []

    # 1. PyTorch benchmark
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = YOLO(model_weights)
    for i in range(num_warmup):
        model.predict(frames[i % len(frames)], imgsz=imgsz, device=device, verbose=False)

    tracemalloc.start()
    pt_latencies: list[float] = []
    for i in range(num_runs):
        t0 = time.perf_counter()
        model.predict(frames[i % len(frames)], imgsz=imgsz, device=device, verbose=False)
        pt_latencies.append((time.perf_counter() - t0) * 1000.0)
    pt_mem = _peak_memory_mb()
    tracemalloc.stop()

    pt_arr = np.asarray(pt_latencies, dtype=np.float64)
    results.append(
        EdgeBenchmarkResult(
            runtime="pytorch",
            model_path=str(model_weights),
            input_size=imgsz,
            fps=round(1000.0 / float(np.mean(pt_arr)), 2),
            p50_latency_ms=round(float(np.percentile(pt_arr, 50)), 2),
            p95_latency_ms=round(float(np.percentile(pt_arr, 95)), 2),
            peak_memory_mb=pt_mem,
            device=device,
        )
    )

    # 2. ONNX Runtime benchmark
    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if "CUDAExecutionProvider" in ort.get_available_providers() else ["CPUExecutionProvider"]
    session = ort.InferenceSession(str(onnx_path), providers=providers)
    input_name = session.get_inputs()[0].name
    tensors = [_frame_to_nchw(f) for f in frames]

    for i in range(num_warmup):
        session.run(None, {input_name: tensors[i % len(tensors)]})

    tracemalloc.start()
    ort_latencies: list[float] = []
    for i in range(num_runs):
        t0 = time.perf_counter()
        session.run(None, {input_name: tensors[i % len(tensors)]})
        ort_latencies.append((time.perf_counter() - t0) * 1000.0)
    ort_mem = _peak_memory_mb()
    tracemalloc.stop()

    ort_arr = np.asarray(ort_latencies, dtype=np.float64)
    results.append(
        EdgeBenchmarkResult(
            runtime="onnxruntime",
            model_path=str(onnx_path),
            input_size=imgsz,
            fps=round(1000.0 / float(np.mean(ort_arr)), 2),
            p50_latency_ms=round(float(np.percentile(ort_arr, 50)), 2),
            p95_latency_ms=round(float(np.percentile(ort_arr, 95)), 2),
            peak_memory_mb=ort_mem,
            device=providers[0],
        )
    )

    payload = {
        "input_source": input_source,
        "num_warmup": num_warmup,
        "num_runs": num_runs,
        "benchmarks": [r.model_dump() for r in results],
    }
    out_path = Path(output_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Benchmark PyTorch vs ONNX Runtime for YOLO.")
    parser.add_argument("--model", type=str, default="yolov8n.pt")
    parser.add_argument("--video", type=Path, default=Path("data/raw/drone.mp4"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/edge_benchmark.json"))
    parser.add_argument("--imgsz", type=int, default=416)
    args = parser.parse_args(argv)
    run_edge_benchmark(args.model, args.video, args.output, imgsz=args.imgsz)


if __name__ == "__main__":
    main()
