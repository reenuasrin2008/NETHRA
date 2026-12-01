import type { AgentStateRecord } from '../types/api';

interface Props {
  agents: AgentStateRecord[];
  running: boolean;
  onRunAgents: () => Promise<void>;
}

export function AgentMonitorView({ agents, running, onRunAgents }: Props) {
  function stateClass(s: AgentStateRecord['state']): string {
    if (s === 'COMPLETED') return 'ok';
    if (s === 'RUNNING') return 'amber';
    if (s === 'FAILED' || s === 'BLOCKED') return 'critical';
    return 'dim';
  }

  return (
    <div className="scroll">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '4px 8px', borderBottom: '1px solid #232B36', background: '#0B0E12' }}>
        <span className="mono dim">LIVE 7-AGENT EXECUTION PIPELINE (REAL BACKEND EVENTS)</span>
        <button type="button" onClick={onRunAgents} disabled={running}>
          {running ? 'EXECUTING...' : 'RUN 7-AGENT PIPELINE'}
        </button>
      </div>
      <table className="ops-tbl" data-testid="agent-monitor-table">
        <thead>
          <tr>
            <th>STAGE</th>
            <th>STATE</th>
            <th className="num">DUR(ms)</th>
            <th className="num">CLAIMS</th>
            <th>OPERATION / OUTPUT</th>
            <th>INPUT</th>
          </tr>
        </thead>
        <tbody>
          {agents.map((a) => (
            <tr key={a.agent_id}>
              <td className="amber">{a.stage}</td>
              <td className={stateClass(a.state)} style={{ fontWeight: 700 }}>{a.state}</td>
              <td className="num">{a.duration_ms !== null ? a.duration_ms.toFixed(1) : '--'}</td>
              <td className="num">{a.claims_verified}/{a.claims_total}</td>
              <td style={{ whiteSpace: 'normal' }}>
                {a.error ? <span className="critical">{a.error}</span> : (a.output_summary || a.current_operation)}
              </td>
              <td className="dim">{a.input_summary || '--'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
