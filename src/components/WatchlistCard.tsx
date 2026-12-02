import axios from 'axios';
import { BrainCircuit, Loader, X, Zap } from 'lucide-react';
import React, { useState } from 'react';
import { C, css, mono, pillBadge } from '../theme';
import type { Stock, WatchlistAnalysis } from '../types';
import { TickerFactorForm } from './TradingSetup';

export function WatchlistCard({ item, userEmail, agentEnabled, onRequestTerms, onRemove }: {
  item: { id: number; ticker: string; live_price: number; rsi?: number; day_change_pct?: number; has_factors: boolean };
  userEmail: string; agentEnabled: boolean; onRequestTerms: () => void; onRemove: () => void;
}) {
  const dayPct = item.day_change_pct ?? 0;
  const isUp = dayPct >= 0;
  const fakeStock = { ticker: item.ticker } as Stock;

  const [analysis, setAnalysis] = useState<WatchlistAnalysis | null>(null);
  const [analysing, setAnalysing] = useState(false);

  const runAnalysis = async (e: React.MouseEvent) => {
    e.stopPropagation();
    setAnalysing(true);
    try {
      const r = await axios.post(`/api/watchlist/${userEmail}/analyze/${item.ticker}`);
      setAnalysis(r.data);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'AI Engine error');
    } finally {
      setAnalysing(false);
    }
  };

  const sentLabel = (s: number) => s > 0.1 ? '▲ Bullish' : s < -0.1 ? '▼ Bearish' : '● Neutral';
  const sentColor = (s: number) => s > 0.1 ? C.green : s < -0.1 ? C.red : 'var(--text-muted)';

  return (
    <div className="finvy-card-hover" style={{
      ...css.card, padding: 16, cursor: 'default',
      borderLeft: `3px solid ${item.has_factors ? C.amber : 'var(--border-soft)'}`,
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 10 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: 14, fontWeight: 900, ...(css.txt as any) }}>
              {item.ticker.replace('.NS', '')}
            </span>
            <span style={{
              fontSize: 8, fontWeight: 700, padding: '2px 6px', borderRadius: 4,
              background: 'rgba(74,222,128,0.08)', color: C.primary, border: '1px solid rgba(74,222,128,0.18)',
              textTransform: 'uppercase' as const, letterSpacing: '0.06em',
            }}>Watching</span>
          </div>
          <p style={{ ...mono(18, 700), ...(css.txt as any), margin: '4px 0 0' }}>
            ₹{item.live_price.toLocaleString(undefined, { maximumFractionDigits: 2 })}
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{
            ...pillBadge(
              isUp ? 'rgba(22,163,74,0.10)' : 'rgba(220,38,38,0.10)',
              isUp ? C.green : C.red,
              isUp ? 'rgba(22,163,74,0.22)' : 'rgba(220,38,38,0.22)',
            ),
            fontSize: 10, padding: '3px 8px',
          }}>
            {isUp ? '+' : ''}{dayPct.toFixed(2)}%
          </span>
          <button onClick={e => { e.stopPropagation(); onRemove(); }} title="Remove from watchlist" style={{
            background: 'transparent', border: 'none', cursor: 'pointer',
            color: 'var(--text-muted)', opacity: 0.5, padding: 2,
          }}>
            <X size={12} />
          </button>
        </div>
      </div>

      {item.rsi != null && (
        <div style={{ display: 'flex', gap: 12, marginBottom: 10 }}>
          <div>
            <span style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>RSI</span>
            <p style={{ ...mono(12, 600), ...(css.txt as any), margin: '2px 0 0',
              color: item.rsi < 30 ? C.green : item.rsi > 70 ? C.red : 'var(--text-primary)',
            }}>{item.rsi.toFixed(1)}</p>
          </div>
        </div>
      )}

      {/* AI Analysis Section */}
      {analysis ? (
        <div style={{ marginBottom: 10, padding: 10, borderRadius: 10, background: 'var(--bg-inner)', border: '1px solid var(--border-soft)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
            <span style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase' as const, letterSpacing: '0.06em', ...(css.muted as any), display: 'flex', alignItems: 'center', gap: 4 }}>
              <BrainCircuit size={10} /> AI Analysis
            </span>
            {analysis.prediction_signal && (
              <span style={{
                fontSize: 9, fontWeight: 700, padding: '2px 7px', borderRadius: 99, letterSpacing: '0.05em',
                ...(analysis.prediction_signal === 'bullish'
                  ? { background: 'rgba(22,163,74,0.12)', color: C.green, border: '1px solid rgba(22,163,74,0.30)' }
                  : analysis.prediction_signal === 'bearish'
                    ? { background: 'rgba(220,38,38,0.12)', color: C.red, border: '1px solid rgba(220,38,38,0.30)' }
                    : { background: 'var(--bg-tag)', color: 'var(--text-muted)', border: '1px solid var(--border)' }),
              }}>
                {analysis.prediction_signal.toUpperCase()}
              </span>
            )}
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 6, marginBottom: 8 }}>
            {analysis.ai_confidence != null && (
              <div style={{ textAlign: 'center' as const }}>
                <span style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), textTransform: 'uppercase' as const }}>Confidence</span>
                <p style={{ ...mono(12, 600), color: C.primary, margin: '2px 0 0' }}>{(analysis.ai_confidence * 100).toFixed(0)}%</p>
              </div>
            )}
            {analysis.sentiment_score != null && (
              <div style={{ textAlign: 'center' as const }}>
                <span style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), textTransform: 'uppercase' as const }}>Sentiment</span>
                <p style={{ fontSize: 10, fontWeight: 600, color: sentColor(analysis.sentiment_score), margin: '2px 0 0' }}>
                  {sentLabel(analysis.sentiment_score)}
                </p>
              </div>
            )}
            {analysis.target_price != null && (
              <div style={{ textAlign: 'center' as const }}>
                <span style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), textTransform: 'uppercase' as const }}>Target</span>
                <p style={{ ...mono(12, 600), color: (analysis.return_pct ?? 0) >= 0 ? C.green : C.red, margin: '2px 0 0' }}>
                  ₹{analysis.target_price.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                </p>
              </div>
            )}
          </div>

          {(analysis.target_price != null || analysis.pred_price_5d != null) && (
            <div style={{ display: 'flex', gap: 6 }}>
              {analysis.target_price != null && analysis.return_pct != null && (
                <div style={{ flex: 1, padding: '6px 4px', borderRadius: 8, textAlign: 'center' as const, background: 'var(--bg-deep)', border: '1px solid var(--border-soft)' }}>
                  <div style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), letterSpacing: '0.05em', textTransform: 'uppercase' as const }}>1D</div>
                  <div style={{ ...mono(11, 600), color: C.primary }}>{analysis.return_pct >= 0 ? '+' : ''}{analysis.return_pct.toFixed(1)}%</div>
                </div>
              )}
              {analysis.pred_price_5d != null && analysis.pred_return_5d != null && (
                <div style={{ flex: 1, padding: '6px 4px', borderRadius: 8, textAlign: 'center' as const, background: 'var(--bg-deep)', border: '1px solid var(--border-soft)' }}>
                  <div style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), letterSpacing: '0.05em', textTransform: 'uppercase' as const }}>5D</div>
                  <div style={{ ...mono(11, 600), color: analysis.pred_return_5d >= 0 ? C.green : C.red }}>{analysis.pred_return_5d >= 0 ? '+' : ''}{analysis.pred_return_5d.toFixed(1)}%</div>
                </div>
              )}
            </div>
          )}

          {analysis.news_summary && (
            <p style={{ fontSize: 9, lineHeight: 1.5, ...(css.muted as any), margin: '8px 0 0', borderTop: '1px solid var(--border-soft)', paddingTop: 6 }}>
              {analysis.news_summary.length > 150 ? analysis.news_summary.slice(0, 150) + '…' : analysis.news_summary}
            </p>
          )}

          <button onClick={runAnalysis} disabled={analysing} style={{
            width: '100%', marginTop: 8, fontSize: 9, fontWeight: 700, padding: '5px 0', borderRadius: 6,
            background: 'transparent', border: '1px dashed var(--border-soft)',
            color: 'var(--text-muted)', cursor: analysing ? 'not-allowed' : 'pointer',
            textTransform: 'uppercase' as const, letterSpacing: '0.06em',
          }}>
            {analysing ? <><Loader className="animate-spin" size={9} /> Refreshing…</> : 'Refresh Analysis'}
          </button>
        </div>
      ) : (
        <div style={{ marginBottom: 10 }}>
          <button onClick={runAnalysis} disabled={analysing} style={{
            width: '100%', fontSize: 11, fontWeight: 700, padding: '8px 0', borderRadius: 10,
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
            background: 'rgba(251,146,60,0.12)', border: '1px solid rgba(251,146,60,0.28)',
            color: C.amber, cursor: analysing ? 'not-allowed' : 'pointer', transition: 'all 0.18s',
          }}>
            {analysing ? <><Loader className="animate-spin" size={12} /> ANALYSING…</> : <><Zap size={12} /> RUN AI ANALYSIS</>}
          </button>
        </div>
      )}

      {!item.has_factors && (
        <p style={{ fontSize: 9, ...(css.muted as any), margin: '0 0 6px', opacity: 0.7 }}>
          Set trading factors below to auto-buy when conditions are met
        </p>
      )}

      <TickerFactorForm stock={fakeStock} userEmail={userEmail} agentEnabled={agentEnabled} onRequestTerms={onRequestTerms} />
    </div>
  );
}
