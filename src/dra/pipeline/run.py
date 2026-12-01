"""Offline end-to-end pipeline CLI: perception -> georef -> satellite -> geo -> agents."""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from dra.agents.orchestrator import Orchestrator
from dra.agents.tools import ArtifactToolkit
from dra.common.config import load_config
from dra.common.schemas import CameraIntrinsics, DetectionRecord, ResourceInventory
from dra.geo.roads import build_and_export_road_network
from dra.geo.routing import load_road_graph
from dra.geo.zones import build_zones_and_facilities
from dra.georef.attach import attach_georef_to_detections
from dra.georef.montecarlo import run_monte_carlo_suite
from dra.georef.plots import generate_georef_plots
from dra.georef.synth_meta import generate_synthetic_flight_metadata, save_flight_metadata
from dra.satellite.agreement import run_offline_flood_mapping

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("dra.pipeline")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run DRA offline precomputation pipeline.")
    parser.add_argument("--config", type=str, default="configs/demo.yaml")
    parser.add_argument("--edge", action="store_true", help="Run YOLO in edge mode (imgsz=416, stride=2).")
    parser.add_argument("--skip-perception", action="store_true", help="Skip YOLO if annotated outputs exist.")
    parser.add_argument("--skip-benchmark", action="store_true", help="Skip ONNX benchmark.")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    art_dir = Path(cfg.artifacts.output_dir)
    art_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"dra-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

    # 1. Perception (real YOLO + ByteTrack on real drone video)
    pixels_csv = art_dir / "detections_pixels.csv"
    if not args.skip_perception:
        from dra.perception.detector import run_detection_and_tracking

        summary = run_detection_and_tracking(
            video_path=cfg.perception.drone_video_path,
            output_video_path=art_dir / "annotated.mp4",
            output_csv_path=pixels_csv,
            model_weights=cfg.perception.yolo_model,
            conf_threshold=cfg.perception.confidence_threshold,
            iou_threshold=cfg.perception.iou_threshold,
            edge=args.edge,
            max_frames=cfg.perception.max_frames,
        )
        logger.info("Perception finished: %d detections.", summary.detections_count)

    if not args.skip_benchmark and not args.skip_perception:
        from dra.perception.benchmark import run_edge_benchmark

        run_edge_benchmark(
            model_weights=cfg.perception.yolo_model,
            video_path=cfg.perception.drone_video_path,
            output_json=art_dir / "edge_benchmark.json",
            imgsz=cfg.perception.edge_imgsz if args.edge else cfg.perception.imgsz,
        )

    # 2. Georeferencing Monte Carlo + plots + attach lat/lon
    metrics, raw_samples = run_monte_carlo_suite(
        n_samples=cfg.georef.monte_carlo.n_samples,
        seed=cfg.georef.monte_carlo.seed,
        target_m=cfg.georef.monte_carlo.target_mean_error_m,
        scenarios=cfg.georef.monte_carlo.scenarios,
        output_metrics_path=art_dir / "metrics.json",
    )
    generate_georef_plots(metrics, raw_samples, output_dir=art_dir / "plots")

    intrinsics = CameraIntrinsics(**cfg.georef.camera_intrinsics.model_dump())
    flight_meta = generate_synthetic_flight_metadata(
        num_frames=cfg.perception.max_frames,
        anchor_lat=cfg.aoi.center_lat,
        anchor_lon=cfg.aoi.center_lon,
        seed=cfg.georef.monte_carlo.seed,
    )
    save_flight_metadata(flight_meta, art_dir / "flight_metadata.json")

    detections: list[DetectionRecord] = []
    if pixels_csv.exists():
        detections = attach_georef_to_detections(
            pixels_csv_path=pixels_csv,
            flight_metadata=flight_meta,
            intrinsics=intrinsics,
            uncertainty_m=metrics.scenarios["consumer_gnss"].cep90_m,
            output_csv_path=art_dir / "detections.csv",
            output_geojson_path=art_dir / "detections.geojson",
            output_json_path=art_dir / "detections.json",
            lever_arm_body_m=tuple(cfg.georef.lever_arm_body_m),
        )

    # 3. Satellite flood mapping (real Sentinel scenes)
    flood_geojson_path = art_dir / "flood_mask.geojson"
    sentinel_dir = Path(cfg.data_paths.cache_dir) / "sentinel"
    if (sentinel_dir / "s1_before_vv.tif").exists():
        _, flood_geojson = run_offline_flood_mapping(
            sentinel_dir=sentinel_dir,
            artifacts_dir=art_dir,
            sar_threshold_db=cfg.satellite.s1_vv_flood_threshold_db,
            ndwi_threshold=cfg.satellite.s2_ndwi_flood_threshold,
        )
    elif flood_geojson_path.exists():
        flood_geojson = json.loads(flood_geojson_path.read_text(encoding="utf-8"))
    else:
        logger.warning("Sentinel GeoTIFFs not found in %s; run `make fetch-data`.", sentinel_dir)
        flood_geojson = {"type": "FeatureCollection", "features": []}

    # 4. Geo spatial reasoning (roads + zones)
    build_and_export_road_network(
        flood_geojson=flood_geojson,
        osm_graph_path=cfg.data_paths.osm_graph_path,
        fallback_geojson_path=cfg.data_paths.fallback_osm_path,
        artifacts_dir=art_dir,
        blocked_overlap_threshold=cfg.routing.blocked_overlap_threshold,
    )
    road_graph = load_road_graph(art_dir / "road_graph.json")
    inventory = ResourceInventory.model_validate_json(
        Path(cfg.data_paths.resources_path).read_text(encoding="utf-8")
    )
    build_zones_and_facilities(
        bbox=cfg.aoi.bbox,
        road_graph=road_graph,
        flood_geojson=flood_geojson,
        detections=detections,
        inventory=inventory,
        fallback_geojson_path=cfg.data_paths.fallback_osm_path,
        worldpop_path=cfg.satellite.worldpop_raster_path,
        artifacts_dir=art_dir,
    )

    # 5. Agents + Verifier + Trace
    toolkit = ArtifactToolkit(artifacts_dir=art_dir, resources_path=cfg.data_paths.resources_path)
    plan = Orchestrator(toolkit, weights=cfg.priority_weights).run()

    manifest = {
        "run_id": run_id,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": args.config,
        "edge_mode": args.edge,
        "plan_status": plan.status,
        "provenance": {
            "real": ["drone_video", "sentinel1_sar", "sentinel2_ndwi", "osm_roads"],
            "synthetic": ["flight_metadata", "resource_inventory"],
        },
    }
    (art_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    logger.info("Pipeline completed: run_id=%s plan_status=%s", run_id, plan.status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
