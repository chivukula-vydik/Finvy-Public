import axios from 'axios';
import { ArrowDownCircle, ArrowUpCircle, Bell, CheckCircle, Eye, Loader, PieChart, Search, ShieldAlert, ShoppingCart, Target, Wallet } from 'lucide-react';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { HeaderMenu } from './components/HeaderMenu';
import { TradeHistoryPanel } from './components/Orders';
import { PortfolioCard } from './components/PortfolioCard';
import { StockDetailModal } from './components/StockDetailModal';
import { SetupWizard, WeeklyReviewModal } from './components/TradingSetup';
import { WatchlistCard } from './components/WatchlistCard';
import { usePortfolio } from './hooks';
import LandingPage from './landingpage';
import MarketOverview from './Marketoverview';
import OnboardingFlow from './OnboardingFlow';
import ProfileModal from './Profilemodal';
import { C, css, mono, pillBadge, sectionHead } from './theme';
import type { ConditionalOrder, TradingConfigState } from './types';

axios.defaults.baseURL = '';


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
    // The server derives the training weight; the client only reports what it saw.
    axios.post('/api/rlhf', {
      ticker: selectedStock?.ticker,
      prediction: selectedStock?.lstm_prediction_level3 ?? selectedStock?.forecastPrice,
      user_feedback: type, error_pct: errorPct, comment,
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
