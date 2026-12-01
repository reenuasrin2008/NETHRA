#!/usr/bin/env python3
"""Generate honestly labelled SYNTHETIC_DEMO starter artifacts so Vercel deploys with all features working.

Replace these starter artifacts with real YOLO + Sentinel-1/2 outputs by running `make pipeline` locally.
"""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from dra.agents.orchestrator import Orchestrator
from dra.agents.tools import ArtifactToolkit
from dra.common.config import load_config
from dra.common.schemas import CameraIntrinsics, ResourceInventory
from dra.geo.roads import build_and_export_road_network
from dra.geo.routing import load_road_graph
from dra.geo.zones import build_zones_and_facilities
from dra.georef.attach import attach_georef_to_detections
from dra.georef.montecarlo import run_monte_carlo_suite
from dra.georef.plots import generate_georef_plots
from dra.georef.synth_meta import generate_synthetic_flight_metadata, save_flight_metadata
from dra.satellite.agreement import save_flood_artifacts
from dra.satellite.ndwi import detect_ndwi_flood
from dra.satellite.sar import detect_sar_flood

ROOT = Path(__file__).resolve().parents[1]


def build_demo_video_and_pixels(art_dir: Path, fps: int = 30, n_frames: int = 180) -> Path:
    """Create a 6-second H.264 yuv420p aerial simulation clip clearly watermarked SYNTHETIC DEMO."""
    w, h = 1920, 1080
    tmp_mp4 = art_dir / "annotated_tmp.mp4"
    final_mp4 = art_dir / "annotated.mp4"
    writer = cv2.VideoWriter(str(tmp_mp4), cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (w, h))

    # 6 tracked objects moving smoothly across the 6-second clip
    tracks = [
        {"track_id": 1, "cls": "person", "x0": 420, "y0": 380, "vx": 1.6, "vy": 0.4, "bw": 48, "bh": 76, "conf": 0.91},
        {"track_id": 2, "cls": "person", "x0": 510, "y0": 420, "vx": 1.2, "vy": 0.6, "bw": 46, "bh": 72, "conf": 0.88},
        {"track_id": 3, "cls": "vehicle", "x0": 780, "y0": 540, "vx": 2.4, "vy": -0.5, "bw": 130, "bh": 84, "conf": 0.94},
        {"track_id": 4, "cls": "vehicle", "x0": 1120, "y0": 620, "vx": -1.8, "vy": 0.5, "bw": 140, "bh": 88, "conf": 0.89},
        {"track_id": 5, "cls": "building", "x0": 920, "y0": 260, "vx": 0.0, "vy": 0.0, "bw": 240, "bh": 170, "conf": 0.93},
        {"track_id": 6, "cls": "person", "x0": 1340, "y0": 480, "vx": -1.1, "vy": 0.3, "bw": 48, "bh": 74, "conf": 0.86},
    ]
    colors = {"person": (80, 185, 63), "vehicle": (36, 165, 245), "building": (77, 72, 229)}

    rows = []
    det_idx = 0
    for f in range(n_frames):
        frame = np.full((h, w, 3), (24, 29, 36), dtype=np.uint8)
        # Draw stylized river channel & floodwater zone
        pts = np.array([[0, 220], [650, 280], [1300, 200], [1920, 260], [1920, 740], [1250, 700], [600, 790], [0, 710]], dtype=np.int32)
        cv2.fillPoly(frame, [pts], (95, 78, 38))
        # Subtle grid lines
        for gx in range(0, w, 160):
            cv2.line(frame, (gx, 0), (gx, h), (38, 46, 58), 1)
        for gy in range(0, h, 160):
            cv2.line(frame, (0, gy), (w, gy), (38, 46, 58), 1)

        t_s = round(f / float(fps), 4)
        for tr in tracks:
            x1 = int(tr["x0"] + tr["vx"] * f)
            y1 = int(tr["y0"] + tr["vy"] * f)
            x2 = x1 + tr["bw"]
            y2 = y1 + tr["bh"]
            col = colors[tr["cls"]]
            cv2.rectangle(frame, (x1, y1), (x2, y2), col, 3)
            cv2.putText(frame, f"{tr['cls']}#{tr['track_id']} {tr['conf']:.2f}", (x1, max(24, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.75, col, 2, cv2.LINE_AA)

            # Record keyframe detections every 30 frames (1 Hz) -> 36 georeferenced detections
            if f % 30 == 0:
                det_idx += 1
                rows.append(
                    {
                        "id": f"det_{det_idx:06d}",
                        "source_file": "SYNTHETIC_DEMO_VIDEO",
                        "frame": f,
                        "timestamp": t_s,
                        "model": "SYNTHETIC_DEMO_TRACKS",
                        "track_id": tr["track_id"],
                        "class_name": tr["cls"],
                        "raw_class_name": tr["cls"],
                        "confidence": tr["conf"],
                        "x1": float(x1),
                        "y1": float(y1),
                        "x2": float(x2),
                        "y2": float(y2),
                        "img_width": w,
                        "img_height": h,
                    }
                )

        # Clear honest watermark banner
        cv2.rectangle(frame, (16, 16), (1180, 68), (11, 14, 18), cv2.FILLED)
        cv2.putText(
            frame,
            f"SYNTHETIC DEMO FEED (REPLACE WITH data/raw/drone.mp4) | FRM {f:03d} | t={t_s:.2f}s",
            (28, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.85,
            (8, 160, 227),
            2,
            cv2.LINE_AA,
        )
        writer.write(frame)
    writer.release()

    # Re-encode to browser-compatible H.264 yuv420p +faststart (< 2 MB)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(tmp_mp4),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "26",
            "-movflags",
            "+faststart",
            "-an",
            str(final_mp4),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    tmp_mp4.unlink(missing_ok=True)

    pixels_csv = art_dir / "detections_pixels.csv"
    with pixels_csv.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wcsv.writeheader()
        wcsv.writerows(rows)
    return pixels_csv


def main() -> None:
    cfg = load_config(ROOT / "configs/demo.yaml")
    art_dir = ROOT / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)

    # 1. Real Monte Carlo N=10,000 + 5 diagnostic plots
    metrics, raw = run_monte_carlo_suite(
        n_samples=cfg.georef.monte_carlo.n_samples,
        seed=cfg.georef.monte_carlo.seed,
        output_metrics_path=art_dir / "metrics.json",
    )
    generate_georef_plots(metrics, raw, output_dir=art_dir / "plots")

    # 2. Starter video + georeferenced detections via REAL georef math
    pixels_csv = build_demo_video_and_pixels(art_dir)
    flight_meta = generate_synthetic_flight_metadata(
        num_frames=180,
        fps=30.0,
        anchor_lat=cfg.aoi.center_lat,
        anchor_lon=cfg.aoi.center_lon,
        seed=42,
    )
    save_flight_metadata(flight_meta, art_dir / "flight_metadata.json")
    detections = attach_georef_to_detections(
        pixels_csv_path=pixels_csv,
        flight_metadata=flight_meta,
        intrinsics=CameraIntrinsics(**cfg.georef.camera_intrinsics.model_dump()),
        uncertainty_m=metrics.scenarios["consumer_gnss"].cep90_m,
        output_csv_path=art_dir / "detections.csv",
        output_geojson_path=art_dir / "detections.geojson",
        output_json_path=art_dir / "detections.json",
        lever_arm_body_m=tuple(cfg.georef.lever_arm_body_m),
    )

    # 3. Synthetic-demo SAR & NDWI arrays over Guwahati Brahmaputra channel
    before_vv = np.full((64, 64), 0.28, dtype=np.float32)
    after_vv = np.full((64, 64), 0.28, dtype=np.float32)
    after_vv[14:38, 12:48] = 0.025
    after_vv[34:50, 24:54] = 0.03
    sar_mask, _, _ = detect_sar_flood(before_vv, after_vv, speckle_method="lee", threshold_db=-2.5)

    green = np.full((64, 64), 0.10, dtype=np.float32)
    nir = np.full((64, 64), 0.34, dtype=np.float32)
    green[15:39, 14:49] = 0.42
    nir[15:39, 14:49] = 0.06
    green[35:49, 26:52] = 0.38
    nir[35:49, 26:52] = 0.07
    ndwi_mask, _ = detect_ndwi_flood(green, nir, threshold=0.15)

    flood_stats, flood_geojson = save_flood_artifacts(
        sar_mask,
        ndwi_mask,
        artifacts_dir=art_dir,
        bounds=tuple(cfg.aoi.bbox),
        pixel_area_m2=2500.0,
    )
    # Tag clearly as SYNTHETIC_DEMO until real Sentinel scenes are processed
    fs_dict = flood_stats.model_dump()
    fs_dict["source"] = "SYNTHETIC_DEMO"
    (art_dir / "flood_stats.json").write_text(json.dumps(fs_dict, indent=2), encoding="utf-8")

    # 4. Road network blocking + zones + facilities
    build_and_export_road_network(
        flood_geojson=flood_geojson,
        fallback_geojson_path=ROOT / cfg.data_paths.fallback_osm_path,
        artifacts_dir=art_dir,
        blocked_overlap_threshold=cfg.routing.blocked_overlap_threshold,
    )
    road_graph = load_road_graph(art_dir / "road_graph.json")
    inventory = ResourceInventory.model_validate_json((ROOT / cfg.data_paths.resources_path).read_text(encoding="utf-8"))
    build_zones_and_facilities(
        bbox=cfg.aoi.bbox,
        road_graph=road_graph,
        flood_geojson=flood_geojson,
        detections=detections,
        inventory=inventory,
        fallback_geojson_path=ROOT / cfg.data_paths.fallback_osm_path,
        artifacts_dir=art_dir,
    )

    # 5. Run full 6-agent Orchestrator + Verifier
    toolkit = ArtifactToolkit(artifacts_dir=art_dir, resources_path=ROOT / cfg.data_paths.resources_path)
    plan = Orchestrator(toolkit, weights=cfg.priority_weights).run()

    # 6. Copy static media + plots into web/public/ for Vercel CDN serving
    pub_media = ROOT / "web" / "public" / "media"
    pub_plots = ROOT / "web" / "public" / "plots"
    pub_media.mkdir(parents=True, exist_ok=True)
    pub_plots.mkdir(parents=True, exist_ok=True)
    shutil.copy2(art_dir / "annotated.mp4", pub_media / "annotated.mp4")
    for png in (art_dir / "plots").glob("*.png"):
        shutil.copy2(png, pub_plots / png.name)

    manifest = {
        "run_id": f"dra-demo-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        "mode": "SYNTHETIC_DEMO",
        "plan_status": plan.status,
        "detections_count": len(detections),
        "provenance": {
            "real": ["georef_math", "monte_carlo_10k", "verifier_state_machine"],
            "synthetic": ["flight_metadata", "resource_inventory", "starter_demo_video", "starter_demo_flood_mask"],
        },
    }
    (art_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"STARTER ARTIFACTS READY: plan={plan.status}, detections={len(detections)}, flood_iou={flood_stats.iou}")


if __name__ == "__main__":
    main()
