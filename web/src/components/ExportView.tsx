const EXPORTS = [
  { title: 'DETECTIONS CSV', desc: 'BBox, frame, timestamp, lat/lon, provenance.', href: '/api/export/csv', file: 'detections.csv' },
  { title: 'DETECTIONS GEOJSON', desc: 'GIS point features with CEP90 uncertainty.', href: '/api/export/geojson', file: 'detections.geojson' },
  { title: 'FLOOD REPORT JSON', desc: 'SAR/NDWI agreement + zone flood fractions.', href: '/api/export/flood-report', file: 'flood_assessment_report.json' },
  { title: 'ALLOCATION REPORT', desc: 'Inventory, routes, ETAs & evidence.', href: '/api/export/allocation-report', file: 'resource_allocation_report.json' },
  { title: 'AGENT TRACE JSONL', desc: 'Timestamped 7-agent execution & Verifier log.', href: '/api/export/trace', file: 'agent_trace.jsonl' },
  { title: 'METRICS JSON', desc: 'Monte Carlo N=10k + operational metrics.', href: '/api/export/metrics', file: 'dra_metrics.json' },
];

export function ExportView() {
  return (
    <div className="scroll" style={{ padding: 10, display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 8, fontFamily: 'var(--mono)' }}>
      {EXPORTS.map((ex) => (
        <div key={ex.file} style={{ border: '1px solid #232B36', background: '#0B0E12', padding: 8, display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div className="amber">{ex.title}</div>
          <div className="dim" style={{ fontSize: 11 }}>{ex.desc}</div>
          <a href={ex.href} download={ex.file} style={{ marginTop: 'auto' }}>
            <button type="button">DOWNLOAD</button>
          </a>
        </div>
      ))}
    </div>
  );
}
