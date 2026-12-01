import type { TraceEvent } from '../types/api';

export function TraceView({ trace }: { trace: TraceEvent[] }) {
  return (
    <div className="scroll">
      <table className="ops-tbl">
        <thead>
          <tr>
            <th>STAGE</th>
            <th>AGENT</th>
            <th>STATUS</th>
            <th className="num">CLAIMS</th>
            <th>SUMMARY</th>
          </tr>
        </thead>
        <tbody>
          {trace.map((ev, idx) => (
            <tr key={idx}>
              <td className="amber">{ev.stage}</td>
              <td>{ev.agent}</td>
              <td className={ev.status === 'OK' || ev.status === 'REPAIRED' ? 'ok' : 'critical'}>{ev.status}</td>
              <td className="num">{ev.claims_verified}/{ev.claims_total}</td>
              <td>{ev.summary}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
