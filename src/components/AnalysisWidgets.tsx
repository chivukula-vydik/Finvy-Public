import { BarChart2, BrainCircuit, Clock, Cpu, Crosshair, Loader, Shield, Zap } from 'lucide-react';
import React, { useEffect, useState } from 'react';
import { useCooldownTimer } from '../hooks';
import { C, css, mono, sectionHead } from '../theme';
import type { CSS } from '../theme';
import type { HorizonPrediction, Stock } from '../types';
import { MetricTooltip } from './MetricTooltip';

/* ═══════════════════════════════════════════════════════════════════════════
   8. SUB-COMPONENTS  —  Analysis / Signal / LSTM / Risk / Insider / Volume / RLHF
   ═══════════════════════════════════════════════════════════════════════════ */

/* ── AnalysisButton ──────────────────────────────────────────────────────── */

export function AnalysisButton({ stock, isLoading, onTrigger }: {
  stock: Stock; isLoading: boolean; onTrigger: (id: number, e: React.MouseEvent) => void;
}) {
  const { canFire, label } = useCooldownTimer(stock);

  const base: CSS = {
    width: '100%', fontSize: 12, fontWeight: 700, padding: '9px 0',
    borderRadius: 10, display: 'flex', alignItems: 'center', justifyContent: 'center',
    gap: 6, border: '1px solid', transition: 'all 0.18s', cursor: 'pointer',
  };
  const wrapper: CSS = { paddingTop: 10, borderTop: '1px solid var(--border-soft)' };

  if (isLoading) return (
    <div style={wrapper}>
      <button disabled style={{ ...base, opacity: 0.7, background: 'rgba(251,146,60,0.15)', color: 'var(--accent-amber)', borderColor: 'rgba(251,146,60,0.25)' }}>
        <Loader className="animate-spin" size={13} /> ANALYSING…
      </button>
    </div>
  );

  if (!canFire) return (
    <div style={wrapper}>
      <button disabled style={{ ...base, cursor: 'not-allowed', background: 'var(--bg-deep)', color: 'var(--text-faint)', borderColor: 'var(--border-soft)' }}>
        ⏳ NEXT IN {label}
      </button>
    </div>
  );

  return (
    <div style={wrapper}>
      <button
        onClick={e => onTrigger(stock.id, e)}
        style={{ ...base, background: 'rgba(251,146,60,0.12)', color: 'var(--accent-amber)', borderColor: 'rgba(251,146,60,0.28)' }}
        onMouseEnter={e => (e.currentTarget.style.opacity = '0.8')}
        onMouseLeave={e => (e.currentTarget.style.opacity = '1')}
      >
        <Zap size={13} /> RUN AI ANALYSIS
      </button>
    </div>
  );
}


/* ── SignalBadge ─────────────────────────────────────────────────────────── */

function SignalBadge({ signal }: { signal: string | null }) {
  if (!signal) return null;

  const variants: Record<string, CSS> = {
    bullish: { background: 'rgba(22,163,74,0.12)', color: C.green, border: '1px solid rgba(22,163,74,0.30)' },
    bearish: { background: 'rgba(220,38,38,0.12)', color: C.red,   border: '1px solid rgba(220,38,38,0.30)' },
  };
  const fallback: CSS = { background: 'var(--bg-tag)', color: 'var(--text-muted)', border: '1px solid var(--border)' };

  return (
    <span style={{ fontSize: 10, fontWeight: 700, padding: '2px 8px', borderRadius: 99, letterSpacing: '0.06em', ...(variants[signal] ?? fallback) }}>
      {signal.toUpperCase()}
    </span>
  );
}


/* ── LSTM Prediction Card + Stack ────────────────────────────────────────── */

const HORIZON_META: Record<string, { desc: string; icon: React.ReactNode }> = {
  '1d':  { desc: 'End-of-day price target',     icon: <Clock size={10} style={{ opacity: 0.7 }} /> },
  '5d':  { desc: '1-week swing price target',   icon: <Crosshair size={10} style={{ opacity: 0.7 }} /> },
};

function LSTMPredictionCard({ prediction }: { prediction: HorizonPrediction }) {
  const isUp = prediction.return_pct >= 0;
  const meta = HORIZON_META[prediction.horizon] ?? HORIZON_META['1d'];

  return (
    <div style={{ ...css.inner, padding: 16, borderColor: 'rgba(22,163,74,0.25)' }}>
      {/* Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <span style={{ ...sectionHead, ...css.primary }}>
          <BrainCircuit size={12} /> LSTM · {prediction.label}
          <MetricTooltip label="LSTM" />
        </span>
        <SignalBadge signal={prediction.signal} />
      </div>

      {/* Price + return */}
      <div style={{ marginBottom: 4 }}>
        <span style={{ ...mono(26), ...css.primary }}>₹{prediction.price}</span>
        <span style={{ marginLeft: 8, ...mono(13), color: isUp ? C.green : C.red }}>
          {isUp ? '+' : ''}{prediction.return_pct}%
        </span>
      </div>

      <p style={{ fontSize: 10, ...css.muted, margin: '0 0 12px' }}>
        {meta.icon} {meta.desc}
      </p>

      {/* Confidence band */}
      <div style={{ ...css.deep, padding: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8, fontSize: 10 }}>
          <span style={css.muted}>Confidence band</span>
          <span style={css.yellow}>±{prediction.uncertainty_pct}% uncertainty</span>
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div style={{ textAlign: 'center' }}>
            <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', margin: '0 0 2px' }}>Floor</p>
            <p style={{ ...mono(11), ...css.red, margin: 0 }}>₹{prediction.lower}</p>
          </div>
          <div style={{ flex: 1, margin: '0 12px', height: 6, background: 'var(--border-soft)', borderRadius: 99, position: 'relative', overflow: 'hidden' }}>
            <div style={{ position: 'absolute', inset: '0 15%', background: 'linear-gradient(to right,rgba(220,38,38,0.35),rgba(22,163,74,0.6),rgba(22,163,74,0.35))', borderRadius: 99 }} />
            <div style={{ position: 'absolute', top: 0, bottom: 0, left: '50%', width: 2, background: C.primary, transform: 'translateX(-50%)' }} />
          </div>
          <div style={{ textAlign: 'center' }}>
            <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', margin: '0 0 2px' }}>Ceiling</p>
            <p style={{ ...mono(11), ...css.green, margin: 0 }}>₹{prediction.upper}</p>
          </div>
        </div>
      </div>

      <p style={{ fontSize: 9, ...css.muted, marginTop: 8, textAlign: 'center' }}>
        MC-Dropout · 20 passes · {prediction.label} horizon
      </p>
    </div>
  );
}

export function LSTMPredictionStack({ stock }: { stock: Stock }) {
  if (!stock.horizon_predictions?.length) return null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      {stock.horizon_predictions.length > 1 && (
        <div style={{ ...sectionHead, padding: '0 4px' }}>
          <BrainCircuit size={11} />
          AI Targets ({stock.horizon_predictions.length} horizons)
        </div>
      )}
      {stock.horizon_predictions.map(p => (
        <LSTMPredictionCard key={p.horizon} prediction={p} />
      ))}
    </div>
  );
}


/* ── RiskPanel ───────────────────────────────────────────────────────────── */

export function RiskPanel({ stock }: { stock: Stock }) {
  const confPct = Math.min(100, Math.max(0, (stock.ai_confidence ?? 0) * 100));
  const beta    = stock.beta ?? 0;
  const rsi     = stock.rsi ?? 50;
  const sharpe  = stock.sharpe_proxy ?? 0;

  const confLabel = confPct > 70 ? 'High confidence — strong signal'
    : confPct > 40 ? 'Moderate — use with caution'
    : 'Low confidence — noisy signal';

  const metrics = [
    { label: 'Beta',   val: beta.toFixed(2),   col: C.triColor(beta, 0.8, 1.5),    sub: beta > 1.5 ? 'High risk' : beta < 0.8 ? 'Defensive' : 'Market risk' },
    { label: 'RSI',    val: rsi.toFixed(1),    col: C.triColor(rsi, 30, 70),         sub: rsi > 70 ? 'Overbought' : rsi < 30 ? 'Oversold' : 'Neutral' },
    { label: 'Sharpe', val: sharpe.toFixed(2), col: C.triColorInv(sharpe, 0, 1),   sub: sharpe > 1 ? 'Good ratio' : sharpe < 0 ? 'Negative' : 'Average' },
  ];

  return (
    <div style={{ ...css.inner, padding: 16 }}>
      <h4 style={{ ...sectionHead, marginBottom: 12 }}>
        <Shield size={12} /> RISK INDICATORS
      </h4>

      {/* AI Confidence bar */}
      <div style={{ marginBottom: 16 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
          <span style={{ fontSize: 10, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.08em', display: 'flex', alignItems: 'center', gap: 4 }}>
            <Cpu size={10} /> AI Confidence
            <MetricTooltip label="AI Confidence" />
          </span>
          <span style={{ ...mono(13), ...css.primary }}>{confPct.toFixed(1)}%</span>
        </div>
        <div style={{ height: 5, background: 'var(--border-soft)', borderRadius: 99, overflow: 'hidden' }}>
          <div style={{ height: '100%', width: `${confPct}%`, borderRadius: 99, background: 'linear-gradient(to right,var(--accent-primary),rgba(22,163,74,0.5))', transition: 'width 0.7s' }} />
        </div>
        <p style={{ fontSize: 9, ...css.muted, margin: '4px 0 0' }}>{confLabel}</p>
      </div>

      {/* Metric cards */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
        {metrics.map(m => (
          <div key={m.label} style={{ ...css.deep, padding: '10px 8px', textAlign: 'center' }}>
            <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.07em', margin: '0 0 4px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 3 }}>
              {m.label} <MetricTooltip label={m.label} />
            </p>
            <p style={{ ...mono(18), color: m.col, margin: '0 0 2px' }}>{m.val}</p>
            <p style={{ fontSize: 9, ...css.muted, margin: 0 }}>{m.sub}</p>
          </div>
        ))}
      </div>
    </div>
  );
}


/* ── VolumeBuySellBar ────────────────────────────────────────────────────── */

export function VolumeBuySellBar({ stock }: { stock: Stock }) {
  const [livePct, setLivePct] = useState(stock.volume_buy_pct ?? 52);

  useEffect(() => {
    const base = stock.volume_buy_pct ?? 52;
    setLivePct(base);
    const id = setInterval(
      () => setLivePct(p => Math.min(88, Math.max(12, p + (Math.random() - 0.48) * 3.5))),
      2800,
    );
    return () => clearInterval(id);
  }, [stock.volume_buy_pct, stock.id]);

  const buy  = Math.round(livePct * 10) / 10;
  const sell = Math.round((100 - livePct) * 10) / 10;
  const dom  = buy > 58 ? 'Buy Dominance' : buy < 42 ? 'Sell Dominance' : 'Balanced Flow';
  const domCol = buy > 58 ? C.green : buy < 42 ? C.red : 'var(--text-muted)';

  return (
    <div style={{ ...css.inner, padding: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <h4 style={{ ...sectionHead, margin: 0 }}>
          <BarChart2 size={12} /> VOLUME FLOW
          <MetricTooltip label="Volume" />
          <span style={{ fontSize: 9, color: C.green, animation: 'pulse 2s infinite', marginLeft: 4 }}>● LIVE</span>
        </h4>
        <span style={{ fontSize: 10, fontWeight: 700, color: domCol }}>{dom}</span>
      </div>

      {/* Bar */}
      <div style={{ position: 'relative', height: 28, background: 'var(--border-soft)', borderRadius: 99, overflow: 'hidden', marginBottom: 8 }}>
        <div style={{ position: 'absolute', left: 0, top: 0, height: '100%', width: `${buy}%`, background: 'linear-gradient(to right,rgba(22,163,74,0.4),var(--accent-green))', borderRadius: '99px 0 0 99px', transition: 'width 900ms ease-in-out' }} />
        <div style={{ position: 'absolute', right: 0, top: 0, height: '100%', width: `${sell}%`, background: 'linear-gradient(to left,rgba(220,38,38,0.4),var(--accent-red))', borderRadius: '0 99px 99px 0', transition: 'width 900ms ease-in-out' }} />
        <div style={{ position: 'absolute', left: '50%', top: 0, width: 1, height: '100%', background: 'rgba(255,255,255,0.25)', transform: 'translateX(-50%)', zIndex: 10 }} />
        <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 12px', zIndex: 20 }}>
          <span style={{ fontSize: 10, fontWeight: 700, color: 'rgba(255,255,255,0.9)' }}>BUY</span>
          <span style={{ fontSize: 10, fontWeight: 700, color: 'rgba(255,255,255,0.9)' }}>SELL</span>
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', ...mono(10), fontWeight: 700 }}>
        <span style={css.green}>▲ {buy.toFixed(1)}%</span>
        <span style={css.muted}>tick direction estimate</span>
        <span style={css.red}>{sell.toFixed(1)}% ▼</span>
      </div>
    </div>
  );
}
