import axios from 'axios';
import { Layers, Loader, MessageCircle, Send, Target, X, Zap } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { C, css, mono } from '../theme';
import type { CSS } from '../theme';
import type { ChatMsg, ConditionalOrder, RagStatus, Stock } from '../types';
import { OrderBadge } from './Orders';

export function AgentChatPanel({ stock, userEmail, onPortfolioChanged, onFactorsChanged }: { stock: Stock; userEmail: string; onPortfolioChanged?: () => void; onFactorsChanged?: () => void }) {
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
