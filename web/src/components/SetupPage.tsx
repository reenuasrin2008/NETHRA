import { useState, type FormEvent } from 'react';
import type { IntegrationStatus } from '../types/api';

interface Props {
  integrations: IntegrationStatus[];
  onSave: (payload: { gemini_api_key?: string; maptiler_api_key?: string }) => Promise<void>;
}

export function SetupPage({ integrations, onSave }: Props) {
  const [geminiKey, setGeminiKey] = useState('');
  const [maptilerKey, setMaptilerKey] = useState('');
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const payload: { gemini_api_key?: string; maptiler_api_key?: string } = {};
      if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim();
      if (maptilerKey.trim()) payload.maptiler_api_key = maptilerKey.trim();
      await onSave(payload);
      setGeminiKey('');
      setMaptilerKey('');
      setMsg('Credentials validated and stored securely in backend .env. Secrets are never exposed to the browser.');
    } catch (err) {
      setMsg(`Validation failed: ${(err as Error).message}`);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-scroll">
      <div className="panel-box">
        <div className="sec-hdr">
          <span>EXTERNAL INTEGRATIONS &amp; CONNECTION STATUS</span>
          <span className="ok">DETERMINISTIC OFFLINE MODE READY</span>
        </div>
        <table className="ops-tbl">
          <thead>
            <tr>
              <th>SERVICE</th>
              <th>STATUS</th>
              <th>KEY REQUIRED</th>
              <th>DETAILS &amp; OFFLINE FALLBACK</th>
            </tr>
          </thead>
          <tbody>
            {integrations.map((it) => (
              <tr key={it.id}>
                <td className="amber">{it.name}</td>
                <td className={it.status === 'CONNECTED' ? 'ok' : it.status === 'FAILED' ? 'critical' : 'warn'} style={{ fontWeight: 700 }}>
                  {it.status}
                </td>
                <td>{it.credential_required ? 'OPTIONAL' : 'PUBLIC (NO KEY)'}</td>
                <td style={{ whiteSpace: 'normal' }}>{it.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="panel-box" style={{ maxWidth: 720 }}>
        <div className="sec-hdr">
          <span>SECURE CREDENTIAL UPDATE (SERVER-SIDE ONLY)</span>
        </div>
        <form onSubmit={handleSubmit} style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 12, fontFamily: 'var(--mono)' }}>
          <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <span>GEMINI_API_KEY (Optional — Verifier-gated natural language synthesis)</span>
            <input
              type="password"
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
              placeholder="Paste Gemini API key (stored in backend .env, never returned to UI)"
              style={{ padding: '6px 8px' }}
            />
          </label>
          <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <span>MAPTILER_API_KEY (Optional — proxied via /api/tiles so key never leaks to frontend JS)</span>
            <input
              type="password"
              value={maptilerKey}
              onChange={(e) => setMaptilerKey(e.target.value)}
              placeholder="Paste MapTiler key or leave blank for free OSM + offline vector layers"
              style={{ padding: '6px 8px' }}
            />
          </label>
          {msg ? <div className="ok" role="status" aria-live="polite">{msg}</div> : null}
          <div>
            <button type="submit" className="btn-primary" disabled={saving}>
              {saving ? 'VALIDATING...' : 'SAVE & VALIDATE CREDENTIALS'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
