import React from 'react';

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

export type CSS = React.CSSProperties;

export const css = {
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

export const C = {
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
export const sectionHead: CSS = {
  fontSize: 10, fontWeight: 700, textTransform: 'uppercase',
  letterSpacing: '0.1em', ...css.muted, margin: 0,
  display: 'flex', alignItems: 'center', gap: 6,
};

/** Pill badge (signal, P&L, etc.). */
export const pillBadge = (bg: string, fg: string, bdr: string): CSS => ({
  fontSize: 10, fontWeight: 700, padding: '2px 8px', borderRadius: 99,
  background: bg, color: fg, border: `1px solid ${bdr}`,
  letterSpacing: '0.06em', textTransform: 'uppercase' as const,
});

/** Monospace number. */
export const mono = (size = 13, weight = 700): CSS => ({
  fontSize: size, fontFamily: 'monospace', fontWeight: weight,
});
