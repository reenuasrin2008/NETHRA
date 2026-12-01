import { useState, type FormEvent, type RefObject } from 'react';
import type { ChatResponse } from '../types/api';

interface Props {
  inputRef: RefObject<HTMLInputElement>;
  history: ChatResponse[];
  onSubmit: (query: string) => Promise<void>;
}

const PRESETS = [
  'Dispatch a helicopter to Sector 4, 500 people are trapped',
  'Analyse the current flood situation',
  'Show the highest-priority sector',
  'Show affected roads',
  'Identify available rescue resources',
];

export function QueryTerminal({ inputRef, history, onSubmit }: Props) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);

  async function runQuery(q: string) {
    const trimmed = q.trim();
    if (!trimmed || busy) return;
    setBusy(true);
    setText('');
    try {
      await onSubmit(trimmed);
    } finally {
      setBusy(false);
    }
  }

  async function handleForm(e: FormEvent) {
    e.preventDefault();
    await runQuery(text);
  }

  return (
    <div className="term">
      <div className="term-presets">
        <span className="dim" style={{ alignSelf: 'center', marginRight: 4 }}>QUICK QUERIES:</span>
        {PRESETS.map((p) => (
          <button key={p} type="button" onClick={() => void runQuery(p)} disabled={busy}>
            {p}
          </button>
        ))}
      </div>

      <div className="term-out" data-testid="query-output">
        {history.length === 0 ? (
          <div className="dim">
            Enter an operational query below or click a quick test above. Every claim is checked against raw tool outputs by VerifierAgent.
          </div>
        ) : null}
        {history.map((item, idx) => (
          <div key={idx} style={{ border: '1px solid #232B36', background: '#11161C', padding: 10, display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div className="amber" style={{ fontWeight: 700 }}>&gt; {item.query}</div>
            <div className="dim">
              <strong>INTENT:</strong> {item.parsed_intent} | <strong>AGENTS:</strong> {(item.agents_invoked || []).join(', ')}
            </div>
            <div className="dim">
              <strong>DATA RETRIEVED:</strong> {(item.data_retrieved || []).join(', ')}
            </div>
            {(item.processing_steps || []).length > 0 ? (
              <div className="dim">
                <strong>STEPS:</strong> {item.processing_steps.join(' → ')}
              </div>
            ) : null}
            {(item.findings || []).length > 0 ? (
              <div className="water">
                <strong>FINDINGS:</strong> {item.findings.join(' | ')}
              </div>
            ) : null}
            <div style={{ marginTop: 4 }}>
              <strong>RESPONSE:</strong> {item.answer}
            </div>
            <div className={item.status === 'VERIFIED' ? 'ok' : 'critical'} style={{ fontWeight: 700 }}>
              {item.status === 'VERIFIED'
                ? `[VERIFIED ${item.claims_verified}/${item.claims_total} | ${item.used_llm ? 'GEMINI PARAPHRASED' : 'DETERMINISTIC OFFLINE'}]`
                : `[REFUSED ${item.claims_verified}/${item.claims_total}] ${item.reasons.join('; ')}`}
            </div>
          </div>
        ))}
      </div>

      <form className="term-form" onSubmit={handleForm}>
        <span className="amber">&gt;</span>
        <input
          ref={inputRef}
          className="term-input"
          data-testid="query-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ask about flood extent, blocked roads, sector priority, inventory, or test helicopter refusal..."
          disabled={busy}
        />
        <button type="submit" className="btn-primary" disabled={busy}>
          {busy ? 'VERIFYING...' : 'EXECUTE'}
        </button>
      </form>
    </div>
  );
}
