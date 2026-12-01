import type {
  AgentStateRecord,
  ChatResponse,
  DetectionRecord,
  EdgeBenchmarkItem,
  GeorefMetrics,
  HealthResponse,
  IntegrationStatus,
  PlanResponse,
  SatelliteSummary,
  TraceEvent,
  VideoStatus,
  ZoneRecord,
} from '../types/api';

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`/api${path}`, { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new Error(`HTTP ${res.status} on ${path}`);
  return (await res.json()) as T;
}

export const api = {
  health: () => getJson<HealthResponse>('/health'),
  manifest: () => getJson<{ mode?: string; gemini_configured?: boolean; maptiler_configured?: boolean }>('/manifest'),
  integrations: () => getJson<{ offline_mode_ready: boolean; integrations: IntegrationStatus[] }>('/integrations'),
  updateIntegrations: async (payload: { gemini_api_key?: string; maptiler_api_key?: string }) => {
    const res = await fetch('/api/integrations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} on /integrations`);
    return (await res.json()) as { offline_mode_ready: boolean; integrations: IntegrationStatus[] };
  },
  zones: () => getJson<ZoneRecord[]>('/zones'),
  plan: () => getJson<PlanResponse>('/plan'),
  resources: () => getJson<{ metadata_source: string; totals: Record<string, number>; depots: unknown[] }>('/resources'),
  detections: () => getJson<DetectionRecord[]>('/detections'),
  flood: () => getJson<{ stats: Record<string, number>; geojson: GeoJSON.FeatureCollection }>('/flood'),
  river: () => getJson<GeoJSON.FeatureCollection>('/river'),
  roads: () => getJson<GeoJSON.FeatureCollection>('/roads'),
  facilities: () => getJson<GeoJSON.FeatureCollection>('/facilities'),
  routes: () => getJson<GeoJSON.FeatureCollection>('/routes'),
  satellite: () => getJson<SatelliteSummary>('/satellite'),
  agentsStatus: () => getJson<AgentStateRecord[]>('/agents/status'),
  runAgents: async () => {
    const res = await fetch('/api/agents/run', { method: 'POST' });
    if (!res.ok) throw new Error(`HTTP ${res.status} on /agents/run`);
    return (await res.json()) as { status: string; agent_states: AgentStateRecord[] };
  },
  videoStatus: () => getJson<VideoStatus>('/video/status'),
  uploadVideo: async (file: File): Promise<VideoStatus> => {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch('/api/video/upload', { method: 'POST', body: form });
    if (!res.ok) throw new Error(`HTTP ${res.status} on /video/upload`);
    return (await res.json()) as VideoStatus;
  },
  trace: () => getJson<TraceEvent[]>('/trace'),
  metrics: () => getJson<GeorefMetrics>('/metrics'),
  benchmark: () => getJson<{ benchmarks: EdgeBenchmarkItem[] }>('/benchmark'),
  chat: async (query: string, runId?: string): Promise<ChatResponse> => {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ query, run_id: runId }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status} on /chat`);
    return (await res.json()) as ChatResponse;
  },
};
