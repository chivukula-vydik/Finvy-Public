import React, { useState, useMemo, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import axios from 'axios';
import {
  AreaChart, Area, ResponsiveContainer, Tooltip,
  LineChart, Line, XAxis, YAxis, CartesianGrid,
} from 'recharts';
import {
  TrendingUp, TrendingDown, Activity, Calendar, X, Zap,
  Search, Loader, PieChart, Layers, Trash, BrainCircuit,
  Monitor, ChevronDown, ChevronUp, Newspaper,
  Shield, BarChart2, Cpu, MessageCircle, Send, Eye,
  ArrowUpCircle, ArrowDownCircle, Target, ShieldAlert, ShoppingCart,
  Bell, CheckCircle, XCircle, Wallet, Clock, Crosshair, Info,
} from 'lucide-react';

import OnboardingFlow from './OnboardingFlow';
import ProfileModal   from './Profilemodal';
import { useMarketPolling } from './Usemarketpolling';
import MarketOverview from './Marketoverview';
import LandingPage    from './landingpage';

axios.defaults.baseURL = '';


/* ═══════════════════════════════════════════════════════════════════════════
   1. THEME INJECTION
   ─────────────────────────────────────────────────────────────────────────
   Injects CSS custom properties for dark/light modes exactly once.
   ═══════════════════════════════════════════════════════════════════════════ */

const THEME_STYLE_ID = 'finvy-theme';

function injectThemeOnce() {
  if (document.getElementById(THEME_STYLE_ID)) return;

  const s   = document.createElement('style');
  s.id      = THEME_STYLE_ID;
  s.textContent = `
    /* ── Dark palette (default) ───────────────────────────── */
    :root {
      --bg-page        : #0a0a0f;
      --bg-card        : rgba(255,255,255,0.05);
      --bg-card-profit : rgba(34,197,94,0.08);
      --bg-card-loss   : rgba(239,68,68,0.08);
      --bg-inner       : rgba(255,255,255,0.04);
      --bg-sunken      : rgba(0,0,0,0.40);
      --bg-deep        : rgba(0,0,0,0.35);
      --bg-input       : rgba(0,0,0,0.40);
      --bg-modal       : #0f0f17;
      --bg-modal-hdr   : rgba(0,0,0,0.50);
      --bg-dropdown    : #111118;
      --bg-tag         : rgba(255,255,255,0.07);

      --border         : rgba(255,255,255,0.10);
      --border-soft    : rgba(255,255,255,0.06);
      --border-profit  : rgba(34,197,94,0.25);
      --border-loss    : rgba(239,68,68,0.25);

      --text-primary   : #f0f0f8;
      --text-secondary : rgba(240,240,248,0.72);
      --text-muted     : rgba(240,240,248,0.45);
      --text-faint     : rgba(240,240,248,0.22);

      --accent-primary    : #4ade80;
      --accent-green   : #4ade80;
      --accent-red     : #f87171;
      --accent-yellow  : #facc15;
      --accent-amber   : #fb923c;

      --chart-grid     : rgba(255,255,255,0.06);
      --chart-axis     : rgba(255,255,255,0.30);
      --tooltip-bg     : #0f0f17;

      --scrollbar-track: rgba(255,255,255,0.04);
      --scrollbar-thumb: rgba(255,255,255,0.12);

      --chat-user-bg   : rgba(74,222,128,0.18);
      --chat-user-text : #bbf7d0;
      --chat-ai-bg     : rgba(255,255,255,0.06);
      --chat-ai-text   : rgba(240,240,248,0.80);
    }

    /* ── Light palette ────────────────────────────────────── */
    html.light {
      --bg-page        : #f0f2f8;
      --bg-card        : #ffffff;
      --bg-card-profit : #f0faf4;
      --bg-card-loss   : #fff4f4;
      --bg-inner       : #f7f8fc;
      --bg-sunken      : #eef0f6;
      --bg-deep        : #e8ebf4;
      --bg-input       : #ffffff;
      --bg-modal       : #ffffff;
      --bg-modal-hdr   : #f7f8fc;
      --bg-dropdown    : #ffffff;
      --bg-tag         : #eef0f7;

      --border         : rgba(30,40,100,0.12);
      --border-soft    : rgba(30,40,100,0.07);
      --border-profit  : rgba(22,163,74,0.30);
      --border-loss    : rgba(220,38,38,0.25);

      --text-primary   : #111827;
      --text-secondary : #374151;
      --text-muted     : #6b7280;
      --text-faint     : #9ca3af;

      --accent-primary    : #16a34a;
      --accent-green   : #16a34a;
      --accent-red     : #dc2626;
      --accent-yellow  : #ca8a04;
      --accent-amber   : #c2410c;

      --chart-grid     : rgba(30,40,100,0.08);
      --chart-axis     : #9ca3af;
      --tooltip-bg     : #ffffff;

      --scrollbar-track: rgba(30,40,100,0.05);
      --scrollbar-thumb: rgba(30,40,100,0.18);

      --chat-user-bg   : #16a34a;
      --chat-user-text : #ffffff;
      --chat-ai-bg     : #f1f5f9;
      --chat-ai-text   : #1e293b;
    }

    /* ── Resets & global ──────────────────────────────────── */
    *, *::before, *::after { box-sizing: border-box; }
    body {
      background: var(--bg-page) !important;
      color: var(--text-primary) !important;
      transition: background 0.3s, color 0.3s;
      margin: 0;
    }

    ::-webkit-scrollbar            { width: 5px; height: 5px; }
    ::-webkit-scrollbar-track      { background: var(--scrollbar-track); }
    ::-webkit-scrollbar-thumb      { background: var(--scrollbar-thumb); border-radius: 3px; }

    .finvy-chart .recharts-cartesian-grid-horizontal line,
    .finvy-chart .recharts-cartesian-grid-vertical   line { stroke: var(--chart-grid) !important; }
    .finvy-chart .recharts-xAxis line,
    .finvy-chart .recharts-yAxis line                     { stroke: var(--chart-axis) !important; }
    .finvy-chart .recharts-xAxis .recharts-text,
    .finvy-chart .recharts-yAxis .recharts-text           { fill: var(--chart-axis) !important; }

    @keyframes pulse  { 0%,100%{opacity:1} 50%{opacity:.4} }
    @keyframes bounce { 0%,100%{transform:translateY(0)} 50%{transform:translateY(-4px)} }
    @keyframes spin   { to{transform:rotate(360deg)} }
    .animate-spin { animation: spin 1s linear infinite; }

    html.light .finvy-card-hover:hover {
      box-shadow: 0 8px 32px rgba(30,40,100,0.12) !important;
    }
    html.light .finvy-modal-backdrop {
      background: rgba(15,20,60,0.55) !important;
    }

    /* ── Metric tooltip ───────────────────────────────────── */
    .metric-tooltip-wrapper {
      position: relative;
      display: inline-flex;
      align-items: center;
    }
    .metric-tooltip-popup {
      position: absolute;
      bottom: calc(100% + 8px);
      left: 50%;
      transform: translateX(-50%);
      background: var(--bg-modal);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px 12px;
      font-size: 11px;
      line-height: 1.5;
      color: var(--text-secondary);
      z-index: 9999;
      box-shadow: 0 8px 24px rgba(0,0,0,0.25);
      pointer-events: none;
      max-width: 220px;
      white-space: normal;
      text-align: center;
    }
    .metric-tooltip-popup::after {
      content: '';
      position: absolute;
      top: 100%;
      left: 50%;
      transform: translateX(-50%);
      border: 5px solid transparent;
      border-top-color: var(--border);
    }
  `;
  document.head.appendChild(s);
}

injectThemeOnce();


/* ═══════════════════════════════════════════════════════════════════════════
   2. STYLE TOKENS
   ─────────────────────────────────────────────────────────────────────────
   Reusable style shorthands keyed to CSS variables.
   ═══════════════════════════════════════════════════════════════════════════ */

type CSS = React.CSSProperties;

const css = {
  page   : { background: 'var(--bg-page)',    color: 'var(--text-primary)' }   as CSS,
  card   : { background: 'var(--bg-card)',    border: '1px solid var(--border)',      borderRadius: 16, color: 'var(--text-primary)' } as CSS,
  inner  : { background: 'var(--bg-inner)',   border: '1px solid var(--border-soft)', borderRadius: 12, color: 'var(--text-primary)' } as CSS,
  sunken : { background: 'var(--bg-sunken)',  border: '1px solid var(--border-soft)', borderRadius: 12, color: 'var(--text-primary)' } as CSS,
  deep   : { background: 'var(--bg-deep)',    border: '1px solid var(--border-soft)', borderRadius: 10, color: 'var(--text-primary)' } as CSS,
  modal  : { background: 'var(--bg-modal)',   border: '1px solid var(--border)',      borderRadius: 24, color: 'var(--text-primary)' } as CSS,
  mhdr   : { background: 'var(--bg-modal-hdr)', borderBottom: '1px solid var(--border-soft)' } as CSS,
  input  : { background: 'var(--bg-input)',   border: '1px solid var(--border)', color: 'var(--text-primary)' } as CSS,
  txt    : { color: 'var(--text-primary)' }    as CSS,
  sec    : { color: 'var(--text-secondary)' }  as CSS,
  muted  : { color: 'var(--text-muted)' }      as CSS,
  faint  : { color: 'var(--text-faint)' }      as CSS,
  tooltip: { backgroundColor: 'var(--tooltip-bg)', border: '1px solid var(--border)', color: 'var(--text-primary)', borderRadius: 8, fontSize: 12 } as CSS,
  primary: { color: 'var(--accent-primary)' }  as CSS,
  green  : { color: 'var(--accent-green)' }    as CSS,
  red    : { color: 'var(--accent-red)' }      as CSS,
  yellow : { color: 'var(--accent-yellow)' }   as CSS,
  amber  : { color: 'var(--accent-amber)' }    as CSS,
};


/* ═══════════════════════════════════════════════════════════════════════════
   3. COLOR HELPERS
   ═══════════════════════════════════════════════════════════════════════════ */

const C = {
  green  : 'var(--accent-green)',
  red    : 'var(--accent-red)',
  yellow : 'var(--accent-yellow)',
  primary: 'var(--accent-primary)',
  amber  : 'var(--accent-amber)',

  /** Red when high, green when low, yellow in between. */
  triColor:    (val: number, lo: number, hi: number) =>
    val > hi ? 'var(--accent-red)' : val < lo ? 'var(--accent-green)' : 'var(--accent-yellow)',

  /** Inverted: green when high, red when low. */
  triColorInv: (val: number, lo: number, hi: number) =>
    val > hi ? 'var(--accent-green)' : val < lo ? 'var(--accent-red)' : 'var(--accent-yellow)',

  profitColor:    (up: boolean) => up ? 'var(--accent-green)' : 'var(--accent-red)',
  sentColor:      (s: number)   => s > 0.1 ? 'var(--accent-green)' : s < -0.1 ? 'var(--accent-red)' : 'var(--text-muted)',
  headDot:        (s: number)   => s > 0.05 ? 'var(--accent-green)' : s < -0.05 ? 'var(--accent-red)' : 'var(--text-muted)',
  profitCardBg:   (up: boolean) => up ? 'var(--bg-card-profit)' : 'var(--bg-card-loss)',
  profitCardBdr:  (up: boolean) => up ? 'var(--border-profit)' : 'var(--border-loss)',
};


/* ═══════════════════════════════════════════════════════════════════════════
   4. SHARED MICRO-STYLE FACTORIES
   ─────────────────────────────────────────────────────────────────────────
   Tiny helpers that return inline styles used in many places.
   ═══════════════════════════════════════════════════════════════════════════ */

/** Section heading: all-caps 10 px muted with optional icon. */
const sectionHead: CSS = {
  fontSize: 10, fontWeight: 700, textTransform: 'uppercase',
  letterSpacing: '0.1em', ...css.muted, margin: 0,
  display: 'flex', alignItems: 'center', gap: 6,
};

/** Pill badge (signal, P&L, etc.). */
const pillBadge = (bg: string, fg: string, bdr: string): CSS => ({
  fontSize: 10, fontWeight: 700, padding: '2px 8px', borderRadius: 99,
  background: bg, color: fg, border: `1px solid ${bdr}`,
  letterSpacing: '0.06em', textTransform: 'uppercase' as const,
});

/** Monospace number. */
const mono = (size = 13, weight = 700): CSS => ({
  fontSize: size, fontFamily: 'monospace', fontWeight: weight,
});


/* ═══════════════════════════════════════════════════════════════════════════
   5. TYPES
   ═══════════════════════════════════════════════════════════════════════════ */

interface HistoryPoint    { date: string; price: number; predicted?: number | null; }
interface ComparisonPoint { date: string; stockVal: number; marketVal: number; }
interface Headline        { title: string; score: number; date: string; }
interface ChatMsg         { role: 'user' | 'assistant'; content: string; sources?: any[]; }
interface RagStatus       { ready: boolean; chunks: number; reason: string; qdrant_cloud: boolean; }

interface HorizonPrediction {
  horizon: '1d' | '5d';
  label: 'EOD' | '1 Week';
  price: number;
  return_pct: number;
  upper: number | null;
  lower: number | null;
  signal: string;
  uncertainty_pct: number | null;
}

interface Stock {
  id: number; ticker: string; qty: number; buyPrice: number; buyDate: string | null;
  currentPrice: number; prevClose: number | null; forecastPrice: number; isProfit: boolean;
  newsReason: string; newsHeadlines: Headline[]; aiReasonLog: string; sentimentScore: number;
  reviewDate: string; history: HistoryPoint[]; comparisonData: ComparisonPoint[];
  canAnalyze: boolean; secondsRemaining: number; lastAnalyzedAt: string | null;
  beta: number | null; rsi: number | null; sharpe_proxy: number | null;
  ai_confidence: number | null; volume_buy_pct: number | null;

  preferred_horizons:    ('1d' | '5d')[];
  horizon_predictions:   HorizonPrediction[];
  primary_horizon:       '1d' | '5d';
  primary_horizon_label: 'EOD' | '1 Week';

  preferred_horizon: '1d' | '5d';
  horizon_label:     'EOD' | '1 Week';
  lstm_prediction_level3: number | null;
  prediction_return_pct:  number | null;
  prediction_upper:       number | null;
  prediction_lower:       number | null;
  prediction_signal:      string | null;
  uncertainty_pct:        number | null;
}

interface ConditionalOrder {
  id: number; ticker: string; order_type: string;
  trigger_price: number; qty: number; status: string;
  paired_id: number | null; notes: string | null; created_via: string;
  created_at: string | null; triggered_at: string | null;
  trigger_price_actual: number | null; pnl: number | null;
}

interface TradingConfigState {
  is_configured: boolean;
  virtual_cash: number;
  initial_cash: number;
  authorized_tickers: string[];
  max_concurrent_trades: number;
  terms_accepted_at: string | null;
  last_review_at: string | null;
}

interface TickerFactorsState {
  rsi_buy_below: number | null;
  rsi_sell_above: number | null;
  limit_buy_price: number | null;
  limit_sell_price: number | null;
  min_sentiment_score: number | null;
  min_ai_confidence: number | null;
  take_profit_pct: number | null;
  stop_loss_pct: number | null;
  trailing_stop_pct: number | null;
  capital_mode: string | null;
  capital_pct: number | null;
  capital_fixed: number | null;
  fixed_qty: number | null;
}

interface InsiderResult {
  ticker: string;
  current_price: number;
  news_text: string;
  sentiment_score: number;
  sentiment_label: string;
  finbert_confidence: number;
  scored_by: string;
  user_weight: number;
  predictions: Record<string, {
    label: string; price: number; return_pct: number;
    upper: number; lower: number; signal: string;
    decay_factor: number; weight_applied: number;
  }>;
}


/* ═══════════════════════════════════════════════════════════════════════════
   6. METRIC TOOLTIP
   ═══════════════════════════════════════════════════════════════════════════ */

const METRIC_EXPLANATIONS: Record<string, string> = {
  Beta:            'Measures how much this stock moves vs the market. >1 = more volatile, <1 = more stable.',
  RSI:             'Relative Strength Index. >70 means possibly overbought (may fall), <30 means possibly oversold (may rise).',
  Sharpe:          'Risk-adjusted return. Higher is better. Negative means returns don\'t justify the risk.',
  'AI Conf.':      'How confident the AI model is in its prediction. Higher % = stronger signal.',
  'AI Confidence': 'How confident the AI model is in its prediction. Higher % = stronger signal.',
  LSTM:            'Long Short-Term Memory neural network prediction — AI-forecasted price for your trading horizon.',
  Volume:          'Estimated split between buy and sell orders in real time. More buys = upward pressure.',
  Sentiment:       'News sentiment score from Gemini AI. Positive = bullish news, Negative = bearish.',
};

function MetricTooltip({ label }: { label: string }) {
  const [visible, setVisible] = useState(false);
  const tip = METRIC_EXPLANATIONS[label];
  if (!tip) return null;

  return (
    <span
      className="metric-tooltip-wrapper"
      style={{ marginLeft: 4, cursor: 'help' }}
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
    >
      <Eye size={10} style={{ color: 'var(--text-faint)', verticalAlign: 'middle' }} />
      {visible && <span className="metric-tooltip-popup">{tip}</span>}
    </span>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   7. HOOKS
   ═══════════════════════════════════════════════════════════════════════════ */

function useCooldownTimer(stock: Stock) {
  const [secondsLeft, setSecondsLeft] = useState(stock.secondsRemaining);

  useEffect(() => { setSecondsLeft(stock.secondsRemaining); }, [stock.id, stock.secondsRemaining]);

  useEffect(() => {
    if (secondsLeft <= 0) return;
    const id = setInterval(() => setSecondsLeft(s => Math.max(0, s - 1)), 1000);
    return () => clearInterval(id);
  }, [secondsLeft]);

  const canFire = secondsLeft <= 0;
  const label   = canFire
    ? null
    : `${String(Math.floor(secondsLeft / 60)).padStart(2, '0')}:${String(secondsLeft % 60).padStart(2, '0')}`;

  return { canFire, label };
}

/** Manages portfolio fetch + market status fetch, returning to parent. */
function usePortfolio(authed: boolean, userEmail: string, selectedStockId: number | null) {
  const [portfolio,     setPortfolio]     = useState<Stock[]>([]);
  const [marketIndices, setMarketIndices] = useState<any[]>([]);

  const fetchMarket = useCallback(async () => {
    try { setMarketIndices((await axios.get('/api/market-status')).data); } catch { /* noop */ }
  }, []);

  const fetchPortfolio = useCallback(async (email: string) => {
    try { setPortfolio((await axios.get(`/api/portfolio/${email}`)).data); }
    catch { /* noop */ }
  }, []);

  const { isMarketOpen, nextEventLabel } = useMarketPolling({
    intervalMs:   90_000,
    fetchOnMount: true,
    onTick: async () => {
      if (!authed || !userEmail) return;
      await Promise.all([fetchMarket(), fetchPortfolio(userEmail)]);
    },
  });

  useEffect(() => {
    if (authed && userEmail) {
      fetchMarket();
      fetchPortfolio(userEmail);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed, userEmail]);

  // Keep selectedStock in sync after portfolio refresh
  const selectedStock = useMemo(
    () => (selectedStockId ? portfolio.find(s => s.id === selectedStockId) ?? null : null),
    [portfolio, selectedStockId],
  );

  return { portfolio, setPortfolio, marketIndices, isMarketOpen, nextEventLabel, fetchPortfolio, selectedStock };
}


/* ═══════════════════════════════════════════════════════════════════════════
   8. SUB-COMPONENTS  —  Analysis / Signal / LSTM / Risk / Insider / Volume / RLHF
   ═══════════════════════════════════════════════════════════════════════════ */

/* ── AnalysisButton ──────────────────────────────────────────────────────── */

function AnalysisButton({ stock, isLoading, onTrigger }: {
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

function LSTMPredictionStack({ stock }: { stock: Stock }) {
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

function RiskPanel({ stock }: { stock: Stock }) {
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


/* ── InsiderInfoPanel ────────────────────────────────────────────────────── */

const INSIDER_EXAMPLES = [
  'Company just won a ₹2000cr government contract',
  'Promoter sold 3% stake in open market yesterday',
  'Management gave strong Q3 guidance in analyst call',
  'Major institutional investor filed for stake reduction',
];

const INSIDER_HORIZON_ORDER = ['1d', '5d'];
const INSIDER_HORIZON_COLORS: Record<string, string> = { '1d': C.green, '5d': C.yellow };

function InsiderInfoPanel({ stock, userEmail }: { stock: Stock; userEmail: string }) {
  const [newsText, setNewsText] = useState('');
  const [loading,  setLoading]  = useState(false);
  const [result,   setResult]   = useState<InsiderResult | null>(null);
  const [error,    setError]    = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { setResult(null); setError(''); setNewsText(''); }, [stock.id]);

  const charCount = newsText.trim().length;
  const canSubmit = charCount >= 10 && !loading;

  const handleSubmit = async () => {
    if (!canSubmit) return;
    setLoading(true); setError(''); setResult(null);
    try {
      const res = await axios.post(
        `/api/portfolio/${userEmail}/insider-prediction/${stock.id}`,
        { ticker: stock.ticker, news_text: newsText.trim() },
      );
      setResult(res.data);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Could not process your information.');
    } finally {
      setLoading(false);
    }
  };

  const sentimentColor = (score: number) =>
    score > 0.1 ? C.green : score < -0.1 ? C.red : 'var(--text-muted)';

  return (
    <div style={{ ...css.inner, padding: 16, borderColor: 'rgba(139,92,246,0.30)' }}>

      {/* Header */}
      <div style={{ marginBottom: 12 }}>
        <h4 style={{ ...sectionHead, color: '#a78bfa', marginBottom: 4 }}>
          <BrainCircuit size={12} /> WHAT DO YOU KNOW?
        </h4>
        <p style={{ fontSize: 10, ...css.muted, margin: 0, lineHeight: 1.5 }}>
          Got news, insider context, or a gut read? Type it below — the model
          will factor your information into the price prediction.
        </p>
      </div>

      {/* Example prompts */}
      {!result && !newsText && (
        <div style={{ marginBottom: 10, display: 'flex', flexDirection: 'column', gap: 5 }}>
          {INSIDER_EXAMPLES.map(ex => (
            <button
              key={ex}
              onClick={() => { setNewsText(ex); textareaRef.current?.focus(); }}
              style={{
                textAlign: 'left', fontSize: 10, padding: '6px 10px', borderRadius: 8,
                cursor: 'pointer', transition: 'all 0.12s',
                background: 'var(--bg-tag)', border: '1px solid var(--border-soft)',
                color: 'var(--text-secondary)', fontFamily: 'inherit',
              }}
              onMouseEnter={e => (e.currentTarget.style.borderColor = 'rgba(139,92,246,0.35)')}
              onMouseLeave={e => (e.currentTarget.style.borderColor = 'var(--border-soft)')}
            >
              {ex}
            </button>
          ))}
        </div>
      )}

      {/* Textarea */}
      <div style={{ position: 'relative', marginBottom: 10 }}>
        <textarea
          ref={textareaRef}
          value={newsText}
          onChange={e => { setNewsText(e.target.value); setResult(null); setError(''); }}
          onKeyDown={e => { if (e.key === 'Enter' && e.ctrlKey) handleSubmit(); }}
          placeholder="Describe what you know about this stock…"
          rows={3}
          style={{
            ...css.input, width: '100%', padding: '10px 12px', fontSize: 12,
            borderRadius: 10, outline: 'none', resize: 'none', fontFamily: 'inherit',
            lineHeight: 1.55, transition: 'border-color 0.15s',
            borderColor: newsText.length > 0 ? 'rgba(139,92,246,0.35)' : 'var(--border)',
          }}
        />
        <span style={{ position: 'absolute', bottom: 8, right: 10, fontSize: 9, color: charCount < 10 ? C.red : 'var(--text-faint)' }}>
          {charCount} chars {charCount < 10 && charCount > 0 ? '(too short)' : ''}
        </span>
      </div>

      {/* Submit */}
      <button
        onClick={handleSubmit}
        disabled={!canSubmit}
        style={{
          width: '100%', padding: '9px 0', borderRadius: 10,
          fontSize: 12, fontWeight: 700, fontFamily: 'inherit',
          cursor: canSubmit ? 'pointer' : 'not-allowed',
          transition: 'all 0.15s', opacity: canSubmit ? 1 : 0.5,
          background: canSubmit ? 'rgba(139,92,246,0.14)' : 'var(--bg-tag)',
          color:      canSubmit ? '#a78bfa' : 'var(--text-faint)',
          border: `1px solid ${canSubmit ? 'rgba(139,92,246,0.35)' : 'var(--border-soft)'}`,
          display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
        }}
      >
        {loading
          ? <><Loader className="animate-spin" size={13} /> Analysing with Gemini…</>
          : <><BrainCircuit size={13} /> Get prediction based on my info</>}
      </button>

      {error && <p style={{ fontSize: 11, color: C.red, marginTop: 8, textAlign: 'center' }}>{error}</p>}

      {/* ── Results ── */}
      {result && (
        <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border-soft)' }}>

          {/* Gemini verdict */}
          <div style={{ ...css.deep, padding: '10px 14px', marginBottom: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 3 }}>
                <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.08em', margin: 0 }}>Scored by</p>
                <span style={{
                  fontSize: 9, padding: '1px 6px', borderRadius: 4, fontWeight: 700,
                  background: result.scored_by === 'keyword-heuristic'
                    ? 'rgba(234,179,8,0.12)' : 'rgba(139,92,246,0.12)',
                  color: result.scored_by === 'keyword-heuristic'
                    ? '#ca8a04' : '#a78bfa',
                  border: `1px solid ${result.scored_by === 'keyword-heuristic' ? 'rgba(234,179,8,0.25)' : 'rgba(139,92,246,0.25)'}`,
                }}>
                  {result.scored_by === 'keyword-heuristic' ? 'KEYWORD FALLBACK' : result.scored_by.toUpperCase()}
                </span>
              </div>
              <p style={{ fontSize: 13, fontWeight: 700, color: sentimentColor(result.sentiment_score), margin: 0 }}>
                {result.sentiment_label}
                <span style={{ ...mono(10, 400), marginLeft: 6, ...css.muted }}>
                  score {result.sentiment_score > 0 ? '+' : ''}{result.sentiment_score.toFixed(3)}
                </span>
              </p>
            </div>
            <div style={{ textAlign: 'right' }}>
              <p style={{ fontSize: 9, ...css.muted, margin: '0 0 3px' }}>Model confidence</p>
              <p style={{ ...mono(13), ...css.primary, margin: 0 }}>{Math.round(result.finbert_confidence * 100)}%</p>
            </div>
          </div>

          {/* Per-horizon adjusted predictions */}
          <p style={{ fontSize: 9, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 8 }}>
            Adjusted price targets
          </p>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
            {INSIDER_HORIZON_ORDER.map(hKey => {
              const h = result.predictions[hKey];
              if (!h) return null;
              const isUp   = h.return_pct >= 0;
              const retCol = isUp ? C.green : C.red;
              const hCol   = INSIDER_HORIZON_COLORS[hKey];

              return (
                <div key={hKey} style={{ ...css.deep, padding: '10px 14px', borderLeft: `2px solid ${hCol}` }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 3 }}>
                        <span style={{ ...mono(10, 700), color: hCol }}>{h.label}</span>
                        <span style={{
                          ...pillBadge(
                            isUp ? 'rgba(22,163,74,0.10)' : 'rgba(220,38,38,0.10)',
                            retCol,
                            isUp ? 'rgba(22,163,74,0.22)' : 'rgba(220,38,38,0.22)',
                          ),
                          fontSize: 9, padding: '1px 6px', borderRadius: 4,
                        }}>
                          {h.signal.toUpperCase()}
                        </span>
                      </div>
                      <p style={{ fontSize: 9, ...css.muted, margin: 0 }}>
                        Your info weighted at {h.weight_applied}%
                        {hKey !== '1d' && <span style={css.faint}> (decay ×{h.decay_factor})</span>}
                      </p>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <p style={{ ...mono(16), ...css.primary, margin: '0 0 2px' }}>₹{h.price}</p>
                      <p style={{ ...mono(10), color: retCol, margin: 0 }}>{isUp ? '+' : ''}{h.return_pct}%</p>
                    </div>
                  </div>

                  {/* Confidence band */}
                  <div style={{ marginTop: 8 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 9, ...css.muted, marginBottom: 3 }}>
                      <span>₹{h.lower}</span>
                      <span>confidence band</span>
                      <span>₹{h.upper}</span>
                    </div>
                    <div style={{ height: 3, background: 'var(--border-soft)', borderRadius: 99, overflow: 'hidden', position: 'relative' }}>
                      <div style={{ position: 'absolute', inset: '0 20%', background: `linear-gradient(to right, ${C.red}44, ${hCol}, ${C.green}44)`, borderRadius: 99 }} />
                      <div style={{ position: 'absolute', top: 0, bottom: 0, left: '50%', width: 2, background: hCol, transform: 'translateX(-50%)' }} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Decay callout */}
          <div style={{ ...css.deep, padding: '8px 12px', marginTop: 10, display: 'flex', gap: 8, alignItems: 'flex-start' }}>
            <Info size={14} style={{ flexShrink: 0, color: C.primary, opacity: 0.7 }} />
            <p style={{ fontSize: 10, ...css.muted, margin: 0, lineHeight: 1.55 }}>
              Your information has the most impact on the <strong style={{ color: C.primary }}>EOD</strong> target.
              The 1-week target is less influenced — the model
              assumes your news gets priced in quickly.
            </p>
          </div>

          {/* Reset */}
          <button
            onClick={() => { setResult(null); setNewsText(''); }}
            style={{
              marginTop: 10, width: '100%', padding: '7px 0', fontSize: 10,
              borderRadius: 8, background: 'none', cursor: 'pointer',
              border: '1px solid var(--border-soft)', color: 'var(--text-faint)', fontFamily: 'inherit',
              transition: 'all 0.12s',
            }}
            onMouseEnter={e => (e.currentTarget.style.color = 'var(--text-muted)')}
            onMouseLeave={e => (e.currentTarget.style.color = 'var(--text-faint)')}
          >
            Try different information
          </button>
        </div>
      )}
    </div>
  );
}


/* ── VolumeBuySellBar ────────────────────────────────────────────────────── */

function VolumeBuySellBar({ stock }: { stock: Stock }) {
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


/* ── RLHFPanel ───────────────────────────────────────────────────────────── */

const RLHF_OPTIONS = [
  { key: 'TOO_HIGH', label: '↑ Too High', activeBg: 'rgba(220,38,38,0.12)',  activeBdr: 'rgba(220,38,38,0.40)',  activeCol: C.red },
  { key: 'FAIR',     label: '✓ Fair',     activeBg: 'rgba(22,163,74,0.12)',  activeBdr: 'rgba(22,163,74,0.40)',  activeCol: C.green },
  { key: 'TOO_LOW',  label: '↓ Too Low',  activeBg: 'rgba(202,138,4,0.12)', activeBdr: 'rgba(202,138,4,0.40)', activeCol: C.yellow },
];

function RLHFPanel({ stock, onFeedback }: {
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


/* ═══════════════════════════════════════════════════════════════════════════
   9. AGENT CHAT PANEL (LangGraph-powered)
   ═══════════════════════════════════════════════════════════════════════════ */

function OrderBadge({ type }: { type: string }) {
  const cfg: Record<string, { icon: React.ReactNode; bg: string; border: string; color: string; label: string }> = {
    stop_loss:   { icon: <ShieldAlert size={9} />, bg: 'rgba(239,68,68,0.12)', border: 'rgba(239,68,68,0.30)', color: C.red,   label: 'Stop Loss' },
    target_sell: { icon: <Target size={9} />,      bg: 'rgba(22,163,74,0.12)', border: 'rgba(22,163,74,0.30)', color: C.green, label: 'Target' },
    limit_buy:   { icon: <ShoppingCart size={9} />, bg: 'rgba(251,146,60,0.12)', border: 'rgba(251,146,60,0.30)', color: C.amber, label: 'Limit Buy' },
  };
  const c = cfg[type] || cfg.stop_loss;
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 3, fontSize: 9, fontWeight: 700, padding: '2px 7px', borderRadius: 99, background: c.bg, border: `1px solid ${c.border}`, color: c.color }}>
      {c.icon} {c.label}
    </span>
  );
}

function ActiveOrdersBar({ orders, onCancel }: { orders: ConditionalOrder[]; onCancel: (id: number) => void }) {
  const [confirmId, setConfirmId] = useState<number | null>(null);

  useEffect(() => {
    if (confirmId == null) return;
    const t = setTimeout(() => setConfirmId(null), 5000);
    return () => clearTimeout(t);
  }, [confirmId]);

  if (!orders.length) return null;
  return (
    <div style={{ padding: '6px 12px', borderBottom: '1px solid var(--border-soft)', background: 'var(--bg-inner)', maxHeight: 120, overflowY: 'auto' }}>
      <p style={{ fontSize: 8, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.1em', ...css.muted as any, margin: '0 0 4px' }}>
        <Bell size={8} /> Active Orders ({orders.length})
      </p>
      {orders.map(o => (
        <div key={o.id} style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '3px 0', fontSize: 10 }}>
          <OrderBadge type={o.order_type} />
          <span style={css.txt as any}>{o.qty}x @ ₹{o.trigger_price}</span>
          {confirmId === o.id ? (
            <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 4 }}>
              <span style={{ fontSize: 9, color: C.red, fontWeight: 700 }}>Cancel?</span>
              <button onClick={() => { onCancel(o.id); setConfirmId(null); }} style={{
                background: 'rgba(239,68,68,0.15)', border: '1px solid rgba(239,68,68,0.30)',
                borderRadius: 4, padding: '1px 6px', fontSize: 9, fontWeight: 700,
                color: C.red, cursor: 'pointer',
              }}>Yes</button>
              <button onClick={() => setConfirmId(null)} style={{
                background: 'var(--bg-tag)', border: '1px solid var(--border-soft)',
                borderRadius: 4, padding: '1px 6px', fontSize: 9, fontWeight: 700,
                color: 'var(--text-muted)', cursor: 'pointer',
              }}>No</button>
            </div>
          ) : (
            <button onClick={() => setConfirmId(o.id)} style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', padding: 2 }} title="Cancel order">
              <XCircle size={11} style={{ color: 'var(--text-muted)' }} />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

function AgentChatPanel({ stock, userEmail, onPortfolioChanged, onFactorsChanged }: { stock: Stock; userEmail: string; onPortfolioChanged?: () => void; onFactorsChanged?: () => void }) {
  const [open,          setOpen]          = useState(false);
  const [ragStatus,     setRagStatus]     = useState<RagStatus | null>(null);
  const [history,       setHistory]       = useState<ChatMsg[]>([]);
  const [orders,        setOrders]        = useState<ConditionalOrder[]>([]);
  const [input,         setInput]         = useState('');
  const [loading,       setLoading]       = useState(false);
  const [statusLoading, setStatusLoading] = useState(true);
  const [tab,           setTab]           = useState<'chat' | 'orders'>('chat');
  const chatEndRef = useRef<HTMLDivElement>(null);

  const tickerShort = stock.ticker.replace('.NS', '').replace('.BO', '');

  useEffect(() => {
    setOpen(false); setHistory([]); setInput(''); setRagStatus(null); setStatusLoading(true); setTab('chat');
    axios.get(`/api/rag/status/${stock.ticker}`)
      .then(r => setRagStatus(r.data))
      .catch(() => setRagStatus({ ready: false, chunks: 0, reason: 'unreachable', qdrant_cloud: false }))
      .finally(() => setStatusLoading(false));
    fetchOrders();
  }, [stock.id, stock.ticker]);

  useEffect(() => {
    if (ragStatus?.ready) return;
    const id = setInterval(() => {
      axios.get(`/api/rag/status/${stock.ticker}`).then(r => setRagStatus(r.data)).catch(() => {});
    }, 8000);
    return () => clearInterval(id);
  }, [ragStatus?.ready, stock.ticker]);

  useEffect(() => { chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [history, open]);

  const fetchOrders = () => {
    if (!userEmail) return;
    const base = stock.ticker.replace('.NS', '').replace('.BO', '');
    axios.get(`/api/orders/${userEmail}?status=active`)
      .then(r => setOrders((r.data as ConditionalOrder[]).filter(o => o.ticker === stock.ticker || o.ticker === base || o.ticker === base + '.NS')))
      .catch(() => {});
  };

  const cancelOrder = async (id: number) => {
    try {
      await axios.delete(`/api/orders/${userEmail}/${id}`);
      fetchOrders();
    } catch { /* noop */ }
  };

  const send = async () => {
    const q = input.trim();
    if (!q || loading) return;

    const userMsg: ChatMsg = { role: 'user', content: q };
    const newHistory = [...history, userMsg];
    setHistory(newHistory); setInput(''); setLoading(true);

    try {
      const res = await axios.post(`/api/agent/chat/${stock.ticker}`, {
        query: q, email: userEmail,
        history: newHistory.map(m => ({ role: m.role, content: m.content })),
      });
      const d = res.data;
      setHistory(prev => [...prev, { role: 'assistant', content: d.answer, sources: d.sources ?? [] }]);
      if (d.order_created || d.tools_used?.includes('update_ticker_factors')) fetchOrders();
      if (d.tools_used?.includes('update_ticker_factors') && onFactorsChanged) onFactorsChanged();
      if (onPortfolioChanged) onPortfolioChanged();
    } catch {
      try {
        if (ragStatus?.ready) {
          const res = await axios.post(`/api/rag/chat/${stock.ticker}`, {
            query: q, history: newHistory.map(m => ({ role: m.role, content: m.content })),
          });
          setHistory(prev => [...prev, { role: 'assistant', content: res.data.answer, sources: res.data.sources ?? [] }]);
        } else {
          setHistory(prev => [...prev, { role: 'assistant', content: 'Agent unavailable. Run AI analysis first.', sources: [] }]);
        }
      } catch {
        setHistory(prev => [...prev, { role: 'assistant', content: 'Failed to get a response. Try again.', sources: [] }]);
      }
    } finally {
      setLoading(false);
    }
  };

  const canSend   = input.trim() && !loading;
  const isReady   = !!ragStatus?.ready;
  const statusTxt = statusLoading ? 'Loading…' : isReady ? `Agent · ${ragStatus!.chunks} chunks` : 'Agent ready';

  return (
    <div style={{ position: 'absolute', bottom: 32, right: 32, zIndex: 10, display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 12 }}>

      <div style={{
        width: 360, height: 520, display: 'flex', flexDirection: 'column',
        background: 'var(--bg-modal)', border: '1px solid var(--border)',
        borderRadius: 20, boxShadow: '0 20px 60px rgba(0,0,0,0.25)', overflow: 'hidden',
        opacity: open ? 1 : 0, transform: open ? 'scale(1)' : 'scale(0.94)',
        pointerEvents: open ? 'auto' : 'none',
        transformOrigin: 'bottom right', transition: 'all 0.22s cubic-bezier(.4,0,.2,1)',
      }}>
        {/* Header */}
        <div style={{ padding: '10px 16px', borderBottom: '1px solid var(--border-soft)', background: 'var(--bg-modal-hdr)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div style={{ width: 28, height: 28, borderRadius: '50%', background: 'linear-gradient(135deg,rgba(22,163,74,0.20),rgba(22,163,74,0.15))', border: '1px solid rgba(22,163,74,0.25)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Zap size={13} style={css.primary as any} />
            </div>
            <div>
              <p style={{ fontSize: 11, fontWeight: 700, ...(css.txt as any), lineHeight: 1, margin: 0 }}>Finvy Agent</p>
              <p style={{ fontSize: 9, ...(css.muted as any), margin: '2px 0 0' }}>{tickerShort} · {statusTxt}</p>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <button onClick={() => setHistory([])} style={{ fontSize: 9, ...(css.muted as any), background: 'none', border: 'none', cursor: 'pointer', textTransform: 'uppercase', letterSpacing: '0.05em' }}>Clear</button>
            <button onClick={() => setOpen(false)} style={{ background: 'none', border: 'none', cursor: 'pointer', ...(css.muted as any) }}><X size={14} /></button>
          </div>
        </div>

        {/* Tabs */}
        <div style={{ display: 'flex', borderBottom: '1px solid var(--border-soft)', background: 'var(--bg-modal-hdr)' }}>
          {(['chat', 'orders'] as const).map(t => (
            <button key={t} onClick={() => setTab(t)} style={{
              flex: 1, padding: '6px 0', fontSize: 10, fontWeight: 700, textTransform: 'uppercase',
              letterSpacing: '0.08em', border: 'none', cursor: 'pointer', transition: 'all 0.15s',
              background: tab === t ? 'var(--bg-inner)' : 'transparent',
              color: tab === t ? 'var(--accent-primary)' : 'var(--text-muted)',
              borderBottom: tab === t ? '2px solid var(--accent-primary)' : '2px solid transparent',
            }}>
              {t === 'chat' ? <><MessageCircle size={10} /> Chat</> : <><Layers size={10} /> Orders{orders.length ? ` (${orders.length})` : ''}</>}
            </button>
          ))}
        </div>

        {tab === 'orders' ? (
          /* ── Orders tab ── */
          <div style={{ flex: 1, overflowY: 'auto', padding: 12 }}>
            {orders.length === 0 ? (
              <div style={{ textAlign: 'center', paddingTop: 40, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                <Target size={24} style={{ color: 'var(--text-muted)' }} />
                <p style={{ fontSize: 11, ...(css.muted as any), margin: 0 }}>No active orders for {tickerShort}</p>
                <p style={{ fontSize: 10, ...(css.muted as any), margin: 0, lineHeight: 1.5 }}>
                  Use chat to set stop-loss, targets, or limit buys.<br/>
                  Try: "Set stop loss at ₹2400"
                </p>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {orders.map(o => {
                  const typeLabel: Record<string, string> = { stop_loss: 'Stop Loss', target_sell: 'Target Sell', limit_buy: 'Limit Buy' };
                  return (
                    <div key={o.id} style={{ ...(css.inner as any), padding: 12 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                        <OrderBadge type={o.order_type} />
                        <button onClick={() => cancelOrder(o.id)} style={{
                          fontSize: 9, padding: '3px 8px', borderRadius: 6, cursor: 'pointer',
                          background: 'rgba(239,68,68,0.10)', border: '1px solid rgba(239,68,68,0.25)', color: C.red,
                        }}>Cancel</button>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11 }}>
                        <span style={css.muted as any}>Trigger</span>
                        <span style={{ ...(mono(12, 600) as any), ...(css.txt as any) }}>₹{o.trigger_price.toLocaleString()}</span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, marginTop: 2 }}>
                        <span style={css.muted as any}>Qty</span>
                        <span style={css.txt as any}>{o.qty} shares</span>
                      </div>
                      {o.notes && <p style={{ fontSize: 9, ...(css.muted as any), marginTop: 4, fontStyle: 'italic' }}>{o.notes}</p>}
                      {o.paired_id && <p style={{ fontSize: 8, color: C.amber, marginTop: 2, display: 'flex', alignItems: 'center', gap: 3 }}><Layers size={8} /> Bracket (OCO pair)</p>}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        ) : (
          /* ── Chat tab ── */
          <>
            <div style={{ flex: 1, overflowY: 'auto', padding: '12px 16px', display: 'flex', flexDirection: 'column', gap: 10 }}>
              {history.length === 0 && (
                <div style={{ textAlign: 'center', paddingTop: 20, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                  <div style={{ width: 40, height: 40, borderRadius: '50%', background: 'linear-gradient(135deg,rgba(22,163,74,0.15),rgba(22,163,74,0.10))', border: '1px solid rgba(22,163,74,0.20)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <Zap size={18} style={{ color: C.primary }} />
                  </div>
                  <p style={{ fontSize: 11, fontWeight: 700, ...(css.txt as any), margin: 0 }}>Finvy Trading Agent</p>
                  <p style={{ fontSize: 10, ...(css.muted as any), lineHeight: 1.5, margin: 0 }}>
                    Ask questions, set orders, manage trades.
                  </p>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 5, marginTop: 6, width: '100%' }}>
                    {[
                      `Set stop loss at ₹${Math.round(stock.currentPrice * 0.95)} for ${tickerShort}`,
                      `Set target at ₹${Math.round(stock.currentPrice * 1.10)}`,
                      `Why is ${tickerShort} moving today?`,
                      `Show my active orders`,
                    ].map(q => (
                      <button key={q} onClick={() => setInput(q)} style={{
                        fontSize: 10, textAlign: 'left', background: 'var(--bg-inner)',
                        border: '1px solid var(--border)', padding: '6px 12px', borderRadius: 10,
                        color: 'var(--text-secondary)', cursor: 'pointer', transition: 'background 0.15s',
                      }}>{q}</button>
                    ))}
                  </div>
                </div>
              )}

              {history.map((msg, i) => (
                <div key={i} style={{ display: 'flex', justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start' }}>
                  <div style={{
                    maxWidth: '85%', padding: '8px 12px', fontSize: 11, lineHeight: 1.5, borderRadius: 14,
                    borderBottomRightRadius: msg.role === 'user' ? 3 : 14,
                    borderBottomLeftRadius:  msg.role === 'user' ? 14 : 3,
                    background: msg.role === 'user' ? 'var(--chat-user-bg)' : 'var(--chat-ai-bg)',
                    color:      msg.role === 'user' ? 'var(--chat-user-text)' : 'var(--chat-ai-text)',
                    border: `1px solid ${msg.role === 'user' ? 'rgba(22,163,74,0.30)' : 'var(--border-soft)'}`,
                  }}>
                    <ReactMarkdown components={{
                      p:      ({ node, ...p }) => <p style={{ margin: '0 0 4px' }} {...p} />,
                      strong: ({ node, ...p }) => <strong style={{ fontWeight: 700 }} {...p} />,
                      ul:     ({ node, ...p }) => <ul style={{ margin: '4px 0', paddingLeft: 16 }} {...p} />,
                      code:   ({ node, ...p }) => <code style={{ background: 'var(--bg-deep)', color: C.primary, padding: '1px 5px', borderRadius: 4, fontSize: 10, fontFamily: 'monospace' }} {...p} />,
                    }}>
                      {msg.content}
                    </ReactMarkdown>

                    {msg.sources && msg.sources.length > 0 && (
                      <div style={{ marginTop: 6, paddingTop: 6, borderTop: '1px solid var(--border-soft)', display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                        {msg.sources.map((s: any, j: number) => {
                          const label = typeof s === 'string' ? s : s.name;
                          const href  = typeof s === 'string' ? null : (s.url || null);
                          const chip: CSS = { fontSize: 9, background: 'rgba(22,163,74,0.10)', border: '1px solid rgba(22,163,74,0.25)', padding: '2px 6px', borderRadius: 99, color: C.primary, textDecoration: 'none' };
                          return href
                            ? <a key={j} href={href} target="_blank" rel="noopener noreferrer" style={chip}>{label}</a>
                            : <span key={j} style={chip}>{label}</span>;
                        })}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {loading && (
                <div style={{ display: 'flex' }}>
                  <div style={{ background: 'var(--bg-inner)', border: '1px solid var(--border-soft)', padding: '8px 14px', borderRadius: 14, borderBottomLeftRadius: 3, display: 'flex', alignItems: 'center', gap: 8 }}>
                    {[0, 1, 2].map(i => (
                      <span key={i} style={{ width: 6, height: 6, background: C.primary, borderRadius: '50%', display: 'inline-block', animation: 'bounce 1s infinite', animationDelay: `${i * 0.15}s` }} />
                    ))}
                    <span style={{ fontSize: 10, ...(css.muted as any) }}>Agent thinking…</span>
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>
          </>
        )}

        {/* Input bar — always visible */}
        {tab === 'chat' && (
          <div style={{ padding: '8px 12px', borderTop: '1px solid var(--border-soft)', background: 'var(--bg-modal-hdr)', display: 'flex', gap: 8, alignItems: 'center' }}>
            <input
              type="text" value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}
              disabled={loading}
              placeholder={`Ask or set orders for ${tickerShort}…`}
              style={{ flex: 1, ...(css.input as any), padding: '7px 12px', fontSize: 11, borderRadius: 10, outline: 'none', opacity: loading ? 0.5 : 1 }}
            />
            <button
              onClick={send}
              disabled={!canSend}
              style={{
                padding: 8, borderRadius: 9, border: 'none', flexShrink: 0,
                cursor: canSend ? 'pointer' : 'not-allowed', transition: 'all 0.15s',
                background: canSend ? C.primary : 'var(--bg-tag)',
                color:      canSend ? '#fff' : 'var(--text-faint)',
              }}
            >
              {loading ? <Loader className="animate-spin" size={13} /> : <Send size={13} />}
            </button>
          </div>
        )}
      </div>

      {/* FAB */}
      <button
        onClick={() => setOpen(o => !o)}
        style={{
          width: 52, height: 52, borderRadius: '50%',
          background: 'linear-gradient(135deg,var(--accent-primary),rgba(22,163,74,0.7))',
          border: 'none', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
          boxShadow: '0 6px 20px rgba(0,0,0,0.20)', transition: 'transform 0.2s', position: 'relative',
        }}
        onMouseEnter={e => (e.currentTarget.style.transform = 'scale(1.08)')}
        onMouseLeave={e => (e.currentTarget.style.transform = 'scale(1)')}
      >
        {open ? <X size={20} style={{ color: '#fff' }} /> : <Zap size={22} style={{ color: '#fff' }} />}
        <span style={{ position: 'absolute', top: 4, right: 4, width: 11, height: 11, borderRadius: '50%', background: C.green, border: '2px solid var(--bg-modal)' }} />
        {orders.length > 0 && !open && (
          <span style={{ position: 'absolute', top: -4, right: -4, width: 18, height: 18, borderRadius: '50%', background: C.amber, color: '#000', fontSize: 9, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            {orders.length}
          </span>
        )}
      </button>
    </div>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   10. HEADER MENU
   ═══════════════════════════════════════════════════════════════════════════ */

function HeaderMenu({ userEmail, onLogout, isDark, setIsDark, onProfileClick }: {
  userEmail: string; onLogout: () => void; isDark: boolean;
  setIsDark: (v: boolean) => void; onProfileClick: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const initials = userEmail ? userEmail.split('@')[0].slice(0, 2).toUpperCase() : 'U';

  useEffect(() => {
    const h = (e: MouseEvent) => {
      if (open && ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, [open]);

  const MenuItem = ({ onClick, danger, children }: { onClick?: () => void; danger?: boolean; children: React.ReactNode }) => (
    <button
      onClick={onClick}
      style={{
        display: 'flex', alignItems: 'center', gap: 10, padding: '7px 8px', borderRadius: 7, width: '100%',
        fontSize: 13, fontWeight: 500, cursor: 'pointer', border: 'none', background: 'transparent', textAlign: 'left',
        color: danger ? C.red : 'var(--text-secondary)', transition: 'background 0.12s',
      }}
      onMouseEnter={e => (e.currentTarget.style.background = danger ? 'rgba(220,38,38,0.08)' : 'var(--bg-tag)')}
      onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
    >
      {children}
    </button>
  );

  const IconWrap = ({ bg, children }: { bg: string; children: React.ReactNode }) => (
    <span style={{ width: 26, height: 26, borderRadius: 7, background: bg, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
      {children}
    </span>
  );

  return (
    <div style={{ position: 'relative' }} ref={ref}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <button
          onClick={() => setOpen(o => !o)}
          style={{ width: 36, height: 36, borderRadius: '50%', background: 'rgba(22,163,74,0.20)', color: C.primary, fontSize: 12, fontWeight: 700, border: '1px solid rgba(22,163,74,0.30)', cursor: 'pointer' }}
        >
          {initials}
        </button>
        <button
          onClick={() => setOpen(o => !o)}
          style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-faint)', transition: 'color 0.15s' }}
        >
          <svg width={13} height={13} viewBox="0 0 13 13" fill="none" style={{ transition: 'transform 0.2s', transform: open ? 'rotate(180deg)' : 'rotate(0deg)' }}>
            <path d="M2.5 4.5L6.5 8.5L10.5 4.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      {open && (
        <div style={{
          position: 'absolute', top: 'calc(100% + 8px)', right: 0, width: 228,
          background: 'var(--bg-dropdown)', border: '1px solid var(--border)', borderRadius: 14,
          overflow: 'hidden', zIndex: 200, boxShadow: '0 12px 40px rgba(0,0,0,0.18)',
        }}>
          {/* User info */}
          <div style={{ padding: '12px 14px', borderBottom: '1px solid var(--border-soft)', display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{ width: 32, height: 32, borderRadius: '50%', background: 'rgba(22,163,74,0.15)', border: '1px solid rgba(22,163,74,0.25)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700, color: C.primary, flexShrink: 0 }}>
              {initials}
            </div>
            <div style={{ minWidth: 0 }}>
              <p style={{ fontSize: 13, fontWeight: 600, ...css.txt, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', margin: 0 }}>{userEmail.split('@')[0]}</p>
              <p style={{ fontSize: 11, ...css.muted, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', margin: '2px 0 0' }}>{userEmail}</p>
            </div>
          </div>

          {/* Appearance */}
          <div style={{ padding: 6, borderBottom: '1px solid var(--border-soft)' }}>
            <p style={{ fontSize: 10, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.07em', padding: '6px 8px', margin: 0 }}>Appearance</p>
            <MenuItem onClick={() => setIsDark(!isDark)}>
              <IconWrap bg="rgba(22,163,74,0.10)">
                <svg width={14} height={14} viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="2.5" stroke={C.primary} strokeWidth="1.3" /><path d="M7 1.5V2.5M7 11.5V12.5M1.5 7H2.5M11.5 7H12.5M3.4 3.4L4.1 4.1M9.9 9.9L10.6 10.6M10.6 3.4L9.9 4.1M4.1 9.9L3.4 10.6" stroke={C.primary} strokeWidth="1.2" strokeLinecap="round" /></svg>
              </IconWrap>
              <span style={{ flex: 1, color: 'var(--text-secondary)' }}>{isDark ? 'Dark mode' : 'Light mode'}</span>
              <span style={{ width: 34, height: 18, background: isDark ? C.primary : 'var(--border)', borderRadius: 9, display: 'inline-block', position: 'relative', flexShrink: 0, transition: 'background 0.2s' }}>
                <span style={{ position: 'absolute', top: 3, left: 3, width: 12, height: 12, background: '#fff', borderRadius: '50%', transition: 'transform 0.2s', transform: isDark ? 'translateX(16px)' : 'translateX(0)' }} />
              </span>
            </MenuItem>
          </div>

          {/* Account */}
          <div style={{ padding: 6, borderBottom: '1px solid var(--border-soft)' }}>
            <p style={{ fontSize: 10, ...css.muted, textTransform: 'uppercase', letterSpacing: '0.07em', padding: '6px 8px', margin: 0 }}>Account</p>
            <MenuItem onClick={() => { setOpen(false); onProfileClick(); }}>
              <IconWrap bg="var(--bg-tag)">
                <svg width={14} height={14} viewBox="0 0 14 14" fill="none"><circle cx="7" cy="5" r="2.2" stroke="currentColor" strokeWidth="1.2" /><path d="M2 12c0-2.2 2.2-4 5-4s5 1.8 5 4" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" /></svg>
              </IconWrap>
              <span style={{ color: 'var(--text-secondary)' }}>Profile</span>
            </MenuItem>
            <MenuItem>
              <IconWrap bg="var(--bg-tag)">
                <svg width={14} height={14} viewBox="0 0 14 14" fill="none"><circle cx="7" cy="7" r="5" stroke="currentColor" strokeWidth="1.2" /><circle cx="7" cy="7" r="1.8" stroke="currentColor" strokeWidth="1.2" /><path d="M7 2v1.5M7 10.5V12M2 7h1.5M10.5 7H12" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" /></svg>
              </IconWrap>
              <span style={{ color: 'var(--text-secondary)' }}>Settings</span>
            </MenuItem>
          </div>

          {/* Logout */}
          <div style={{ padding: 6 }}>
            <MenuItem onClick={() => { setOpen(false); onLogout(); }} danger>
              <IconWrap bg="rgba(220,38,38,0.08)">
                <svg width={14} height={14} viewBox="0 0 14 14" fill="none"><path d="M5.5 2H3a1 1 0 00-1 1v8a1 1 0 001 1h2.5" stroke={C.red} strokeWidth="1.2" strokeLinecap="round" /><path d="M9 4.5L11.5 7 9 9.5M5.5 7h6" stroke={C.red} strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
              </IconWrap>
              Log out
            </MenuItem>
          </div>
        </div>
      )}
    </div>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   11. DETAIL MODAL
   ─────────────────────────────────────────────────────────────────────────
   Extracted the modal into its own component to keep App lean.
   ═══════════════════════════════════════════════════════════════════════════ */

function StockDetailModal({ stock, userEmail, onClose, onFeedback, onPortfolioChanged, onFactorsChanged }: {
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
   12b. TRADE HISTORY SIDE PANEL
   ═══════════════════════════════════════════════════════════════════════════ */

function TradeHistoryPanel({ email }: { email: string }) {
  const [orders, setOrders]   = useState<ConditionalOrder[]>([]);
  const [filter, setFilter]   = useState<'all' | 'triggered' | 'cancelled'>('all');
  const [collapsed, setCollapsed] = useState(true);

  useEffect(() => {
    if (!email) return;
    const fetch = () => {
      axios.get(`/api/orders/${email}?status=all`)
        .then(r => setOrders((r.data as ConditionalOrder[]).filter(o => o.status !== 'active')))
        .catch(() => {});
    };
    fetch();
    const id = setInterval(fetch, 30_000);
    return () => clearInterval(id);
  }, [email]);

  const filtered = filter === 'all' ? orders : orders.filter(o => o.status === filter);
  const typeIcon: Record<string, React.ReactNode> = { stop_loss: <ShieldAlert size={10} />, target_sell: <Target size={10} />, limit_buy: <ShoppingCart size={10} />, market_buy: <ShoppingCart size={10} />, market_sell: <Target size={10} /> };
  const typeLabel: Record<string, string> = { stop_loss: 'Stop Loss', target_sell: 'Target', limit_buy: 'Limit Buy', market_buy: 'Buy', market_sell: 'Sell' };

  return (
    <div style={{
      ...(css.card as any), padding: 0, overflow: 'hidden',
      transition: 'all 0.3s ease',
    }}>
      {/* Header — always visible */}
      <div
        onClick={() => setCollapsed(c => !c)}
        style={{
          padding: '14px 18px', cursor: 'pointer', display: 'flex', alignItems: 'center',
          justifyContent: 'space-between', background: 'var(--bg-inner)',
          borderBottom: collapsed ? 'none' : '1px solid var(--border-soft)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Activity size={14} style={css.primary as any} />
          <span style={{ fontSize: 12, fontWeight: 700, ...(css.txt as any) }}>Trade History</span>
          {orders.filter(o => o.status === 'triggered').length > 0 && (
            <span style={{
              fontSize: 9, fontWeight: 700, padding: '2px 6px', borderRadius: 99,
              background: 'rgba(22,163,74,0.12)', color: C.green, border: '1px solid rgba(22,163,74,0.25)',
            }}>{orders.filter(o => o.status === 'triggered').length} executed</span>
          )}
        </div>
        {collapsed ? <ChevronDown size={14} style={css.muted as any} /> : <ChevronUp size={14} style={css.muted as any} />}
      </div>

      {/* Body */}
      {!collapsed && (
        <div style={{ maxHeight: 400, overflowY: 'auto' }}>
          {/* Filter tabs */}
          <div style={{ display: 'flex', gap: 0, borderBottom: '1px solid var(--border-soft)' }}>
            {(['all', 'triggered', 'cancelled'] as const).map(f => (
              <button key={f} onClick={() => setFilter(f)} style={{
                flex: 1, padding: '6px 0', fontSize: 9, fontWeight: 700, textTransform: 'uppercase',
                letterSpacing: '0.06em', border: 'none', cursor: 'pointer',
                background: filter === f ? 'var(--bg-inner)' : 'transparent',
                color: filter === f ? 'var(--accent-primary)' : 'var(--text-muted)',
                borderBottom: filter === f ? '2px solid var(--accent-primary)' : '2px solid transparent',
              }}>{f === 'all' ? `All (${orders.length})` : f === 'triggered' ? `Executed (${orders.filter(o => o.status === 'triggered').length})` : `Cancelled (${orders.filter(o => o.status === 'cancelled').length})`}</button>
            ))}
          </div>

          {filtered.length === 0 ? (
            <div style={{ padding: 24, textAlign: 'center' }}>
              <p style={{ fontSize: 11, ...(css.muted as any) }}>No trade history yet</p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column' }}>
              {filtered.map(o => (
                <div key={o.id} style={{ padding: '10px 18px', borderBottom: '1px solid var(--border-soft)', display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span style={{ display: 'inline-flex', alignItems: 'center' }}>{typeIcon[o.order_type] || <Layers size={12} />}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{ fontSize: 11, fontWeight: 700, ...(css.txt as any) }}>{o.ticker.replace('.NS', '')}</span>
                      <span style={{ fontSize: 9, padding: '1px 5px', borderRadius: 4, background: 'var(--bg-tag)', ...(css.muted as any) }}>
                        {typeLabel[o.order_type] || o.order_type}
                      </span>
                    </div>
                    <div style={{ fontSize: 10, ...(css.muted as any), marginTop: 2 }}>
                      {o.qty} shares @ ₹{o.trigger_price_actual || o.trigger_price}
                      {o.created_via === 'chat' && <span style={{ color: C.primary }}> · via Agent</span>}
                    </div>
                  </div>
                  <div style={{ textAlign: 'right', flexShrink: 0 }}>
                    {o.status === 'triggered' && o.pnl != null && (
                      <div style={{ fontSize: 12, fontWeight: 700, color: o.pnl >= 0 ? C.green : C.red }}>
                        {o.pnl >= 0 ? '+' : ''}₹{o.pnl.toLocaleString()}
                      </div>
                    )}
                    <div style={{
                      fontSize: 9, fontWeight: 700, textTransform: 'uppercase',
                      color: o.status === 'triggered' ? C.green : C.red,
                    }}>
                      {o.status === 'triggered' ? '✓ Executed' : '✗ Cancelled'}
                    </div>
                    {o.triggered_at && (
                      <div style={{ fontSize: 8, ...(css.muted as any) }}>
                        {new Date(o.triggered_at).toLocaleDateString()} {new Date(o.triggered_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}


/* ═══════════════════════════════════════════════════════════════════════════
   12c. SETUP WIZARD
   ═══════════════════════════════════════════════════════════════════════════ */

function SetupWizard({ email, onComplete }: { email: string; portfolio?: Stock[]; onComplete: () => void }) {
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

function WeeklyReviewModal({ email, tickers, onDismiss }: { email: string; tickers: string[]; onDismiss: () => void }) {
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

function TickerFactorForm({ stock, userEmail, agentEnabled, onRequestTerms, factorsVersion = 0 }: {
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


/* ═══════════════════════════════════════════════════════════════════════════
   12. PORTFOLIO CARD
   ─────────────────────────────────────────────────────────────────────────
   Single stock card in the portfolio grid — extracted for clarity.
   ═══════════════════════════════════════════════════════════════════════════ */

function PortfolioCard({ stock, isAnalysing, onSelect, onAnalyse, onRemove, userEmail, agentEnabled, onRequestTerms, factorsVersion = 0 }: {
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


/* ═══════════════════════════════════════════════════════════════════════════
   12f. WATCHLIST CARD
   ═══════════════════════════════════════════════════════════════════════════ */

interface WatchlistAnalysis {
  sentiment_score?: number;
  news_summary?: string;
  prediction_signal?: string;
  ai_confidence?: number;
  target_price?: number;
  return_pct?: number;
  pred_price_5d?: number;
  pred_return_5d?: number;
  pred_signal_5d?: string;
}

function WatchlistCard({ item, userEmail, agentEnabled, onRequestTerms, onRemove }: {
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


/* ═══════════════════════════════════════════════════════════════════════════
   13. MAIN APP
   ═══════════════════════════════════════════════════════════════════════════ */

export default function App() {
  const navigate = useNavigate();
  const location = useLocation();

  /* ── Theme ── */
  const [isDark, setIsDark] = useState(true);
  useEffect(() => { document.documentElement.classList.toggle('light', !isDark); }, [isDark]);

  /* ── Auth ── */
  const [authed,    setAuthed]    = useState(false);
  const [userEmail, setUserEmail] = useState('');
  const [authChecked, setAuthChecked] = useState(false);
  const [authView, setAuthView] = useState<'landing' | 'login' | 'register'>('landing');

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const oauthToken = params.get('token');
    const oauthEmail = params.get('email');
    const isNewUser = params.get('is_new_user') === 'true';

    if (oauthToken && oauthEmail) {
      window.history.replaceState({}, document.title, window.location.pathname);
      if (isNewUser) {
        setAuthView('login');
        setAuthChecked(true);
        return;
      }
      localStorage.setItem('finvy_session_token', oauthToken);
      axios.defaults.headers.common['Authorization'] = `Bearer ${oauthToken}`;
      const alreadyAccepted = localStorage.getItem('finvy_agent_terms') === 'accepted';
      if (alreadyAccepted) {
        setAgentEnabled(true);
      }
      setUserEmail(oauthEmail);
      setAuthed(true);
      setAuthChecked(true);
      return;
    }

    const token = localStorage.getItem('finvy_session_token');
    if (token) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
      axios.get('/api/auth/me')
        .then(r => { setUserEmail(r.data.email); setAuthed(true); })
        .catch(() => { localStorage.removeItem('finvy_session_token'); delete axios.defaults.headers.common['Authorization']; })
        .finally(() => setAuthChecked(true));
    } else {
      setAuthChecked(true);
    }
  }, []);

  const handleOnboardingComplete = useCallback((email: string, token: string, agentAccepted?: boolean) => {
    localStorage.setItem('finvy_session_token', token);
    axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
    if (agentAccepted) {
      localStorage.setItem('finvy_agent_terms', 'accepted');
      setAgentEnabled(true);
    }
    setUserEmail(email); setAuthed(true);
  }, []);

  const handleLogout = useCallback(async () => {
    try { await axios.post('/api/auth/logout'); } catch {}
    localStorage.removeItem('finvy_session_token');
    delete axios.defaults.headers.common['Authorization'];
    setAuthed(false); setUserEmail(''); setSelectedStockId(null);
  }, []);

  /* ── Portfolio state ── */
  const [selectedStockId,  setSelectedStockId]  = useState<number | null>(null);
  const [analysisLoading,  setAnalysisLoading]  = useState<number | null>(null);
  const profileMatch = location.pathname.match(/^\/profile(?:\/(\w+))?$/);
  const showProfile = !!profileMatch;
  const profileSection = (profileMatch?.[1] || 'personal') as 'personal' | 'trading' | 'agentic' | 'password' | 'security' | 'danger';

  useEffect(() => {
    if (authed && location.pathname === '/') navigate('/home', { replace: true });
  }, [authed, location.pathname]);
  const [factorsVersion,   setFactorsVersion]   = useState(0);

  const {
    portfolio, setPortfolio, marketIndices,
    isMarketOpen, nextEventLabel, fetchPortfolio, selectedStock,
  } = usePortfolio(authed, userEmail, selectedStockId);

  /* ── Watchlist state ── */
  const [watchlist, setWatchlist] = useState<{id: number; ticker: string; live_price: number; rsi?: number; day_change_pct?: number; has_factors: boolean}[]>([]);
  const [mainTab, setMainTab] = useState<'portfolio' | 'watchlist'>('portfolio');
  const [wlTicker, setWlTicker] = useState('');
  const [wlAdding, setWlAdding] = useState(false);

  const fetchWatchlist = useCallback(async (email: string) => {
    try {
      const r = await axios.get(`/api/watchlist/${email}`);
      setWatchlist(r.data);
    } catch {}
  }, []);

  useEffect(() => {
    if (authed && userEmail) fetchWatchlist(userEmail);
  }, [authed, userEmail, fetchWatchlist]);

  const handleAddToWatchlist = async () => {
    if (!wlTicker.trim()) return;
    setWlAdding(true);
    try {
      await axios.post(`/api/watchlist/${userEmail}`, { ticker: wlTicker.trim() });
      setWlTicker('');
      await fetchWatchlist(userEmail);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to add');
    } finally {
      setWlAdding(false);
    }
  };

  const handleRemoveFromWatchlist = async (t: string) => {
    try {
      await axios.delete(`/api/watchlist/${userEmail}/${t}`);
      await fetchWatchlist(userEmail);
    } catch {}
  };

  /* ── Trade form ── */
  const [ticker,   setTicker]   = useState('');
  const [qty,      setQty]      = useState('');
  const [buyPrice, setBuyPrice] = useState('');
  const [buyDate,  setBuyDate]  = useState('');
  const [loading,  setLoading]  = useState(false);

  const clearTradeForm = () => { setTicker(''); setQty(''); setBuyPrice(''); setBuyDate(''); };

  /* ── Agent / Orders state ── */
  const [agentEnabled,    setAgentEnabled]    = useState(() => localStorage.getItem('finvy_agent_terms') === 'accepted');
  const [activeOrders,    setActiveOrders]    = useState<ConditionalOrder[]>([]);
  const [triggeredOrders, setTriggeredOrders] = useState<ConditionalOrder[]>([]);

  /* ── Trading Config state ── */
  const [tradingConfig,    setTradingConfig]    = useState<TradingConfigState | null>(null);
  const [showSetupWizard,  setShowSetupWizard]  = useState(false);
  const [showWeeklyReview, setShowWeeklyReview] = useState(false);
  const [showWalletAdd,    setShowWalletAdd]    = useState(false);
  const [walletAddAmt,     setWalletAddAmt]     = useState('');

  useEffect(() => {
    if (!authed || !userEmail) return;
    axios.get(`/api/trading-config/${userEmail}`)
      .then(r => {
        const cfg = r.data as TradingConfigState;
        setTradingConfig(cfg);
        if (cfg.last_review_at) {
          const daysSince = (Date.now() - new Date(cfg.last_review_at).getTime()) / (1000 * 60 * 60 * 24);
          if (daysSince > 7) setShowWeeklyReview(true);
        }
      })
      .catch(() => {});
  }, [authed, userEmail]);

  useEffect(() => {
    if (agentEnabled && tradingConfig && !tradingConfig.is_configured) {
      setShowSetupWizard(true);
    }
  }, [agentEnabled, tradingConfig]);

  const handleSetupComplete = useCallback(() => {
    setShowSetupWizard(false);
    axios.get(`/api/trading-config/${userEmail}`)
      .then(r => setTradingConfig(r.data as TradingConfigState))
      .catch(() => {});
  }, [userEmail]);

  const handleDismissReview = useCallback(() => {
    setShowWeeklyReview(false);
    axios.post(`/api/trading-config/${userEmail}/dismiss-review`).catch(() => {});
  }, [userEmail]);

  useEffect(() => {
    if (!authed || !userEmail) return;
    const fetchOrders = () => {
      axios.get(`/api/orders/${userEmail}?status=active`).then(r => setActiveOrders(r.data)).catch(() => {});
      axios.get(`/api/orders/${userEmail}?status=triggered`).then(r => {
        const recent = (r.data as ConditionalOrder[]).filter(o => {
          if (!o.triggered_at) return false;
          return Date.now() - new Date(o.triggered_at).getTime() < 3600_000;
        });
        setTriggeredOrders(recent);
      }).catch(() => {});
    };
    fetchOrders();
    const id = setInterval(fetchOrders, 30_000);
    return () => clearInterval(id);
  }, [authed, userEmail]);

  /* ── Handlers ── */

  const handleTriggerAnalysis = async (stockId: number, e: React.MouseEvent) => {
    e.stopPropagation();
    setAnalysisLoading(stockId);
    try {
      await axios.post(`/api/portfolio/${userEmail}/analyze/${stockId}`);
      await fetchPortfolio(userEmail);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'AI Engine error.');
    } finally {
      setAnalysisLoading(null);
    }
  };

  const handleTrade = async (action: 'buy' | 'sell') => {
    const parsedQty = Number(qty);
    if (!ticker || !qty || !buyPrice) { alert('Fill in ticker, amount, and price.'); return; }
    if (parsedQty <= 0 || !Number.isFinite(parsedQty)) { alert('Quantity must be a positive number.'); return; }

    const normalizedTicker = ticker.toUpperCase();

    if (action === 'sell') {
      const existing = portfolio.find(s => s.ticker.toUpperCase() === normalizedTicker);
      if (!existing) { alert(`You don't hold ${normalizedTicker} to sell.`); return; }
      if (parsedQty > existing.qty) { alert(`You only hold ${existing.qty} units of ${normalizedTicker}.`); return; }
      setLoading(true);
      try {
        const res = await axios.post(`/api/portfolio/${userEmail}/sell`, { ticker: normalizedTicker, qty: parsedQty, sell_price: Number(buyPrice) });
        const pnl = res.data.total_pnl;
        const pnlStr = pnl >= 0 ? `+₹${pnl.toLocaleString()}` : `-₹${Math.abs(pnl).toLocaleString()}`;
        alert(`Sold ${parsedQty} ${normalizedTicker} — P&L: ${pnlStr}`);
        if (tradingConfig?.is_configured) {
          axios.get(`/api/trading-config/${userEmail}`).then(r => setTradingConfig(r.data)).catch(() => {});
        }
        await fetchPortfolio(userEmail);
        clearTradeForm();
      } catch (err: any) {
        alert(err?.response?.data?.detail ? `Error: ${err.response.data.detail}` : 'Cannot reach backend.');
      } finally { setLoading(false); }
      return;
    }

    /* Buy */
    setLoading(true);
    try {
      const existing = portfolio.find(s => s.ticker.toUpperCase() === normalizedTicker);
      const dateVal  = buyDate || new Date().toISOString().split('T')[0];
      if (existing) {
        await axios.post(`/api/portfolio/${userEmail}/buy-more`, { ticker: normalizedTicker, qty: parsedQty, buy_price: Number(buyPrice), buy_date: dateVal });
      } else {
        await axios.post(`/api/portfolio/${userEmail}/add`, { ticker: normalizedTicker, qty: parsedQty, buy_price: Number(buyPrice), buy_date: dateVal });
      }
      if (tradingConfig?.is_configured) {
        axios.get(`/api/trading-config/${userEmail}`).then(r => setTradingConfig(r.data)).catch(() => {});
      }
      await fetchPortfolio(userEmail);
      clearTradeForm();
    } catch (err: any) {
      const d  = err?.response?.data?.detail;
      const st = err?.response?.status;
      alert(st === 404 ? 'User not found — re-login.' : d ? `Error: ${d}` : 'Cannot reach backend.');
    } finally { setLoading(false); }
  };

  const handleRemoveStock = async (id: number, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await axios.delete(`/api/portfolio/${userEmail}/remove/${id}`);
      setPortfolio(p => p.filter(s => s.id !== id));
      if (selectedStockId === id) setSelectedStockId(null);
    } catch { /* noop */ }
  };

  const handleFeedback = useCallback((type: string, errorPct: number, comment: string) => {
    const rm: Record<string, number> = { TOO_HIGH: -1, CORRECT: 1, TOO_LOW: -0.5 };
    const wr = parseFloat(((rm[type] ?? 0) * Math.max(0.05, 1 - errorPct / 100)).toFixed(4));
    axios.post('/api/rlhf', {
      ticker: selectedStock?.ticker,
      prediction: selectedStock?.lstm_prediction_level3 ?? selectedStock?.forecastPrice,
      user_feedback: type, error_pct: errorPct, weighted_reward: wr, comment,
    }).catch(() => {});
  }, [selectedStock]);

  /* ── Derived data ── */

  const portfolioHistory = useMemo(() => {
    if (!portfolio.length || !portfolio[0].history) return [];
    const inv = portfolio.reduce((s, x) => s + x.buyPrice * x.qty, 0);
    return portfolio[0].history.map((h, idx) => ({
      date:     h.date,
      value:    parseFloat(portfolio.reduce((s, x) => s + (x.history[idx]?.price ?? 0) * x.qty, 0).toFixed(2)),
      invested: parseFloat(inv.toFixed(2)),
    }));
  }, [portfolio]);

  const currentTotal  = portfolioHistory.length ? portfolioHistory[portfolioHistory.length - 1].value : 0;
  const totalInvested = useMemo(() => portfolio.reduce((s, x) => s + x.buyPrice * x.qty, 0), [portfolio]);
  const totalPnL      = currentTotal - totalInvested;
  const totalPnLPct   = totalInvested > 0 ? (totalPnL / totalInvested) * 100 : 0;
  const isPnLProfit   = totalPnL >= 0;

  /* ── Gate: onboarding ── */
  if (!authChecked) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100vh', background: 'var(--bg-page)', color: 'var(--text-muted)' }}>
        Loading...
      </div>
    );
  }
  if (!authed) {
    if (authView === 'landing') {
      return <LandingPage onLogin={() => setAuthView('login')} onSignup={() => setAuthView('register')} />;
    }
    return <OnboardingFlow onComplete={handleOnboardingComplete} initialStep={authView === 'register' ? 'REGISTER_OTP' : 'LOGIN'} onBackToLanding={() => setAuthView('landing')} />;
  }

  /* ── RENDER ── */
  return (
    <div style={{ ...css.page, minHeight: '100vh', fontFamily: 'system-ui, sans-serif', transition: 'background 0.3s, color 0.3s' }}>

      {/* ── Top bar ── */}
      <div style={{ padding: '28px 24px 0', maxWidth: 1280, margin: '0 auto', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <h1 style={{ fontSize: 52, fontWeight: 900, letterSpacing: '-0.05em', ...css.txt, margin: 0 }}>FINVY</h1>
          <p style={{ fontSize: 10, letterSpacing: '0.28em', textTransform: 'uppercase', ...css.muted, margin: '4px 0 0' }}>Live Market Intelligence</p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          {tradingConfig?.is_configured && (
            <div style={{ position: 'relative' }}>
              <button onClick={() => { setShowWalletAdd(v => !v); setWalletAddAmt(''); }} style={{
                display: 'flex', alignItems: 'center', gap: 6,
                fontSize: 10, fontWeight: 700, padding: '4px 12px', borderRadius: 99,
                background: 'rgba(74,222,128,0.08)', color: C.primary,
                border: '1px solid rgba(74,222,128,0.22)', cursor: 'pointer',
              }}>
                <Wallet size={12} />
                ₹{tradingConfig.virtual_cash.toLocaleString(undefined, { maximumFractionDigits: 0 })}
              </button>
              {showWalletAdd && (
                <div style={{
                  position: 'absolute', top: '110%', right: 0, zIndex: 50,
                  background: 'var(--bg-card)', border: '1px solid var(--border-soft)',
                  borderRadius: 12, padding: 12, minWidth: 200, boxShadow: '0 8px 24px rgba(0,0,0,0.4)',
                }}>
                  <label style={{ fontSize: 9, fontWeight: 700, ...(css.muted as any), display: 'block', marginBottom: 4, textTransform: 'uppercase' as const, letterSpacing: '0.05em' }}>Add Funds (₹)</label>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <input
                      type="number"
                      value={walletAddAmt}
                      onChange={e => setWalletAddAmt(e.target.value)}
                      placeholder="Amount"
                      autoFocus
                      style={{ ...(css.input as any), flex: 1, borderRadius: 6, padding: '6px 8px', fontSize: 11, outline: 'none', boxSizing: 'border-box' as const }}
                    />
                    <button onClick={async () => {
                      const add = Number(walletAddAmt);
                      if (!add || add <= 0) return;
                      const newTotal = tradingConfig.virtual_cash + add;
                      await axios.put(`/api/wallet/${userEmail}`, { amount: newTotal });
                      setTradingConfig(prev => prev ? { ...prev, virtual_cash: newTotal } : prev);
                      setShowWalletAdd(false); setWalletAddAmt('');
                    }} style={{
                      padding: '6px 12px', borderRadius: 6, fontSize: 10, fontWeight: 700,
                      background: 'rgba(74,222,128,0.15)', border: `1px solid rgba(74,222,128,0.30)`,
                      color: C.primary, cursor: 'pointer', whiteSpace: 'nowrap' as const,
                    }}>Add</button>
                  </div>
                </div>
              )}
            </div>
          )}
          <HeaderMenu userEmail={userEmail} onLogout={handleLogout} isDark={isDark} setIsDark={setIsDark} onProfileClick={() => navigate('/profile/personal')} />
          <div style={{
            display: 'flex', alignItems: 'center', gap: 6,
            fontSize: 10, fontWeight: 700, padding: '4px 12px', borderRadius: 99,
            background: isMarketOpen ? 'rgba(22,163,74,0.10)' : 'rgba(255,255,255,0.05)',
            color:      isMarketOpen ? C.green : 'var(--text-muted)',
            border: `1px solid ${isMarketOpen ? 'rgba(22,163,74,0.22)' : 'var(--border-soft)'}`,
          }}>
            <span style={{ animation: isMarketOpen ? 'pulse 2s infinite' : 'none' }}>&#9679;</span>
            {isMarketOpen ? 'NSE LIVE' : 'NSE CLOSED'}
            <span style={{ fontWeight: 400, opacity: 0.65, marginLeft: 2 }}>&middot; {nextEventLabel}</span>
          </div>
        </div>
      </div>

      <div style={{ maxWidth: 1280, margin: '0 auto', padding: '28px 16px 64px' }}>

        {/* ── Tab bar ── */}
        <div style={{
          display: 'inline-flex', background: 'var(--bg-inner)',
          border: '1px solid var(--border)', borderRadius: 12,
          padding: 4, gap: 2, marginBottom: 28,
        }}>
          {(['portfolio', 'watchlist'] as const).map(t => (
            <button key={t} onClick={() => setMainTab(t)} style={{
              padding: '8px 20px', borderRadius: 8, fontSize: 11, fontWeight: 700,
              background: mainTab === t ? 'var(--bg-card)' : 'transparent',
              color: mainTab === t ? C.primary : 'var(--text-muted)',
              border: mainTab === t ? '1px solid var(--border-soft)' : '1px solid transparent',
              cursor: 'pointer', textTransform: 'uppercase' as const, letterSpacing: '0.06em',
              transition: 'all 0.15s',
            }}>
              {t === 'portfolio' ? `Portfolio (${portfolio.length})` : `Watchlist (${watchlist.length})`}
            </button>
          ))}
        </div>

        <div>

        {/* ── Market Indices ── */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 20, marginBottom: 28 }}>
          {marketIndices.map((idx, i) => {
            const isUp = idx.change?.includes('+');
            return (
              <div key={i} style={{ ...css.card, padding: 20 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 10 }}>
                  <div>
                    <h3 style={{ ...sectionHead, marginBottom: 6 }}>{idx.name}</h3>
                    <p style={{ ...mono(22, 600), ...css.txt, margin: 0 }}>₹{idx.value?.toLocaleString()}</p>
                  </div>
                  <span style={{
                    ...pillBadge(
                      isUp ? 'rgba(22,163,74,0.10)' : 'rgba(220,38,38,0.10)',
                      isUp ? C.green : C.red,
                      isUp ? 'rgba(22,163,74,0.22)' : 'rgba(220,38,38,0.22)',
                    ),
                    fontSize: 11, padding: '4px 10px', borderRadius: 8,
                  }}>
                    {idx.change}
                  </span>
                </div>
                <div style={{ height: 52, marginTop: 6, opacity: 0.8 }} className="finvy-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={(idx.data ?? []).map((v: number) => ({ val: v }))}>
                      <Area type="monotone" dataKey="val" stroke={isUp ? C.green : C.red} fillOpacity={0.08} strokeWidth={1.5} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            );
          })}
        </div>

        {/* ── Triggered Orders Banner ── */}
        {triggeredOrders.length > 0 && (
          <div style={{
            ...css.card, padding: '14px 20px', marginBottom: 20,
            background: 'rgba(22,163,74,0.08)', border: '1px solid rgba(22,163,74,0.25)',
            display: 'flex', flexDirection: 'column', gap: 8,
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <CheckCircle size={14} style={{ color: C.green }} />
              <span style={{ fontSize: 11, fontWeight: 700, color: C.green, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                Orders Executed
              </span>
              <button onClick={() => setTriggeredOrders([])} style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', ...css.muted, fontSize: 10 }}>Dismiss</button>
            </div>
            {triggeredOrders.map(o => {
              const typeLabel: Record<string, string> = { stop_loss: 'Stop Loss', target_sell: 'Target Sell', limit_buy: 'Limit Buy' };
              const isSell = o.order_type !== 'limit_buy';
              return (
                <div key={o.id} style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 12, ...css.txt }}>
                  <span style={{ fontWeight: 700 }}>{o.ticker.replace('.NS', '')}</span>
                  <span style={{ fontSize: 10, padding: '2px 6px', borderRadius: 4, background: isSell ? 'rgba(239,68,68,0.12)' : 'rgba(74,222,128,0.12)', color: isSell ? C.red : C.primary }}>
                    {typeLabel[o.order_type] || o.order_type}
                  </span>
                  <span style={css.muted}>{o.qty} shares @ ₹{o.trigger_price_actual || o.trigger_price}</span>
                  {o.pnl != null && (
                    <span style={{ fontWeight: 700, color: o.pnl >= 0 ? C.green : C.red }}>
                      {o.pnl >= 0 ? '+' : ''}₹{o.pnl.toLocaleString()}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* ── Active Orders Strip ── */}
        {activeOrders.length > 0 && (
          <div style={{
            ...css.card, padding: '10px 20px', marginBottom: 20,
            display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Bell size={12} style={{ color: C.amber }} />
              <span style={{ fontSize: 10, fontWeight: 700, color: C.amber, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                {activeOrders.length} Active Order{activeOrders.length > 1 ? 's' : ''}
              </span>
            </div>
            {activeOrders.slice(0, 5).map(o => {
              const icon = o.order_type === 'stop_loss' ? <ShieldAlert size={10} /> : o.order_type === 'target_sell' ? <Target size={10} /> : <ShoppingCart size={10} />;
              return (
                <span key={o.id} style={{ fontSize: 10, padding: '3px 8px', borderRadius: 8, background: 'var(--bg-inner)', border: '1px solid var(--border-soft)', ...css.txt }}>
                  {icon} {o.ticker.replace('.NS', '')} @ ₹{o.trigger_price}
                </span>
              );
            })}
            {activeOrders.length > 5 && <span style={{ fontSize: 10, ...css.muted }}>+{activeOrders.length - 5} more</span>}
          </div>
        )}

        {/* ── Net Worth ── */}
        {portfolio.length > 0 && (
          <div style={{ ...css.card, padding: 28, marginBottom: 40 }} className="finvy-chart">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: 20 }}>
              <div>
                <h2 style={{ ...sectionHead, ...css.primary, letterSpacing: '0.15em', marginBottom: 8 }}>
                  <PieChart size={13} /> NET WORTH
                </h2>
                <div style={{ display: 'flex', alignItems: 'flex-end', gap: 20, flexWrap: 'wrap' }}>
                  <p style={{ ...mono(34), ...css.txt, margin: 0 }}>
                    ₹{currentTotal.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </p>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 2, paddingBottom: 4, borderLeft: '1px solid var(--border-soft)', paddingLeft: 20 }}>
                    <span style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.1em', ...css.muted }}>Total P&L</span>
                    <span style={{ ...mono(20), color: isPnLProfit ? C.green : C.red }}>
                      {isPnLProfit ? '+' : ''}₹{totalPnL.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                    <span style={{ ...mono(11), color: isPnLProfit ? C.green : C.red }}>
                      {isPnLProfit ? '▲' : '▼'} {Math.abs(totalPnLPct).toFixed(2)}%
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 2, paddingBottom: 4, borderLeft: '1px solid var(--border-soft)', paddingLeft: 20 }}>
                    <span style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.1em', ...css.muted }}>Invested</span>
                    <span style={{ ...mono(20), ...css.muted }}>
                      ₹{totalInvested.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                  </div>
                </div>
              </div>
            </div>
            <div style={{ height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={portfolioHistory}>
                  <defs>
                    <linearGradient id="grad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%"  stopColor={C.primary} stopOpacity={0.20} />
                      <stop offset="95%" stopColor={C.primary} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <Tooltip contentStyle={css.tooltip} />
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
                  <XAxis dataKey="date" stroke="var(--chart-axis)" tick={{ fontSize: 10, fill: 'var(--chart-axis)' }} />
                  <YAxis stroke="var(--chart-axis)" tick={{ fontSize: 10, fill: 'var(--chart-axis)' }} domain={['auto', 'auto']} />
                  <Area type="monotone" dataKey="value" stroke={C.primary} strokeWidth={2.5} fill="url(#grad)" name="Net Worth" />
                  <Line type="monotone" dataKey="invested" stroke={C.red} strokeWidth={1.5} strokeDasharray="5 5" dot={false} name="Invested" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {/* ── Trade Bar ── */}
        <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 48 }}>
          <div style={{ ...css.card, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, padding: 8, width: '100%', maxWidth: '100%' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '8px 16px', flex: 1, minWidth: 160 }}>
              <Search size={17} style={css.muted} />
              <input
                value={ticker} onChange={e => setTicker(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleTrade('buy')}
                style={{ background: 'transparent', border: 'none', ...css.txt, outline: 'none', width: '100%', fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', fontSize: 16 }}
                placeholder="RELIANCE.NS"
              />
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <input type="number" value={qty} min={1} step={1}
                onChange={e => { const v = e.target.value; if (v === '' || Number(v) > 0) setQty(v); }}
                style={{ ...css.input, borderRadius: 10, padding: '10px 14px', width: 80, textAlign: 'center', outline: 'none', fontSize: 14 }}
                placeholder="Qty" />
              <input type="number" value={buyPrice} onChange={e => setBuyPrice(e.target.value)}
                style={{ ...css.input, borderRadius: 10, padding: '10px 14px', width: 110, textAlign: 'center', outline: 'none', fontSize: 14 }}
                placeholder="Amount ₹" />
              <input type="date" value={buyDate} onChange={e => setBuyDate(e.target.value)}
                style={{ ...css.input, borderRadius: 10, padding: '10px 10px', width: 140, outline: 'none', fontSize: 12, ...css.muted }} />
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                onClick={() => handleTrade('buy')} disabled={loading} title="Buy — add to holdings"
                style={{
                  background: 'rgba(22,163,74,0.15)', color: C.green, fontWeight: 700,
                  padding: '10px 18px', borderRadius: 10, border: '1px solid rgba(22,163,74,0.30)',
                  cursor: loading ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center',
                  gap: 7, fontSize: 13, opacity: loading ? 0.7 : 1, transition: 'all 0.15s',
                }}
                onMouseEnter={e => !loading && (e.currentTarget.style.background = 'rgba(22,163,74,0.28)')}
                onMouseLeave={e => (e.currentTarget.style.background = 'rgba(22,163,74,0.15)')}
              >
                {loading ? <Loader className="animate-spin" size={15} /> : <ArrowUpCircle size={15} />} BUY
              </button>
              <button
                onClick={() => handleTrade('sell')} disabled={loading} title="Sell — reduce holdings"
                style={{
                  background: 'rgba(239,68,68,0.12)', color: C.red, fontWeight: 700,
                  padding: '10px 18px', borderRadius: 10, border: '1px solid rgba(239,68,68,0.28)',
                  cursor: loading ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center',
                  gap: 7, fontSize: 13, opacity: loading ? 0.7 : 1, transition: 'all 0.15s',
                }}
                onMouseEnter={e => !loading && (e.currentTarget.style.background = 'rgba(239,68,68,0.26)')}
                onMouseLeave={e => (e.currentTarget.style.background = 'rgba(239,68,68,0.12)')}
              >
                {loading ? <Loader className="animate-spin" size={15} /> : <ArrowDownCircle size={15} />} SELL
              </button>
            </div>
          </div>
        </div>

        {/* ── Portfolio + Trade History (side by side) ── */}
        {mainTab === 'portfolio' && (
        <div style={{ display: 'grid', gridTemplateColumns: portfolio.length > 0 ? '1fr 300px' : '1fr', gap: 24, alignItems: 'start' }}>
          {/* Portfolio Grid */}
          <div style={{ minWidth: 0 }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(270px, 1fr))', gap: 16, alignItems: 'start' }}>
              {portfolio.map(stock => (
                <PortfolioCard
                  key={stock.id}
                  stock={stock}
                  isAnalysing={analysisLoading === stock.id}
                  onSelect={() => setSelectedStockId(stock.id)}
                  onAnalyse={handleTriggerAnalysis}
                  onRemove={handleRemoveStock}
                  userEmail={userEmail}
                  agentEnabled={agentEnabled}
                  onRequestTerms={() => navigate('/profile/personal')}
                  factorsVersion={factorsVersion}
                />
              ))}
            </div>
          </div>

          {/* Trade History Side Panel */}
          {portfolio.length > 0 && (
            <div style={{ position: 'sticky', top: 20 }}>
              <TradeHistoryPanel email={userEmail} />
            </div>
          )}
        </div>
        )}

        {/* ── Watchlist ── */}
        {mainTab === 'watchlist' && (
        <div>
          {/* Add ticker input */}
          <div style={{ display: 'flex', gap: 8, marginBottom: 20, maxWidth: 400 }}>
            <input
              value={wlTicker}
              onChange={e => setWlTicker(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleAddToWatchlist()}
              placeholder="Add ticker (e.g. INFY)"
              style={{ ...(css.input as any), flex: 1, borderRadius: 8, padding: '8px 12px', fontSize: 12, outline: 'none', boxSizing: 'border-box' as const }}
            />
            <button onClick={handleAddToWatchlist} disabled={wlAdding} style={{
              padding: '8px 18px', borderRadius: 8, fontSize: 11, fontWeight: 700,
              background: 'rgba(74,222,128,0.12)', border: '1px solid rgba(74,222,128,0.30)',
              color: C.primary, cursor: wlAdding ? 'not-allowed' : 'pointer',
            }}>
              {wlAdding ? <Loader className="animate-spin" size={12} /> : '+ Add'}
            </button>
          </div>

          {watchlist.length === 0 ? (
            <div style={{ ...css.card, padding: 40, textAlign: 'center' as const }}>
              <Eye size={28} style={{ ...(css.muted as any), marginBottom: 10 }} />
              <p style={{ fontSize: 13, ...(css.muted as any), margin: 0 }}>
                No tickers in watchlist yet. Add one above to start tracking.
              </p>
              <p style={{ fontSize: 11, ...(css.muted as any), marginTop: 6, opacity: 0.7 }}>
                Set trading factors on watchlist items and the agent will auto-buy when conditions are met.
              </p>
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(270px, 1fr))', gap: 16, alignItems: 'start' }}>
              {watchlist.map(w => (
                <WatchlistCard
                  key={w.id}
                  item={w}
                  userEmail={userEmail}
                  agentEnabled={agentEnabled}
                  onRequestTerms={() => navigate('/profile/personal')}
                  onRemove={() => handleRemoveFromWatchlist(w.ticker)}
                />
              ))}
            </div>
          )}
        </div>
        )}

        <MarketOverview isMarketOpen={isMarketOpen} />

      </div>

      {/* ── Detail Modal ── */}
      {selectedStock && (
        <StockDetailModal
          stock={selectedStock}
          userEmail={userEmail}
          onClose={() => setSelectedStockId(null)}
          onFeedback={handleFeedback}
          onPortfolioChanged={() => {
            fetchPortfolio(userEmail);
            if (tradingConfig?.is_configured) {
              axios.get(`/api/trading-config/${userEmail}`).then(r => setTradingConfig(r.data)).catch(() => {});
            }
          }}
          onFactorsChanged={() => setFactorsVersion(v => v + 1)}
        />
      )}

        </div>{/* end main content wrapper */}

      {/* ── Profile Modal ── */}
      {showProfile && (
        <ProfileModal
          email={userEmail}
          initialSection={profileSection}
          onNavigate={(section) => navigate(`/profile/${section}`)}
          onClose={() => navigate('/home')}
          onDelete={handleLogout}
          agentEnabled={agentEnabled}
          onToggleAgent={(enabled) => {
            if (enabled) {
              localStorage.setItem('finvy_agent_terms', 'accepted');
              setAgentEnabled(true);
              if (!tradingConfig?.is_configured) setShowSetupWizard(true);
            } else {
              localStorage.removeItem('finvy_agent_terms');
              setAgentEnabled(false);
            }
          }}
        />
      )}

      {/* Agent terms now handled in sign-in flow; toggle available in Settings */}
      {showSetupWizard && (
        <SetupWizard email={userEmail} onComplete={handleSetupComplete} />
      )}
      {showWeeklyReview && tradingConfig && (
        <WeeklyReviewModal email={userEmail} tickers={portfolio.map(s => s.ticker)} onDismiss={handleDismissReview} />
      )}
    </div>
  );
}


 