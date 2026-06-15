import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowRight, ArrowLeft, GitCommit, Github, Linkedin, Globe } from 'lucide-react';

/* ═══════════════════════════════════════════════════════════════════════════
   FINVY · LANDING  (v5 — live terminal)
   ─────────────────────────────────────────────────────────────────────────
   Interactive: prices tick live, watchlist switches the chart, the chart
   has a hover crosshair with an OHLC readout. Green/red market palette.
   Views: 'home' | 'journey' | 'creators'. Always dark.
   ═══════════════════════════════════════════════════════════════════════════ */

interface LandingPageProps {
  onLogin:  () => void;   // → OnboardingFlow @ LOGIN
  onSignup: () => void;   // → OnboardingFlow @ REGISTER_OTP
}

type CSS = React.CSSProperties;
type View = 'home' | 'journey' | 'creators' | 'pillar';

const P = {
  page  : '#0a0a0f',
  panel : 'rgba(255,255,255,0.03)',
  border: 'rgba(255,255,255,0.10)',
  soft  : 'rgba(255,255,255,0.06)',
  hair  : 'rgba(255,255,255,0.045)',
  txt   : '#f0f0f8',
  sec   : 'rgba(240,240,248,0.72)',
  muted : 'rgba(240,240,248,0.45)',
  faint : 'rgba(240,240,248,0.22)',
  green : '#4ade80',
  red   : '#f87171',
  yellow: '#facc15',
};

const mono: CSS = { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace' };
const fmt = (n: number) => n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/* ═══════════════════════════════════════════════════════════════════════════
   JOURNEY — replace placeholders with your story. Timeline renders any count.
   ═══════════════════════════════════════════════════════════════════════════ */
const JOURNEY: { phase: string; date: string; title: string; story: string }[] = [
  { phase: 'ORIGIN',       date: 'Month 20XX', title: 'Where it started',
    story: 'Placeholder. The problem that started Finvy. Replace with your story.' },
  { phase: 'FIRST BUILD',  date: 'Month 20XX', title: 'The first version',
    story: 'Placeholder. The first prototype, the first stack, the first thing that broke.' },
  { phase: 'THE WALL',     date: 'Month 20XX', title: 'The hard part',
    story: 'Placeholder. The hardest stretch of the build and how you got through it.' },
  { phase: 'BREAKTHROUGH', date: 'Month 20XX', title: 'When it clicked',
    story: 'Placeholder. The first time the agent worked end to end.' },
  { phase: 'NOW',          date: 'Today',      title: 'Where Finvy stands',
    story: 'Placeholder. What Finvy is today, and what comes next.' },
];

/* ═══════════════════════════════════════════════════════════════════════════
   CREATORS — edit freely. Links are optional (set to '' to hide the icon).
   ═══════════════════════════════════════════════════════════════════════════ */
const CREATORS: {
  name: string; role: string; bio: string;
  github?: string; linkedin?: string; site?: string;
}[] = [
  {
    name: 'Vydik Chivukula',
    role: 'Founder · Engineering',
    bio : 'Placeholder. Your one or two line bio. What you do on Finvy, what you care about.',
    github  : 'https://github.com/chivukula-vydik',
    linkedin: '',
    site    : '',
  },
];

/* ── Injected styles ───────────────────────────────────────────────────── */
const STYLE_ID = 'finvy-landing-anim';
function injectStyles() {
  document.getElementById(STYLE_ID)?.remove();
  const s = document.createElement('style');
  s.id = STYLE_ID;
  s.textContent = `
    @keyframes finvyFadeUp { from { opacity:0; transform:translateY(12px); } to { opacity:1; transform:translateY(0); } }
    @keyframes finvyTicker { from { transform:translateX(0); } to { transform:translateX(-50%); } }
    @keyframes finvyBlink  { 0%,100% { opacity:1; } 50% { opacity:0.25; } }
    @keyframes finvyGlowGreen {
      0%   { opacity: 0; }
      14%  { opacity: 1; }
      30%  { opacity: 1; }
      46%  { opacity: 0; }
      100% { opacity: 0; }
    }
    @keyframes finvyGlowRed {
      0%   { opacity: 0; }
      50%  { opacity: 0; }
      64%  { opacity: 1; }
      80%  { opacity: 1; }
      96%  { opacity: 0; }
      100% { opacity: 0; }
    }
    .finvy-glow-green { opacity: 0; animation: finvyGlowGreen 12s ease-in-out infinite; }
    .finvy-glow-red   { opacity: 0; animation: finvyGlowRed   12s ease-in-out infinite; }
    .finvy-fade { animation: finvyFadeUp 0.8s cubic-bezier(0.22,1,0.36,1) both; }
    .finvy-ticker-track { animation: finvyTicker 42s linear infinite; }
    .finvy-blink { animation: finvyBlink 1.6s ease infinite; }
    .finvy-cta:hover { background: #86efac !important; }
    .finvy-ghost:hover { border-color: rgba(255,255,255,0.30) !important; color: #f0f0f8 !important; }
    .finvy-tab { background:none; border:none; cursor:pointer; padding:8px 2px; font-size:12px; font-weight:700; letter-spacing:0.05em; transition: color 0.2s; }
    .finvy-learn:hover { color: #4ade80 !important; }
    .finvy-link:hover { color: #f0f0f8 !important; border-color: rgba(255,255,255,0.3) !important; }
    .finvy-row { cursor: pointer; transition: background 0.5s; }
    .finvy-row:hover { background: rgba(255,255,255,0.035); }
    .finvy-row.flash-up   { background: rgba(74,222,128,0.10); transition: background 0.05s; }
    .finvy-row.flash-down { background: rgba(248,113,113,0.10); transition: background 0.05s; }
    .finvy-row.selected   { background: rgba(255,255,255,0.05); }
    .finvy-market { cursor: pointer; transition: text-shadow 0.2s; }
    .finvy-market:hover { text-shadow: 0 0 24px rgba(74,222,128,0.55); }
    .finvy-glass {
      background: linear-gradient(135deg, rgba(255,255,255,0.085), rgba(255,255,255,0.025));
      backdrop-filter: blur(20px) saturate(150%);
      -webkit-backdrop-filter: blur(20px) saturate(150%);
      border: 1px solid rgba(255,255,255,0.14);
      box-shadow: 0 8px 32px rgba(0,0,0,0.38), inset 0 1px 0 rgba(255,255,255,0.10);
    }
    .finvy-glass-dark {
      background: linear-gradient(160deg, rgba(20,20,30,0.62), rgba(8,8,14,0.55));
      backdrop-filter: blur(22px) saturate(140%);
      -webkit-backdrop-filter: blur(22px) saturate(140%);
      border: 1px solid rgba(255,255,255,0.13);
      box-shadow: 0 24px 80px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.08);
    }
    @media (prefers-reduced-motion: reduce) {
      .finvy-fade, .finvy-ticker-track, .finvy-blink, .finvy-glow-green, .finvy-glow-red { animation: none !important; }
    }
  `;
  document.head.appendChild(s);
}

const btnPrimary: CSS = {
  display: 'inline-flex', alignItems: 'center', gap: 8,
  background: P.green, color: '#000', fontWeight: 700, fontSize: 13,
  letterSpacing: '0.06em', padding: '13px 26px', borderRadius: 12,
  border: 'none', cursor: 'pointer', transition: 'background 0.2s',
};
const btnGhost: CSS = {
  display: 'inline-flex', alignItems: 'center', gap: 8,
  background: 'rgba(255,255,255,0.06)', color: P.sec, fontWeight: 700, fontSize: 13,
  letterSpacing: '0.04em', padding: '13px 26px', borderRadius: 12,
  border: '1px solid rgba(255,255,255,0.14)', cursor: 'pointer',
  backdropFilter: 'blur(14px)', WebkitBackdropFilter: 'blur(14px)',
  boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.08)',
  transition: 'border-color 0.2s, color 0.2s',
};

/* ── Background — green/red market glow ────────────────────────────────── */
function GridBackground() {
  return (
    <div style={{ position: 'fixed', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
      <div style={{
        position: 'absolute', inset: 0,
        backgroundImage: `
          linear-gradient(rgba(74,222,128,0.025) 1px, transparent 1px),
          linear-gradient(90deg, rgba(74,222,128,0.025) 1px, transparent 1px)
        `,
        backgroundSize: '48px 48px',
        maskImage: 'radial-gradient(ellipse 80% 60% at 50% 0%, black 40%, transparent 100%)',
        WebkitMaskImage: 'radial-gradient(ellipse 80% 60% at 50% 0%, black 40%, transparent 100%)',
      }} />
      <div className="finvy-glow-green" style={{ position: 'absolute', inset: 0, opacity: 0 }}>
        <div style={{
          position: 'absolute', top: 0, bottom: 0, left: 0, width: 180,
          background: 'linear-gradient(90deg, rgba(74,222,128,0.14), transparent)',
        }} />
        <div style={{
          position: 'absolute', top: 0, bottom: 0, right: 0, width: 180,
          background: 'linear-gradient(270deg, rgba(74,222,128,0.14), transparent)',
        }} />
      </div>
      <div className="finvy-glow-red" style={{ position: 'absolute', inset: 0, opacity: 0 }}>
        <div style={{
          position: 'absolute', top: 0, bottom: 0, left: 0, width: 180,
          background: 'linear-gradient(90deg, rgba(248,113,113,0.13), transparent)',
        }} />
        <div style={{
          position: 'absolute', top: 0, bottom: 0, right: 0, width: 180,
          background: 'linear-gradient(270deg, rgba(248,113,113,0.13), transparent)',
        }} />
      </div>
    </div>
  );
}

/* ═══════════════════════════════════════════════════════════════════════════
   LIVE PRICE ENGINE
   ═══════════════════════════════════════════════════════════════════════════ */

interface Candle { o: number; h: number; l: number; c: number; }
interface Quote  { sym: string; base: number; ltp: number; prevClose: number; candles: Candle[]; flash: 'up' | 'down' | null; }

const SYMBOLS: { sym: string; base: number }[] = [
  { sym: 'RELIANCE',   base: 2984.65 },
  { sym: 'TCS',        base: 4118.30 },
  { sym: 'HDFCBANK',   base: 1672.10 },
  { sym: 'INFY',       base: 1548.85 },
  { sym: 'TATAMOTORS', base: 1043.20 },
  { sym: 'ICICIBANK',  base: 1224.45 },
];

function rng(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function genHistory(sym: string, base: number, n = 18): Candle[] {
  const r = rng(sym.split('').reduce((a, ch) => a + ch.charCodeAt(0), 7));
  const out: Candle[] = [];
  let price = base * (0.985 + r() * 0.01);
  for (let i = 0; i < n; i++) {
    const drift = (r() - 0.46) * base * 0.006;
    const o = price;
    const c = price + drift;
    const h = Math.max(o, c) + r() * base * 0.0025;
    const l = Math.min(o, c) - r() * base * 0.0025;
    out.push({ o, h, l, c });
    price = c;
  }
  return out;
}

function usePrices() {
  const [quotes, setQuotes] = useState<Quote[]>(() =>
    SYMBOLS.map(({ sym, base }) => {
      const candles = genHistory(sym, base);
      const ltp = candles[candles.length - 1].c;
      return { sym, base, ltp, prevClose: base * 0.992, candles, flash: null };
    })
  );

  useEffect(() => {
    const id = setInterval(() => {
      setQuotes(qs => qs.map(q => {
        if (Math.random() < 0.45) return q;
        const delta = (Math.random() - 0.485) * q.base * 0.0011;
        const ltp = Math.max(q.base * 0.9, q.ltp + delta);
        const candles = q.candles.slice();
        const lastC = { ...candles[candles.length - 1] };
        lastC.c = ltp;
        lastC.h = Math.max(lastC.h, ltp);
        lastC.l = Math.min(lastC.l, ltp);
        candles[candles.length - 1] = lastC;
        return { ...q, ltp, candles, flash: delta >= 0 ? 'up' : 'down' };
      }));
      setTimeout(() => setQuotes(qs => qs.map(q => q.flash ? { ...q, flash: null } : q)), 450);
    }, 1400);
    return () => clearInterval(id);
  }, []);

  return quotes;
}

const chgPct = (q: Quote) => ((q.ltp - q.prevClose) / q.prevClose) * 100;

/* ═══════════════════════════════════════════════════════════════════════════
   THE TERMINAL
   ═══════════════════════════════════════════════════════════════════════════ */

const LOG_POOL: { type: string; color: string; line: string }[] = [
  { type: 'EXEC',  color: P.green,  line: 'SELL 12 TATAMOTORS @ 1,043.20 · TARGET +6.1%' },
  { type: 'SIG',   color: P.green,  line: 'BUY TCS · MODEL CONF 0.84 · SENTIMENT +0.41' },
  { type: 'GUARD', color: P.yellow, line: 'STOP-LOSS ARMED INFY @ 1,540.00' },
  { type: 'NEWS',  color: P.sec,    line: 'HDFCBANK · 14 SOURCES SCORED · NET +0.62' },
  { type: 'FCST',  color: P.green,  line: 'RELIANCE 7D +2.4% · 21D +4.1% · CONF 0.81' },
  { type: 'EXEC',  color: P.green,  line: 'BUY 8 INFY @ 1,548.85 · LIMIT FILLED' },
  { type: 'RISK',  color: P.red,    line: 'PORTFOLIO BETA 1.08 · EXPOSURE WITHIN BOUNDS' },
  { type: 'SIG',   color: P.red,    line: 'EXIT ITC · MOMENTUM REVERSAL · CONF 0.77' },
];

function useClock() {
  const [t, setT] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setT(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  return t.toLocaleTimeString('en-IN', { hour12: false });
}

const VB = { w: 560, h: 200, padTop: 14, padBot: 18 };

function CandleChart({ q }: { q: Quote }) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);

  const candles = q.candles;
  const n = candles.length;
  const histW = VB.w * 0.74;
  const slot = histW / n;
  const bodyW = Math.min(13, slot * 0.62);

  const { lo, hi } = useMemo(() => {
    let lo = Infinity, hi = -Infinity;
    candles.forEach(c => { lo = Math.min(lo, c.l); hi = Math.max(hi, c.h); });
    const pad = (hi - lo) * 0.28 || 1;
    return { lo: lo - pad * 0.4, hi: hi + pad };
  }, [candles]);
  const y = (p: number) => VB.padTop + (1 - (p - lo) / (hi - lo)) * (VB.h - VB.padTop - VB.padBot);

  const last = candles[n - 1];
  const nowX = histW;
  const mom = (last.c - candles[Math.max(0, n - 6)].c) * 0.9;
  const fEnd = last.c + mom * 1.6;
  const bandTop = y(Math.max(last.c, fEnd) + Math.abs(mom) * 0.9 + (hi - lo) * 0.02);
  const bandBot = y(Math.min(last.c, fEnd) - Math.abs(mom) * 0.6 - (hi - lo) * 0.02);
  const fcUp = fEnd >= last.c;
  const fcColor = fcUp ? P.green : P.red;

  const onMove = (e: React.MouseEvent | React.TouchEvent) => {
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    const clientX = 'touches' in e ? e.touches[0]?.clientX : (e as React.MouseEvent).clientX;
    if (clientX == null) return;
    const x = ((clientX - rect.left) / rect.width) * VB.w;
    if (x > histW) { setHover(null); return; }
    setHover(Math.max(0, Math.min(n - 1, Math.floor(x / slot))));
  };

  const hc = hover != null ? candles[hover] : null;
  const hUp = hc ? hc.c >= hc.o : true;

  return (
    <div style={{ padding: '12px 14px 6px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', minHeight: 18, marginBottom: 4, flexWrap: 'wrap', gap: 6 }}>
        {hc ? (
          <span style={{ ...mono, fontSize: 10, letterSpacing: '0.06em', color: P.muted }}>
            O <span style={{ color: P.sec }}>{fmt(hc.o)}</span>{'  '}
            H <span style={{ color: P.green }}>{fmt(hc.h)}</span>{'  '}
            L <span style={{ color: P.red }}>{fmt(hc.l)}</span>{'  '}
            C <span style={{ color: hUp ? P.green : P.red, fontWeight: 700 }}>{fmt(hc.c)}</span>
          </span>
        ) : (
          <span style={{ ...mono, fontSize: 10, letterSpacing: '0.06em', color: P.faint }}>
            HOVER FOR OHLC · AGENT 7D <span style={{ color: fcColor, fontWeight: 700 }}>{fcUp ? '+' : ''}{(((fEnd - last.c) / last.c) * 100).toFixed(1)}%</span> · CONF 0.81
          </span>
        )}
        <span style={{ ...mono, fontSize: 10, fontWeight: 700, color: chgPct(q) >= 0 ? P.green : P.red }}>
          LTP {fmt(q.ltp)}
        </span>
      </div>

      <svg
        ref={svgRef} viewBox={`0 0 ${VB.w} ${VB.h}`} width="100%" height="auto"
        preserveAspectRatio="none" style={{ display: 'block', cursor: 'crosshair', touchAction: 'pan-y' }}
        onMouseMove={onMove} onMouseLeave={() => setHover(null)}
        onTouchStart={onMove} onTouchMove={onMove} onTouchEnd={() => setHover(null)}
      >
        {[0.2, 0.4, 0.6, 0.8].map(f => (
          <line key={f} x1="0" y1={VB.h * f} x2={VB.w} y2={VB.h * f} stroke={P.hair} strokeWidth="1" />
        ))}
        {candles.map((c, i) => {
          const cx = i * slot + slot / 2;
          const up = c.c >= c.o;
          const col = up ? P.green : P.red;
          const top = y(Math.max(c.o, c.c));
          const bot = y(Math.min(c.o, c.c));
          return (
            <g key={i} opacity={hover != null && hover !== i ? 0.45 : 1} style={{ transition: 'opacity 0.15s' }}>
              <line x1={cx} y1={y(c.h)} x2={cx} y2={y(c.l)} stroke={col} strokeWidth="1" opacity="0.75" />
              <rect x={cx - bodyW / 2} y={top} width={bodyW} height={Math.max(1.5, bot - top)} rx="1"
                fill={up ? 'rgba(74,222,128,0.85)' : 'rgba(248,113,113,0.85)'} />
            </g>
          );
        })}
        <path d={`M${nowX},${y(last.c)} L${VB.w},${y(fEnd)} L${VB.w},${bandBot} L${nowX},${y(last.c)} Z
                  M${nowX},${y(last.c)} L${VB.w},${y(fEnd)} L${VB.w},${bandTop} L${nowX},${y(last.c)} Z`}
          fill={fcUp ? 'rgba(74,222,128,0.08)' : 'rgba(248,113,113,0.08)'} stroke="none" />
        <line x1={nowX} y1={y(last.c)} x2={VB.w} y2={y(fEnd)}
          stroke={fcColor} strokeWidth="1.6" strokeDasharray="5 4" />
        <line x1={nowX} y1="0" x2={nowX} y2={VB.h} stroke="rgba(240,240,248,0.18)" strokeWidth="1" strokeDasharray="2 4" />
        <circle cx={nowX} cy={y(last.c)} r="3" fill={fcColor} />
        {hover != null && hc && (
          <g pointerEvents="none">
            <line x1={hover * slot + slot / 2} y1="0" x2={hover * slot + slot / 2} y2={VB.h}
              stroke="rgba(240,240,248,0.25)" strokeWidth="1" strokeDasharray="3 3" />
            <line x1="0" y1={y(hc.c)} x2={VB.w} y2={y(hc.c)}
              stroke="rgba(240,240,248,0.18)" strokeWidth="1" strokeDasharray="3 3" />
            <circle cx={hover * slot + slot / 2} cy={y(hc.c)} r="3.5" fill="none"
              stroke={hUp ? P.green : P.red} strokeWidth="1.5" />
          </g>
        )}
      </svg>
      <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 2px 4px' }}>
        <span style={{ ...mono, fontSize: 9, color: P.faint, letterSpacing: '0.1em' }}>09:15</span>
        <span style={{ ...mono, fontSize: 9, color: P.sec, letterSpacing: '0.1em' }}>NOW</span>
        <span style={{ ...mono, fontSize: 9, color: fcColor, letterSpacing: '0.1em' }}>T+7D</span>
      </div>
    </div>
  );
}

function Terminal({ quotes }: { quotes: Quote[] }) {
  const clock = useClock();
  const [selected, setSelected] = useState('TATAMOTORS');
  const [logIdx, setLogIdx] = useState(4);
  const [stamps] = useState<string[]>(() => {
    const now = new Date();
    return Array.from({ length: LOG_POOL.length * 2 }, (_, i) => {
      const d = new Date(now.getTime() - i * 47000);
      return d.toLocaleTimeString('en-IN', { hour12: false });
    });
  });

  useEffect(() => {
    const id = setInterval(() => setLogIdx(i => i + 1), 3200);
    return () => clearInterval(id);
  }, []);

  const rows = Array.from({ length: 5 }, (_, i) => {
    const item = LOG_POOL[(logIdx - i + LOG_POOL.length * 4) % LOG_POOL.length];
    return { ...item, ts: stamps[i] };
  });

  const sel = quotes.find(q => q.sym === selected) ?? quotes[0];
  const cell: CSS = { padding: '9px 14px', borderBottom: `1px solid ${P.hair}` };

  return (
    <div className="finvy-fade finvy-glass-dark" style={{
      animationDelay: '0.2s',
      width: '100%', maxWidth: 1080, margin: '0 auto',
      borderRadius: 18, overflow: 'hidden',
    }}>
      <div style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        padding: '10px 16px', borderBottom: `1px solid ${P.soft}`, background: 'rgba(0,0,0,0.45)',
      }}>
        <span style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.18em', color: P.muted }}>
          FINVY · AGENT TERMINAL
        </span>
        <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
          <span style={{ ...mono, fontSize: 10, color: P.faint, letterSpacing: '0.08em' }}>NSE · EQ</span>
          <span style={{ ...mono, fontSize: 10, color: P.muted, letterSpacing: '0.08em' }}>{clock} IST</span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, ...mono, fontSize: 10, fontWeight: 700, color: P.green, letterSpacing: '0.1em' }}>
            <span className="finvy-blink" style={{ fontSize: 8 }}>●</span> LIVE
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap' }}>
        <div style={{ flex: '1 1 250px', minWidth: 240, borderRight: `1px solid ${P.soft}` }}>
          <div style={{ ...cell, display: 'flex', justifyContent: 'space-between', background: 'rgba(0,0,0,0.3)' }}>
            <span style={{ ...mono, fontSize: 9, fontWeight: 700, letterSpacing: '0.16em', color: P.faint }}>SYMBOL</span>
            <span style={{ ...mono, fontSize: 9, fontWeight: 700, letterSpacing: '0.16em', color: P.faint }}>LTP / CHG</span>
          </div>
          {quotes.map(q => {
            const pct = chgPct(q);
            const up = pct >= 0;
            return (
              <div
                key={q.sym}
                role="button" tabIndex={0}
                onClick={() => setSelected(q.sym)}
                onKeyDown={e => (e.key === 'Enter' || e.key === ' ') && setSelected(q.sym)}
                className={`finvy-row${q.flash ? ` flash-${q.flash}` : ''}${selected === q.sym ? ' selected' : ''}`}
                style={{
                  ...cell, display: 'flex', justifyContent: 'space-between', alignItems: 'baseline',
                  boxShadow: `inset 2px 0 0 ${up ? 'rgba(74,222,128,0.5)' : 'rgba(248,113,113,0.5)'}`,
                  outline: 'none',
                }}
              >
                <span style={{ ...mono, fontSize: 12, fontWeight: 700, color: selected === q.sym ? P.txt : P.sec }}>
                  {q.sym}
                </span>
                <span style={{ textAlign: 'right' }}>
                  <span style={{ ...mono, fontSize: 12, color: P.sec }}>{fmt(q.ltp)}</span>
                  <span style={{ ...mono, fontSize: 11, fontWeight: 700, marginLeft: 10, color: up ? P.green : P.red }}>
                    {up ? '+' : ''}{pct.toFixed(2)}%
                  </span>
                </span>
              </div>
            );
          })}
          <div style={{ padding: '8px 14px' }}>
            <span style={{ ...mono, fontSize: 9, color: P.faint, letterSpacing: '0.12em' }}>TAP A SYMBOL TO CHART IT</span>
          </div>
        </div>

        <div style={{ flex: '2 1 420px', minWidth: 300 }}>
          <div style={{ ...cell, display: 'flex', justifyContent: 'space-between', background: 'rgba(0,0,0,0.3)' }}>
            <span style={{ ...mono, fontSize: 9, fontWeight: 700, letterSpacing: '0.16em', color: P.faint }}>
              {sel.sym} · 1D · AGENT FORECAST OVERLAY
            </span>
            <span style={{ ...mono, fontSize: 9, fontWeight: 700, letterSpacing: '0.1em', color: chgPct(sel) >= 0 ? P.green : P.red }}>
              {chgPct(sel) >= 0 ? '+' : ''}{chgPct(sel).toFixed(2)}%
            </span>
          </div>
          <CandleChart q={sel} />
        </div>
      </div>

      <div style={{ borderTop: `1px solid ${P.soft}` }}>
        <div style={{ ...cell, background: 'rgba(0,0,0,0.3)' }}>
          <span style={{ ...mono, fontSize: 9, fontWeight: 700, letterSpacing: '0.16em', color: P.faint }}>AGENT LOG</span>
        </div>
        {rows.map((r, i) => (
          <div key={`${r.type}-${i}`} style={{
            display: 'flex', alignItems: 'center',
            padding: '8px 14px', borderBottom: i < rows.length - 1 ? `1px solid ${P.hair}` : 'none',
            opacity: 1 - i * 0.16, transition: 'opacity 0.5s',
          }}>
            <span style={{ ...mono, fontSize: 11, color: P.faint, width: 78, flexShrink: 0 }}>{r.ts}</span>
            <span style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.1em', color: r.color, width: 64, flexShrink: 0 }}>{r.type}</span>
            <span style={{ ...mono, fontSize: 11, color: P.sec, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{r.line}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ── Ticker strip ───────────────────────────────────────────────────────── */
function TickerStrip({ quotes }: { quotes: Quote[] }) {
  const row = (
    <>
      {quotes.map(q => {
        const pct = chgPct(q);
        return (
          <span key={q.sym} style={{ display: 'inline-flex', alignItems: 'center', gap: 8, padding: '0 28px' }}>
            <span style={{ ...mono, fontSize: 11, fontWeight: 700, color: P.sec }}>{q.sym}</span>
            <span style={{ ...mono, fontSize: 11, color: P.muted }}>{fmt(q.ltp)}</span>
            <span style={{ ...mono, fontSize: 11, fontWeight: 700, color: pct >= 0 ? P.green : P.red }}>
              {pct >= 0 ? '+' : ''}{pct.toFixed(2)}%
            </span>
          </span>
        );
      })}
    </>
  );
  return (
    <div style={{
      overflow: 'hidden', borderTop: '1px solid rgba(255,255,255,0.12)', borderBottom: '1px solid rgba(255,255,255,0.12)',
      padding: '10px 0', background: 'rgba(255,255,255,0.04)',
      backdropFilter: 'blur(16px)', WebkitBackdropFilter: 'blur(16px)',
      boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.06)',
    }} aria-hidden="true">
      <div className="finvy-ticker-track" style={{ display: 'inline-flex', whiteSpace: 'nowrap' }}>
        {row}{row}
      </div>
    </div>
  );
}

/* ── Pillars ────────────────────────────────────────────────────────────── */
const PILLARS: { n: string; word: string; line: string; accent: string; details: string[] }[] = [
  {
    n: '01', word: 'FORECAST', accent: P.green,
    line: 'Our in-house AI reads the market and shows you where it could go next.',
    details: [
      'We built our in-house AI model from the ground up. It has studied years of market history. The rallies, the crashes, the slow boring weeks. It uses all of that to look ahead.',
      'Pick any stock you own or follow. The model gives you a clear view of where the price could be tomorrow, next week and next month. Not a tip from a stranger. A read from something that never stops studying.',
      'And it is honest with you. Every forecast comes with a confidence level. When the model is sure, you will know. When the picture is unclear, you will know that too. No fake certainty, ever.',
    ],
  },
  {
    n: '02', word: 'WATCH', accent: P.yellow,
    line: 'It watches the market every second, so you never have to.',
    details: [
      'Prices move while you are working, eating, sleeping. Your agent sees every move on every stock that matters to you, the moment it happens.',
      'When news breaks about one of your companies, the agent reads it instantly and works out whether it is good or bad for you. Usually before most people have even opened the article.',
      'It also keeps a quiet eye on your risk in the background. How exposed you are, where the pressure is building, and when something does not look right. You stay informed without staring at a screen all day.',
    ],
  },
  {
    n: '03', word: 'EXECUTE', accent: P.red,
    line: 'Set your rules once. It acts on them every single time.',
    details: [
      'Tell the agent your plan one time. Sell if the price falls to this level. Take profit at that level. Buy if it dips to here. That is all it needs from you.',
      'When the moment arrives, it acts instantly. No fear, no greed, no hesitation. The exact trade you wanted, at the exact moment you wanted it. Even if you are in a meeting, or asleep.',
      'Nothing happens behind your back. Every action is recorded with the time and the reason. You can always see what it did and why. Your money, your rules, its discipline.',
    ],
  },
];

function Pillar({ p, onMore }: { p: typeof PILLARS[number]; onMore: () => void }) {
  return (
    <div className="finvy-glass" style={{
      padding: '26px 24px 22px',
      borderRadius: 18,
      borderTop: `2px solid ${p.accent}66`,
      height: '100%', minHeight: 230,
      display: 'flex', flexDirection: 'column',
      boxSizing: 'border-box',
    }}>
      <span style={{ ...mono, fontSize: 10, color: p.accent, letterSpacing: '0.2em' }}>{p.n}</span>
      <h2 style={{ fontSize: 28, fontWeight: 900, letterSpacing: '-0.02em', margin: '10px 0 10px', color: P.txt }}>
        {p.word}
      </h2>
      <p style={{ fontSize: 13, lineHeight: 1.65, color: P.muted, margin: '0 0 18px', maxWidth: 300 }}>{p.line}</p>
      <button className="finvy-learn" onClick={onMore} style={{
        display: 'inline-flex', alignItems: 'center', gap: 6,
        background: 'none', border: 'none', cursor: 'pointer', padding: 0,
        marginTop: 'auto', alignSelf: 'flex-start',
        ...mono, fontSize: 11, fontWeight: 700, letterSpacing: '0.12em', color: P.muted,
        transition: 'color 0.2s',
      }}>
        LEARN MORE <ArrowRight size={12} />
      </button>
    </div>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   VIEW · PILLAR DETAIL
   ═══════════════════════════════════════════════════════════════════════ */
function PillarDetailView({ idx, onBack }: { idx: number; onBack: () => void }) {
  const p = PILLARS[idx];
  return (
    <section style={{ maxWidth: 760, margin: '0 auto', padding: '48px 24px 96px' }}>
      <button onClick={onBack} style={{
        display: 'inline-flex', alignItems: 'center', gap: 6, background: 'none', border: 'none',
        color: P.muted, fontSize: 12, fontWeight: 700, cursor: 'pointer', padding: 0, marginBottom: 32,
      }}>
        <ArrowLeft size={14} /> Home
      </button>
      <p style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.34em', color: p.accent, margin: 0, textTransform: 'uppercase' }}>
        {p.n} · The Agent
      </p>
      <h1 style={{ fontSize: 'clamp(40px, 6vw, 64px)', fontWeight: 900, letterSpacing: '-0.05em', margin: '14px 0 10px', lineHeight: 1.0 }}>
        {p.word}
      </h1>
      <p style={{ fontSize: 16, lineHeight: 1.6, color: P.sec, margin: '0 0 40px', maxWidth: 520 }}>
        {p.line}
      </p>
      <div className="finvy-glass" style={{ borderRadius: 18, borderTop: `2px solid ${p.accent}66`, padding: 'clamp(24px, 4vw, 40px)' }}>
        {p.details.map((d, i) => (
          <p key={i} style={{ fontSize: 15, lineHeight: 1.85, color: P.sec, margin: i === 0 ? 0 : '22px 0 0' }}>
            {d}
          </p>
        ))}
      </div>
      <div style={{ marginTop: 36 }}>
        <button className="finvy-ghost" onClick={onBack} style={btnGhost}>
          <ArrowLeft size={15} /> Go back
        </button>
      </div>
    </section>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   EASTER EGG — MarketWord
   ─────────────────────────────────────────────────────────────────────
   Click "market": a compact terminal quote card appears below the word,
   types out a stock lookup line character by character, then shows a
   live-style quote with a blinking cursor. Fades out after 3s.
   Feels like the agent just looked it up. No layout disruption.
   ═══════════════════════════════════════════════════════════════════════ */

const QUOTE_POOL: { sym: string; ltp: string; chg: string; up: boolean; signal: string }[] = [
  { sym: 'RELIANCE',   ltp: '2,984.65', chg: '+1.24%', up: true,  signal: 'ACCUMULATE' },
  { sym: 'TCS',        ltp: '4,118.30', chg: '+0.61%', up: true,  signal: 'BUY'        },
  { sym: 'HDFCBANK',   ltp: '1,672.10', chg: '-0.38%', up: false, signal: 'HOLD'       },
  { sym: 'INFY',       ltp: '1,548.85', chg: '+0.92%', up: true,  signal: 'BUY'        },
  { sym: 'TATAMOTORS', ltp: '1,043.20', chg: '-1.05%', up: false, signal: 'WATCH'      },
  { sym: 'ICICIBANK',  ltp: '1,224.45', chg: '+0.77%', up: true,  signal: 'ACCUMULATE' },
  { sym: 'NIFTY 50',   ltp: '24,831.0', chg: '+0.44%', up: true,  signal: 'BULLISH'    },
  { sym: 'SENSEX',     ltp: '81,520.4', chg: '+0.39%', up: true,  signal: 'BULLISH'    },
];

let _qOverlay: HTMLDivElement | null = null;
function getQOverlay(): HTMLDivElement {
  if (!_qOverlay) {
    _qOverlay = document.createElement('div');
    _qOverlay.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:99999;';
    document.body.appendChild(_qOverlay);
  }
  return _qOverlay;
}

function showQuoteCard(anchorRect: DOMRect) {
  const overlay = getQOverlay();
  const q = QUOTE_POOL[Math.floor(Math.random() * QUOTE_POOL.length)];
  const mono = 'ui-monospace,SFMono-Regular,Menlo,monospace';
  const green = '#4ade80', red = '#f87171', muted = 'rgba(240,240,248,0.45)', faint = 'rgba(240,240,248,0.22)';
  const col = q.up ? green : red;

  /* Card — centred under the word */
  const card = document.createElement('div');
  const cardW = 230;
  const cardX = Math.min(
    Math.max(anchorRect.left + anchorRect.width / 2 - cardW / 2, 12),
    window.innerWidth - cardW - 12
  );
  const cardY = anchorRect.bottom + 14;

  card.style.cssText = `
    position:fixed; left:${cardX}px; top:${cardY}px; width:${cardW}px;
    background:rgba(10,10,15,0.96);
    border:1px solid rgba(255,255,255,0.13);
    border-top:2px solid ${col};
    border-radius:12px;
    padding:14px 16px 12px;
    box-shadow:0 16px 48px rgba(0,0,0,0.6);
    font-family:${mono};
    opacity:0;
    transition:opacity 0.18s ease;
  `;

  /* Prompt line that types itself out */
  const prompt = document.createElement('div');
  prompt.style.cssText = `font-size:10px; color:${faint}; letter-spacing:0.08em; margin-bottom:10px; min-height:14px;`;
  card.appendChild(prompt);

  /* Quote row */
  const quoteRow = document.createElement('div');
  quoteRow.style.cssText = `display:flex; justify-content:space-between; align-items:baseline; margin-bottom:8px;`;

  const symEl = document.createElement('span');
  symEl.textContent = q.sym;
  symEl.style.cssText = `font-size:13px; font-weight:700; color:#f0f0f8; letter-spacing:0.02em;`;

  const ltpEl = document.createElement('span');
  ltpEl.textContent = `₹${q.ltp}`;
  ltpEl.style.cssText = `font-size:13px; font-weight:700; color:#f0f0f8;`;

  quoteRow.appendChild(symEl);
  quoteRow.appendChild(ltpEl);
  card.appendChild(quoteRow);

  /* Change + signal row */
  const metaRow = document.createElement('div');
  metaRow.style.cssText = `display:flex; justify-content:space-between; align-items:center;`;

  const chgEl = document.createElement('span');
  chgEl.textContent = q.chg;
  chgEl.style.cssText = `font-size:12px; font-weight:700; color:${col};`;

  const sigEl = document.createElement('span');
  sigEl.style.cssText = `
    font-size:9px; font-weight:700; letter-spacing:0.14em;
    color:${col}; background:${q.up ? 'rgba(74,222,128,0.10)' : 'rgba(248,113,113,0.10)'};
    border:1px solid ${q.up ? 'rgba(74,222,128,0.28)' : 'rgba(248,113,113,0.28)'};
    border-radius:4px; padding:2px 7px;
  `;
  sigEl.textContent = q.signal;

  metaRow.appendChild(chgEl);
  metaRow.appendChild(sigEl);
  card.appendChild(metaRow);

  /* Blinking cursor bar at bottom */
  const cursor = document.createElement('div');
  cursor.style.cssText = `
    margin-top:10px; height:1px;
    background:linear-gradient(90deg,${col},transparent);
    animation:finvyCursorPulse 0.9s ease infinite alternate;
  `;
  card.appendChild(cursor);

  /* Inject cursor pulse keyframe once */
  if (!document.getElementById('finvy-cursor-kf')) {
    const s = document.createElement('style');
    s.id = 'finvy-cursor-kf';
    s.textContent = `@keyframes finvyCursorPulse { from { opacity:1; } to { opacity:0.15; } }`;
    document.head.appendChild(s);
  }

  overlay.appendChild(card);

  /* Fade card in */
  requestAnimationFrame(() => { card.style.opacity = '1'; });

  /* Type the prompt line character by character */
  const promptText = `> QUOTE ${q.sym} NSE`;
  let i = 0;
  const typeId = setInterval(() => {
    prompt.textContent = promptText.slice(0, ++i) + (i < promptText.length ? '█' : '');
    if (i >= promptText.length) clearInterval(typeId);
  }, 38);

  /* Fade out and remove after 3s */
  setTimeout(() => {
    card.style.transition = 'opacity 0.4s ease';
    card.style.opacity = '0';
    setTimeout(() => card.parentNode?.removeChild(card), 420);
  }, 3000);
}

function MarketWord({ children }: { children: React.ReactNode }) {
  const wordRef = useRef<HTMLSpanElement>(null);

  const fire = () => {
    const el = wordRef.current;
    if (!el) return;
    showQuoteCard(el.getBoundingClientRect());
  };

  return (
    <span className="finvy-market" ref={wordRef} onClick={fire} style={{ display: 'inline-block' }}>
      {children}
    </span>
  );
}

/* ── Split-flap logo ────────────────────────────────────────────────────── */
const FLAP_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789▲▼₹%';

function FinvyLogo() {
  const word = 'FINVY';
  const [letters, setLetters] = useState<{ ch: string; tone: 'up' | 'down' | null }[] | null>(null);
  const running = useRef(false);

  const flip = () => {
    if (running.current) return;
    running.current = true;
    const start = Date.now();
    const settleAt = word.split('').map((_, i) => 340 + i * 110);

    const id = setInterval(() => {
      const t = Date.now() - start;
      let done = true;
      const next = word.split('').map((target, i) => {
        if (t >= settleAt[i]) return { ch: target, tone: null as null };
        done = false;
        return {
          ch: FLAP_CHARS[Math.floor(Math.random() * FLAP_CHARS.length)],
          tone: (Math.random() > 0.5 ? 'up' : 'down') as 'up' | 'down',
        };
      });
      if (done) {
        clearInterval(id);
        running.current = false;
        setLetters(null);
      } else {
        setLetters(next);
      }
    }, 45);
  };

  return (
    <span onMouseEnter={flip} onTouchStart={flip} style={{ display: 'inline-block' }}>
      <span style={{
        position: 'relative', display: 'inline-block',
        fontSize: 34, fontWeight: 900, letterSpacing: '-0.055em', lineHeight: 1, color: P.txt,
      }}>
        <span style={{ visibility: letters ? 'hidden' : 'visible' }}>{word}</span>
        {letters && (
          <span style={{
            position: 'absolute', inset: 0,
            display: 'flex', justifyContent: 'space-between', alignItems: 'center',
            letterSpacing: 0,
          }}>
            {letters.map((l, i) => (
              <span key={i} style={{
                color: l.tone === 'up' ? P.green : l.tone === 'down' ? P.red : P.txt,
                flex: '0 0 auto',
              }}>
                {l.ch}
              </span>
            ))}
          </span>
        )}
      </span>
      <span style={{ ...mono, fontSize: 8, letterSpacing: '0.3em', textTransform: 'uppercase', color: P.muted, display: 'block', marginTop: 3 }}>
        Live Market Intelligence
      </span>
    </span>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   VIEW · HOME
   ═══════════════════════════════════════════════════════════════════════ */
function HomeView({ onLogin, onSignup, onLearnMore }: LandingPageProps & { onLearnMore: (i: number) => void }) {
  const quotes = usePrices();

  return (
    <>
      <header style={{ maxWidth: 1080, margin: '0 auto', padding: '76px 24px 56px', textAlign: 'center' }}>
        <p className="finvy-fade" style={{
          ...mono, fontSize: 13, fontWeight: 700, letterSpacing: '0.28em',
          color: P.green, margin: '0 0 26px', textTransform: 'uppercase',
        }}>
          Agentic Trading
        </p>

        <h1 className="finvy-fade" style={{
          fontSize: 'clamp(48px, 8vw, 92px)', fontWeight: 900, letterSpacing: '-0.055em',
          lineHeight: 0.98, margin: '0 0 22px', animationDelay: '0.05s',
        }}>
          The <MarketWord>market</MarketWord>,<br />
          <span style={{
            background: `linear-gradient(90deg, ${P.green}, #f0f0f8 60%, ${P.red})`,
            WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent',
          }}>handled.</span>
        </h1>

        <p className="finvy-fade" style={{
          fontSize: 16, lineHeight: 1.6, color: P.muted, margin: '0 auto 36px',
          maxWidth: 460, animationDelay: '0.1s',
        }}>
          An AI agent that forecasts, watches and executes on your rules, in real time.
        </p>

        <div className="finvy-fade" style={{ display: 'flex', gap: 12, justifyContent: 'center', flexWrap: 'wrap', animationDelay: '0.15s' }}>
          <button className="finvy-cta" onClick={onSignup} style={btnPrimary}>
            Open account <ArrowRight size={15} />
          </button>
          <button className="finvy-ghost" onClick={onLogin} style={btnGhost}>
            Log in
          </button>
        </div>
      </header>

      <div style={{ padding: '0 24px 84px' }}>
        <Terminal quotes={quotes} />
      </div>

      <TickerStrip quotes={quotes} />

      <section style={{ maxWidth: 1080, margin: '0 auto', padding: '84px 24px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 16, alignItems: 'stretch' }}>
          {PILLARS.map((p, i) => <Pillar key={p.word} p={p} onMore={() => onLearnMore(i)} />)}
        </div>
      </section>

      <section style={{ maxWidth: 1080, margin: '0 auto', padding: '0 24px 96px', textAlign: 'center' }}>
        <h2 style={{ fontSize: 'clamp(28px, 4.5vw, 44px)', fontWeight: 900, letterSpacing: '-0.045em', margin: '0 0 30px' }}>
          It's already watching.
        </h2>
        <button className="finvy-cta" onClick={onSignup} style={btnPrimary}>
          Open account <ArrowRight size={15} />
        </button>
      </section>
    </>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   VIEW · JOURNEY
   ═══════════════════════════════════════════════════════════════════════ */
function JourneyView({ onSignup, onBack }: { onSignup: () => void; onBack: () => void }) {
  return (
    <section style={{ maxWidth: 820, margin: '0 auto', padding: '48px 24px 96px' }}>

      {/* ── Top bar: back link + CTA ── */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 40, flexWrap: 'wrap', gap: 12 }}>
        <button onClick={onBack} style={{
          display: 'inline-flex', alignItems: 'center', gap: 6, background: 'none', border: 'none',
          color: P.muted, fontSize: 12, fontWeight: 700, cursor: 'pointer', padding: 0,
        }}>
          <ArrowLeft size={14} /> Home
        </button>
        <button className="finvy-cta" onClick={onSignup} style={{ ...btnPrimary, padding: '10px 20px', fontSize: 12 }}>
          Open account <ArrowRight size={14} />
        </button>
      </div>

      <p style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.34em', color: P.green, margin: 0, textTransform: 'uppercase' }}>
        The Journey
      </p>
      <h1 style={{ fontSize: 'clamp(34px, 5vw, 52px)', fontWeight: 900, letterSpacing: '-0.05em', margin: '14px 0 48px', lineHeight: 1.04 }}>
        Built, not bought.
      </h1>

      <div>
        {/* ── Existing milestones ── */}
        {JOURNEY.map((m, i) => (
          <div key={i} className="finvy-fade" style={{ display: 'flex', gap: 20, animationDelay: `${i * 0.07}s` }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <span style={{
                width: 32, height: 32, borderRadius: 99, flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: 'rgba(74,222,128,0.08)',
                border: '1px solid rgba(74,222,128,0.22)',
              }}>
                <GitCommit size={13} color={P.green} />
              </span>
              {/* line continues down to next node — including the unfinished one */}
              <div style={{ width: 1, flex: 1, background: P.soft, margin: '6px 0' }} />
            </div>
            <div style={{ paddingBottom: 22, flex: 1 }}>
              <div className="finvy-glass" style={{ borderRadius: 18, padding: '20px 22px' }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 14, flexWrap: 'wrap', marginBottom: 8 }}>
                  <span style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.18em', color: P.green }}>{m.phase}</span>
                  <span style={{ ...mono, fontSize: 10, color: P.faint }}>{m.date}</span>
                </div>
                <h3 style={{ fontSize: 17, fontWeight: 800, color: P.txt, margin: '0 0 8px', letterSpacing: '-0.02em' }}>{m.title}</h3>
                <p style={{ fontSize: 13.5, lineHeight: 1.7, color: P.sec, margin: 0 }}>{m.story}</p>
              </div>
            </div>
          </div>
        ))}

        {/* ── Unfinished / open node ── */}
        <div className="finvy-fade" style={{ display: 'flex', gap: 20, animationDelay: `${JOURNEY.length * 0.07}s` }}>
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
            {/* dashed circle — signals this is open, not committed */}
            <span style={{
              width: 32, height: 32, borderRadius: 99, flexShrink: 0,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: 'transparent',
              border: '1.5px dashed rgba(74,222,128,0.45)',
            }}>
              <span className="finvy-blink" style={{ width: 7, height: 7, borderRadius: 99, background: P.green, display: 'block' }} />
            </span>
          </div>

          <div style={{ flex: 1, paddingBottom: 0 }}>
            <div style={{
              borderRadius: 18, padding: '20px 22px',
              border: '1px dashed rgba(255,255,255,0.10)',
              background: 'rgba(74,222,128,0.03)',
            }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 14, flexWrap: 'wrap', marginBottom: 8 }}>
                <span style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.18em', color: P.green }}>NEXT</span>
                <span style={{ ...mono, fontSize: 10, color: P.faint }}>Writing now</span>
              </div>
              <h3 style={{ fontSize: 17, fontWeight: 800, color: P.txt, margin: '0 0 8px', letterSpacing: '-0.02em' }}>
                The story isn't finished.
              </h3>
              <p style={{ fontSize: 13.5, lineHeight: 1.7, color: P.muted, margin: '0 0 18px' }}>
                Every account opened is a new commit to this timeline. The agent is live, the market doesn't stop, and neither do we. Open an account and be part of what comes next.
              </p>
              <button className="finvy-cta" onClick={onSignup} style={{ ...btnPrimary, padding: '11px 22px', fontSize: 12 }}>
                Open account <ArrowRight size={14} />
              </button>
            </div>
          </div>
        </div>
      </div>

    </section>
  );
}

/* ═══════════════════════════════════════════════════════════════════════
   VIEW · CREATORS
   ═══════════════════════════════════════════════════════════════════════ */
function CreatorsView({ onBack }: { onBack: () => void }) {
  const linkStyle: CSS = {
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
    width: 32, height: 32, borderRadius: 9,
    border: `1px solid ${P.border}`, color: P.muted,
    transition: 'color 0.2s, border-color 0.2s',
  };

  return (
    <section style={{ maxWidth: 820, margin: '0 auto', padding: '48px 24px 96px' }}>
      <button onClick={onBack} style={{
        display: 'inline-flex', alignItems: 'center', gap: 6, background: 'none', border: 'none',
        color: P.muted, fontSize: 12, fontWeight: 700, cursor: 'pointer', padding: 0, marginBottom: 32,
      }}>
        <ArrowLeft size={14} /> Home
      </button>

      <p style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.34em', color: P.green, margin: 0, textTransform: 'uppercase' }}>
        Team
      </p>
      <h1 style={{ fontSize: 'clamp(34px, 5vw, 52px)', fontWeight: 900, letterSpacing: '-0.05em', margin: '14px 0 48px', lineHeight: 1.04 }}>
        The people behind<br />the agent.
      </h1>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 16 }}>
        {CREATORS.map(c => {
          const initials = c.name.split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase();
          return (
            <div key={c.name} className="finvy-fade finvy-glass" style={{ borderRadius: 18, padding: 24 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 16 }}>
                <div style={{
                  width: 52, height: 52, borderRadius: 14, flexShrink: 0,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  background: 'linear-gradient(135deg, rgba(74,222,128,0.14), rgba(248,113,113,0.10))',
                  border: '1px solid rgba(74,222,128,0.28)',
                  fontSize: 17, fontWeight: 900, letterSpacing: '-0.02em', color: P.txt,
                }}>
                  {initials}
                </div>
                <div>
                  <h3 style={{ fontSize: 17, fontWeight: 800, color: P.txt, margin: 0, letterSpacing: '-0.02em' }}>{c.name}</h3>
                  <p style={{ ...mono, fontSize: 10, fontWeight: 700, letterSpacing: '0.14em', color: P.green, margin: '4px 0 0', textTransform: 'uppercase' }}>
                    {c.role}
                  </p>
                </div>
              </div>
              <p style={{ fontSize: 13.5, lineHeight: 1.7, color: P.sec, margin: '0 0 18px' }}>{c.bio}</p>
              <div style={{ display: 'flex', gap: 8 }}>
                {c.github   && <a className="finvy-link" href={c.github}   target="_blank" rel="noreferrer" style={linkStyle} aria-label="GitHub"><Github size={15} /></a>}
                {c.linkedin && <a className="finvy-link" href={c.linkedin} target="_blank" rel="noreferrer" style={linkStyle} aria-label="LinkedIn"><Linkedin size={15} /></a>}
                {c.site     && <a className="finvy-link" href={c.site}     target="_blank" rel="noreferrer" style={linkStyle} aria-label="Website"><Globe size={15} /></a>}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/* ═══════════════════════════════════════════════════════════════════════ */

export default function LandingPage({ onLogin, onSignup }: LandingPageProps) {
  const [view, setView] = useState<View>('home');
  const [pillarIdx, setPillarIdx] = useState(0);
  useEffect(() => { injectStyles(); }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [view]);

  const tab = (v: View, label: string) => (
    <button className="finvy-tab" onClick={() => setView(v)}
      style={{
        color: view === v ? P.txt : P.muted,
        borderBottom: `1px solid ${view === v ? P.green : 'transparent'}`,
      }}>
      {label}
    </button>
  );

  return (
    <div style={{ minHeight: '100vh', background: P.page, color: P.txt, fontFamily: 'system-ui, sans-serif', position: 'relative' }}>
      <GridBackground />

      <div style={{ position: 'relative', zIndex: 1 }}>
        <div style={{
          position: 'sticky', top: 0, zIndex: 10,
          background: 'rgba(10,10,15,0.55)',
          backdropFilter: 'blur(22px) saturate(150%)', WebkitBackdropFilter: 'blur(22px) saturate(150%)',
          borderBottom: '1px solid rgba(255,255,255,0.10)',
          boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.05)',
        }}>
          <nav style={{
            maxWidth: 1200, margin: '0 auto', padding: '16px 24px 14px',
            display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 36, flexWrap: 'wrap' }}>
              <button onClick={() => setView('home')} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, textAlign: 'left' }}>
                <FinvyLogo />
              </button>
              <div style={{ display: 'flex', gap: 22 }}>
                {tab('home', 'Home')}
                {tab('journey', 'Journey')}
                {tab('creators', 'Team')}
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <button className="finvy-ghost" onClick={onLogin} style={{ ...btnGhost, padding: '9px 18px', fontSize: 12 }}>
                Log in
              </button>
              <button className="finvy-cta" onClick={onSignup} style={{ ...btnPrimary, padding: '9px 18px', fontSize: 12 }}>
                Sign up
              </button>
            </div>
          </nav>
        </div>

        {view === 'home'     && <HomeView onLogin={onLogin} onSignup={onSignup} onLearnMore={(i) => { setPillarIdx(i); setView('pillar'); }} />}
        {view === 'pillar'   && <PillarDetailView idx={pillarIdx} onBack={() => setView('home')} />}
        {view === 'journey'  && <JourneyView onSignup={onSignup} onBack={() => setView('home')} />}
        {view === 'creators' && <CreatorsView onBack={() => setView('home')} />}

        <footer style={{
          borderTop: '1px solid rgba(255,255,255,0.10)', padding: '26px 24px',
          background: 'rgba(255,255,255,0.03)',
          backdropFilter: 'blur(16px)', WebkitBackdropFilter: 'blur(16px)',
        }}>
          <div style={{ maxWidth: 1200, margin: '0 auto', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 14 }}>
            <span style={{ fontSize: 13, fontWeight: 900, letterSpacing: '-0.04em' }}>FINVY</span>
            <p style={{ fontSize: 11, lineHeight: 1.6, color: P.faint, margin: 0 }}>
              Markets carry risk. Automated execution follows your rules and all decisions remain yours.
            </p>
          </div>
        </footer>
      </div>
    </div>
  );
}