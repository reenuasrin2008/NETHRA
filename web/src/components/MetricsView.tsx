import type { EdgeBenchmarkItem, GeorefMetrics } from '../types/api';

interface Props {
  metrics: GeorefMetrics | null;
  benchmarks: EdgeBenchmarkItem[];
  floodStats: Record<string, number> | null;
}

const PLOTS = [
  { file: 'error_histogram.png', label: 'Error Histogram' },
  { file: 'cep_scatter.png', label: 'CEP50 / CEP90 Scatter' },
  { file: 'sensitivity_tornado.png', label: 'Sensitivity Tornado' },
  { file: 'error_vs_altitude.png', label: 'Error vs Altitude' },
  { file: 'error_vs_off_nadir.png', label: 'Error vs Off-Nadir' },
];

export function MetricsView({ metrics, benchmarks, floodStats }: Props) {
  const scenarios = metrics?.scenarios ? Object.values(metrics.scenarios) : [];
  const op = metrics?.operational;
  return (
    <div className="scroll">
      <div className="kpi-row">
        <div className="kpi-cell">
          <div className="dim">TOTAL DETECTIONS</div>
          <div className="amber">{op?.total_detections ?? '--'}</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">FLOODED AREA</div>
          <div className="water">{(op?.flooded_area_km2 ?? floodStats?.flooded_area_km2 ?? 0).toFixed(2)} km2</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">AFFECTED ZONES</div>
          <div>{op?.affected_zones ?? '--'}</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">RESOURCE UTIL</div>
          <div className="ok">{op?.resource_utilization_pct !== undefined ? `${op.resource_utilization_pct}%` : '--'}</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">SAR/NDWI IoU</div>
          <div className="water">{floodStats?.iou !== undefined ? floodStats.iou.toFixed(3) : '--'}</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">FAIL CROSSING</div>
          <div className="warn">{metrics?.failure_crossing_scale ? `${metrics.failure_crossing_scale}x` : '--'}</div>
        </div>
      </div>

      <table className="ops-tbl">
        <thead>
          <tr>
            <th>SCENARIO</th>
            <th className="num">MEAN(m)</th>
            <th className="num">CEP50(m)</th>
            <th className="num">CEP90(m)</th>
            <th className="num">RMSE(m)</th>
            <th>vs 10m</th>
          </tr>
        </thead>
        <tbody>
          {scenarios.map((s) => (
            <tr key={s.scenario}>
              <td>{s.scenario}</td>
              <td className="num">{s.mean_error_m.toFixed(2)}</td>
              <td className="num">{s.cep50_m.toFixed(2)}</td>
              <td className="num">{s.cep90_m.toFixed(2)}</td>
              <td className="num">{s.rmse_m.toFixed(2)}</td>
              <td className={s.status === 'PASS' ? 'ok' : 'critical'}>{s.status}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {benchmarks.length > 0 ? (
        <table className="ops-tbl">
          <thead>
            <tr>
              <th>RUNTIME</th>
              <th className="num">IMGSZ</th>
              <th className="num">FPS</th>
              <th className="num">P50(ms)</th>
              <th className="num">P95(ms)</th>
              <th className="num">MEM(MB)</th>
            </tr>
          </thead>
          <tbody>
            {benchmarks.map((b) => (
              <tr key={b.runtime}>
                <td>{b.runtime}</td>
                <td className="num">{b.input_size}</td>
                <td className="num">{b.fps.toFixed(1)}</td>
                <td className="num">{b.p50_latency_ms.toFixed(1)}</td>
                <td className="num">{b.p95_latency_ms.toFixed(1)}</td>
                <td className="num">{b.peak_memory_mb.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <div style={{ display: 'flex', gap: 8, padding: 8, overflowX: 'auto' }}>
        {PLOTS.map((p) => (
          <div key={p.file} style={{ border: '1px solid #232B36', padding: 4, background: '#0B0E12', flex: '0 0 auto' }}>
            <div className="mono dim" style={{ fontSize: 10, marginBottom: 4 }}>{p.label}</div>
            <img src={`/plots/${p.file}`} alt={p.label} style={{ height: 110, display: 'block' }} />
          </div>
        ))}
      </div>
    </div>
  );
}
