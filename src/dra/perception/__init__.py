"""Stage 2: Drone perception (YOLO + ByteTrack detection and ONNX edge benchmarking)."""

from dra.perception.benchmark import export_yolo_to_onnx, run_edge_benchmark
from dra.perception.detector import (
    COCO_CLASS_MAP,
    DETECTION_CSV_COLUMNS,
    VISDRONE_CLASS_MAP,
    DetectorRunSummary,
    map_class_name,
    run_detection_and_tracking,
)

__all__ = [
    "COCO_CLASS_MAP",
    "DETECTION_CSV_COLUMNS",
    "VISDRONE_CLASS_MAP",
    "DetectorRunSummary",
    "export_yolo_to_onnx",
    "map_class_name",
    "run_detection_and_tracking",
    "run_edge_benchmark",
]
