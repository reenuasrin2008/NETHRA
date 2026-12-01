"""Canonical Pydantic schemas (v2 primary, v1-compatible) shared across all DRA modules."""

from __future__ import annotations

import json
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound="DraModel")

try:
    from pydantic import ConfigDict

    _HAS_V2 = hasattr(BaseModel, "model_validate")
except ImportError:
    ConfigDict = None  # type: ignore[assignment]
    _HAS_V2 = False


class DraModel(BaseModel):
    """Base model supporting Pydantic v2 natively and Pydantic v1 seamlessly."""

    if not _HAS_V2:
        @classmethod
        def model_validate(cls: type[T], obj: Any) -> T:
            return cls.parse_obj(obj)

        @classmethod
        def model_validate_json(cls: type[T], json_data: str | bytes) -> T:
            return cls.parse_raw(json_data)

        def model_dump(self, **kwargs: Any) -> dict[str, Any]:
            return self.dict(**kwargs)

        def model_dump_json(self, **kwargs: Any) -> str:
            indent = kwargs.pop("indent", None)
            if indent is not None:
                return json.dumps(self.dict(**kwargs), indent=indent)
            return self.json(**kwargs)


class BBox(DraModel):
    x1: float
    y1: float
    x2: float
    y2: float


class DetectionRecord(DraModel):
    if _HAS_V2:
        model_config = ConfigDict(extra="allow")  # type: ignore[misc]
    else:
        class Config:
            extra = "allow"

    id: str = ""
    track_id: int = -1
    class_name: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BBox
    frame: int = Field(ge=0)
    timestamp: float = Field(ge=0.0)
    lat: float | None = None
    lon: float | None = None
    alt_est: float | None = None
    uncertainty_m: float | None = None
    metadata_source: str = "SYNTHETIC"
    model: str = "yolov8n.pt"
    source_file: str = "data/raw/drone.mp4"
    zone_id: str | None = None
    verification_status: str = "VERIFIED"


class CameraIntrinsics(DraModel):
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


class FlightMetadataRecord(DraModel):
    frame: int = Field(ge=0)
    timestamp: float = Field(ge=0.0)
    lat: float
    lon: float
    alt_agl: float = Field(gt=0.0)
    yaw: float
    pitch: float
    roll: float
    gimbal_yaw: float = 0.0
    gimbal_pitch: float = -75.0
    gimbal_roll: float = 0.0
    ground_speed_mps: float = 8.0
    metadata_source: str = "SYNTHETIC"


class FloodStats(DraModel):
    if _HAS_V2:
        model_config = ConfigDict(extra="allow")  # type: ignore[misc]
    else:
        class Config:
            extra = "allow"

    iou: float = Field(ge=0.0, le=1.0)
    precision: float = Field(default=0.0, ge=0.0, le=1.0)
    recall: float = Field(default=0.0, ge=0.0, le=1.0)
    f1: float = Field(default=0.0, ge=0.0, le=1.0)
    sar_area_km2: float = Field(default=0.0, ge=0.0)
    ndwi_area_km2: float = Field(default=0.0, ge=0.0)
    flooded_area_km2: float = Field(default=0.0, ge=0.0)
    flood_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    source: str = "REAL_SENTINEL"


class ZoneRecord(DraModel):
    if _HAS_V2:
        model_config = ConfigDict(extra="allow")  # type: ignore[misc]
    else:
        class Config:
            extra = "allow"

    zone_id: str
    name: str
    centroid_lat: float
    centroid_lon: float
    polygon: list[list[float]] = Field(default_factory=list)
    detections_count: int = 0
    person_count: int = 0
    vehicle_count: int = 0
    building_count: int = 0
    flood_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    exposed_population: int = Field(default=0, ge=0)
    population_source: str = "OSM_BUILDING_PROXY"
    damaged_buildings: int = Field(default=0, ge=0)
    damage_severity: float = Field(default=0.0, ge=0.0, le=1.0)
    accessibility: float = Field(default=1.0, ge=0.0, le=1.0)
    nearest_facility_m: float = Field(default=0.0, ge=0.0)
    node_id: str | None = None
    priority_score: float = Field(default=0.0, ge=0.0, le=1.0)
    priority_breakdown: dict[str, float] = Field(default_factory=dict)


class DepotRecord(DraModel):
    depot_id: str
    name: str
    lat: float
    lon: float
    address: str = ""
    resources: dict[str, int] = Field(default_factory=dict)


class ResourceInventory(DraModel):
    metadata_source: str = "SYNTHETIC"
    region: str = ""
    updated_at: str = ""
    depots: list[DepotRecord] = Field(default_factory=list)
    totals: dict[str, int] = Field(default_factory=dict)


class RouteRecord(DraModel):
    route_id: str
    depot_id: str
    zone_id: str
    edge_ids: list[str] = Field(default_factory=list)
    coordinates: list[list[float]] = Field(default_factory=list)
    length_m: float = Field(ge=0.0)
    eta_min: float = Field(ge=0.0)
    flood_penalized: bool = False
    has_blocked_edge: bool = False


class AllocationRecord(DraModel):
    allocation_id: str = ""
    zone_id: str
    resource_type: str
    quantity: int = Field(gt=0)
    depot_id: str
    depot_name: str = ""
    route_id: str = ""
    eta_min: float = Field(default=0.0, ge=0.0)
    route_status: str = "OPEN"
    evidence: list[str] = Field(default_factory=list)


class Claim(DraModel):
    claim_id: str
    text: str
    type: Literal["count", "entity", "allocation", "route", "area"]
    value: Any
    unit: str = ""
    source_tool: str
    source_ref: str
    tolerance: float = 0.0


class VerificationResult(DraModel):
    status: Literal["VERIFIED", "REFUSED"]
    claims_verified: int = Field(ge=0)
    claims_total: int = Field(ge=0)
    reasons: list[str] = Field(default_factory=list)
    repaired: bool = False


class AgentStateRecord(DraModel):
    agent_id: str
    agent_name: str
    stage: str
    state: Literal["IDLE", "RUNNING", "COMPLETED", "FAILED", "BLOCKED"] = "IDLE"
    current_operation: str = "Awaiting execution"
    steps: list[str] = Field(default_factory=list)
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: float | None = None
    input_summary: str = ""
    output_summary: str = ""
    claims_verified: int = 0
    claims_total: int = 0
    error: str | None = None


class TraceEvent(DraModel):
    timestamp_utc: str
    stage: str
    agent: str
    tool_calls: list[str] = Field(default_factory=list)
    status: Literal["OK", "REPAIRED", "REFUSED", "ERROR"]
    claims_verified: int = 0
    claims_total: int = 0
    duration_ms: float = 0.0
    summary: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class IntegrationStatus(DraModel):
    id: str
    name: str
    status: Literal["CONNECTED", "NOT CONFIGURED", "FAILED"]
    credential_required: bool = False
    message: str = ""
    offline_fallback: str = ""


class IntegrationUpdateRequest(DraModel):
    gemini_api_key: str | None = None
    maptiler_api_key: str | None = None


class VideoStatusResponse(DraModel):
    status: Literal["IDLE", "PROCESSING", "COMPLETED", "FAILED"] = "IDLE"
    source_file: str = ""
    frames_processed: int = 0
    total_frames: int = 0
    processing_fps: float = 0.0
    detections_count: int = 0
    progress_pct: float = 0.0
    error: str | None = None


class ChatRequest(DraModel):
    query: str = Field(min_length=1, max_length=500)
    run_id: str | None = None


class ChatResponse(DraModel):
    query: str
    status: Literal["VERIFIED", "REFUSED"]
    answer: str
    parsed_intent: str = "general_status"
    data_retrieved: list[str] = Field(default_factory=list)
    agents_invoked: list[str] = Field(default_factory=list)
    processing_steps: list[str] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
    claims_verified: int = 0
    claims_total: int = 0
    reasons: list[str] = Field(default_factory=list)
    used_llm: bool = False
    claims: list[Claim] = Field(default_factory=list)


class HealthResponse(DraModel):
    status: str
    run_id: str
    artifacts_hash: str


class EdgeBenchmarkResult(DraModel):
    runtime: str
    model_path: str
    input_size: int
    fps: float
    p50_latency_ms: float
    p95_latency_ms: float
    peak_memory_mb: float
    device: str = "cpu"


class GeorefScenarioMetrics(DraModel):
    scenario: str
    n_samples: int
    mean_error_m: float
    median_error_m: float
    rmse_m: float
    cep50_m: float
    cep90_m: float
    target_m: float = 10.0
    status: Literal["PASS", "FAIL"]


class GeorefMetrics(DraModel):
    seed: int
    n_samples: int
    target_m: float = 10.0
    metadata_source: str = "SYNTHETIC"
    scenarios: dict[str, GeorefScenarioMetrics]
    noise_sweep: list[dict[str, Any]] = Field(default_factory=list)
    failure_crossing_scale: float | None = None
    sensitivity_tornado: list[dict[str, Any]] = Field(default_factory=list)
    groundtruth_math_check: dict[str, Any] = Field(default_factory=dict)
