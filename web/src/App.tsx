import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api/client';
import { AgentMonitorView } from './components/AgentMonitorView';
import { ExportView } from './components/ExportView';
import { MetricsView } from './components/MetricsView';
import { OpsMap } from './components/OpsMap';
import { OverviewPage } from './components/OverviewPage';
import { PriorityResourcesPage } from './components/PriorityResourcesPage';
import { QueryTerminal } from './components/QueryTerminal';
import { SatelliteView } from './components/SatelliteView';
import { SetupPage } from './components/SetupPage';
import { SidebarNav, type NavPage } from './components/SidebarNav';
import { TopBar } from './components/TopBar';
import { TraceView } from './components/TraceView';
import { VideoPanel } from './components/VideoPanel';
import type {
  AgentStateRecord,
  AllocationRecord,
  ChatResponse,
  DetectionRecord,
  EdgeBenchmarkItem,
  GeorefMetrics,
  HealthResponse,
  IntegrationStatus,
  SatelliteSummary,
  TraceEvent,
  VideoStatus,
  ZoneRecord,
} from './types/api';

export function App() {
  const [activePage, setActivePage] = useState<NavPage>('overview');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [manifest, setManifest] = useState<{ mode?: string; gemini_configured?: boolean } | null>(null);
  const [integrations, setIntegrations] = useState<IntegrationStatus[]>([]);
  const [zones, setZones] = useState<ZoneRecord[]>([]);
  const [allocations, setAllocations] = useState<AllocationRecord[]>([]);
  const [resources, setResources] = useState<{ metadata_source: string; totals: Record<string, number> } | null>(null);
  const [detections, setDetections] = useState<DetectionRecord[]>([]);
  const [river, setRiver] = useState<GeoJSON.FeatureCollection | null>(null);
  const [flood, setFlood] = useState<GeoJSON.FeatureCollection | null>(null);
  const [floodStats, setFloodStats] = useState<Record<string, number> | null>(null);
  const [roads, setRoads] = useState<GeoJSON.FeatureCollection | null>(null);
  const [routes, setRoutes] = useState<GeoJSON.FeatureCollection | null>(null);
  const [facilities, setFacilities] = useState<GeoJSON.FeatureCollection | null>(null);
  const [satellite, setSatellite] = useState<SatelliteSummary | null>(null);
  const [agents, setAgents] = useState<AgentStateRecord[]>([]);
  const [agentsRunning, setAgentsRunning] = useState(false);
  const [videoStatus, setVideoStatus] = useState<VideoStatus | null>(null);
  const [trace, setTrace] = useState<TraceEvent[]>([]);
  const [metrics, setMetrics] = useState<GeorefMetrics | null>(null);
  const [benchmarks, setBenchmarks] = useState<EdgeBenchmarkItem[]>([]);
  const [selectedZoneId, setSelectedZoneId] = useState<string | null>(null);
  const [selectedDetection, setSelectedDetection] = useState<DetectionRecord | null>(null);
  const [chatHistory, setChatHistory] = useState<ChatResponse[]>([]);
  const [stepDelta, setStepDelta] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const queryInputRef = useRef<HTMLInputElement>(null);

  const loadAll = useCallback(async () => {
    try {
      const [h, man, integ, z, p, res, d, rv, fl, rd, rt, fac, sat, ag, vs, tr, met, bm] = await Promise.all([
        api.health(),
        api.manifest(),
        api.integrations(),
        api.zones(),
        api.plan(),
        api.resources(),
        api.detections(),
        api.river(),
        api.flood(),
        api.roads(),
        api.routes(),
        api.facilities(),
        api.satellite(),
        api.agentsStatus(),
        api.videoStatus(),
        api.trace(),
        api.metrics(),
        api.benchmark(),
      ]);
      setHealth(h);
      setManifest(man);
      setIntegrations(integ.integrations ?? []);
      setZones(z);
      if (z.length > 0 && !selectedZoneId) setSelectedZoneId(z[0].zone_id);
      setAllocations(p.allocations ?? []);
      setResources(res);
      setDetections(d);
      setRiver(rv);
      setFlood(fl.geojson ?? null);
      setFloodStats(fl.stats ?? null);
      setRoads(rd);
      setRoutes(rt);
      setFacilities(fac);
      setSatellite(sat);
      setAgents(ag);
      setVideoStatus(vs);
      setTrace(tr);
      setMetrics(met && Object.keys(met).length > 0 ? met : null);
      setBenchmarks(bm.benchmarks ?? []);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [selectedZoneId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    let es: EventSource | null = null;
    try {
      es = new EventSource('/api/events');
      es.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === 'snapshot') {
          if (msg.agents?.length) setAgents(msg.agents);
          if (msg.video) setVideoStatus(msg.video);
        } else if (msg.type === 'agents') {
          setAgents(msg.payload);
        } else if (msg.type === 'video') {
          setVideoStatus(msg.payload);
          if (msg.payload?.status === 'COMPLETED') void loadAll();
        }
      };
    } catch {
      // Ignore SSE errors on serverless hosts
    }
    return () => es?.close();
  }, [loadAll]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const inInput = target?.tagName === 'INPUT' || target?.tagName === 'TEXTAREA';
      if (e.key === '/' && !inInput) {
        e.preventDefault();
        setActivePage('query');
        window.setTimeout(() => queryInputRef.current?.focus(), 50);
      } else if (!inInput && e.key === '[') {
        setStepDelta((s) => (s <= 0 ? s - 1 : -1));
      } else if (!inInput && e.key === ']') {
        setStepDelta((s) => (s >= 0 ? s + 1 : 1));
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  async function handleQuery(query: string) {
    const resp = await api.chat(query, health?.run_id);
    setChatHistory((prev) => [...prev, resp]);
  }

  async function handleRunAgents() {
    setAgentsRunning(true);
    try {
      const res = await api.runAgents();
      setAgents(res.agent_states);
      await loadAll();
    } finally {
      setAgentsRunning(false);
    }
  }

  async function handleUploadVideo(file: File) {
    const status = await api.uploadVideo(file);
    setVideoStatus(status);
  }

  async function handleSaveIntegrations(payload: { gemini_api_key?: string; maptiler_api_key?: string }) {
    const res = await api.updateIntegrations(payload);
    setIntegrations(res.integrations);
    const man = await api.manifest();
    setManifest(man);
  }

  const agentsOk = agents.filter((a) => a.state === 'COMPLETED').length;
  const apisConnected = integrations.filter((i) => i.status === 'CONNECTED').length;

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">Skip to main content</a>
      <TopBar
        health={health}
        manifest={manifest}
        agents={agents}
        error={error}
        onOpenSetup={() => setActivePage('setup')}
      />
      <div className="app-body">
        <SidebarNav
          activePage={activePage}
          onSelectPage={setActivePage}
          counts={{
            sectors: zones.length,
            detections: detections.length,
            agentsOk,
            agentsTotal: agents.length || 7,
            allocations: allocations.length,
            apisConnected,
          }}
        />
        <main id="main-content" className="workspace" tabIndex={-1}>
          {activePage === 'overview' ? (
            <OverviewPage
              zones={zones}
              selectedZoneId={selectedZoneId}
              onSelectZone={setSelectedZoneId}
              river={river}
              flood={flood}
              floodStats={floodStats}
              roads={roads}
              routes={routes}
              facilities={facilities}
              allocations={allocations}
              detections={detections}
              selectedDetection={selectedDetection}
              onSelectDetection={setSelectedDetection}
              videoStatus={videoStatus}
              onUploadVideo={handleUploadVideo}
              agents={agents}
              onRunAgents={handleRunAgents}
              agentsRunning={agentsRunning}
              metrics={metrics}
              onNavigate={setActivePage}
              stepDelta={stepDelta}
            />
          ) : null}

          {activePage === 'map' ? (
            <div className="page-full">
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
                onSelectDetection={setSelectedDetection}
              />
            </div>
          ) : null}

          {activePage === 'video' ? (
            <div className="page-full">
              <VideoPanel
                detections={detections}
                selectedDetection={selectedDetection}
                videoStatus={videoStatus}
                onSelectDetection={setSelectedDetection}
                onUploadVideo={handleUploadVideo}
                stepDelta={stepDelta}
              />
            </div>
          ) : null}

          {activePage === 'priority' ? (
            <PriorityResourcesPage
              zones={zones}
              selectedZoneId={selectedZoneId}
              onSelectZone={setSelectedZoneId}
              allocations={allocations}
              resources={resources}
            />
          ) : null}

          {activePage === 'agents' ? (
            <div className="page-scroll">
              <div className="panel-box">
                <AgentMonitorView agents={agents} running={agentsRunning} onRunAgents={handleRunAgents} />
              </div>
              <div className="panel-box">
                <div className="sec-hdr"><span>EXECUTION TRACE LOG (trace.jsonl)</span></div>
                <TraceView trace={trace} />
              </div>
            </div>
          ) : null}

          {activePage === 'satellite' ? (
            <div className="page-scroll">
              <div className="panel-box">
                <div className="sec-hdr"><span>SENTINEL-1 SAR &amp; SENTINEL-2 NDWI FLOOD ANALYSIS</span></div>
                <SatelliteView satellite={satellite} />
              </div>
            </div>
          ) : null}

          {activePage === 'query' ? (
            <div className="page-full">
              <div className="sec-hdr"><span>VERIFIED OPERATIONAL QUERY TERMINAL</span></div>
              <QueryTerminal inputRef={queryInputRef} history={chatHistory} onSubmit={handleQuery} />
            </div>
          ) : null}

          {activePage === 'metrics' ? (
            <div className="page-scroll">
              <div className="panel-box">
                <div className="sec-hdr"><span>OPERATIONAL &amp; GEOREFERENCING METRICS (MONTE CARLO N=10,000)</span></div>
                <MetricsView metrics={metrics} benchmarks={benchmarks} floodStats={floodStats} />
              </div>
              <div className="panel-box">
                <div className="sec-hdr"><span>REPORT &amp; DATA EXPORTS</span></div>
                <ExportView />
              </div>
            </div>
          ) : null}

          {activePage === 'setup' ? (
            <SetupPage integrations={integrations} onSave={handleSaveIntegrations} />
          ) : null}
        </main>
      </div>
    </div>
  );
}
