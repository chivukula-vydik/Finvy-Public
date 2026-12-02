import axios from 'axios';
import { Loader, ShieldAlert, Zap } from 'lucide-react';
import React, { useCallback, useEffect, useState } from 'react';
import { C, css } from '../theme';
import type { Stock, TickerFactorsState } from '../types';

/* ═══════════════════════════════════════════════════════════════════════════
   12a. AGENT T&C MODAL
   ═══════════════════════════════════════════════════════════════════════════ */

function AgentTermsModal({ onAccept, onDecline }: { onAccept: () => void; onDecline: () => void }) {
  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
      <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.80)', backdropFilter: 'blur(8px)' }} onClick={onDecline} />
      <div style={{ ...(css.modal as any), position: 'relative', width: '100%', maxWidth: 520, padding: 0, overflow: 'hidden' }}>
        <div style={{ padding: '24px 28px', borderBottom: '1px solid var(--border-soft)', background: 'var(--bg-modal-hdr)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div style={{ width: 40, height: 40, borderRadius: 12, background: 'rgba(251,146,60,0.12)', border: '1px solid rgba(251,146,60,0.30)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <ShieldAlert size={20} style={{ color: C.amber }} />
            </div>
            <div>
              <h2 style={{ fontSize: 18, fontWeight: 900, ...(css.txt as any), margin: 0 }}>Agentic Trading</h2>
              <p style={{ fontSize: 11, ...(css.muted as any), margin: '2px 0 0' }}>Terms & Conditions</p>
            </div>
          </div>
        </div>
        <div style={{ padding: '20px 28px', maxHeight: 340, overflowY: 'auto' }}>
          <div style={{ fontSize: 12, lineHeight: 1.7, ...(css.sec as any) }}>
            <p style={{ fontWeight: 700, color: C.amber, marginTop: 0 }}>Please read carefully before enabling:</p>
            <p><strong>1. Automated Execution:</strong> When you set stop-loss, target-sell, or limit-buy orders, the Finvy AI agent will <strong>automatically execute trades</strong> in your portfolio when conditions are met. No manual confirmation will be asked.</p>
            <p><strong>2. No Guaranteed Prices:</strong> Market prices fluctuate. The actual execution price may differ from the trigger price due to market volatility and polling intervals (~2 minutes).</p>
            <p><strong>3. Risk Acknowledgement:</strong> You understand that automated trading carries inherent risks including but not limited to partial fills, slippage, and adverse market movements.</p>
            <p><strong>4. No Liability:</strong> FINVY and its AI agent are tools for your convenience. <strong>We are not responsible for any financial losses</strong> resulting from automated trade execution. All trading decisions are ultimately yours.</p>
            <p><strong>5. Paper Trading:</strong> This is a portfolio tracking system. No real broker orders are placed. Trades modify your tracked portfolio data only.</p>
            <p style={{ fontWeight: 700, color: C.red, marginBottom: 0 }}>By accepting, you acknowledge these terms and enable agentic trading features.</p>
          </div>
        </div>
        <div style={{ padding: '16px 28px', borderTop: '1px solid var(--border-soft)', display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
          <button onClick={onDecline} style={{
            padding: '10px 20px', borderRadius: 10, fontSize: 13, fontWeight: 600,
            background: 'var(--bg-tag)', border: '1px solid var(--border)', cursor: 'pointer',
            color: 'var(--text-muted)',
          }}>Decline</button>
          <button onClick={onAccept} style={{
            padding: '10px 24px', borderRadius: 10, fontSize: 13, fontWeight: 700,
            background: 'rgba(251,146,60,0.15)', border: '1px solid rgba(251,146,60,0.40)',
            cursor: 'pointer', color: C.amber,
          }}>I Accept & Enable</button>
        </div>
      </div>
    </div>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   12c. SETUP WIZARD
   ═══════════════════════════════════════════════════════════════════════════ */

export function SetupWizard({ email, onComplete }: { email: string; portfolio?: Stock[]; onComplete: () => void }) {
  const [virtualCash, setVirtualCash] = useState('');
  const [maxTrades, setMaxTrades] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFinish = async () => {
    setSubmitting(true); setError(null);
    try {
      await axios.post(`/api/trading-config/${email}/setup`, {
        virtual_cash: virtualCash ? Number(virtualCash) : undefined,
        max_concurrent_trades: maxTrades ? Number(maxTrades) : undefined,
      });
      onComplete();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Setup failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
      <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.80)', backdropFilter: 'blur(8px)' }} />
      <div style={{ ...(css.modal as any), position: 'relative', width: '100%', maxWidth: 540, padding: 0, overflow: 'hidden' }}>
        {/* Header */}
        <div style={{ padding: '20px 24px', borderBottom: '1px solid var(--border-soft)', background: 'var(--bg-modal-hdr)' }}>
          <h2 style={{ fontSize: 16, fontWeight: 900, ...(css.txt as any), margin: 0 }}>Trading Setup</h2>
          <p style={{ fontSize: 10, ...(css.muted as any), margin: '2px 0 0' }}>Configure your trading parameters — factors can be set per ticker afterwards</p>
        </div>

        {/* Body */}
        <div style={{ padding: '20px 24px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div>
              <label style={{ fontSize: 11, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 6 }}>Virtual Cash (₹)</label>
              <div style={{ display: 'flex', alignItems: 'center', ...(css.input as any), borderRadius: 8, overflow: 'hidden' }}>
                <span style={{ padding: '8px 10px', fontSize: 12, ...(css.muted as any) }}>₹</span>
                <input
                  type="number"
                  value={virtualCash}
                  onChange={e => setVirtualCash(e.target.value)}
                  placeholder=""
                  style={{ flex: 1, background: 'transparent', border: 'none', outline: 'none', padding: '8px 8px', fontSize: 13, color: 'var(--text-primary)' }}
                />
              </div>
            </div>
            <div>
              <label style={{ fontSize: 11, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 6 }}>Max Concurrent Trades</label>
              <input
                type="number"
                value={maxTrades}
                onChange={e => setMaxTrades(e.target.value)}
                placeholder=""
                style={{ ...(css.input as any), width: '100%', borderRadius: 8, padding: '8px 12px', fontSize: 13, outline: 'none', boxSizing: 'border-box' as const }}
              />
            </div>
          </div>

          {error && (
            <p style={{ fontSize: 11, fontWeight: 700, color: C.red, marginTop: 12 }}>{error}</p>
          )}
        </div>

        {/* Footer */}
        <div style={{ padding: '14px 24px', borderTop: '1px solid var(--border-soft)', display: 'flex', justifyContent: 'flex-end' }}>
          <button onClick={handleFinish} disabled={submitting} style={{
            padding: '9px 22px', borderRadius: 10, fontSize: 12, fontWeight: 700,
            background: 'rgba(74,222,128,0.15)', border: `1px solid rgba(74,222,128,0.40)`,
            cursor: submitting ? 'not-allowed' : 'pointer', color: C.primary,
            display: 'flex', alignItems: 'center', gap: 6,
          }}>
            {submitting ? <Loader className="animate-spin" size={12} /> : null} Finish Setup
          </button>
        </div>
      </div>
    </div>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   12d. WEEKLY REVIEW MODAL
   ═══════════════════════════════════════════════════════════════════════════ */

export function WeeklyReviewModal({ email, tickers, onDismiss }: { email: string; tickers: string[]; onDismiss: () => void }) {
  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
      <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.80)', backdropFilter: 'blur(8px)' }} onClick={onDismiss} />
      <div style={{ ...(css.modal as any), position: 'relative', width: '100%', maxWidth: 420, padding: 0, overflow: 'hidden' }}>
        <div style={{ padding: '20px 24px', borderBottom: '1px solid var(--border-soft)', background: 'var(--bg-modal-hdr)' }}>
          <h2 style={{ fontSize: 16, fontWeight: 900, ...(css.txt as any), margin: 0 }}>Weekly Review</h2>
          <p style={{ fontSize: 10, ...(css.muted as any), margin: '2px 0 0' }}>Trading factors check-in</p>
        </div>
        <div style={{ padding: '20px 24px' }}>
          <p style={{ fontSize: 13, lineHeight: 1.6, ...(css.sec as any), marginTop: 0 }}>
            It's been a week. Want to review your trading factors for{' '}
            {tickers.length > 0
              ? tickers.map(t => t.replace('.NS', '')).join(', ')
              : 'your tickers'}?
          </p>
          <p style={{ fontSize: 11, ...(css.muted as any) }}>
            Open each stock card and click "Trading Factors" to update your parameters.
          </p>
        </div>
        <div style={{ padding: '14px 24px', borderTop: '1px solid var(--border-soft)', display: 'flex', justifyContent: 'flex-end' }}>
          <button onClick={onDismiss} style={{
            padding: '10px 22px', borderRadius: 10, fontSize: 12, fontWeight: 700,
            background: 'rgba(74,222,128,0.10)', border: `1px solid rgba(74,222,128,0.30)`,
            cursor: 'pointer', color: C.primary,
          }}>Got it, dismiss</button>
        </div>
      </div>
    </div>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   12e. TICKER FACTOR FORM (expandable on each card)
   ═══════════════════════════════════════════════════════════════════════════ */

export function TickerFactorForm({ stock, userEmail, agentEnabled, onRequestTerms, factorsVersion = 0 }: {
  stock: Stock; userEmail: string; agentEnabled: boolean; onRequestTerms: () => void; factorsVersion?: number;
}) {
  const isWeekend = [0, 6].includes(new Date().getDay());
  const [expanded, setExpanded] = useState(false);
  const [factors, setFactors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const factorFields = [
    { key: 'rsi_buy_below', label: 'RSI Buy Below' },
    { key: 'rsi_sell_above', label: 'RSI Sell Above' },
    { key: 'limit_buy_price', label: 'Limit Buy (₹)' },
    { key: 'limit_sell_price', label: 'Limit Sell (₹)' },
    { key: 'min_sentiment_score', label: 'Min Sentiment' },
    { key: 'min_ai_confidence', label: 'Min AI Conf (0-100)' },
    { key: 'take_profit_pct', label: 'Take Profit %' },
    { key: 'stop_loss_pct', label: 'Stop Loss %' },
    { key: 'trailing_stop_pct', label: 'Trailing Stop %' },
    { key: 'fixed_qty', label: 'Fixed Qty (shares)' },
  ];

  const fetchFactors = useCallback(() => {
    axios.get(`/api/trading-config/${userEmail}/factors/${stock.ticker}`)
      .then(r => {
        const data = r.data as Partial<TickerFactorsState>;
        const mapped: Record<string, string> = {};
        factorFields.forEach(f => {
          const v = (data as any)[f.key];
          mapped[f.key] = v != null ? String(v) : '';
        });
        if (data.capital_mode != null) mapped['capital_mode'] = data.capital_mode;
        if (data.capital_pct != null) mapped['capital_pct'] = String(data.capital_pct);
        if (data.capital_fixed != null) mapped['capital_fixed'] = String(data.capital_fixed);
        setFactors(mapped);
      })
      .catch(() => {});
  }, [userEmail, stock.ticker]);

  useEffect(() => {
    if (factorsVersion > 0) fetchFactors();
  }, [factorsVersion, fetchFactors]);

  const toggle = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!agentEnabled) { onRequestTerms(); return; }
    if (!expanded) fetchFactors();
    setExpanded(x => !x);
    setResult(null);
  };

  const save = async (e: React.MouseEvent) => {
    e.stopPropagation();
    setSubmitting(true); setResult(null);
    try {
      const payload: Record<string, number | string | null> = {};
      factorFields.forEach(f => {
        const v = factors[f.key];
        if (v !== undefined && v !== '') payload[f.key] = Number(v);
      });
      if (factors['capital_mode']) {
        payload['capital_mode'] = factors['capital_mode'];
        if (factors['capital_mode'] === 'percentage' && factors['capital_pct'] !== undefined && factors['capital_pct'] !== '') {
          payload['capital_pct'] = Number(factors['capital_pct']);
        }
        if (factors['capital_mode'] === 'fixed' && factors['capital_fixed'] !== undefined && factors['capital_fixed'] !== '') {
          payload['capital_fixed'] = Number(factors['capital_fixed']);
        }
      }
      await axios.put(`/api/trading-config/${userEmail}/factors/${stock.ticker}`, payload);
      setResult('Saved');
      setTimeout(() => { setExpanded(false); setResult(null); }, 1500);
    } catch (err: any) {
      setResult(err?.response?.data?.detail || 'Failed');
    } finally {
      setSubmitting(false);
    }
  };

  const getVal = (key: string) => factors[key] ?? '';
  const setVal = (key: string, val: string) => setFactors(prev => ({ ...prev, [key]: val }));

  return (
    <div onClick={e => e.stopPropagation()}>
      <button onClick={toggle} style={{
        width: '100%', padding: '7px 10px', borderRadius: 8, fontSize: 10, fontWeight: 700,
        display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 5,
        background: agentEnabled ? 'rgba(251,146,60,0.06)' : 'var(--bg-tag)',
        border: `1px dashed ${agentEnabled ? 'rgba(251,146,60,0.25)' : 'var(--border-soft)'}`,
        color: agentEnabled ? C.amber : 'var(--text-muted)',
        cursor: 'pointer', textTransform: 'uppercase' as const, letterSpacing: '0.06em',
        transition: 'all 0.15s',
      }}>
        <Zap size={10} /> {expanded ? 'Close' : 'Trading Factors'}
        {!agentEnabled && <span style={{ fontSize: 8, opacity: 0.6, marginLeft: 2 }}>(enable first)</span>}
        {agentEnabled && isWeekend && <span style={{ fontSize: 8, opacity: 0.6, marginLeft: 2 }}>(paused — weekend)</span>}
      </button>

      {expanded && (
        <div style={{
          marginTop: 6, padding: 10, borderRadius: 10,
          background: 'var(--bg-inner)', border: '1px solid var(--border-soft)',
        }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginBottom: 8 }}>
            {factorFields.map(f => (
              <div key={f.key}>
                <label style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 2, textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>{f.label}</label>
                <input
                  type="number"
                  value={getVal(f.key)}
                  onChange={e => setVal(f.key, e.target.value)}
                  onClick={e => e.stopPropagation()}
                  placeholder=""
                  style={{ ...(css.input as any), width: '100%', borderRadius: 5, padding: '4px 6px', fontSize: 10, outline: 'none', boxSizing: 'border-box' as const }}
                />
              </div>
            ))}
            <div style={{ gridColumn: '1 / -1' }}>
              <label style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 2, textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>Capital Mode</label>
              <select
                value={getVal('capital_mode')}
                onChange={e => setVal('capital_mode', e.target.value)}
                onClick={e => e.stopPropagation()}
                style={{ ...(css.input as any), width: '100%', borderRadius: 5, padding: '4px 6px', fontSize: 10, outline: 'none', boxSizing: 'border-box' as const }}
              >
                <option value="">Select...</option>
                <option value="percentage">% of cash</option>
                <option value="fixed">Fixed (₹)</option>
              </select>
            </div>
            {getVal('capital_mode') === 'percentage' && (
              <div>
                <label style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 2, textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>Capital %</label>
                <input
                  type="number"
                  value={getVal('capital_pct')}
                  onChange={e => setVal('capital_pct', e.target.value)}
                  onClick={e => e.stopPropagation()}
                  placeholder=""
                  style={{ ...(css.input as any), width: '100%', borderRadius: 5, padding: '4px 6px', fontSize: 10, outline: 'none', boxSizing: 'border-box' as const }}
                />
              </div>
            )}
            {getVal('capital_mode') === 'fixed' && (
              <div>
                <label style={{ fontSize: 8, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 2, textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>Amount (₹)</label>
                <input
                  type="number"
                  value={getVal('capital_fixed')}
                  onChange={e => setVal('capital_fixed', e.target.value)}
                  onClick={e => e.stopPropagation()}
                  placeholder=""
                  style={{ ...(css.input as any), width: '100%', borderRadius: 5, padding: '4px 6px', fontSize: 10, outline: 'none', boxSizing: 'border-box' as const }}
                />
              </div>
            )}
          </div>

          <button onClick={save} disabled={submitting} style={{
            width: '100%', padding: '7px 0', borderRadius: 6, fontSize: 10, fontWeight: 700,
            background: 'rgba(251,146,60,0.15)', border: '1px solid rgba(251,146,60,0.35)',
            color: C.amber, cursor: submitting ? 'not-allowed' : 'pointer',
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 4,
          }}>
            {submitting ? <Loader className="animate-spin" size={10} /> : null} Save Factors
          </button>

          {result && (
            <p style={{
              fontSize: 9, fontWeight: 700, margin: '6px 0 0', textAlign: 'center',
              color: result === 'Saved' ? C.green : C.red,
            }}>{result}</p>
          )}
        </div>
      )}
    </div>
  );
}
