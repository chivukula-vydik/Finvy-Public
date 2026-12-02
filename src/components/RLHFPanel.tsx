import { BrainCircuit } from 'lucide-react';
import { useEffect, useState } from 'react';
import { C, css, mono, sectionHead } from '../theme';
import type { Stock } from '../types';

/* ── RLHFPanel ───────────────────────────────────────────────────────────── */

const RLHF_OPTIONS = [
  { key: 'TOO_HIGH', label: '↑ Too High', activeBg: 'rgba(220,38,38,0.12)',  activeBdr: 'rgba(220,38,38,0.40)',  activeCol: C.red },
  { key: 'FAIR',     label: '✓ Fair',     activeBg: 'rgba(22,163,74,0.12)',  activeBdr: 'rgba(22,163,74,0.40)',  activeCol: C.green },
  { key: 'TOO_LOW',  label: '↓ Too Low',  activeBg: 'rgba(202,138,4,0.12)', activeBdr: 'rgba(202,138,4,0.40)', activeCol: C.yellow },
];

export function RLHFPanel({ stock, onFeedback }: {
  stock: Stock;
  onFeedback: (type: string, errorPct: number, comment: string) => void;
}) {
  const [submitted, setSubmitted] = useState(false);
  const [errorPct,  setErrorPct]  = useState(5);
  const [comment,   setComment]   = useState('');
  const [selected,  setSelected]  = useState<string | null>(null);

  useEffect(() => {
    setSubmitted(false); setSelected(null); setComment(''); setErrorPct(5);
  }, [stock.lastAnalyzedAt]);

  if (!stock.lastAnalyzedAt || !stock.secondsRemaining) return null;

  if (submitted) return (
    <div style={{ ...css.inner, padding: 16, textAlign: 'center' }}>
      <p style={{ color: C.green, fontSize: 20, margin: '0 0 4px' }}>✓</p>
      <p style={{ fontSize: 12, fontWeight: 700, ...css.txt, margin: '0 0 4px' }}>Feedback recorded</p>
      <p style={{ fontSize: 10, ...css.muted, margin: 0 }}>RLHF panel reopens after next AI run</p>
    </div>
  );

  const predicted = stock.lstm_prediction_level3 ?? stock.forecastPrice;
  const autoError = predicted && stock.currentPrice
    ? parseFloat(Math.abs(((predicted - stock.currentPrice) / stock.currentPrice) * 100).toFixed(2))
    : 0;
  const weight  = Math.max(0.05, parseFloat((1 - errorPct / 100).toFixed(2)));
  const wCol    = errorPct < 15 ? C.green : errorPct < 30 ? C.yellow : C.red;
  const wLabel  = errorPct < 5 ? 'Max weight' : errorPct < 15 ? 'High weight' : errorPct < 30 ? 'Moderate weight' : 'Low weight';

  return (
    <div style={{ ...css.inner, padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
      <h3 style={sectionHead}>
        <BrainCircuit size={11} /> PREDICTION FEEDBACK (RLHF)
      </h3>

      {autoError > 0 && (
        <div style={{ ...css.deep, padding: '8px 12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontSize: 10, ...css.muted }}>Current vs predicted error</span>
          <span style={{ ...mono(10), color: autoError < 2 ? C.green : autoError < 5 ? C.yellow : C.red }}>{autoError}%</span>
        </div>
      )}

      {/* Error slider */}
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, marginBottom: 4 }}>
          <span style={css.muted}>How wrong was the prediction?</span>
          <span style={{ ...mono(10), color: wCol }}>{errorPct}% off</span>
        </div>
        <input
          type="range" min={0} max={50} step={1} value={errorPct}
          onChange={e => setErrorPct(Number(e.target.value))}
          style={{ width: '100%', accentColor: 'var(--accent-primary)' }}
        />
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 9, ...css.muted, marginTop: 2 }}>
          <span>Spot on (0%)</span><span>Way off (50%+)</span>
        </div>
      </div>

      {/* Weight display */}
      <div style={{ ...css.deep, padding: '8px 12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.07em' }}>RLHF weight applied</span>
        <div style={{ textAlign: 'right' }}>
          <span style={{ ...mono(12), color: wCol }}>{weight.toFixed(2)}</span>
          <span style={{ display: 'block', fontSize: 9, color: wCol }}>{wLabel}</span>
        </div>
      </div>

      {/* Vote buttons */}
      <div style={{ display: 'flex', gap: 8 }}>
        {RLHF_OPTIONS.map(opt => (
          <button
            key={opt.key}
            onClick={() => setSelected(opt.key)}
            style={{
              flex: 1, padding: '8px 0', borderRadius: 8, fontSize: 12, fontWeight: 700,
              cursor: 'pointer', transition: 'all 0.15s',
              background: selected === opt.key ? opt.activeBg : 'var(--bg-tag)',
              color:      selected === opt.key ? opt.activeCol : 'var(--text-muted)',
              border: `1px solid ${selected === opt.key ? opt.activeBdr : 'var(--border-soft)'}`,
            }}
          >
            {opt.label}
          </button>
        ))}
      </div>

      <textarea
        value={comment} onChange={e => setComment(e.target.value)}
        placeholder="What happened? (earnings beat, macro shift, circuit breaker…)"
        rows={2}
        style={{ ...css.input, width: '100%', padding: '8px 12px', fontSize: 12, borderRadius: 10, outline: 'none', resize: 'none', fontFamily: 'inherit' }}
      />

      <button
        disabled={!selected}
        onClick={() => { if (!selected) return; onFeedback(selected, errorPct, comment); setSubmitted(true); }}
        style={{
          width: '100%', padding: '8px 0', borderRadius: 8, fontSize: 12, fontWeight: 700,
          transition: 'all 0.15s', cursor: selected ? 'pointer' : 'not-allowed',
          background: selected ? 'rgba(22,163,74,0.12)' : 'var(--bg-tag)',
          color:      selected ? C.primary : 'var(--text-faint)',
          border: `1px solid ${selected ? 'rgba(22,163,74,0.30)' : 'var(--border-soft)'}`,
        }}
      >
        Submit Feedback
      </button>
    </div>
  );
}
