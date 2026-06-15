/**
 * MarketOverview.tsx  ->  src/MarketOverview.tsx
 *
 * Shows top-5 gainers and top-5 losers for the NSE today.
 * Backend route is in the comment block at the bottom of this file.
 *
 * Usage in App.tsx -- add after the portfolio grid, before closing wrapper div:
 *   import MarketOverview from './MarketOverview';
 *   ...
 *   <MarketOverview isMarketOpen={isMarketOpen} />
 */

import React, { useEffect, useState, useCallback } from 'react';
import axios from 'axios';
import { TrendingUp, TrendingDown, RefreshCw } from 'lucide-react';

interface MarketMover {
  ticker:     string;
  name:       string;
  price:      number;
  change_pct: number;
  volume:     number;
}
interface MarketOverviewData {
  gainers: MarketMover[];
  losers:  MarketMover[];
  as_of:   string;
}

const css = {
  card  : { background: 'var(--bg-card)',  border: '1px solid var(--border)',      borderRadius: 16, color: 'var(--text-primary)' } as React.CSSProperties,
  inner : { background: 'var(--bg-inner)', border: '1px solid var(--border-soft)', borderRadius: 12, color: 'var(--text-primary)' } as React.CSSProperties,
  muted : { color: 'var(--text-muted)'   } as React.CSSProperties,
  primary : { color: 'var(--accent-primary)' } as React.CSSProperties,
  green : { color: 'var(--accent-green)' } as React.CSSProperties,
  red   : { color: 'var(--accent-red)'   } as React.CSSProperties,
};

function fmtVol(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000)     return `${(n / 1_000).toFixed(0)}K`;
  return String(n);
}

function SkeletonRow() {
  return (
    <div style={{ display: 'flex', alignItems: 'center', padding: '10px 0', gap: 12,
                  borderTop: '1px solid var(--border-soft)' }}>
      <div style={{ width: 80, height: 12, background: 'var(--border-soft)', borderRadius: 6,
                    animation: 'pulse 1.5s ease-in-out infinite' }} />
      <div style={{ flex: 1 }} />
      <div style={{ width: 52, height: 12, background: 'var(--border-soft)', borderRadius: 6,
                    animation: 'pulse 1.5s ease-in-out 0.1s infinite' }} />
      <div style={{ width: 36, height: 12, background: 'var(--border-soft)', borderRadius: 6,
                    animation: 'pulse 1.5s ease-in-out 0.2s infinite' }} />
      <div style={{ width: 56, height: 20, background: 'var(--border-soft)', borderRadius: 8,
                    animation: 'pulse 1.5s ease-in-out 0.3s infinite' }} />
    </div>
  );
}

function MoverRow({ m, isGainer }: { m: MarketMover; isGainer: boolean }) {
  const col  = isGainer ? 'var(--accent-green)' : 'var(--accent-red)';
  const bg   = isGainer ? 'rgba(22,163,74,0.10)' : 'rgba(220,38,38,0.10)';
  const bdr  = isGainer ? 'rgba(22,163,74,0.22)' : 'rgba(220,38,38,0.22)';
  const sign = isGainer ? '+' : '';
  const short = m.ticker.replace('.NS','').replace('.BO','');

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10,
                  padding: '9px 0', borderTop: '1px solid var(--border-soft)' }}>
      <div style={{ minWidth: 90 }}>
        <span style={{ fontSize: 12, fontWeight: 800, letterSpacing: '0.04em',
                       color: 'var(--text-primary)' }}>{short}</span>
        {m.name && m.name !== short && (
          <span style={{ display: 'block', fontSize: 9, ...css.muted, marginTop: 1,
                         whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                         maxWidth: 88 }}>{m.name}</span>
        )}
      </div>
      <div style={{ flex: 1, height: 3, background: 'var(--border-soft)',
                    borderRadius: 99, overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${Math.min(100, Math.abs(m.change_pct) * 10)}%`,
                      background: col, borderRadius: 99, transition: 'width 0.6s ease' }} />
      </div>
      <span style={{ fontSize: 11, fontFamily: 'monospace', fontWeight: 600,
                     color: 'var(--text-primary)', minWidth: 58, textAlign: 'right' }}>
        {'\u20B9'}{m.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
      </span>
      <span style={{ fontSize: 9, ...css.muted, minWidth: 38, textAlign: 'right' }}>
        {fmtVol(m.volume)}
      </span>
      <span style={{ fontSize: 11, fontWeight: 700, padding: '2px 8px', borderRadius: 99,
                     background: bg, color: col, border: `1px solid ${bdr}`,
                     minWidth: 58, textAlign: 'center' }}>
        {sign}{m.change_pct.toFixed(2)}%
      </span>
    </div>
  );
}

function ColHeaders() {
  return (
    <div style={{ display: 'flex', gap: 10, paddingBottom: 4 }}>
      <span style={{ fontSize: 9, ...css.muted, minWidth: 90 }}>TICKER</span>
      <span style={{ flex: 1 }} />
      <span style={{ fontSize: 9, ...css.muted, minWidth: 58, textAlign: 'right' }}>PRICE</span>
      <span style={{ fontSize: 9, ...css.muted, minWidth: 38, textAlign: 'right' }}>VOL</span>
      <span style={{ fontSize: 9, ...css.muted, minWidth: 58, textAlign: 'right' }}>CHG %</span>
    </div>
  );
}

interface Props {
  isMarketOpen?: boolean;
  refreshMs?:    number;
}

export default function MarketOverview({ isMarketOpen = false, refreshMs = 120_000 }: Props) {
  const [data,      setData]      = useState<MarketOverviewData | null>(null);
  const [loading,   setLoading]   = useState(true);
  const [lastFetch, setLastFetch] = useState<Date | null>(null);

  const doFetch = useCallback(async () => {
    setLoading(true);
    try {
      const res = await axios.get<MarketOverviewData>('/api/market-overview');
      setData(res.data);
      setLastFetch(new Date());
    } catch { /* keep stale data */ }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { void doFetch(); }, [doFetch]);

  useEffect(() => {
    if (!isMarketOpen) return;
    const id = setInterval(() => void doFetch(), refreshMs);
    return () => clearInterval(id);
  }, [isMarketOpen, refreshMs, doFetch]);

  const asOf = lastFetch
    ? `Updated ${lastFetch.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}`
    : '';

  return (
    <div style={{ ...css.card, padding: 28, marginTop: 40 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between',
                    alignItems: 'center', marginBottom: 22 }}>
        <div>
          <h2 style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.15em',
                       textTransform: 'uppercase', ...css.primary,
                       margin: '0 0 4px', display: 'flex', alignItems: 'center', gap: 6 }}>
            <TrendingUp size={13} /> MARKET OVERVIEW
          </h2>
          <p style={{ fontSize: 11, ...css.muted, margin: 0 }}>
            Today&apos;s top movers &middot; NSE Nifty 50
            {isMarketOpen && (
              <span style={{ marginLeft: 8, color: 'var(--accent-green)',
                             fontSize: 9, fontWeight: 700, animation: 'pulse 2s infinite' }}>
                &#9679; LIVE
              </span>
            )}
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {asOf && <span style={{ fontSize: 9, ...css.muted }}>{asOf}</span>}
          <button onClick={doFetch} title="Refresh"
            style={{ background: 'var(--bg-tag)', border: '1px solid var(--border-soft)',
                     borderRadius: 8, padding: '5px 8px', cursor: 'pointer',
                     display: 'flex', alignItems: 'center', color: 'var(--text-muted)' }}>
            <RefreshCw size={12}
              style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
          </button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        {/* Gainers */}
        <div style={{ ...css.inner, padding: '14px 18px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
            <TrendingUp size={12} style={css.green} />
            <span style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase',
                           letterSpacing: '0.10em', color: 'var(--accent-green)' }}>
              Top Gainers
            </span>
          </div>
          <ColHeaders />
          {loading && !data
            ? Array.from({ length: 5 }).map((_, i) => <SkeletonRow key={i} />)
            : (data?.gainers ?? []).map(m => <MoverRow key={m.ticker} m={m} isGainer />)}
          {!loading && (data?.gainers ?? []).length === 0 && (
            <p style={{ fontSize: 11, ...css.muted, textAlign: 'center', padding: '16px 0', margin: 0 }}>
              No data yet
            </p>
          )}
        </div>

        {/* Losers */}
        <div style={{ ...css.inner, padding: '14px 18px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
            <TrendingDown size={12} style={css.red} />
            <span style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase',
                           letterSpacing: '0.10em', color: 'var(--accent-red)' }}>
              Top Losers
            </span>
          </div>
          <ColHeaders />
          {loading && !data
            ? Array.from({ length: 5 }).map((_, i) => <SkeletonRow key={i} />)
            : (data?.losers ?? []).map(m => <MoverRow key={m.ticker} m={m} isGainer={false} />)}
          {!loading && (data?.losers ?? []).length === 0 && (
            <p style={{ fontSize: 11, ...css.muted, textAlign: 'center', padding: '16px 0', margin: 0 }}>
              No data yet
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

/*
================================================================================
  BACKEND -- paste this block into main.py (after /api/market-status route)
================================================================================

NIFTY50_TICKERS = [
    "RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS",
    "HINDUNILVR.NS","ITC.NS","SBIN.NS","BHARTIARTL.NS","KOTAKBANK.NS",
    "LT.NS","BAJFINANCE.NS","HCLTECH.NS","ASIANPAINT.NS","AXISBANK.NS",
    "MARUTI.NS","SUNPHARMA.NS","TITAN.NS","ULTRACEMCO.NS","WIPRO.NS",
    "NESTLEIND.NS","POWERGRID.NS","NTPC.NS","ONGC.NS","ADANIENT.NS",
    "JSWSTEEL.NS","TATASTEEL.NS","M&M.NS","TECHM.NS","DIVISLAB.NS",
    "DRREDDY.NS","CIPLA.NS","EICHERMOT.NS","HEROMOTOCO.NS","BAJAJFINSV.NS",
    "TATACONSUM.NS","COALINDIA.NS","BRITANNIA.NS","INDUSINDBK.NS","SBILIFE.NS",
    "APOLLOHOSP.NS","HDFCLIFE.NS","GRASIM.NS","HINDALCO.NS","TATAMOTORS.NS",
    "BPCL.NS","UPL.NS","SHREECEM.NS","LTIM.NS","BAJAJ-AUTO.NS",
]

_overview_cache: dict = {"data": None, "ts": None}
_OVERVIEW_TTL = 120  # seconds

@app.get("/api/market-overview")
def get_market_overview():
    now = datetime.now(timezone.utc)
    if (
        _overview_cache["data"] is not None
        and _overview_cache["ts"] is not None
        and (now - _overview_cache["ts"]).total_seconds() < _OVERVIEW_TTL
    ):
        return _overview_cache["data"]
    try:
        movers = []
        batch = yf.Tickers(" ".join(NIFTY50_TICKERS))
        for sym in NIFTY50_TICKERS:
            try:
                fi    = batch.tickers[sym].fast_info
                price = float(getattr(fi, "last_price",      0) or 0)
                prev  = float(getattr(fi, "previous_close", price) or price)
                vol   = int(getattr(fi,   "three_month_average_volume", 0) or 0)
                if prev == 0 or price == 0:
                    continue
                movers.append({
                    "ticker":     sym,
                    "name":       sym.replace(".NS","").replace(".BO",""),
                    "price":      round(price, 2),
                    "change_pct": round((price - prev) / prev * 100, 2),
                    "volume":     vol,
                })
            except Exception:
                continue
        movers.sort(key=lambda x: x["change_pct"], reverse=True)
        result = {
            "gainers": movers[:5],
            "losers":  movers[-5:][::-1],
            "as_of":   now.isoformat(),
        }
        _overview_cache["data"] = result
        _overview_cache["ts"]   = now
        return result
    except Exception as e:
        print(f"[MarketOverview] error: {e}")
        return {"gainers": [], "losers": [], "as_of": now.isoformat()}

================================================================================
*/