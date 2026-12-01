"""Pydantic configuration loader for configs/demo.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field

from dra.common.schemas import DraModel


class ProjectConfig(DraModel):
    name: str = "Agentic AI-Powered Disaster Assessment & Emergency Response System"
    package: str = "dra"
    version: str = "0.1.0"


class AOIConfig(DraModel):
    name: str = "Guwahati / Brahmaputra Floodplain, Assam, India"
    center_lat: float = 26.1445
    center_lon: float = 91.7362
    bbox: list[float] = Field(default_factory=lambda: [91.68, 26.10, 91.79, 26.19])
    crs: str = "EPSG:4326"
    projected_crs: str = "EPSG:32646"


class SatelliteConfig(DraModel):
    stac_api_url: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    sentinel1_collection: str = "sentinel-1-grd"
    sentinel2_collection: str = "sentinel-2-l2a"
    before_start: str = "2022-05-01"
    before_end: str = "2022-05-20"
    after_start: str = "2022-06-15"
    after_end: str = "2022-06-30"
    max_cloud_cover: float = 25.0
    s1_vv_flood_threshold_db: float = -2.5
    s2_ndwi_flood_threshold: float = 0.15
    worldpop_raster_path: str = "data/raw/worldpop_ind.tif"


class PerceptionConfig(DraModel):
    drone_video_path: str = "data/raw/drone.mp4"
    yolo_model: str = "yolov8n.pt"
    onnx_model_path: str = "artifacts/models/yolov8n.onnx"
    confidence_threshold: float = 0.25
    iou_threshold: float = 0.45
    frame_stride: int = 1
    max_frames: int = 300
    imgsz: int = 640
    edge_imgsz: int = 416
    edge_frame_stride: int = 2


class CameraIntrinsicsConfig(DraModel):
    width: int = 1920
    height: int = 1080
    fx: float = 1000.0
    fy: float = 1000.0
    cx: float = 960.0
    cy: float = 540.0
    k1: float = 0.0
    k2: float = 0.0
    p1: float = 0.0
    p2: float = 0.0


class MonteCarloScenarioConfig(DraModel):
    gnss_horiz_sigma_m: float
    gnss_vert_sigma_m: float
    attitude_sigma_deg: float
    gimbal_sigma_deg: float = 0.3
    dem_sigma_m: float = 2.0
    focal_sigma_px: float = 5.0
    pixel_sigma_px: float = 2.0
    time_sync_sigma_s: float = 0.05


class MonteCarloConfig(DraModel):
    n_samples: int = 10000
    seed: int = 42
    target_mean_error_m: float = 10.0
    scenarios: dict[str, MonteCarloScenarioConfig] = Field(
        default_factory=lambda: {
            "consumer_gnss": MonteCarloScenarioConfig(
                gnss_horiz_sigma_m=2.0,
                gnss_vert_sigma_m=3.5,
                attitude_sigma_deg=0.5,
                gimbal_sigma_deg=0.3,
                dem_sigma_m=2.0,
                focal_sigma_px=5.0,
                pixel_sigma_px=2.0,
                time_sync_sigma_s=0.05,
            ),
            "rtk": MonteCarloScenarioConfig(
                gnss_horiz_sigma_m=0.05,
                gnss_vert_sigma_m=0.10,
                attitude_sigma_deg=0.2,
                gimbal_sigma_deg=0.1,
                dem_sigma_m=0.5,
                focal_sigma_px=2.0,
                pixel_sigma_px=1.0,
                time_sync_sigma_s=0.01,
            ),
            "degraded": MonteCarloScenarioConfig(
                gnss_horiz_sigma_m=5.0,
                gnss_vert_sigma_m=8.0,
                attitude_sigma_deg=1.5,
                gimbal_sigma_deg=0.8,
                dem_sigma_m=5.0,
                focal_sigma_px=10.0,
                pixel_sigma_px=4.0,
                time_sync_sigma_s=0.15,
            ),
        }
    )


class GeorefConfig(DraModel):
    camera_intrinsics: CameraIntrinsicsConfig = Field(default_factory=CameraIntrinsicsConfig)
    lever_arm_body_m: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.15])
    default_altitude_agl_m: float = 100.0
    default_gimbal_pitch_deg: float = -75.0
    monte_carlo: MonteCarloConfig = Field(default_factory=MonteCarloConfig)


class PriorityWeightsConfig(DraModel):
    exposed_population: float = 0.35
    damage_severity: float = 0.25
    flood_fraction: float = 0.20
    inaccessibility: float = 0.20


class RoutingConfig(DraModel):
    flood_penalty_factor: float = 2.5
    blocked_overlap_threshold: float = 0.35
    default_speed_kmh: float = 30.0
    boat_speed_kmh: float = 18.0


class DataPathsConfig(DraModel):
    raw_dir: str = "data/raw"
    cache_dir: str = "data/cache"
    fallback_osm_path: str = "data/fallback/osm_fallback.geojson"
    resources_path: str = "data/resources.json"
    osm_graph_path: str = "data/cache/osm_roads.graphml"
    osm_facilities_path: str = "data/cache/osm_facilities.geojson"


class ArtifactsConfig(DraModel):
    output_dir: str = "artifacts"


class DemoConfig(DraModel):
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    aoi: AOIConfig = Field(default_factory=AOIConfig)
    satellite: SatelliteConfig = Field(default_factory=SatelliteConfig)
    perception: PerceptionConfig = Field(default_factory=PerceptionConfig)
    georef: GeorefConfig = Field(default_factory=GeorefConfig)
    priority_weights: PriorityWeightsConfig = Field(default_factory=PriorityWeightsConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    data_paths: DataPathsConfig = Field(default_factory=DataPathsConfig)
    artifacts: ArtifactsConfig = Field(default_factory=ArtifactsConfig)


def load_config(path: str | Path = "configs/demo.yaml") -> DemoConfig:
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    raw: dict[str, Any] = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return DemoConfig.model_validate(raw)
