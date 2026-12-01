import type {
  AgentStateRecord,
  AllocationRecord,
  DetectionRecord,
  GeorefMetrics,
  VideoStatus,
  ZoneRecord,
} from '../types/api';
import { OpsMap } from './OpsMap';
import type { NavPage } from './SidebarNav';
import { VideoPanel } from './VideoPanel';

interface Props {
  zones: ZoneRecord[];
  selectedZoneId: string | null;
  onSelectZone: (id: string) => void;
  river: GeoJSON.FeatureCollection | null;
  flood: GeoJSON.FeatureCollection | null;
  floodStats: Record<string, number> | null;
  roads: GeoJSON.FeatureCollection | null;
  routes: GeoJSON.FeatureCollection | null;
  facilities: GeoJSON.FeatureCollection | null;
  allocations: AllocationRecord[];
  detections: DetectionRecord[];
  selectedDetection: DetectionRecord | null;
  onSelectDetection: (d: DetectionRecord) => void;
  videoStatus: VideoStatus | null;
  onUploadVideo: (f: File) => Promise<void>;
  agents: AgentStateRecord[];
  onRunAgents: () => Promise<void>;
  agentsRunning: boolean;
  metrics: GeorefMetrics | null;
  onNavigate: (p: NavPage) => void;
  stepDelta: number;
}

export function OverviewPage({
  zones,
  selectedZoneId,
  onSelectZone,
  river,
  flood,
  floodStats,
  roads,
  routes,
  facilities,
  allocations,
  detections,
  selectedDetection,
  onSelectDetection,
  videoStatus,
  onUploadVideo,
  agents,
  onRunAgents,
  agentsRunning,
  metrics,
  onNavigate,
  stepDelta,
}: Props) {
  const sortedZones = [...zones].sort((a, b) => b.priority_score - a.priority_score);
  const blockedRoads = (roads?.features ?? []).filter((f) => f.properties?.blocked === true).length;
  const totalPop = zones.reduce((acc, z) => acc + z.exposed_population, 0);
  const cg = metrics?.scenarios?.consumer_gnss;

  return (
    <div className="page-scroll">
      {/* Top KPI Row */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Flooded Area</div>
          <div className="kpi-val water">{(floodStats?.flooded_area_km2 ?? 0).toFixed(2)} km²</div>
          <div className="kpi-sub">SAR/NDWI IoU {(floodStats?.iou ?? 0).toFixed(3)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Exposed Population</div>
          <div className="kpi-val critical">{totalPop}</div>
          <div className="kpi-sub">Across {zones.length} Guwahati sectors</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">UAV Detections</div>
          <div className="kpi-val amber">{detections.length}</div>
          <div className="kpi-sub">Tracked &amp; georeferenced</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Blocked Roads</div>
          <div className="kpi-val critical">{blockedRoads}</div>
          <div className="kpi-sub">{(routes?.features ?? []).length} verified safe routes</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Recommended Units</div>
          <div className="kpi-val ok">{allocations.length}</div>
          <div className="kpi-sub">Inventory-verified plan</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Georef Error (MC)</div>
          <div className={`kpi-val ${cg?.status === 'PASS' ? 'ok' : 'warn'}`}>
            {cg ? `${cg.mean_error_m.toFixed(2)} m` : '--'}
          </div>
          <div className="kpi-sub">Target ≤ 10.0 m ({cg?.status ?? 'N/A'})</div>
        </div>
      </div>

      {/* 7-Agent Live Strip */}
      <div className="panel-box">
        <div className="sec-hdr">
          <span>7-AGENT EXECUTION PIPELINE</span>
          <div className="topbar-group">
            <button type="button" onClick={() => onNavigate('agents')}>FULL MONITOR</button>
            <button type="button" className="btn-primary" onClick={onRunAgents} disabled={agentsRunning}>
              {agentsRunning ? 'RUNNING...' : 'RUN AGENTS NOW'}
            </button>
          </div>
        </div>
        <div className="agent-strip" style={{ padding: 10 }}>
          {agents.map((a) => (
            <div key={a.agent_id} className={`agent-chip ${a.state.toLowerCase()}`}>
              <div className="amber" style={{ fontSize: 10, fontWeight: 700 }}>{a.stage}</div>
              <div className={a.state === 'COMPLETED' ? 'ok' : a.state === 'RUNNING' ? 'amber' : 'critical'} style={{ fontSize: 11, marginTop: 3 }}>
                {a.state} {a.duration_ms !== null ? `(${a.duration_ms.toFixed(0)}ms)` : ''}
              </div>
              <div className="dim" style={{ fontSize: 10, marginTop: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {a.output_summary || a.current_operation}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Interactive Map + Synced UAV Video */}
      <div className="grid-2" style={{ minHeight: 430 }}>
        <div className="panel-box">
          <div className="sec-hdr">
            <span>LIVE GEOSPATIAL SITUATION — GUWAHATI FLOODPLAIN</span>
            <button type="button" onClick={() => onNavigate('map')}>EXPAND MAP</button>
          </div>
          <OpsMap
            zones={zones}
            selectedZoneId={selectedZoneId}
            river={river}
            flood={flood}
            roads={roads}
            routes={routes}
            facilities={facilities}
            allocations={allocations}
            detections={detections}
            selectedDetection={selectedDetection}
            onSelectDetection={onSelectDetection}
          />
        </div>

        <div className="panel-box">
          <VideoPanel
            detections={detections}
            selectedDetection={selectedDetection}
            videoStatus={videoStatus}
            onSelectDetection={onSelectDetection}
            onUploadVideo={onUploadVideo}
            stepDelta={stepDelta}
            compact
          />
        </div>
      </div>

      {/* Priority Queue Summary + Recommended Allocations */}
      <div className="grid-2-eq">
        <div className="panel-box">
          <div className="sec-hdr">
            <span>TOP PRIORITY SECTORS (0.35 POP + 0.25 DMG + 0.20 FLD + 0.20 INACC)</span>
            <button type="button" onClick={() => onNavigate('priority')}>DETAILS</button>
          </div>
          <table className="ops-tbl">
            <thead>
              <tr>
                <th>RANK</th>
                <th>SECTOR</th>
                <th className="num">SCORE</th>
                <th className="num">EXPOSED POP</th>
                <th className="num">FLOOD %</th>
                <th className="num">ACCESS</th>
              </tr>
            </thead>
            <tbody>
              {sortedZones.map((z, idx) => (
                <tr
                  key={z.zone_id}
                  className={z.zone_id === selectedZoneId ? 'selected' : ''}
                  onClick={() => onSelectZone(z.zone_id)}
                >
                  <td className="amber">#{idx + 1}</td>
                  <td>{z.name}</td>
                  <td className="num">{z.priority_score.toFixed(3)}</td>
                  <td className="num">{z.exposed_population}</td>
                  <td className="num water">{Math.round(z.flood_fraction * 100)}%</td>
                  <td className="num">{Math.round(z.accessibility * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="panel-box">
          <div className="sec-hdr">
            <span>RECOMMENDED DEPLOYMENT PLAN (DECISION SUPPORT)</span>
            <button type="button" onClick={() => onNavigate('query')}>OPEN TERMINAL</button>
          </div>
          <div className="scroll" style={{ maxHeight: 210 }}>
            <table className="ops-tbl">
              <thead>
                <tr>
                  <th>SECTOR</th>
                  <th>RESOURCE</th>
                  <th>DEPOT</th>
                  <th className="num">ETA</th>
                  <th>ROUTE</th>
                </tr>
              </thead>
              <tbody>
                {allocations.map((a) => (
                  <tr key={a.allocation_id}>
                    <td>{a.zone_id}</td>
                    <td className="amber">{a.resource_type}</td>
                    <td className="dim">{a.depot_id}</td>
                    <td className="num">{a.eta_min.toFixed(1)}m</td>
                    <td className={a.route_status === 'OPEN' ? 'ok' : 'warn'}>{a.route_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
