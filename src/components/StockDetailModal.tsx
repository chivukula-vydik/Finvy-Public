import { Activity, BrainCircuit, Calendar, ChevronDown, ChevronUp, Layers, Monitor, Newspaper, X } from 'lucide-react';
import { useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { C, css, mono, sectionHead } from '../theme';
import type { CSS } from '../theme';
import type { Stock } from '../types';
import { AgentChatPanel } from './AgentChatPanel';
import { LSTMPredictionStack, RiskPanel, VolumeBuySellBar } from './AnalysisWidgets';
import { InsiderInfoPanel } from './InsiderInfoPanel';
import { MetricTooltip } from './MetricTooltip';
import { RLHFPanel } from './RLHFPanel';

/* ═══════════════════════════════════════════════════════════════════════════
   11. DETAIL MODAL
   ─────────────────────────────────────────────────────────────────────────
   Extracted the modal into its own component to keep App lean.
   ═══════════════════════════════════════════════════════════════════════════ */

export function StockDetailModal({ stock, userEmail, onClose, onFeedback, onPortfolioChanged, onFactorsChanged }: {
  stock: Stock; userEmail: string; onClose: () => void;
  onFeedback: (type: string, errorPct: number, comment: string) => void;
  onPortfolioChanged?: () => void; onFactorsChanged?: () => void;
}) {
  const [showAiDetails, setShowAiDetails] = useState(false);
  const [showHeadlines, setShowHeadlines] = useState(false);

  const sentLabel = (s: number) => s > 0.1 ? '▲ Bullish' : s < -0.1 ? '▼ Bearish' : '● Neutral';
  const sentStyle = (s: number): CSS =>
    s > 0.1
      ? { background: 'rgba(22,163,74,0.12)', color: C.green, border: '1px solid rgba(22,163,74,0.30)' }
      : s < -0.1
        ? { background: 'rgba(220,38,38,0.12)', color: C.red, border: '1px solid rgba(220,38,38,0.28)' }
        : { background: 'var(--bg-tag)', color: 'var(--text-muted)', border: '1px solid var(--border-soft)' };

  const riskMetrics = [
    { label: 'Beta',     val: (stock.beta ?? 0).toFixed(2),                        col: C.triColor(stock.beta ?? 0, 0.8, 1.5),         sub: (stock.beta ?? 0) > 1.5 ? 'High risk' : (stock.beta ?? 0) < 0.8 ? 'Defensive' : 'Market' },
    { label: 'RSI',      val: (stock.rsi ?? 0).toFixed(1),                         col: C.triColor(stock.rsi ?? 50, 30, 70),             sub: (stock.rsi ?? 50) > 70 ? 'Overbought' : (stock.rsi ?? 50) < 30 ? 'Oversold' : 'Neutral' },
    { label: 'Sharpe',   val: (stock.sharpe_proxy ?? 0).toFixed(2),                col: C.triColorInv(stock.sharpe_proxy ?? 0, 0, 1),   sub: (stock.sharpe_proxy ?? 0) > 1 ? 'Good' : (stock.sharpe_proxy ?? 0) < 0 ? 'Negative' : 'Average' },
    { label: 'AI Conf.', val: `${((stock.ai_confidence ?? 0) * 100).toFixed(0)}%`, col: C.primary,                                         sub: (stock.ai_confidence ?? 0) > 0.7 ? 'Strong' : (stock.ai_confidence ?? 0) > 0.4 ? 'Moderate' : 'Weak' },
  ];

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 50, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
      {/* Backdrop */}
      <div
        className="finvy-modal-backdrop"
        style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.72)', backdropFilter: 'blur(8px)' }}
        onClick={onClose}
      />

      {/* Panel */}
      <div style={{ ...css.modal, position: 'relative', width: '100%', maxWidth: 1100, maxHeight: '90vh', display: 'flex', flexDirection: 'column', overflow: 'hidden', boxShadow: '0 30px 80px rgba(0,0,0,0.30)' }}>

        {/* Header */}
        <div style={{ ...css.mhdr, padding: '24px 28px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
            <div style={{ width: 4, height: 52, borderRadius: 99, background: C.profitColor(stock.isProfit) }} />
            <div>
              <h2 style={{ fontSize: 32, fontWeight: 900, letterSpacing: '-0.03em', ...css.txt, margin: 0 }}>{stock.ticker}</h2>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 11, ...css.muted, marginTop: 5, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                <Calendar size={11} /> {stock.reviewDate}
                {stock.lastAnalyzedAt && (
                  <span style={css.primary}>· Last AI: {new Date(stock.lastAnalyzedAt).toLocaleTimeString()}</span>
                )}
              </div>
            </div>
          </div>
          <button onClick={onClose} style={{ padding: 8, borderRadius: '50%', background: 'var(--bg-tag)', border: '1px solid var(--border-soft)', cursor: 'pointer', ...css.muted, display: 'flex' }}>
            <X size={20} />
          </button>
        </div>

        {/* Body: two-column grid */}
        <div style={{ flex: 1, overflowY: 'auto', padding: 28, display: 'grid', gridTemplateColumns: '1fr 2fr', gap: 24 }}>

          {/* ── LEFT COLUMN ── */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

            {/* Signal / sentiment */}
            <div style={{ ...css.inner, padding: 20 }}>
              <h3 style={{ ...sectionHead, ...css.primary, marginBottom: 12 }}>
                <Activity size={13} /> SIGNAL <MetricTooltip label="Sentiment" />
              </h3>
              <div style={{ marginBottom: 10 }}>
                <span style={{ ...sentStyle(stock.sentimentScore), fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', padding: '4px 12px', borderRadius: 99 }}>
                  {sentLabel(stock.sentimentScore)} {stock.sentimentScore.toFixed(3)}
                </span>
              </div>
              <p style={{ fontSize: 13, fontWeight: 400, lineHeight: 1.65, margin: 0, ...css.sec }}>
                {stock.newsReason && !stock.newsReason.includes('Pending')
                  ? stock.newsReason
                  : "Run today's AI analysis to generate a news summary."}
              </p>

              {/* Headlines toggle */}
              {stock.newsHeadlines?.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  <button
                    onClick={() => setShowHeadlines(!showHeadlines)}
                    style={{ ...sectionHead, width: '100%', background: 'none', border: 'none', cursor: 'pointer', padding: 0, marginBottom: showHeadlines ? 8 : 0 }}
                  >
                    <Newspaper size={11} /> {showHeadlines ? 'Hide' : 'Show'} headlines ({stock.newsHeadlines.length})
                    {showHeadlines ? <ChevronUp size={11} style={{ marginLeft: 'auto' }} /> : <ChevronDown size={11} style={{ marginLeft: 'auto' }} />}
                  </button>
                  {showHeadlines && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {stock.newsHeadlines.map((h, i) => (
                        <div key={i} style={{ ...css.deep, padding: 10 }}>
                          <div style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                            <span style={{ fontSize: 12, color: C.headDot(h.score), flexShrink: 0, lineHeight: 1.2, marginTop: 2 }}>●</span>
                            <div>
                              <p style={{ fontSize: 11, ...css.txt, lineHeight: 1.45, margin: 0 }}>{h.title}</p>
                              <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
                                <span style={{ fontSize: 9, ...css.muted }}>{h.date}</span>
                                <span style={{ fontSize: 9, fontWeight: 700, color: h.score > 0.05 ? C.green : h.score < -0.05 ? C.red : 'var(--text-muted)' }}>
                                  {h.score > 0.05 ? '↑' : h.score < -0.05 ? '↓' : '→'} {h.score.toFixed(3)}
                                </span>
                              </div>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <LSTMPredictionStack stock={stock} />
            <RiskPanel stock={stock} />
            <InsiderInfoPanel stock={stock} userEmail={userEmail} />
            <VolumeBuySellBar stock={stock} />

            {/* Sentiment debug */}
            <div
              onClick={() => setShowAiDetails(!showAiDetails)}
              style={{ ...css.inner, padding: 16, cursor: 'pointer', borderColor: 'rgba(202,138,4,0.22)', transition: 'background 0.15s' }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <span style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', ...css.muted }}>Sentiment Target</span>
                <BrainCircuit size={13} style={css.muted} />
              </div>
              <span style={{ ...mono(22), color: C.amber }}>₹{stock.forecastPrice}</span>
              {showAiDetails && (
                <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border-soft)' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11, fontWeight: 700, ...css.muted, marginBottom: 8 }}>
                    <Monitor size={11} /> ENGINE DEBUG
                  </div>
                  <pre style={{ fontSize: 9, fontFamily: 'monospace', color: C.green, whiteSpace: 'pre-wrap', margin: 0 }}>
                    {stock.aiReasonLog || 'No debug data.'}
                  </pre>
                </div>
              )}
            </div>

            <RLHFPanel stock={stock} onFeedback={onFeedback} />
          </div>

          {/* ── RIGHT COLUMN ── */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

            {/* Performance chart */}
            <div style={{ ...css.inner, padding: 22 }} className="finvy-chart">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                <h3 style={{ ...sectionHead, letterSpacing: '0.12em' }}>
                  <Layers size={13} /> MARKET PERFORMANCE
                </h3>
                <div style={{ display: 'flex', gap: 14, fontSize: 10, fontWeight: 700 }}>
                  <span style={css.primary}>● {stock.ticker}</span>
                  <span style={css.amber}>● NSE</span>
                </div>
              </div>
              <div style={{ height: 180 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={stock.comparisonData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
                    <XAxis dataKey="date" stroke="var(--chart-axis)" tick={{ fontSize: 10, fill: 'var(--chart-axis)' }} />
                    <YAxis stroke="var(--chart-axis)" tick={{ fontSize: 10, fill: 'var(--chart-axis)' }} unit="%" domain={['auto', 'auto']} />
                    <Tooltip contentStyle={css.tooltip} />
                    <Line type="monotone" dataKey="stockVal"  stroke={C.primary}  strokeWidth={2} dot={false} name={stock.ticker} />
                    <Line type="monotone" dataKey="marketVal" stroke={C.amber} strokeWidth={1.5} dot={false} strokeDasharray="5 5" name="NSE" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 7-day performance log */}
            <div style={{ ...css.inner, padding: 22, overflowY: 'auto' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <h3 style={{ ...sectionHead, letterSpacing: '0.12em' }}>
                  <Calendar size={13} /> 7-DAY PERFORMANCE LOG
                </h3>
                <span style={{ fontSize: 9, ...css.muted }}>Close · AI Pred · Error</span>
              </div>
              <table style={{ width: '100%', fontSize: 12, borderCollapse: 'collapse', marginTop: 14 }}>
                <thead>
                  <tr>
                    {['Date', 'Close', 'AI Pred.', 'Δ Error'].map((h, i) => (
                      <th key={h} style={{ paddingBottom: 8, textAlign: i === 0 ? 'left' : 'right', fontWeight: 600, fontSize: 10, ...css.muted }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody style={{ fontFamily: 'monospace' }}>
                  {stock.history.slice(-7).map((pt, i, arr) => {
                    const isLatest = i === arr.length - 1;
                    const pred = pt.predicted ?? (isLatest ? stock.lstm_prediction_level3 : null);
                    const err  = pred ? ((pt.price - pred) / pred * 100) : null;
                    const errCol = err === null ? 'var(--text-muted)' : Math.abs(err) < 1 ? C.green : Math.abs(err) < 3 ? C.yellow : C.red;
                    return (
                      <tr key={i} style={{ borderTop: '1px solid var(--border-soft)' }}>
                        <td style={{ padding: '8px 0', fontSize: 11, ...css.muted }}>{pt.date}</td>
                        <td style={{ padding: '8px 0', textAlign: 'right', ...css.txt }}>₹{pt.price}</td>
                        <td style={{ padding: '8px 0', textAlign: 'right', ...css.primary }}>{pred ? `₹${pred}` : <span style={css.muted}>—</span>}</td>
                        <td style={{ padding: '8px 0', textAlign: 'right', fontSize: 10, fontWeight: 700, color: errCol }}>
                          {err !== null ? `${err > 0 ? '+' : ''}${err.toFixed(2)}%` : '—'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {/* Risk snapshot */}
              <div style={{ marginTop: 20, paddingTop: 16, borderTop: '1px solid var(--border-soft)' }}>
                <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.1em', marginBottom: 12 }}>Risk Snapshot</p>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
                  {riskMetrics.map(item => (
                    <div key={item.label} style={{ ...css.deep, padding: '10px 8px', textAlign: 'center' }}>
                      <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.07em', margin: '0 0 3px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 3 }}>
                        {item.label} <MetricTooltip label={item.label} />
                      </p>
                      <p style={{ ...mono(14), color: item.col, margin: '0 0 2px' }}>{item.val}</p>
                      <p style={{ fontSize: 9, ...css.muted, margin: 0 }}>{item.sub}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Agent Chat — anchored inside modal */}
        <AgentChatPanel stock={stock} userEmail={userEmail} onPortfolioChanged={onPortfolioChanged} onFactorsChanged={onFactorsChanged} />
      </div>
    </div>
  );
}
