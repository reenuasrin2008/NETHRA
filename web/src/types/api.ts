export interface HealthResponse {
  status: string;
  run_id: string;
  artifacts_hash: string;
}

export interface BBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface DetectionRecord {
  id: string;
  track_id: number;
  class_name: string;
  confidence: number;
  bbox: BBox;
  frame: number;
  timestamp: number;
  lat: number | null;
  lon: number | null;
  alt_est: number | null;
  uncertainty_m: number | null;
  metadata_source: string;
  model: string;
  source_file: string;
  zone_id?: string | null;
  verification_status?: string;
}

export interface ZoneRecord {
  zone_id: string;
  name: string;
  rank?: number;
  centroid_lat: number;
  centroid_lon: number;
  polygon: number[][];
  detections_count: number;
  person_count: number;
  vehicle_count: number;
  building_count: number;
  flood_fraction: number;
  exposed_population: number;
  population_source: string;
  damaged_buildings: number;
  damage_severity: number;
  accessibility: number;
  nearest_facility_m: number;
  priority_score: number;
  priority_breakdown: Record<string, number>;
}

export interface AllocationRecord {
  allocation_id: string;
  zone_id: string;
  resource_type: string;
  quantity: number;
  depot_id: string;
  depot_name: string;
  route_id: string;
  eta_min: number;
  route_status: string;
  evidence: string[];
}

export interface PlanResponse {
  status: string;
  allocations: AllocationRecord[];
  routes: unknown[];
}

export interface AgentStateRecord {
  agent_id: string;
  agent_name: string;
  stage: string;
  state: 'IDLE' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'BLOCKED';
  current_operation: string;
  steps: string[];
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  input_summary: string;
  output_summary: string;
  claims_verified: number;
  claims_total: number;
  error: string | null;
}

export interface IntegrationStatus {
  id: string;
  name: string;
  status: 'CONNECTED' | 'NOT CONFIGURED' | 'FAILED';
  credential_required: boolean;
  message: string;
  offline_fallback: string;
}

export interface VideoStatus {
  status: 'IDLE' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
  source_file: string;
  frames_processed: number;
  total_frames: number;
  processing_fps: number;
  detections_count: number;
  progress_pct: number;
  error: string | null;
}

export interface SatelliteSummary {
  status: string;
  source: string;
  before_window: string;
  after_window: string;
  stats: Record<string, number>;
  images: {
    before_sar: string;
    after_sar: string;
    flood_mask: string;
  };
}

export interface ChatResponse {
  query: string;
  status: 'VERIFIED' | 'REFUSED';
  answer: string;
  parsed_intent: string;
  data_retrieved: string[];
  agents_invoked: string[];
  processing_steps: string[];
  findings: string[];
  claims_verified: number;
  claims_total: number;
  reasons: string[];
  used_llm: boolean;
}

export interface TraceEvent {
  timestamp_utc: string;
  stage: string;
  agent: string;
  tool_calls: string[];
  status: string;
  claims_verified: number;
  claims_total: number;
  duration_ms?: number;
  summary: string;
}

export interface ScenarioMetric {
  scenario: string;
  n_samples: number;
  mean_error_m: number;
  median_error_m: number;
  rmse_m: number;
  cep50_m: number;
  cep90_m: number;
  target_m: number;
  status: 'PASS' | 'FAIL';
}

export interface GeorefMetrics {
  seed: number;
  n_samples: number;
  target_m: number;
  metadata_source: string;
  scenarios: Record<string, ScenarioMetric>;
  failure_crossing_scale: number | null;
  operational?: {
    frames_processed: number;
    total_detections: number;
    flooded_area_km2: number;
    affected_zones: number;
    processing_fps: number;
    resource_utilization_pct: number;
  };
}

export interface EdgeBenchmarkItem {
  runtime: string;
  model_path: string;
  input_size: number;
  fps: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  peak_memory_mb: number;
  device: string;
}

export type DockTab = 'QUERY' | 'AGENTS' | 'SATELLITE' | 'TRACE' | 'METRICS' | 'EXPORT';
