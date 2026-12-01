import type { AllocationRecord, ZoneRecord } from '../types/api';

interface Props {
  zones: ZoneRecord[];
  selectedZoneId: string | null;
  onSelectZone: (id: string) => void;
  allocations: AllocationRecord[];
  resources: { metadata_source: string; totals: Record<string, number> } | null;
}

export function PriorityResourcesPage({ zones, selectedZoneId, onSelectZone, allocations, resources }: Props) {
  const sorted = [...zones].sort((a, b) => b.priority_score - a.priority_score);
  const active = sorted.find((z) => z.zone_id === selectedZoneId) ?? sorted[0] ?? null;
  const bd = active?.priority_breakdown ?? {};
  const totals = resources?.totals ?? {};

  return (
    <div className="page-scroll">
      <div className="kpi-grid">
        {Object.entries(totals).map(([key, qty]) => {
          const used = allocations.filter((a) => a.resource_type === key).reduce((s, a) => s + a.quantity, 0);
          return (
            <div key={key} className="kpi-card">
              <div className="kpi-label">{key.replace('_', ' ')}</div>
              <div className={`kpi-val ${qty === 0 ? 'critical' : 'ok'}`}>{qty} AVAIL</div>
              <div className="kpi-sub">{used} assigned | {resources?.metadata_source ?? 'SYNTHETIC'}</div>
            </div>
          );
        })}
      </div>

      <div className="grid-2-eq">
        <div className="panel-box">
          <div className="sec-hdr">
            <span>DYNAMIC ZONE PRIORITY QUEUE</span>
            <span className="amber">{sorted.length} SECTORS RANKED</span>
          </div>
          <table className="ops-tbl">
            <thead>
              <tr>
                <th>RANK</th>
                <th>ZONE</th>
                <th className="num">SCORE</th>
                <th className="num">POP</th>
                <th className="num">DMG BLDG</th>
                <th className="num">FLOOD%</th>
                <th className="num">ACCESS%</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((z, idx) => (
                <tr
                  key={z.zone_id}
                  className={z.zone_id === active?.zone_id ? 'selected' : ''}
                  onClick={() => onSelectZone(z.zone_id)}
                >
                  <td className="amber">#{idx + 1}</td>
                  <td>{z.name}</td>
                  <td className="num">{z.priority_score.toFixed(3)}</td>
                  <td className="num">{z.exposed_population}</td>
                  <td className="num">{z.damaged_buildings}</td>
                  <td className="num water">{Math.round(z.flood_fraction * 100)}%</td>
                  <td className="num">{Math.round(z.accessibility * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="panel-box">
          <div className="sec-hdr">
            <span>SELECTED SECTOR BREAKDOWN &amp; EVIDENCE</span>
            <span className="amber">{active?.name ?? '--'}</span>
          </div>
          {active ? (
            <div className="factor-box">
              <div className="dim">
                Formula: 0.35 × Pop Exposure + 0.25 × Damage Severity + 0.20 × Flood Fraction + 0.20 × (1 − Accessibility)
              </div>
              {[
                { lbl: '0.35 POP NORM', val: bd.exposed_population_norm ?? 0, cls: 'critical' },
                { lbl: '0.25 DAMAGE', val: bd.damage_severity ?? 0, cls: 'warn' },
                { lbl: '0.20 FLOOD FRAC', val: bd.flood_fraction ?? 0, cls: 'water' },
                { lbl: '0.20 INACCESS', val: bd.inaccessibility ?? 0, cls: '' },
              ].map((f) => (
                <div className="factor-row" key={f.lbl}>
                  <span>{f.lbl}</span>
                  <div className="bar-track">
                    <div className={`bar-fill ${f.cls}`} style={{ width: `${Math.min(100, Math.round(f.val * 100))}%` }} />
                  </div>
                  <span className="num">{f.val.toFixed(3)}</span>
                </div>
              ))}
              <div style={{ borderTop: '1px solid #232B36', paddingTop: 8, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                <div>Population Source: <span className="warn">{active.population_source}</span></div>
                <div>Nearest Facility: <span className="ok">{active.nearest_facility_m.toFixed(0)} m</span></div>
                <div>UAV Detections: <span className="amber">{active.detections_count}</span></div>
                <div>Centroid: <span>{active.centroid_lat.toFixed(4)}, {active.centroid_lon.toFixed(4)}</span></div>
              </div>
            </div>
          ) : null}
        </div>
      </div>

      <div className="panel-box">
        <div className="sec-hdr">
          <span>TRACEABLE RESOURCE ALLOCATION PLAN (DECISION SUPPORT ONLY — NO PHYSICAL DISPATCH)</span>
          <span className="ok">{allocations.length} VERIFIED ASSIGNMENTS</span>
        </div>
        <table className="ops-tbl">
          <thead>
            <tr>
              <th>ALLOC ID</th>
              <th>SECTOR</th>
              <th>RESOURCE</th>
              <th className="num">QTY</th>
              <th>DEPOT</th>
              <th className="num">ETA</th>
              <th>ROUTE STATUS</th>
              <th>EVIDENCE</th>
            </tr>
          </thead>
          <tbody>
            {allocations.map((a) => (
              <tr key={a.allocation_id}>
                <td>{a.allocation_id}</td>
                <td>{a.zone_id}</td>
                <td className="amber">{a.resource_type}</td>
                <td className="num">{a.quantity}</td>
                <td>{a.depot_name || a.depot_id}</td>
                <td className="num">{a.eta_min.toFixed(1)} min</td>
                <td className={a.route_status === 'OPEN' ? 'ok' : 'warn'}>{a.route_status}</td>
                <td className="dim">{a.evidence.join(' | ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
