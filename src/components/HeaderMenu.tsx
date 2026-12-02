import React, { useEffect, useRef, useState } from 'react';
import { C, css } from '../theme';

/* ═══════════════════════════════════════════════════════════════════════════
   10. HEADER MENU
   ═══════════════════════════════════════════════════════════════════════════ */

export function HeaderMenu({ userEmail, onLogout, isDark, setIsDark, onProfileClick }: {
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
