import { Trash, TrendingDown, TrendingUp } from 'lucide-react';
import React from 'react';
import { C, css, mono, pillBadge } from '../theme';
import type { Stock } from '../types';
import { AnalysisButton } from './AnalysisWidgets';
import { TickerFactorForm } from './TradingSetup';

/* ═══════════════════════════════════════════════════════════════════════════
   12. PORTFOLIO CARD
   ─────────────────────────────────────────────────────────────────────────
   Single stock card in the portfolio grid — extracted for clarity.
   ═══════════════════════════════════════════════════════════════════════════ */

export function PortfolioCard({ stock, isAnalysing, onSelect, onAnalyse, onRemove, userEmail, agentEnabled, onRequestTerms, factorsVersion = 0 }: {
  stock: Stock; isAnalysing: boolean;
  onSelect: () => void; onAnalyse: (id: number, e: React.MouseEvent) => void;
  onRemove: (id: number, e: React.MouseEvent) => void;
  userEmail: string; agentEnabled: boolean; onRequestTerms: () => void; factorsVersion?: number;
}) {
  const priceDelta    = stock.prevClose ? ((stock.currentPrice - stock.prevClose) / stock.prevClose) * 100 : 0;
  const totalValue    = stock.currentPrice * stock.qty;
  const totalCost     = stock.buyPrice * stock.qty;
  const tickerPnL     = totalValue - totalCost;
  const tickerPnLPct  = totalCost > 0 ? (tickerPnL / totalCost) * 100 : 0;
  const isTickerProfit = tickerPnL >= 0;

  return (
    <div
      onClick={onSelect}
      className="finvy-card-hover"
      style={{
        position: 'relative', cursor: 'pointer', padding: 20, borderRadius: 18,
        background: C.profitCardBg(stock.isProfit),
        border: `1px solid ${C.profitCardBdr(stock.isProfit)}`,
        transition: 'transform 0.18s, box-shadow 0.18s',
        display: 'flex', flexDirection: 'column',
      }}
      onMouseEnter={e => ((e.currentTarget as HTMLDivElement).style.transform = 'translateY(-3px)')}
      onMouseLeave={e => ((e.currentTarget as HTMLDivElement).style.transform = 'none')}
    >
      {/* Top row: ticker + actions */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
        <div>
          <h2 style={{ fontSize: 24, fontWeight: 900, letterSpacing: '-0.02em', margin: '0 0 2px', ...css.txt }}>
            {stock.ticker.replace('.NS', '').replace('.BO', '')}
          </h2>
          <span style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em', ...css.muted }}>{stock.qty} units</span>
        </div>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <div style={{ padding: 6, borderRadius: '50%', background: stock.isProfit ? 'rgba(22,163,74,0.12)' : 'rgba(220,38,38,0.12)', color: C.profitColor(stock.isProfit), display: 'flex' }}>
            {stock.isProfit ? <TrendingUp size={15} /> : <TrendingDown size={15} />}
          </div>
          <button onClick={e => onRemove(stock.id, e)} style={{ padding: 6, borderRadius: '50%', background: 'var(--bg-tag)', border: '1px solid var(--border-soft)', cursor: 'pointer', ...css.muted, display: 'flex' }}>
            <Trash size={13} />
          </button>
        </div>
      </div>

      {/* Price / Value */}
      <div style={{ ...css.deep, padding: '10px 14px', marginBottom: 10, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
        <div>
          <p style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', ...css.muted, margin: '0 0 4px' }}>Price</p>
          <p style={{ ...mono(16, 600), ...css.txt, margin: 0 }}>₹{stock.currentPrice.toLocaleString()}</p>
          {stock.prevClose && (
            <p style={{ ...mono(10), color: priceDelta >= 0 ? C.green : C.red, margin: '3px 0 0' }}>
              {priceDelta >= 0 ? '▲' : '▼'} {Math.abs(priceDelta).toFixed(2)}%
            </p>
          )}
        </div>
        <div>
          <p style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', ...css.muted, margin: '0 0 4px' }}>Value</p>
          <p style={{ ...mono(16, 600), ...css.txt, margin: 0 }}>₹{totalValue.toLocaleString(undefined, { maximumFractionDigits: 0 })}</p>
          <p style={{ ...mono(10), color: isTickerProfit ? C.green : C.red, margin: '3px 0 0' }}>
            {isTickerProfit ? '+' : ''}₹{tickerPnL.toLocaleString(undefined, { maximumFractionDigits: 0 })}
          </p>
        </div>
      </div>

      {/* P&L + Avg cost row */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', ...css.muted }}>Avg</span>
          <span style={{ ...mono(11, 400), ...css.muted }}>₹{stock.buyPrice.toLocaleString()}</span>
        </div>
        <span style={{
          ...pillBadge(
            isTickerProfit ? 'rgba(22,163,74,0.10)' : 'rgba(220,38,38,0.10)',
            isTickerProfit ? C.green : C.red,
            isTickerProfit ? 'rgba(22,163,74,0.22)' : 'rgba(220,38,38,0.22)',
          ),
          fontSize: 11, fontFamily: 'monospace',
        }}>
          {isTickerProfit ? '+' : ''}{tickerPnLPct.toFixed(2)}%
        </span>
      </div>

      {/* AI targets — flex:1 to push buttons down */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12 }}>
        {stock.horizon_predictions?.length > 0 ? (
          <>
            <span style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', ...css.muted }}>AI Targets</span>
            <div style={{ display: 'flex', gap: 5 }}>
              {stock.horizon_predictions.map(p => {
                const isUp = (p.return_pct ?? 0) >= 0;
                return (
                  <div key={p.horizon} style={{
                    flex: 1, padding: '8px 6px', borderRadius: 10, textAlign: 'center',
                    background: 'var(--bg-inner)', border: '1px solid var(--border-soft)',
                  }}>
                    <div style={{ fontSize: 8, fontWeight: 700, color: 'var(--text-muted)', letterSpacing: '0.06em', marginBottom: 4, textTransform: 'uppercase' }}>{p.label}</div>
                    <div style={{ ...mono(13, 600), color: C.primary, marginBottom: 2 }}>₹{p.price?.toLocaleString()}</div>
                    <div style={{ fontSize: 9, fontWeight: 700, color: isUp ? C.green : C.red }}>
                      {isUp ? '+' : ''}{p.return_pct?.toFixed(1)}%
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end' }}>
            <span style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase', ...css.muted }}>AI Target</span>
            <span style={{ ...mono(15), color: C.amber }}>₹{stock.forecastPrice?.toLocaleString()}</span>
          </div>
        )}
      </div>

      {/* Buttons — always at bottom */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <AnalysisButton stock={stock} isLoading={isAnalysing} onTrigger={onAnalyse} />
        <TickerFactorForm stock={stock} userEmail={userEmail} agentEnabled={agentEnabled} onRequestTerms={onRequestTerms} factorsVersion={factorsVersion} />
      </div>
    </div>
  );
}
