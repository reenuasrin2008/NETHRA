"""Attach WGS84 coordinates and uncertainty to pixel detections and export CSV + GeoJSON."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any

from dra.common.schemas import BBox, CameraIntrinsics, DetectionRecord, FlightMetadataRecord
from dra.georef.camera import detection_pixel_anchor
from dra.georef.transform import AboveHorizonError, georeference_pixel

logger = logging.getLogger(__name__)


def attach_georef_to_detections(
    pixels_csv_path: str | Path,
    flight_metadata: list[FlightMetadataRecord],
    intrinsics: CameraIntrinsics,
    uncertainty_m: float,
    output_csv_path: str | Path = "artifacts/detections.csv",
    output_geojson_path: str | Path = "artifacts/detections.geojson",
    output_json_path: str | Path = "artifacts/detections.json",
    lever_arm_body_m: tuple[float, float, float] = (0.0, 0.0, 0.15),
) -> list[DetectionRecord]:
    """Read pixel detections CSV, georeference each detection, and write CSV + GeoJSON + JSON."""
    meta_by_frame = {m.frame: m for m in flight_metadata}
    records: list[DetectionRecord] = []

    with Path(pixels_csv_path).open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=1):
            frame = int(row["frame"])
            meta = meta_by_frame.get(frame) or (flight_metadata[min(frame, len(flight_metadata) - 1)] if flight_metadata else None)
            if meta is None:
                continue

            bbox = BBox(
                x1=float(row["x1"]),
                y1=float(row["y1"]),
                x2=float(row["x2"]),
                y2=float(row["y2"]),
            )
            u, v = detection_pixel_anchor(bbox, row["class_name"])
            try:
                geo = georeference_pixel(u, v, meta, intrinsics, lever_arm_body_m=lever_arm_body_m)
            except AboveHorizonError:
                logger.warning("Skipping detection %s in frame %d (above horizon).", row.get("id", idx), frame)
                continue

            rec = DetectionRecord(
                id=row.get("id") or f"det_{idx:06d}",
                track_id=int(row["track_id"]),
                class_name=row["class_name"],
                confidence=float(row["confidence"]),
                bbox=bbox,
                frame=frame,
                timestamp=float(row["timestamp"]),
                lat=round(geo["lat"], 7),
                lon=round(geo["lon"], 7),
                alt_est=round(meta.alt_agl, 2),
                uncertainty_m=round(float(uncertainty_m), 3),
                metadata_source=meta.metadata_source,
                model=row.get("model", "yolov8n.pt"),
                source_file=row.get("source_file", "data/raw/drone.mp4"),
            )
            records.append(rec)

    write_georeferenced_outputs(records, output_csv_path, output_geojson_path, output_json_path)
    return records


def write_georeferenced_outputs(
    records: list[DetectionRecord],
    output_csv_path: str | Path = "artifacts/detections.csv",
    output_geojson_path: str | Path = "artifacts/detections.geojson",
    output_json_path: str | Path = "artifacts/detections.json",
) -> None:
    """Persist georeferenced DetectionRecord list to CSV, GeoJSON, and JSON."""
    out_csv = Path(output_csv_path)
    out_geojson = Path(output_geojson_path)
    out_json = Path(output_json_path)
    for p in (out_csv, out_geojson, out_json):
        p.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "id",
        "track_id",
        "class_name",
        "confidence",
        "x1",
        "y1",
        "x2",
        "y2",
        "frame",
        "timestamp",
        "lat",
        "lon",
        "alt_est",
        "uncertainty_m",
        "metadata_source",
        "model",
        "source_file",
        "zone_id",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(
                {
                    "id": r.id,
                    "track_id": r.track_id,
                    "class_name": r.class_name,
                    "confidence": r.confidence,
                    "x1": r.bbox.x1,
                    "y1": r.bbox.y1,
                    "x2": r.bbox.x2,
                    "y2": r.bbox.y2,
                    "frame": r.frame,
                    "timestamp": r.timestamp,
                    "lat": r.lat,
                    "lon": r.lon,
                    "alt_est": r.alt_est,
                    "uncertainty_m": r.uncertainty_m,
                    "metadata_source": r.metadata_source,
                    "model": r.model,
                    "source_file": r.source_file,
                    "zone_id": r.zone_id or "",
                }
            )

    features: list[dict[str, Any]] = []
    for r in records:
        if r.lat is None or r.lon is None:
            continue
        props = r.model_dump()
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
                "properties": props,
            }
        )
    out_geojson.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, indent=2),
        encoding="utf-8",
    )
    out_json.write_text(
        json.dumps([r.model_dump() for r in records], indent=2),
        encoding="utf-8",
    )
