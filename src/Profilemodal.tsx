import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import {
  X, RefreshCw, Phone, CheckCircle, AlertTriangle,
  ChevronRight, Pencil, Trash2,
} from 'lucide-react';

// ── Types ─────────────────────────────────────────────────────────────────────
type NavKey = 'personal' | 'trading' | 'agentic' | 'password' | 'security' | 'danger';

interface ProfileData {
  email:          string;
  full_name:      string;
  phone:          string;
  phone_verified: string | null;
  dob:            string;
  city:           string;
  experience:     string;
  style:          string[];
  risk:           number;
  goal:           string[];
  capital:        string;
  bio:            string;
  updated_at:     string | null;
}

interface ProfileModalProps {
  email:    string;
  initialSection?: NavKey;
  onNavigate?: (section: NavKey) => void;
  onClose:  () => void;
  onDelete?: () => void;
  agentEnabled?: boolean;
  onToggleAgent?: (enabled: boolean) => void;
}

// ── Design tokens ─────────────────────────────────────────────────────────────
const C = {
  bg:          '#0d0d10',
  border:      'rgba(255,255,255,0.07)',
  borderSoft:  'rgba(255,255,255,0.05)',
  primary:       '#4ade80',
  primaryBg:     'rgba(74,222,128,0.08)',
  primaryBorder: 'rgba(74,222,128,0.22)',
  red:         'rgba(239,68,68,0.75)',
  redBg:       'rgba(239,68,68,0.07)',
  redBorder:   'rgba(239,68,68,0.18)',
  text:        '#ffffff',
  textMuted:   'rgba(255,255,255,0.45)',
  textFaint:   'rgba(255,255,255,0.28)',
};

// ── Shared styles ─────────────────────────────────────────────────────────────
const fieldLabel: React.CSSProperties = {
  fontSize: 11, color: C.textFaint, marginBottom: 5, letterSpacing: '.03em', display: 'block',
};

const underlineInput: React.CSSProperties = {
  background: 'transparent', border: 'none', borderBottom: `1px solid rgba(255,255,255,0.1)`,
  outline: 'none', width: '100%', fontSize: 13, color: C.text,
  fontFamily: 'inherit', paddingBottom: 3, marginTop: 2,
};

const boxInput: React.CSSProperties = {
  width: '100%', background: 'rgba(255,255,255,0.04)',
  border: `1px solid rgba(255,255,255,0.08)`, borderRadius: 8,
  padding: '9px 12px', fontSize: 13, color: C.text,
  fontFamily: 'inherit', outline: 'none',
};

const fieldWrap: React.CSSProperties = {
  padding: '15px 24px', borderBottom: `1px solid ${C.borderSoft}`,
};

const saveBtn: React.CSSProperties = {
  padding: '8px 22px', borderRadius: 8, fontSize: 13, fontWeight: 600,
  border: 'none', background: C.primary, color: '#000', cursor: 'pointer',
  fontFamily: 'inherit', transition: 'opacity .15s',
};

// ── Chip component ────────────────────────────────────────────────────────────
function Chip({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button onClick={onClick} style={{
      padding: '5px 12px', borderRadius: 6, fontSize: 11, cursor: 'pointer',
      fontFamily: 'inherit', transition: 'all .12s',
      background:   active ? C.primaryBg   : 'transparent',
      border:       `1px solid ${active ? C.primaryBorder : 'rgba(255,255,255,0.1)'}`,
      color:        active ? C.primary     : C.textFaint,
    }}>{label}</button>
  );
}

// ── OTP row ───────────────────────────────────────────────────────────────────
function OtpRow({ value, onChange, onConfirm }: {
  value: string[]; onChange: (v: string[]) => void; onConfirm: () => void;
}) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const handleChange = (i: number, v: string) => {
    if (!/^\d*$/.test(v)) return;
    const next = [...value]; next[i] = v.slice(-1); onChange(next);
    if (v && i < 5) refs.current[i + 1]?.focus();
    if (next.every(d => d) && next.join('').length === 6) setTimeout(onConfirm, 120);
  };
  const handleKey = (i: number, e: React.KeyboardEvent) => {
    if (e.key === 'Backspace' && !value[i] && i > 0) refs.current[i - 1]?.focus();
  };
  const handlePaste = (e: React.ClipboardEvent) => {
    const p = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6);
    if (p.length === 6) { onChange(p.split('')); refs.current[5]?.focus(); setTimeout(onConfirm, 150); }
  };
  return (
    <div style={{ display: 'flex', gap: 8 }} onPaste={handlePaste}>
      {value.map((d, i) => (
        <input key={i} ref={el => { refs.current[i] = el; }}
          type="text" inputMode="numeric" maxLength={1} value={d}
          onChange={e => handleChange(i, e.target.value)}
          onKeyDown={e => handleKey(i, e)} onFocus={e => e.target.select()} autoFocus={i === 0}
          style={{
            width: 40, height: 46, textAlign: 'center', fontSize: 20, fontWeight: 700,
            fontFamily: 'monospace', borderRadius: 8, outline: 'none', boxSizing: 'border-box',
            background: d ? C.primaryBg : 'rgba(255,255,255,0.04)',
            border: `1px solid ${d ? C.primaryBorder : 'rgba(255,255,255,0.1)'}`,
            color: d ? C.primary : C.text,
          }} />
      ))}
    </div>
  );
}

// ── Panel: Personal Details ───────────────────────────────────────────────────
function PanelPersonal({ profile, setProfile, onSave, saving, error }: {
  profile: ProfileData;
  setProfile: React.Dispatch<React.SetStateAction<ProfileData>>;
  onSave: () => void; saving: boolean; saved: boolean; error: string;
}) {
  const [phoneStep,    setPhoneStep]    = useState<'idle'|'sending'|'otp'|'verified'>('idle');
  const [phoneOtp,     setPhoneOtp]     = useState(['','','','','','']);
  const [phoneError,   setPhoneError]   = useState('');
  const [phoneLoading, setPhoneLoading] = useState(false);
  const [countdown,    setCountdown]    = useState(0);

  useEffect(() => {
    if (profile.phone_verified && profile.phone_verified === profile.phone) setPhoneStep('verified');
  }, [profile.phone_verified, profile.phone]);

  useEffect(() => {
    if (countdown <= 0) return;
    const id = setInterval(() => setCountdown(c => Math.max(0, c - 1)), 1000);
    return () => clearInterval(id);
  }, [countdown]);

  const rawPhone = profile.phone.replace(/^\+91/, '').replace(/^91/, '').replace(/\D/g, '');

  const sendPhoneOtp = async () => {
    setPhoneError(''); setPhoneLoading(true); setPhoneStep('sending');
    try {
      await axios.post('/api/auth/send-phone-otp', { phone: rawPhone });
      setPhoneOtp(['','','','','','']); setPhoneStep('otp'); setCountdown(30);
    } catch (e: any) {
      setPhoneError(e?.response?.data?.detail || 'Failed to send SMS');
      setPhoneStep('idle');
    } finally { setPhoneLoading(false); }
  };

  const verifyPhoneOtp = async (fresh?: string) => {
    const code = fresh ?? phoneOtp.join('');
    if (code.length !== 6) { setPhoneError('Enter all 6 digits'); return; }
    setPhoneError(''); setPhoneLoading(true);
    try {
      const res = await axios.post('/api/auth/verify-phone-otp', { phone: rawPhone, otp: code });
      await axios.post('/api/auth/profile/verify-phone', { email: profile.email, phone: res.data.phone });
      setProfile(p => ({ ...p, phone: res.data.phone, phone_verified: res.data.phone }));
      setPhoneStep('verified');
    } catch (e: any) {
      setPhoneError(e?.response?.data?.detail || 'Incorrect code');
    } finally { setPhoneLoading(false); }
  };

  const phoneVerified = phoneStep === 'verified';

  return (
    <>
      <div style={{ padding: '22px 24px 18px', borderBottom: `1px solid ${C.border}` }}>
        <h2 style={{ fontSize: 16, fontWeight: 500, color: C.text }}>Personal Details</h2>
      </div>

      <div style={{ flex: 1, overflowY: 'auto' }}>
        {/* Full name */}
        <div style={fieldWrap}>
          <label style={fieldLabel}>Full name</label>
          <input style={underlineInput} type="text" value={profile.full_name}
            onChange={e => setProfile(p => ({ ...p, full_name: e.target.value }))}
            placeholder="Your full name" />
        </div>

        {/* Mobile */}
        <div style={fieldWrap}>
          <label style={fieldLabel}>
            Mobile number
            {phoneVerified && (
              <span style={{
                marginLeft: 8, fontSize: 10, letterSpacing: '.06em',
                color: C.primary, background: C.primaryBg,
                border: `1px solid ${C.primaryBorder}`, borderRadius: 5, padding: '2px 7px',
              }}>
                Verified
              </span>
            )}
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{
              padding: '8px 10px', background: 'rgba(255,255,255,0.04)',
              border: `1px solid rgba(255,255,255,0.08)`, borderRadius: 8,
              fontSize: 12, color: C.textFaint, fontFamily: 'monospace', flexShrink: 0,
            }}>+91</span>
            <input
              style={{
                ...underlineInput,
                borderBottom: `1px solid ${phoneVerified ? C.primaryBorder : 'rgba(255,255,255,0.1)'}`,
              }}
              type="tel" inputMode="numeric" maxLength={10}
              value={rawPhone}
              onChange={e => {
                const v = e.target.value.replace(/\D/g, '').slice(0, 10);
                setProfile(p => ({ ...p, phone: v }));
                if (phoneStep === 'verified' || phoneStep === 'otp') {
                  setPhoneStep('idle'); setPhoneOtp(['','','','','','']);
                }
                setPhoneError('');
              }}
              placeholder="9876543210"
            />
            {phoneVerified
              ? <CheckCircle size={16} style={{ color: C.primary, flexShrink: 0 }} />
              : rawPhone.length === 10 && phoneStep !== 'otp'
              ? (
                <button onClick={sendPhoneOtp} disabled={phoneLoading} style={{
                  padding: '6px 12px', borderRadius: 7, fontSize: 11, fontWeight: 600,
                  background: C.primaryBg, border: `1px solid ${C.primaryBorder}`,
                  color: C.primary, cursor: phoneLoading ? 'not-allowed' : 'pointer',
                  fontFamily: 'inherit', flexShrink: 0, display: 'flex', alignItems: 'center', gap: 4,
                }}>
                  {phoneLoading
                    ? <RefreshCw size={11} style={{ animation: 'spin 1s linear infinite' }} />
                    : <Phone size={11} />
                  }
                  {phoneStep === 'sending' ? 'Sending…' : 'Verify'}
                </button>
              ) : null
            }
          </div>

          {phoneStep === 'otp' && (
            <div style={{
              marginTop: 12, padding: 16,
              background: 'rgba(74,222,128,0.03)', border: `1px solid ${C.primaryBorder}`,
              borderRadius: 10,
            }}>
              <p style={{ fontSize: 11, color: C.textFaint, marginBottom: 12 }}>
                Enter the 6-digit code sent to{' '}
                <span style={{ color: C.primary, fontFamily: 'monospace' }}>+91 {rawPhone}</span>
              </p>
              <OtpRow value={phoneOtp} onChange={setPhoneOtp} onConfirm={() => verifyPhoneOtp(phoneOtp.join(''))} />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }}>
                <span style={{ fontSize: 10, color: C.textFaint }}>
                  {countdown > 0
                    ? <>Resend in <span style={{ color: C.primary, fontFamily: 'monospace' }}>{countdown}s</span></>
                    : <button onClick={sendPhoneOtp} style={{ background: 'none', border: 'none', cursor: 'pointer', color: C.primary, fontSize: 10, fontWeight: 600, padding: 0, fontFamily: 'inherit' }}>Resend SMS</button>
                  }
                </span>
                <button onClick={() => verifyPhoneOtp()} disabled={phoneLoading || phoneOtp.some(d => !d)} style={{
                  padding: '6px 14px', borderRadius: 7, fontSize: 11, fontWeight: 600,
                  border: 'none', fontFamily: 'inherit',
                  background: phoneOtp.every(d => d) ? C.primary : 'rgba(255,255,255,0.06)',
                  color: phoneOtp.every(d => d) ? '#000' : C.textFaint,
                  cursor: phoneLoading || phoneOtp.some(d => !d) ? 'not-allowed' : 'pointer',
                  display: 'flex', alignItems: 'center', gap: 5,
                }}>
                  {phoneLoading
                    ? <><RefreshCw size={11} style={{ animation: 'spin 1s linear infinite' }} /> Verifying…</>
                    : 'Confirm'
                  }
                </button>
              </div>
            </div>
          )}

          {phoneError && (
            <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
              <AlertTriangle size={11} style={{ color: '#f87171' }} />
              <span style={{ fontSize: 11, color: '#f87171' }}>{phoneError}</span>
            </div>
          )}
        </div>

        {/* Email (read-only with edit icon) */}
        <div style={fieldWrap}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <label style={fieldLabel}>Email address</label>
              <span style={{ fontSize: 13, color: C.text }}>{profile.email}</span>
            </div>
            <Pencil size={14} style={{ color: `${C.primary}99`, cursor: 'pointer' }} />
          </div>
        </div>

        {/* DOB + City */}
        <div style={{ ...fieldWrap, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
          <div>
            <label style={fieldLabel}>Date of birth</label>
            <input style={{ ...underlineInput, color: profile.dob ? C.text : C.textFaint }}
              type="date" value={profile.dob}
              onChange={e => setProfile(p => ({ ...p, dob: e.target.value }))} />
          </div>
          <div>
            <label style={fieldLabel}>City</label>
            <input style={underlineInput} type="text" value={profile.city}
              onChange={e => setProfile(p => ({ ...p, city: e.target.value }))}
              placeholder="Mumbai" />
          </div>
        </div>

        {/* Bio */}
        <div style={{ ...fieldWrap, borderBottom: 'none' }}>
          <label style={fieldLabel}>Bio</label>
          <textarea value={profile.bio}
            onChange={e => setProfile(p => ({ ...p, bio: e.target.value }))}
            placeholder="About your trading journey"
            rows={3}
            style={{ ...underlineInput, resize: 'vertical', lineHeight: 1.5 }} />
        </div>

        {error && (
          <div style={{ margin: '0 24px 16px', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 8, padding: '10px 14px', color: '#f87171', fontSize: 12 }}>
            {error}
          </div>
        )}
      </div>

      <div style={{ padding: '14px 24px', borderTop: `1px solid ${C.border}`, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 11, color: 'rgba(255,255,255,0.18)' }}>
          {profile.updated_at ? `Last updated — ${new Date(profile.updated_at).toLocaleDateString()}` : 'Last updated — never'}
        </span>
        <button onClick={onSave} disabled={saving} style={{ ...saveBtn, opacity: saving ? 0.7 : 1 }}>
          {saving ? <><RefreshCw size={13} style={{ animation: 'spin 1s linear infinite', marginRight: 6 }} />Saving…</> : 'Save changes'}
        </button>
      </div>
    </>
  );
}

// ── Panel: Trading Profile ────────────────────────────────────────────────────
function PanelTrading({ profile, setProfile, onSave, saving }: {
  profile: ProfileData;
  setProfile: React.Dispatch<React.SetStateAction<ProfileData>>;
  onSave: () => void; saving: boolean;
}) {
  const toggle = (key: 'style' | 'goal', v: string) => {
    setProfile(p => ({
      ...p, [key]: (p[key] as string[]).includes(v)
        ? (p[key] as string[]).filter(x => x !== v)
        : [...(p[key] as string[]), v],
    }));
  };

  const riskLabel = profile.risk <= 30 ? 'Conservative' : profile.risk <= 60 ? 'Moderate' : profile.risk <= 80 ? 'Aggressive' : 'High risk';

  return (
    <>
      <div style={{ padding: '22px 24px 18px', borderBottom: `1px solid ${C.border}` }}>
        <h2 style={{ fontSize: 16, fontWeight: 500, color: C.text }}>Trading Profile</h2>
      </div>

      <div style={{ flex: 1, overflowY: 'auto' }}>
        <div style={fieldWrap}>
          <label style={fieldLabel}>Experience level</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            {['Beginner','Intermediate','Advanced','Pro'].map(v => (
              <Chip key={v} label={v} active={profile.experience === v}
                onClick={() => setProfile(p => ({ ...p, experience: v }))} />
            ))}
          </div>
        </div>

        <div style={fieldWrap}>
          <label style={fieldLabel}>Trading style</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            {['Intraday','Swing','Positional','Long-term','Options'].map(v => (
              <Chip key={v} label={v} active={profile.style.includes(v)} onClick={() => toggle('style', v)} />
            ))}
          </div>
        </div>

        <div style={fieldWrap}>
          <label style={fieldLabel}>Risk appetite</label>
          <div style={{ marginTop: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
              <span style={{ fontSize: 12, color: C.textMuted }}>{riskLabel}</span>
              <span style={{ fontSize: 12, fontFamily: 'monospace', color: C.primary }}>{profile.risk}</span>
            </div>
            <input type="range" min={0} max={100} value={profile.risk}
              onChange={e => setProfile(p => ({ ...p, risk: Number(e.target.value) }))}
              style={{ width: '100%', accentColor: C.primary, height: 2, cursor: 'pointer' }} />
            <div style={{ height: 2, background: 'rgba(255,255,255,0.07)', borderRadius: 99, marginTop: 4, overflow: 'hidden' }}>
              <div style={{ height: '100%', width: `${profile.risk}%`, background: C.primary, borderRadius: 99, transition: 'width .25s' }} />
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, color: 'rgba(255,255,255,0.2)', marginTop: 4 }}>
              <span>Conservative</span><span>Aggressive</span>
            </div>
          </div>
        </div>

        <div style={fieldWrap}>
          <label style={fieldLabel}>Investment goal</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            {['Wealth building','Passive income','Capital protection','Speculation'].map(v => (
              <Chip key={v} label={v} active={profile.goal.includes(v)} onClick={() => toggle('goal', v)} />
            ))}
          </div>
        </div>

        <div style={{ ...fieldWrap, borderBottom: 'none' }}>
          <label style={fieldLabel}>Capital range</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            {['< ₹50K','₹50K–2L','₹2L–10L','₹10L–50L','₹50L+'].map(v => (
              <Chip key={v} label={v} active={profile.capital === v}
                onClick={() => setProfile(p => ({ ...p, capital: v }))} />
            ))}
          </div>
        </div>
      </div>

      <div style={{ padding: '14px 24px', borderTop: `1px solid ${C.border}`, display: 'flex', justifyContent: 'flex-end' }}>
        <button onClick={onSave} disabled={saving} style={{ ...saveBtn, opacity: saving ? 0.7 : 1 }}>
          {saving ? <><RefreshCw size={13} style={{ animation: 'spin 1s linear infinite', marginRight: 6 }} />Saving…</> : 'Save changes'}
        </button>
      </div>
    </>
  );
}

// ── Panel: Change Password ────────────────────────────────────────────────────
function PanelPassword({ email }: { email: string }) {
  const [current, setCurrent]   = useState('');
  const [next,    setNext]      = useState('');
  const [confirm, setConfirm]   = useState('');
  const [loading, setLoading]   = useState(false);
  const [error,   setError]     = useState('');
  const [success, setSuccess]   = useState(false);

  const handleUpdate = async () => {
    if (next.length < 8) { setError('Password must be at least 8 characters'); return; }
    if (next !== confirm) { setError("Passwords don't match"); return; }
    setLoading(true); setError('');
    try {
      await axios.post('/api/login', { email, password: current });
      await axios.post('/api/auth/set-password', { email, password: next });
      setSuccess(true); setCurrent(''); setNext(''); setConfirm('');
      setTimeout(() => setSuccess(false), 3000);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Incorrect current password');
    } finally { setLoading(false); }
  };

  return (
    <>
      <div style={{ padding: '22px 24px 18px', borderBottom: `1px solid ${C.border}` }}>
        <h2 style={{ fontSize: 16, fontWeight: 500, color: C.text }}>Change Password</h2>
      </div>

      <div style={{ flex: 1 }}>
        <p style={{ padding: '16px 24px', fontSize: 12, color: C.textFaint, lineHeight: 1.7 }}>
          Choose a strong password — at least 8 characters with an uppercase letter, number, and symbol.
        </p>
        {[
          { label: 'Current password', value: current, set: setCurrent },
          { label: 'New password',     value: next,    set: setNext },
          { label: 'Confirm new password', value: confirm, set: setConfirm },
        ].map(({ label, value, set }) => (
          <div key={label} style={{ padding: '14px 24px', borderBottom: `1px solid ${C.borderSoft}` }}>
            <label style={fieldLabel}>{label}</label>
            <input type="password" value={value} onChange={e => set(e.target.value)}
              placeholder="••••••••" style={boxInput} />
          </div>
        ))}
        {error && (
          <div style={{ margin: '12px 24px', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 8, padding: '10px 14px', color: '#f87171', fontSize: 12 }}>
            {error}
          </div>
        )}
      </div>

      <div style={{ padding: '14px 24px', borderTop: `1px solid ${C.border}`, display: 'flex', justifyContent: 'flex-end' }}>
        <button onClick={handleUpdate} disabled={loading} style={{
          ...saveBtn,
          background: success ? 'rgba(34,197,94,0.15)' : C.primary,
          color: success ? '#4ade80' : '#000',
          border: success ? '1px solid rgba(34,197,94,0.3)' : 'none',
          opacity: loading ? 0.7 : 1,
        }}>
          {loading
            ? <><RefreshCw size={13} style={{ animation: 'spin 1s linear infinite', marginRight: 6 }} />Updating…</>
            : success ? 'Password updated' : 'Update password'
          }
        </button>
      </div>
    </>
  );
}

// ── Panel: Security ───────────────────────────────────────────────────────────
function PanelSecurity({ email }: { email: string }) {
  const [sessions, setSessions] = useState<{
    id: number; device_name: string; ip_address: string;
    created_at: string | null; last_active_at: string | null;
    is_current: boolean; revoked: boolean;
  }[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchSessions = () => {
    axios.get('/api/auth/sessions')
      .then(r => setSessions(r.data))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchSessions(); }, []);

  const revokeSession = async (id: number) => {
    try { await axios.delete(`/api/auth/sessions/${id}`); fetchSessions(); } catch {}
  };

  const revokeOthers = async () => {
    try { await axios.post('/api/auth/sessions/revoke-others'); fetchSessions(); } catch {}
  };

  const active = sessions.filter(s => !s.revoked);
  const history = sessions.filter(s => s.revoked).slice(0, 10);

  const formatTime = (iso: string | null) => {
    if (!iso) return '—';
    const d = new Date(iso);
    const now = new Date();
    const diffMs = now.getTime() - d.getTime();
    const diffMin = Math.floor(diffMs / 60000);
    if (diffMin < 1) return 'Just now';
    if (diffMin < 60) return `${diffMin}m ago`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr}h ago`;
    return d.toLocaleDateString();
  };

  return (
    <>
      <div style={{ padding: '22px 24px 18px', borderBottom: `1px solid ${C.border}` }}>
        <h2 style={{ fontSize: 16, fontWeight: 500, color: C.text }}>Security</h2>
      </div>
      <div style={{ flex: 1, overflowY: 'auto' }}>
        {loading ? (
          <div style={{ padding: 40, textAlign: 'center' }}>
            <RefreshCw size={18} style={{ animation: 'spin 1s linear infinite', color: C.primary }} />
          </div>
        ) : (
          <>
            {/* Active sessions */}
            <div style={{ padding: '16px 24px 8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <label style={{ ...fieldLabel, marginBottom: 0 }}>Active sessions ({active.length})</label>
                {active.length > 1 && (
                  <button onClick={revokeOthers} style={{
                    fontSize: 10, padding: '4px 10px', borderRadius: 6,
                    background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.20)',
                    color: 'rgba(239,68,68,0.75)', cursor: 'pointer', fontFamily: 'inherit',
                  }}>Log out all others</button>
                )}
              </div>
              {active.map(s => (
                <div key={s.id} style={{
                  padding: '12px 14px', marginBottom: 8, borderRadius: 10,
                  background: s.is_current ? C.primaryBg : 'rgba(255,255,255,0.03)',
                  border: `1px solid ${s.is_current ? C.primaryBorder : C.borderSoft}`,
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                }}>
                  <div>
                    <p style={{ fontSize: 13, color: C.text, margin: '0 0 3px', fontWeight: 500 }}>
                      {s.device_name} {s.is_current && <span style={{ fontSize: 10, color: C.primary, marginLeft: 6 }}>This device</span>}
                    </p>
                    <p style={{ fontSize: 10, color: C.textFaint, margin: 0 }}>
                      {s.ip_address} · Active {formatTime(s.last_active_at)}
                    </p>
                  </div>
                  {!s.is_current && (
                    <button onClick={() => revokeSession(s.id)} style={{
                      fontSize: 10, padding: '4px 10px', borderRadius: 6,
                      background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.20)',
                      color: 'rgba(239,68,68,0.75)', cursor: 'pointer', fontFamily: 'inherit',
                    }}>Revoke</button>
                  )}
                </div>
              ))}
            </div>

            {/* Login history */}
            {history.length > 0 && (
              <div style={{ padding: '12px 24px' }}>
                <label style={{ ...fieldLabel, marginBottom: 10, display: 'block' }}>Login history</label>
                {history.map(s => (
                  <div key={s.id} style={{ padding: '8px 0', borderBottom: `1px solid ${C.borderSoft}`, display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ fontSize: 12, color: C.textMuted }}>{s.device_name}</span>
                    <span style={{ fontSize: 11, color: C.textFaint }}>{formatTime(s.created_at)}</span>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </>
  );
}

// ── Panel: Agentic Trading ────────────────────────────────────────────────────
function PanelAgentic({ enabled, onToggle }: { enabled: boolean; onToggle: (v: boolean) => void }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <div style={{ padding: '22px 24px 18px', borderBottom: `1px solid ${C.border}` }}>
        <h2 style={{ fontSize: 16, fontWeight: 500, color: C.text }}>Agentic Trading</h2>
      </div>

      <div style={{ flex: 1, overflowY: 'auto' }}>
        <div style={fieldWrap}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div>
              <label style={{ ...fieldLabel, marginBottom: 2 }}>Auto-execution</label>
              <span style={{ fontSize: 13, color: enabled ? '#fb923c' : C.textFaint }}>
                {enabled ? 'Enabled' : 'Disabled'}
              </span>
            </div>
            <div
              onClick={() => onToggle(!enabled)}
              style={{
                width: 44, height: 24, borderRadius: 99, padding: 2,
                background: enabled ? 'rgba(251,146,60,0.65)' : 'rgba(255,255,255,0.10)',
                transition: 'background 0.2s', cursor: 'pointer',
                display: 'flex', alignItems: 'center',
                justifyContent: enabled ? 'flex-end' : 'flex-start',
              }}
            >
              <div style={{
                width: 20, height: 20, borderRadius: '50%',
                background: enabled ? '#fff' : 'rgba(255,255,255,0.35)',
                transition: 'all 0.2s',
              }} />
            </div>
          </div>
          <p style={{ fontSize: 11, color: C.textFaint, marginTop: 10, lineHeight: 1.6 }}>
            When enabled, the AI agent will automatically execute stop-loss, target-sell, and limit-buy orders when your conditions are met. No manual confirmation will be asked.
          </p>
        </div>

        <div style={fieldWrap}>
          <div
            style={{ cursor: 'pointer', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
            onClick={() => setExpanded(e => !e)}
          >
            <label style={{ ...fieldLabel, marginBottom: 0, cursor: 'pointer' }}>Terms & Conditions</label>
            <ChevronRight size={14} style={{
              color: `${C.primary}66`, transform: expanded ? 'rotate(90deg)' : 'none',
              transition: 'transform 0.2s',
            }} />
          </div>
          {expanded && (
            <div style={{ marginTop: 12, fontSize: 11, lineHeight: 1.7, color: C.textFaint }}>
              <p style={{ margin: '0 0 8px' }}><strong style={{ color: C.textMuted }}>1. Automated Execution:</strong> When you set stop-loss, target-sell, or limit-buy orders, the Finvy AI agent will automatically execute trades in your portfolio when conditions are met.</p>
              <p style={{ margin: '0 0 8px' }}><strong style={{ color: C.textMuted }}>2. No Guaranteed Prices:</strong> Market prices fluctuate. The actual execution price may differ from the trigger price due to market volatility and polling intervals (~2 minutes).</p>
              <p style={{ margin: '0 0 8px' }}><strong style={{ color: C.textMuted }}>3. Risk Acknowledgement:</strong> Automated trading carries inherent risks including partial fills, slippage, and adverse market movements.</p>
              <p style={{ margin: '0 0 8px' }}><strong style={{ color: C.textMuted }}>4. No Liability:</strong> FINVY and its AI agent are not responsible for any financial losses resulting from automated trade execution.</p>
              <p style={{ margin: 0 }}><strong style={{ color: C.textMuted }}>5. Paper Trading:</strong> No real broker orders are placed. Trades modify your tracked portfolio data only.</p>
            </div>
          )}
        </div>

        {enabled && (
          <div style={{ padding: '16px 24px' }}>
            <div style={{
              background: 'rgba(74,222,128,0.04)', border: `1px solid ${C.primaryBorder}`,
              borderRadius: 10, padding: '12px 16px',
              display: 'flex', alignItems: 'center', gap: 8,
            }}>
              <CheckCircle size={14} style={{ color: C.primary, flexShrink: 0 }} />
              <span style={{ fontSize: 11, color: C.textMuted }}>
                Agentic trading is active. Your orders will auto-execute when conditions are met.
              </span>
            </div>
          </div>
        )}
      </div>
    </>
  );
}

// ── Panel: Delete Account ─────────────────────────────────────────────────────
function PanelDelete({ email, onDeleted }: { email: string; onDeleted: () => void }) {
  const [password, setPassword] = useState('');
  const [confirm,  setConfirm]  = useState(false);
  const [loading,  setLoading]  = useState(false);
  const [error,    setError]    = useState('');

  const handleDelete = async () => {
    if (!password) { setError('Enter your password to confirm'); return; }
    setLoading(true); setError('');
    try {
      await axios.post('/api/auth/delete-account', { email, password });
      onDeleted();
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Incorrect password');
    } finally { setLoading(false); }
  };

  return (
    <>
      <div style={{ padding: '22px 24px 18px', borderBottom: `1px solid ${C.border}` }}>
        <h2 style={{ fontSize: 16, fontWeight: 500, color: C.text }}>Delete Account</h2>
      </div>

      <div style={{ flex: 1 }}>
        <p style={{ padding: '16px 24px', fontSize: 12, color: C.textFaint, lineHeight: 1.7 }}>
          Permanently deletes your account, portfolio, and all trading history. This cannot be undone.
        </p>

        {!confirm ? (
          <div style={{ padding: '0 24px' }}>
            <div style={{ background: C.redBg, border: `1px solid ${C.redBorder}`, borderRadius: 10, padding: '14px 16px' }}>
              <p style={{ fontSize: 12, color: C.red, lineHeight: 1.7, marginBottom: 14 }}>
                All your stocks, watchlists, and AI analysis data will be permanently removed. Transaction history cannot be recovered.
              </p>
              <button onClick={() => setConfirm(true)} style={{
                padding: '7px 16px', borderRadius: 7, fontSize: 12, fontWeight: 600,
                background: 'transparent', border: `1px solid ${C.redBorder}`,
                color: C.red, cursor: 'pointer', fontFamily: 'inherit',
              }}>
                Yes, I understand — continue
              </button>
            </div>
          </div>
        ) : (
          <div style={{ padding: '14px 24px', borderBottom: `1px solid ${C.borderSoft}` }}>
            <label style={fieldLabel}>Confirm your password</label>
            <input type="password" value={password} onChange={e => setPassword(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleDelete()}
              placeholder="Enter password to confirm" autoFocus style={boxInput} />
          </div>
        )}

        {error && (
          <div style={{ margin: '12px 24px', background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)', borderRadius: 8, padding: '10px 14px', color: '#f87171', fontSize: 12 }}>
            {error}
          </div>
        )}
      </div>

      {confirm && (
        <div style={{ padding: '14px 24px', borderTop: `1px solid ${C.border}`, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <button onClick={() => setConfirm(false)} style={{
            padding: '7px 16px', borderRadius: 7, fontSize: 12, border: `1px solid rgba(255,255,255,0.08)`,
            background: 'transparent', color: C.textFaint, cursor: 'pointer', fontFamily: 'inherit',
          }}>Cancel</button>
          <button onClick={handleDelete} disabled={loading || !password} style={{
            padding: '8px 20px', borderRadius: 8, fontSize: 13, fontWeight: 600,
            border: `1px solid ${C.redBorder}`, background: C.redBg,
            color: C.red, cursor: loading || !password ? 'not-allowed' : 'pointer',
            fontFamily: 'inherit', opacity: loading || !password ? 0.6 : 1,
            display: 'flex', alignItems: 'center', gap: 6,
          }}>
            {loading
              ? <><RefreshCw size={13} style={{ animation: 'spin 1s linear infinite' }} /> Deleting…</>
              : <><Trash2 size={13} /> Delete forever</>
            }
          </button>
        </div>
      )}
    </>
  );
}

// ── Main ProfileModal ─────────────────────────────────────────────────────────
export default function ProfileModal({ email, initialSection = 'personal', onNavigate, onClose, onDelete, agentEnabled = false, onToggleAgent }: ProfileModalProps) {
  const [activeNav, setActiveNavLocal] = useState<NavKey>(initialSection);

  useEffect(() => { setActiveNavLocal(initialSection); }, [initialSection]);

  const setActiveNav = (key: NavKey) => {
    setActiveNavLocal(key);
    onNavigate?.(key);
  };
  const [profile,   setProfile]   = useState<ProfileData>({
    email, full_name: '', phone: '', phone_verified: null,
    dob: '', city: '', experience: '', style: [], risk: 40,
    goal: [], capital: '', bio: '', updated_at: null,
  });
  const [loading, setLoading] = useState(true);
  const [saving,  setSaving]  = useState(false);
  const [saved,   setSaved]   = useState(false);
  const [error,   setError]   = useState('');

  useEffect(() => {
    axios.get(`/api/auth/profile/${email}`)
      .then(r => setProfile({ ...r.data, phone: r.data.phone || '', bio: r.data.bio || '', style: r.data.style || [], goal: r.data.goal || [] }))
      .catch(() => setError('Failed to load profile'))
      .finally(() => setLoading(false));
  }, [email]);

  const handleSave = async () => {
    setSaving(true); setError(''); setSaved(false);
    try {
      await axios.post('/api/auth/profile', {
        email:      profile.email,
        full_name:  profile.full_name,
        phone:      profile.phone,
        dob:        profile.dob,
        city:       profile.city,
        experience: profile.experience,
        style:      profile.style,
        risk:       profile.risk,
        goal:       profile.goal,
        capital:    profile.capital,
        bio:        profile.bio,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (e: any) {
      setError(e?.response?.data?.detail || 'Save failed');
    } finally { setSaving(false); }
  };

  const navItems: { key: NavKey; label: string; danger?: boolean }[] = [
    { key: 'personal', label: 'Basic Details' },
    { key: 'trading',  label: 'Trading Profile' },
    { key: 'agentic',  label: 'Agentic Trading' },
    { key: 'password', label: 'Change Password' },
    { key: 'security', label: 'Security' },
    { key: 'danger',   label: 'Delete Account', danger: true },
  ];

  const initials = profile.full_name
    ? profile.full_name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase()
    : email.slice(0, 2).toUpperCase();

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 100,
      display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16,
    }}>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>

      {/* Backdrop */}
      <div onClick={onClose} style={{
        position: 'absolute', inset: 0,
        background: 'rgba(0,0,0,0.75)', backdropFilter: 'blur(6px)',
      }} />

      {/* Modal shell */}
      <div style={{
        position: 'relative', width: '100%', maxWidth: 820,
        height: '88vh', maxHeight: 640,
        display: 'flex', gap: 0,
        background: C.bg, border: `1px solid ${C.border}`,
        borderRadius: 16, overflow: 'hidden',
        boxShadow: '0 32px 80px rgba(0,0,0,0.5)',
      }}>

        {/* Sidebar */}
        <div style={{
          width: 220, flexShrink: 0, borderRight: `1px solid ${C.border}`,
          display: 'flex', flexDirection: 'column',
        }}>
          {/* Avatar */}
          <div style={{
            padding: '28px 16px 20px', borderBottom: `1px solid ${C.border}`,
            display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8,
          }}>
            <div style={{
              width: 56, height: 56, borderRadius: '50%',
              background: C.primaryBg, border: `1px solid ${C.primaryBorder}`,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontFamily: 'monospace', fontSize: 16, fontWeight: 600, color: C.primary,
            }}>
              {initials}
            </div>
            <div style={{ textAlign: 'center' }}>
              <p style={{ fontSize: 14, fontWeight: 500, color: C.text, margin: 0 }}>
                {profile.full_name || 'Your Profile'}
              </p>
              <p style={{ fontSize: 11, color: C.textFaint, margin: '3px 0 0', fontFamily: 'monospace' }}>
                {email}
              </p>
            </div>
          </div>

          {/* Nav */}
          <nav style={{ flex: 1, padding: '8px 0', overflowY: 'auto' }}>
            {navItems.map(({ key, label, danger }) => {
              const active = activeNav === key;
              return (
                <div key={key} onClick={() => setActiveNav(key)} style={{
                  display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                  padding: '11px 18px', cursor: 'pointer', transition: 'background .12s',
                  borderLeft: `2px solid ${active ? (danger ? 'rgba(239,68,68,0.7)' : C.primary) : 'transparent'}`,
                  background: active
                    ? danger ? 'rgba(239,68,68,0.06)' : C.primaryBg
                    : 'transparent',
                }}>
                  <span style={{
                    fontSize: 13,
                    color: active
                      ? danger ? 'rgba(239,68,68,0.85)' : C.primary
                      : danger ? 'rgba(239,68,68,0.5)' : C.textMuted,
                    fontWeight: active ? 500 : 400,
                    transition: 'color .12s',
                  }}>{label}</span>
                  <ChevronRight size={14} style={{
                    color: active
                      ? danger ? 'rgba(239,68,68,0.5)' : `${C.primary}99`
                      : 'rgba(255,255,255,0.18)',
                  }} />
                </div>
              );
            })}
          </nav>
        </div>

        {/* Content panel */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', position: 'relative' }}>

          {/* Close button */}
          <button onClick={onClose} style={{
            position: 'absolute', top: 16, right: 16, zIndex: 2,
            width: 28, height: 28, borderRadius: '50%',
            background: 'rgba(255,255,255,0.05)', border: `1px solid ${C.border}`,
            cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
            color: C.textMuted,
          }}>
            <X size={15} />
          </button>

          {loading ? (
            <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 12, color: C.textFaint }}>
              <RefreshCw size={22} style={{ animation: 'spin 1s linear infinite', color: C.primary }} />
              <span style={{ fontSize: 13 }}>Loading profile…</span>
            </div>
          ) : (
            <>
              {activeNav === 'personal' && (
                <PanelPersonal profile={profile} setProfile={setProfile}
                  onSave={handleSave} saving={saving} saved={saved} error={error} />
              )}
              {activeNav === 'trading' && (
                <PanelTrading profile={profile} setProfile={setProfile}
                  onSave={handleSave} saving={saving} />
              )}
              {activeNav === 'agentic' && (
                <PanelAgentic enabled={agentEnabled} onToggle={v => onToggleAgent?.(v)} />
              )}
              {activeNav === 'password' && <PanelPassword email={email} />}
              {activeNav === 'security' && <PanelSecurity email={email} />}
              {activeNav === 'danger' && (
                <PanelDelete email={email} onDeleted={() => { onClose(); onDelete?.(); }} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}