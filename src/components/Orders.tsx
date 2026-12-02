import axios from 'axios';
import { Activity, Bell, ChevronDown, ChevronUp, Layers, ShieldAlert, ShoppingCart, Target, XCircle } from 'lucide-react';
import React, { useEffect, useState } from 'react';
import { C, css } from '../theme';
import type { ConditionalOrder } from '../types';

/* ═══════════════════════════════════════════════════════════════════════════
   9. AGENT CHAT PANEL (LangGraph-powered)
   ═══════════════════════════════════════════════════════════════════════════ */

export function OrderBadge({ type }: { type: string }) {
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


/* ═══════════════════════════════════════════════════════════════════════════
   12b. TRADE HISTORY SIDE PANEL
   ═══════════════════════════════════════════════════════════════════════════ */

export function TradeHistoryPanel({ email }: { email: string }) {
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
