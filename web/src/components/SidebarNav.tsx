export type NavPage =
  | 'overview'
  | 'map'
  | 'video'
  | 'agents'
  | 'satellite'
  | 'priority'
  | 'query'
  | 'metrics'
  | 'setup';

interface Props {
  activePage: NavPage;
  onSelectPage: (page: NavPage) => void;
  counts: {
    sectors: number;
    detections: number;
    agentsOk: number;
    agentsTotal: number;
    allocations: number;
    apisConnected: number;
  };
}

export function SidebarNav({ activePage, onSelectPage, counts }: Props) {
  const navGroups: Array<{ title: string; items: Array<{ id: NavPage; label: string; pill?: string }> }> = [
    {
      title: 'OPERATIONS',
      items: [
        { id: 'overview', label: 'Command Overview' },
        { id: 'map', label: 'Live GIS Map', pill: `${counts.sectors}Z` },
        { id: 'video', label: 'UAV Video & Vision', pill: `${counts.detections}` },
        { id: 'priority', label: 'Priority & Resources', pill: `${counts.allocations}` },
      ],
    },
    {
      title: 'INTELLIGENCE',
      items: [
        { id: 'agents', label: '7-Agent Monitor', pill: `${counts.agentsOk}/${counts.agentsTotal}` },
        { id: 'satellite', label: 'Satellite & Flood' },
        { id: 'query', label: 'Verified Terminal' },
      ],
    },
    {
      title: 'SYSTEM',
      items: [
        { id: 'metrics', label: 'Metrics & Exports' },
        { id: 'setup', label: 'API Setup & Keys', pill: `${counts.apisConnected} ON` },
      ],
    },
  ];

  return (
    <nav className="sidebar" aria-label="Primary Operations Navigation">
      <div>
        {navGroups.map((g) => (
          <div key={g.title} style={{ marginBottom: 8 }} role="group" aria-label={g.title}>
            <div className="nav-section-title">{g.title}</div>
            {g.items.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`nav-btn ${activePage === item.id ? 'active' : ''}`}
                aria-current={activePage === item.id ? 'page' : undefined}
                onClick={() => onSelectPage(item.id)}
              >
                <span>{item.label}</span>
                {item.pill ? <span className="nav-pill" aria-hidden="true">{item.pill}</span> : null}
              </button>
            ))}
          </div>
        ))}
      </div>

      <div className="sidebar-footer">
        <div>AOI: GUWAHATI, ASSAM</div>
        <div className="dim">26.1445 N, 91.7362 E</div>
      </div>
    </nav>
  );
}
