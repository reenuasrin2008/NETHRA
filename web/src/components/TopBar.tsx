import { useEffect, useState } from 'react';
import type { AgentStateRecord, HealthResponse } from '../types/api';

interface TopBarProps {
  health: HealthResponse | null;
  manifest: { mode?: string; gemini_configured?: boolean } | null;
  agents: AgentStateRecord[];
  error: string | null;
  onOpenSetup: () => void;
}

function utcStamp(d: Date): string {
  return d.toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
}

export function TopBar({ health, manifest, agents, error, onOpenSetup }: TopBarProps) {
  const [clock, setClock] = useState<string>(() => utcStamp(new Date()));

  useEffect(() => {
    const id = window.setInterval(() => setClock(utcStamp(new Date())), 1000);
    return () => window.clearInterval(id);
  }, []);

  const isDemo = manifest?.mode === 'SYNTHETIC_DEMO';
  const completedCount = agents.filter((a) => a.state === 'COMPLETED').length;
  const runningAgent = agents.find((a) => a.state === 'RUNNING');

  return (
    <header className="topbar">
      <div className="topbar-group">
        <span className="sys-id">DRA-OPS // FLOOD RESPONSE</span>
        <span className="badge" data-testid="run-id">RUN: {health?.run_id ?? 'OFFLINE'}</span>
        <span className="mono">{clock}</span>
        <span className={`badge ${runningAgent ? 'badge-synth' : 'badge-real'}`}>
          {runningAgent ? `RUNNING: ${runningAgent.stage}` : `AGENTS: ${completedCount}/${agents.length || 7} OK`}
        </span>
      </div>
      <div className="topbar-group">
        {error ? <span className="badge critical">{error}</span> : null}
        <button type="button" onClick={onOpenSetup}>API SETUP</button>
        {isDemo ? (
          <span className="badge badge-synth" data-testid="badge-demo">SYNTHETIC DEMO BUNDLE</span>
        ) : (
          <span className="badge badge-real" data-testid="badge-real">REAL: VIDEO + SENTINEL</span>
        )}
        <span className="badge badge-synth" data-testid="badge-synthetic">SYNTHETIC: META + INV</span>
      </div>
    </header>
  );
}
