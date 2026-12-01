import type { SatelliteSummary } from '../types/api';

export function SatelliteView({ satellite }: { satellite: SatelliteSummary | null }) {
  if (!satellite) {
    return <div className="mono dim" style={{ padding: 12 }}>No satellite analysis data loaded.</div>;
  }
  const s = satellite.stats ?? {};
  return (
    <div className="scroll" style={{ padding: 8, fontFamily: 'var(--mono)' }}>
      <div className="kpi-row" style={{ marginBottom: 8 }}>
        <div className="kpi-cell">
          <div className="dim">SOURCE</div>
          <div className={satellite.source === 'REAL_SENTINEL' ? 'ok' : 'warn'}>{satellite.source}</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">FLOODED AREA</div>
          <div className="water">{(s.flooded_area_km2 ?? 0).toFixed(3)} km2</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">SAR / NDWI IoU</div>
          <div className="amber">{(s.iou ?? 0).toFixed(3)}</div>
        </div>
        <div className="kpi-cell">
          <div className="dim">WINDOWS</div>
          <div>{satellite.before_window} -&gt; {satellite.after_window}</div>
        </div>
      </div>

      <div style={{ display: 'flex', gap: 10, overflowX: 'auto' }}>
        {[
          { label: 'BEFORE-FLOOD (S1 VV)', src: satellite.images.before_sar },
          { label: 'AFTER-FLOOD (S1 VV)', src: satellite.images.after_sar },
          { label: 'EXTRACTED FLOOD MASK (SAR + NDWI)', src: satellite.images.flood_mask },
        ].map((img) => (
          <div key={img.label} style={{ border: '1px solid #232B36', background: '#0B0E12', padding: 6 }}>
            <div className="dim" style={{ fontSize: 10, marginBottom: 4 }}>{img.label}</div>
            <img src={img.src} alt={img.label} style={{ height: 110, display: 'block' }} />
          </div>
        ))}
      </div>
    </div>
  );
}
