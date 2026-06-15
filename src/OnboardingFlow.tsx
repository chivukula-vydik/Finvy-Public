import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import {
  ArrowRight, Eye, EyeOff, RefreshCw, ChevronRight,
  Mail, Lock, Phone, CheckCircle, AlertTriangle, ShieldAlert
} from 'lucide-react';

const PRIMARY = '#4ade80';

// ── Types ────────────────────────────────────────────────────────────────────
type OnboardingStep =
  | 'LOGIN'
  | 'REGISTER_OTP'
  | 'OTP'
  | 'PASSWORD'
  | 'FORGOT_OTP'
  | 'RESET_PASS'
  | 'PROFILE'
  | 'TRADER'
  | 'AGENTIC';

type OtpPurpose = 'register' | 'forgot';

interface OnboardingData {
  email: string;
  password: string;
  confirmPassword: string;
  fullName: string;
  phone: string;
  dob: string;
  city: string;
  experience: string;
  style: string[];
  risk: number;
  goal: string[];
  capital: string;
}

interface OnboardingFlowProps {
  onComplete: (email: string, token: string, agentAccepted?: boolean) => void;
  initialStep?: OnboardingStep;
  onBackToLanding: () => void;
}

// ── Google Icon ───────────────────────────────────────────────────────────────
function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
      <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4" />
      <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853" />
      <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05" />
      <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335" />
    </svg>
  );
}

// ── Animated background ───────────────────────────────────────────────────────
function GridBackground() {
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
      <div style={{
        position: 'absolute', inset: 0,
        backgroundImage: `
          linear-gradient(rgba(74,222,128,0.03) 1px, transparent 1px),
          linear-gradient(90deg, rgba(74,222,128,0.03) 1px, transparent 1px)
        `,
        backgroundSize: '48px 48px',
      }} />
      <div style={{
        position: 'absolute', top: '25%', left: '50%', transform: 'translateX(-50%)',
        width: 400, height: 400, borderRadius: '50%',
        background: 'radial-gradient(circle, rgba(74,222,128,0.06) 0%, transparent 70%)',
      }} />
    </div>
  );
}

// ── Progress dots ─────────────────────────────────────────────────────────────
function ProgressDots({ current, total }: { current: number; total: number }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 28 }}>
      {Array.from({ length: total }).map((_, i) => (
        <div key={i} style={{
          height: 2, borderRadius: 99, transition: 'all 0.4s',
          width: i < current ? 32 : i === current ? 20 : 12,
          background: i <= current ? PRIMARY : 'rgba(255,255,255,0.10)',
          opacity: i === current ? 0.7 : 1,
        }} />
      ))}
    </div>
  );
}

const inputStyle: React.CSSProperties = {
  width: '100%',
  background: 'rgba(255,255,255,0.05)',
  border: '1px solid rgba(255,255,255,0.10)',
  borderRadius: 14,
  padding: '14px 16px',
  color: '#fff',
  fontSize: 14,
  fontFamily: 'monospace',
  outline: 'none',
  transition: 'border-color 0.2s',
  boxSizing: 'border-box',
};

const btnPrimary: React.CSSProperties = {
  width: '100%',
  background: PRIMARY,
  color: '#000',
  fontWeight: 700,
  fontSize: 14,
  letterSpacing: '0.06em',
  padding: '14px 0',
  borderRadius: 14,
  border: 'none',
  cursor: 'pointer',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  gap: 8,
  transition: 'background 0.2s, opacity 0.2s',
  marginTop: 8,
};

const btnGoogle: React.CSSProperties = {
  width: '100%',
  background: '#ffffff',
  color: '#000',
  fontWeight: 700,
  fontSize: 14,
  padding: '14px 0',
  borderRadius: 14,
  border: 'none',
  cursor: 'pointer',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  gap: 10,
  transition: 'opacity 0.2s',
};

const btnDisabled: React.CSSProperties = {
  ...btnPrimary,
  background: 'rgba(255,255,255,0.05)',
  color: 'rgba(255,255,255,0.25)',
  cursor: 'not-allowed',
};

const labelStyle: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 700,
  letterSpacing: '0.18em',
  textTransform: 'uppercase',
  color: 'rgba(255,255,255,0.40)',
  display: 'block',
  marginBottom: 8,
};

const errorBox: React.CSSProperties = {
  background: 'rgba(239,68,68,0.10)',
  border: '1px solid rgba(239,68,68,0.25)',
  borderRadius: 10,
  padding: '10px 14px',
  color: '#f87171',
  fontSize: 12,
  fontFamily: 'monospace',
};

const Divider = () => (
  <div style={{ display: 'flex', alignItems: 'center', margin: '14px 0' }}>
    <div style={{ flex: 1, height: 1, background: 'rgba(255,255,255,0.08)' }} />
    <span style={{ margin: '0 12px', fontSize: 10, fontWeight: 700, color: 'rgba(255,255,255,0.3)', letterSpacing: '0.1em' }}>OR</span>
    <div style={{ flex: 1, height: 1, background: 'rgba(255,255,255,0.08)' }} />
  </div>
);

// ── OTP input row ─────────────────────────────────────────────────────────────
function OtpInputRow({
  value,
  onChange,
  onAutoSubmit,
  autoFocusFirst = true,
}: {
  value: string[];
  onChange: (v: string[]) => void;
  onAutoSubmit?: () => void;
  autoFocusFirst?: boolean;
}) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const autoSubmitRef = useRef(onAutoSubmit);
  useEffect(() => { autoSubmitRef.current = onAutoSubmit; }, [onAutoSubmit]);

  const handleChange = (i: number, raw: string) => {
    if (!/^\d*$/.test(raw)) return;
    const digit = raw.slice(-1);
    const next = [...value];
    next[i] = digit;
    onChange(next);
    if (digit && i < 5) refs.current[i + 1]?.focus();
    if (next.every(d => d !== '') && autoSubmitRef.current) {
      setTimeout(() => autoSubmitRef.current?.(), 80);
    }
  };

  const handleKey = (i: number, e: React.KeyboardEvent) => {
    if (e.key === 'Backspace' && !value[i] && i > 0) {
      refs.current[i - 1]?.focus();
    }
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6);
    if (pasted.length === 6) {
      const arr = pasted.split('');
      onChange(arr);
      refs.current[5]?.focus();
      if (arr.every(d => d !== '') && autoSubmitRef.current) {
        setTimeout(() => autoSubmitRef.current?.(), 80);
      }
    }
  };

  return (
    <div style={{ display: 'flex', gap: 8, justifyContent: 'space-between' }} onPaste={handlePaste}>
      {value.map((digit, i) => (
        <input
          key={i}
          ref={el => { refs.current[i] = el; }}
          type="text"
          inputMode="numeric"
          maxLength={1}
          value={digit}
          onChange={e => handleChange(i, e.target.value)}
          onKeyDown={e => handleKey(i, e)}
          onFocus={e => e.target.select()}
          autoFocus={autoFocusFirst && i === 0}
          style={{
            width: 44, height: 52, textAlign: 'center', fontSize: 22, fontWeight: 900,
            fontFamily: 'monospace', borderRadius: 12,
            border: `2px solid ${digit ? 'rgba(74,222,128,0.70)' : 'rgba(255,255,255,0.22)'}`,
            outline: 'none', transition: 'border-color 0.15s, background 0.15s',
            boxSizing: 'border-box' as const,
            background: digit ? 'rgba(74,222,128,0.12)' : 'rgba(255,255,255,0.07)',
            color: digit ? PRIMARY : 'rgba(255,255,255,0.7)',
            WebkitAppearance: 'none' as any,
          }}
        />
      ))}
    </div>
  );
}

// ── Screen: LOGIN ─────────────────────────────────────────────────────────────
function LoginScreen({ onLogin, onRegister, onForgot, onGoogleAuth, onBackToLanding, loading, error }: {
  onLogin: (email: string, password: string) => void;
  onRegister: () => void;
  onForgot: (email: string) => void;
  onGoogleAuth: () => void;
  onBackToLanding: () => void;
  loading: boolean;
  error: string;
}) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPass, setShowPass] = useState(false);

  return (
    <div>
      <button onClick={onBackToLanding} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.40)', fontSize: 12, marginBottom: 20, padding: 0, display: 'flex', alignItems: 'center', gap: 6 }}>
        ← Back
      </button>
      <div style={{ textAlign: 'center', marginBottom: 32 }}>
        <h1 onClick={onBackToLanding} style={{ fontSize: 48, fontWeight: 900, letterSpacing: '-0.04em', color: '#fff', margin: 0, cursor: 'pointer' }}>FINVY</h1>
        <p style={{ fontSize: 10, letterSpacing: '0.38em', textTransform: 'uppercase', color: 'rgba(255,255,255,0.28)', marginTop: 6 }}>
          MARKET INTELLIGENCE
        </p>
        <div style={{ width: 40, height: 2, background: PRIMARY, borderRadius: 2, margin: '10px auto 0' }} />
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div>
          <label style={labelStyle}>Email address</label>
          <div style={{ position: 'relative' }}>
            <input type="email" value={email} onChange={e => setEmail(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && onLogin(email, password)}
              placeholder="you@example.com"
              style={{ ...inputStyle, paddingLeft: 44 }} autoFocus />
            <Mail size={15} style={{ position: 'absolute', left: 15, top: '50%', transform: 'translateY(-50%)', color: 'rgba(255,255,255,0.25)' }} />
          </div>
        </div>

        <div>
          <label style={labelStyle}>Password</label>
          <div style={{ position: 'relative' }}>
            <input type={showPass ? 'text' : 'password'} value={password}
              onChange={e => setPassword(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && onLogin(email, password)}
              placeholder="••••••••"
              style={{ ...inputStyle, paddingLeft: 44, paddingRight: 44 }} />
            <Lock size={15} style={{ position: 'absolute', left: 15, top: '50%', transform: 'translateY(-50%)', color: 'rgba(255,255,255,0.25)' }} />
            <button onClick={() => setShowPass(s => !s)} style={{ position: 'absolute', right: 14, top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.30)', padding: 0 }}>
              {showPass ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
        </div>

        {error && <div style={errorBox}>{error}</div>}

        <button onClick={() => onLogin(email, password)} disabled={loading || !email || !password}
          style={(!email || !password || loading) ? btnDisabled : btnPrimary}>
          {loading ? <RefreshCw size={17} style={{ animation: 'spin 1s linear infinite' }} /> : <>SIGN IN <ArrowRight size={17} /></>}
        </button>

        <Divider />

        <button onClick={onGoogleAuth} style={btnGoogle} type="button">
          <GoogleIcon /> Continue with Google
        </button>

        <div style={{ textAlign: 'center', marginTop: 8 }}>
          <button onClick={() => onForgot(email)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: PRIMARY, fontSize: 12, fontWeight: 600 }}>
            Forgot password?
          </button>
        </div>

        <div style={{ textAlign: 'center', borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: 12, marginTop: 2 }}>
          <span style={{ fontSize: 13, color: 'rgba(255,255,255,0.35)' }}>Don't have an account? </span>
          <button onClick={onRegister} style={{ background: 'none', border: 'none', cursor: 'pointer', color: PRIMARY, fontSize: 13, fontWeight: 700 }}>
            Register
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Screen: EMAIL (for register / forgot) ─────────────────────────────────────
function EmailScreen({ title, subtitle, emailVal, setEmailVal, onNext, onBack, onGoogleAuth, onBackToLanding, loading, error, isRegister }: {
  title: string; subtitle: string;
  emailVal: string; setEmailVal: (v: string) => void;
  onNext: () => void; onBack: () => void; onGoogleAuth: () => void;
  onBackToLanding?: () => void;
  loading: boolean; error: string; isRegister?: boolean;
}) {
  return (
    <div>
      {isRegister && onBackToLanding && (
        <div onClick={onBackToLanding} style={{ textAlign: 'center', marginBottom: 16, cursor: 'pointer' }}>
          <span style={{ fontSize: 22, fontWeight: 900, letterSpacing: '-0.04em', color: '#fff' }}>FINVY</span>
        </div>
      )}
      <button onClick={onBack} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.40)', fontSize: 12, marginBottom: 20, padding: 0, display: 'flex', alignItems: 'center', gap: 6 }}>
        ← Back
      </button>
      <div style={{ marginBottom: 24 }}>
        <p style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.35em', color: PRIMARY, textTransform: 'uppercase', marginBottom: 8 }}>{title}</p>
        <h2 style={{ fontSize: 26, fontWeight: 900, color: '#fff', margin: '0 0 6px', letterSpacing: '-0.03em' }}>{subtitle}</h2>
        <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.40)', margin: 0 }}>We'll send a verification code to your email</p>
      </div>
      <ProgressDots current={0} total={3} />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div>
          <label style={labelStyle}>Email address</label>
          <div style={{ position: 'relative' }}>
            <input type="email" value={emailVal} onChange={e => setEmailVal(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && onNext()}
              placeholder="you@example.com"
              style={{ ...inputStyle, paddingLeft: 44 }} autoFocus />
            <Mail size={15} style={{ position: 'absolute', left: 15, top: '50%', transform: 'translateY(-50%)', color: 'rgba(255,255,255,0.25)' }} />
          </div>
        </div>
        {error && <div style={errorBox}>{error}</div>}
        <button onClick={onNext} disabled={loading || !emailVal} style={(!emailVal || loading) ? btnDisabled : btnPrimary}>
          {loading ? <RefreshCw size={17} style={{ animation: 'spin 1s linear infinite' }} /> : <>Send Code <ArrowRight size={17} /></>}
        </button>

        {isRegister && (
          <>
            <Divider />
            <button onClick={onGoogleAuth} style={btnGoogle} type="button">
              <GoogleIcon /> Sign up with Google
            </button>
          </>
        )}
      </div>
    </div>
  );
}

// ── Screen: EMAIL OTP verify ──────────────────────────────────────────────────
function OTPScreen({ onNext, onResend, onBack, loading, error, email, purpose }: {
  onNext: (code: string) => void;
  onResend: () => void; onBack: () => void;
  loading: boolean; error: string; email: string; purpose: OtpPurpose;
}) {
  const [digits, setDigits] = useState(['', '', '', '', '', '']);
  const [countdown, setCountdown] = useState(30);

  useEffect(() => {
    if (countdown <= 0) return;
    const id = setInterval(() => setCountdown(c => c - 1), 1000);
    return () => clearInterval(id);
  }, [countdown]);

  const allFilled = digits.every(d => d !== '');
  const submit = (freshDigits?: string[]) => {
    const code = (freshDigits ?? digits).join('');
    if (code.length === 6) onNext(code);
  };

  return (
    <div>
      <button onClick={onBack} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.40)', fontSize: 12, marginBottom: 20, padding: 0 }}>
        ← Back
      </button>
      <div style={{ marginBottom: 24 }}>
        <p style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.35em', color: PRIMARY, textTransform: 'uppercase', marginBottom: 8 }}>
          {purpose === 'forgot' ? 'Reset Password' : 'Verification'}
        </p>
        <h2 style={{ fontSize: 26, fontWeight: 900, color: '#fff', margin: '0 0 6px', letterSpacing: '-0.03em' }}>Check your email</h2>
        <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.40)', margin: 0 }}>
          Code sent to <span style={{ color: PRIMARY, fontFamily: 'monospace' }}>{email}</span>
        </p>
      </div>
      <ProgressDots current={1} total={3} />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        <OtpInputRow
          value={digits}
          onChange={fresh => {
            setDigits(fresh);
            if (fresh.every(d => d !== '')) submit(fresh);
          }}
        />

        {error && <div style={errorBox}>{error}</div>}

        <button onClick={() => submit()} disabled={loading || !allFilled}
          style={(!allFilled || loading) ? btnDisabled : btnPrimary}>
          {loading ? <RefreshCw size={17} style={{ animation: 'spin 1s linear infinite' }} /> : <>Verify Code <ArrowRight size={17} /></>}
        </button>

        <p style={{ textAlign: 'center', fontSize: 12, color: 'rgba(255,255,255,0.35)' }}>
          {countdown > 0
            ? <>Resend in <span style={{ color: PRIMARY, fontFamily: 'monospace' }}>{countdown}s</span></>
            : <button onClick={() => { setCountdown(30); setDigits(['','','','','','']); onResend(); }} style={{ background: 'none', border: 'none', cursor: 'pointer', color: PRIMARY, fontSize: 12, fontWeight: 700 }}>Resend code</button>
          }
        </p>
      </div>
    </div>
  );
}

// ── Screen: SET/RESET PASSWORD ────────────────────────────────────────────────
function PasswordScreen({ data, onChange, onNext, onBack, loading, error, isReset }: {
  data: OnboardingData;
  onChange: (k: keyof OnboardingData, v: any) => void;
  onNext: () => void; onBack: () => void;
  loading: boolean; error: string; isReset: boolean;
}) {
  const [showPass, setShowPass] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);

  const strength = (() => {
    const p = data.password; if (!p) return 0;
    let s = 0;
    if (p.length >= 8) s++;
    if (/[A-Z]/.test(p)) s++;
    if (/[0-9]/.test(p)) s++;
    if (/[^A-Za-z0-9]/.test(p)) s++;
    return s;
  })();

  const strengthLabel = ['', 'Weak', 'Fair', 'Good', 'Strong'][strength];
  const strengthColor = ['', '#ef4444', '#eab308', PRIMARY, '#22c55e'][strength];

  return (
    <div>
      {!isReset && (
        <button onClick={onBack} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.40)', fontSize: 12, marginBottom: 20, padding: 0 }}>
          ← Back
        </button>
      )}
      <div style={{ marginBottom: 24 }}>
        <p style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.35em', color: PRIMARY, textTransform: 'uppercase', marginBottom: 8 }}>Security</p>
        <h2 style={{ fontSize: 26, fontWeight: 900, color: '#fff', margin: '0 0 6px', letterSpacing: '-0.03em' }}>
          {isReset ? 'Reset your password' : 'Create a password'}
        </h2>
        <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.40)', margin: 0 }}>
          {isReset ? 'Choose a new strong password' : "You'll use this every time you log in"}
        </p>
      </div>
      {!isReset && <ProgressDots current={2} total={3} />}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div>
          <label style={labelStyle}>New Password</label>
          <div style={{ position: 'relative' }}>
            <input type={showPass ? 'text' : 'password'} value={data.password}
              onChange={e => onChange('password', e.target.value)}
              placeholder="Min. 8 characters"
              style={{ ...inputStyle, paddingRight: 44 }} autoFocus />
            <button onClick={() => setShowPass(s => !s)} style={{ position: 'absolute', right: 14, top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.30)', padding: 0 }}>
              {showPass ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {data.password && (
            <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 8 }}>
              <div style={{ flex: 1, display: 'flex', gap: 3 }}>
                {[1,2,3,4].map(i => (
                  <div key={i} style={{ height: 2, flex: 1, borderRadius: 99, transition: 'background 0.3s', background: i <= strength ? strengthColor : 'rgba(255,255,255,0.08)' }} />
                ))}
              </div>
              <span style={{ fontSize: 10, fontWeight: 700, color: strengthColor }}>{strengthLabel}</span>
            </div>
          )}
        </div>

        <div>
          <label style={labelStyle}>Confirm password</label>
          <div style={{ position: 'relative' }}>
            <input type={showConfirm ? 'text' : 'password'} value={data.confirmPassword}
              onChange={e => onChange('confirmPassword', e.target.value)}
              onKeyDown={e => e.key === 'Enter' && onNext()}
              placeholder="Repeat password"
              style={{ ...inputStyle, paddingRight: 44, borderColor: data.confirmPassword && data.password !== data.confirmPassword ? 'rgba(239,68,68,0.45)' : 'rgba(255,255,255,0.10)' }} />
            <button onClick={() => setShowConfirm(s => !s)} style={{ position: 'absolute', right: 14, top: '50%', transform: 'translateY(-50%)', background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.30)', padding: 0 }}>
              {showConfirm ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {data.confirmPassword && data.password !== data.confirmPassword && (
            <p style={{ fontSize: 10, color: '#f87171', marginTop: 4, fontFamily: 'monospace' }}>Passwords don't match</p>
          )}
        </div>

        {error && <div style={errorBox}>{error}</div>}

        <button onClick={onNext}
          disabled={loading || !data.password || data.password !== data.confirmPassword || strength < 2}
          style={(!data.password || data.password !== data.confirmPassword || strength < 2 || loading) ? btnDisabled : btnPrimary}>
          {loading ? <RefreshCw size={17} style={{ animation: 'spin 1s linear infinite' }} /> : <>Continue <ArrowRight size={17} /></>}
        </button>
      </div>
    </div>
  );
}

// ── Screen: PROFILE ───────────────────────────────────────────────────────────
function ProfileScreen({ data, onChange, onNext }: {
  data: OnboardingData;
  onChange: (k: keyof OnboardingData, v: any) => void;
  onNext: () => void;
}) {
  const [phoneStep, setPhoneStep] = useState<'idle' | 'sending' | 'otp' | 'verified'>('idle');
  const [phoneOtp, setPhoneOtp] = useState(['', '', '', '', '', '']);
  const [phoneError, setPhoneError] = useState('');
  const [phoneLoading, setPhoneLoading] = useState(false);
  const [otpCountdown, setOtpCountdown] = useState(0);

  useEffect(() => {
    if (otpCountdown <= 0) return;
    const id = setInterval(() => setOtpCountdown(c => Math.max(0, c - 1)), 1000);
    return () => clearInterval(id);
  }, [otpCountdown]);

  const rawPhone = data.phone.replace(/^\+91/, '').replace(/^91/, '').replace(/\D/g, '');
  const phoneValid = rawPhone.length === 10;

  const handleSendPhoneOtp = async () => {
    if (!phoneValid) { setPhoneError('Enter a valid 10-digit mobile number'); return; }
    setPhoneError(''); setPhoneLoading(true); setPhoneStep('sending');
    try {
      await axios.post('/api/auth/send-phone-otp', { phone: rawPhone });
      setPhoneOtp(['', '', '', '', '', '']);
      setPhoneStep('otp');
      setOtpCountdown(30);
    } catch (e: any) {
      setPhoneError(e?.response?.data?.detail || 'Failed to send SMS — check your number');
      setPhoneStep('idle');
    } finally {
      setPhoneLoading(false);
    }
  };

  const handleVerifyPhoneOtp = async (freshCode?: string) => {
    const code = freshCode ?? phoneOtp.join('');
    if (code.length !== 6) { setPhoneError('Enter all 6 digits'); return; }
    setPhoneError(''); setPhoneLoading(true);
    try {
      await axios.post('/api/auth/verify-phone-otp', { phone: rawPhone, otp: code });
      setPhoneStep('verified');
      setPhoneError('');
    } catch (e: any) {
      setPhoneError(e?.response?.data?.detail || 'Incorrect code — try again');
    } finally {
      setPhoneLoading(false);
    }
  };

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <p style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.35em', color: PRIMARY, textTransform: 'uppercase', marginBottom: 8 }}>Profile 1/2</p>
        <h2 style={{ fontSize: 26, fontWeight: 900, color: '#fff', margin: '0 0 6px', letterSpacing: '-0.03em' }}>Tell us about you</h2>
        <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.40)', margin: 0 }}>Helps us personalise your dashboard</p>
      </div>
      <ProgressDots current={3} total={5} />

      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div>
          <label style={labelStyle}>Full name</label>
          <input value={data.fullName} onChange={e => onChange('fullName', e.target.value)}
            placeholder="Arjun Sharma" type="text" style={inputStyle} />
        </div>

        <div>
          <label style={labelStyle}>
            Mobile Number
            {phoneStep === 'verified' && (
              <span style={{ marginLeft: 8, color: '#22c55e', fontSize: 9, letterSpacing: '0.1em' }}>✓ VERIFIED</span>
            )}
          </label>

          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <div style={{ padding: '14px 10px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.10)', borderRadius: 14, fontSize: 13, color: 'rgba(255,255,255,0.45)', flexShrink: 0, fontFamily: 'monospace' }}>
              +91
            </div>
            <input
              type="tel"
              inputMode="numeric"
              maxLength={10}
              value={rawPhone}
              onChange={e => {
                const val = e.target.value.replace(/\D/g, '').slice(0, 10);
                onChange('phone', val);
                if (phoneStep === 'verified' || phoneStep === 'otp') {
                  setPhoneStep('idle');
                  setPhoneOtp(['', '', '', '', '', '']);
                }
                setPhoneError('');
              }}
              placeholder="9876543210"
              style={{
                ...inputStyle,
                borderColor: phoneStep === 'verified'
                  ? 'rgba(34,197,94,0.45)'
                  : phoneStep === 'otp'
                  ? 'rgba(74,222,128,0.35)'
                  : 'rgba(255,255,255,0.10)',
              }}
            />
            {phoneStep === 'verified' ? (
              <CheckCircle size={20} style={{ color: '#22c55e', flexShrink: 0 }} />
            ) : phoneValid && phoneStep !== 'otp' ? (
              <button
                onClick={handleSendPhoneOtp}
                disabled={phoneLoading}
                style={{
                  padding: '12px 14px', borderRadius: 12, fontSize: 11, fontWeight: 700, flexShrink: 0,
                  background: 'rgba(74,222,128,0.12)', border: '1px solid rgba(74,222,128,0.35)',
                  color: PRIMARY, cursor: phoneLoading ? 'not-allowed' : 'pointer',
                  display: 'flex', alignItems: 'center', gap: 5, whiteSpace: 'nowrap' as const,
                }}>
                {phoneLoading
                  ? <RefreshCw size={12} style={{ animation: 'spin 1s linear infinite' }} />
                  : <Phone size={12} />
                }
                {phoneStep === 'sending' ? 'Sending…' : 'Verify'}
              </button>
            ) : null}
          </div>

          {phoneStep === 'otp' && (
            <div style={{ marginTop: 12, padding: '16px 14px', background: 'rgba(0,0,0,0.35)', border: '1px solid rgba(74,222,128,0.25)', borderRadius: 14 }}>
              <p style={{ fontSize: 11, color: 'rgba(255,255,255,0.55)', margin: '0 0 14px', lineHeight: 1.5 }}>
                Enter the 6-digit SMS code sent to{' '}
                <span style={{ color: PRIMARY, fontFamily: 'monospace' }}>+91 {rawPhone}</span>
              </p>

              <OtpInputRow
                value={phoneOtp}
                onChange={fresh => {
                  setPhoneOtp(fresh);
                  if (fresh.every(d => d !== '')) handleVerifyPhoneOtp(fresh.join(''));
                }}
                autoFocusFirst={false}
              />

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }}>
                <span style={{ fontSize: 10, color: 'rgba(255,255,255,0.30)' }}>
                  {otpCountdown > 0
                    ? <>Resend in <span style={{ color: PRIMARY, fontFamily: 'monospace' }}>{otpCountdown}s</span></>
                    : <button onClick={handleSendPhoneOtp} style={{ background: 'none', border: 'none', cursor: 'pointer', color: PRIMARY, fontSize: 10, fontWeight: 700, padding: 0 }}>Resend SMS</button>
                  }
                </span>
                <button
                  onClick={() => handleVerifyPhoneOtp()}
                  disabled={phoneLoading || phoneOtp.some(d => !d)}
                  style={{
                    padding: '8px 16px', borderRadius: 9, fontSize: 12, fontWeight: 700, border: 'none',
                    background: phoneOtp.every(d => d) ? PRIMARY : 'rgba(255,255,255,0.06)',
                    color: phoneOtp.every(d => d) ? '#000' : 'rgba(255,255,255,0.25)',
                    cursor: phoneLoading || phoneOtp.some(d => !d) ? 'not-allowed' : 'pointer',
                    display: 'flex', alignItems: 'center', gap: 5,
                  }}>
                  {phoneLoading
                    ? <><RefreshCw size={12} style={{ animation: 'spin 1s linear infinite' }} /> Verifying…</>
                    : 'Confirm'
                  }
                </button>
              </div>
            </div>
          )}

          {phoneStep === 'verified' && (
            <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
              <CheckCircle size={12} style={{ color: '#22c55e' }} />
              <span style={{ fontSize: 11, color: '#22c55e' }}>Phone verified — +91 {rawPhone}</span>
            </div>
          )}

          {phoneError && (
            <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
              <AlertTriangle size={12} style={{ color: '#f87171' }} />
              <span style={{ fontSize: 11, color: '#f87171' }}>{phoneError}</span>
            </div>
          )}
        </div>

        <div>
          <label style={labelStyle}>Date of birth</label>
          <input type="date" value={data.dob} onChange={e => onChange('dob', e.target.value)} style={inputStyle} />
        </div>

        <div>
          <label style={labelStyle}>City</label>
          <input type="text" value={data.city} onChange={e => onChange('city', e.target.value)} placeholder="Mumbai" style={inputStyle} />
        </div>

        <button onClick={onNext} disabled={!data.fullName} style={!data.fullName ? btnDisabled : btnPrimary}>
          Continue <ArrowRight size={17} />
        </button>
        <button onClick={onNext} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.30)', fontSize: 12, padding: '6px 0' }}>
          Skip for now
        </button>
      </div>
    </div>
  );
}

// ── Screen: TRADER ────────────────────────────────────────────────────────────
function TraderScreen({ data, onChange, onNext, loading, agentAccepted, setAgentAccepted }: {
  data: OnboardingData;
  onChange: (k: keyof OnboardingData, v: any) => void;
  onNext: () => void; loading: boolean;
  agentAccepted: boolean; setAgentAccepted: (v: boolean) => void;
}) {
  const toggle = (key: 'style' | 'goal', value: string) => {
    const arr = data[key] as string[];
    onChange(key, arr.includes(value) ? arr.filter(v => v !== value) : [...arr, value]);
  };

  const Chip = ({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) => (
    <button onClick={onClick} style={{
      padding: '6px 14px', borderRadius: 8, fontSize: 11, fontWeight: 700, cursor: 'pointer', transition: 'all 0.15s',
      background: active ? 'rgba(74,222,128,0.15)' : 'rgba(255,255,255,0.05)',
      color: active ? PRIMARY : 'rgba(255,255,255,0.40)',
      border: `1px solid ${active ? 'rgba(74,222,128,0.45)' : 'rgba(255,255,255,0.08)'}`,
    }}>{label}</button>
  );

  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <p style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.35em', color: PRIMARY, textTransform: 'uppercase', marginBottom: 8 }}>Profile 2/2</p>
        <h2 style={{ fontSize: 26, fontWeight: 900, color: '#fff', margin: '0 0 4px', letterSpacing: '-0.03em' }}>How do you trade?</h2>
        <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.40)', margin: 0 }}>Personalises your AI analysis</p>
      </div>
      <ProgressDots current={4} total={5} />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, maxHeight: '52vh', overflowY: 'auto' }}>

        <div>
          <label style={labelStyle}>Experience</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {['Beginner','Intermediate','Advanced','Pro'].map(v => (
              <Chip key={v} label={v} active={data.experience === v} onClick={() => onChange('experience', v)} />
            ))}
          </div>
        </div>

        <div>
          <label style={labelStyle}>Trading style</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {['Intraday','Swing','Positional','Long-term','Options'].map(v => (
              <Chip key={v} label={v} active={(data.style as string[]).includes(v)} onClick={() => toggle('style', v)} />
            ))}
          </div>
        </div>

        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <label style={{ ...labelStyle, marginBottom: 0 }}>Risk appetite</label>
            <span style={{ fontSize: 10, fontFamily: 'monospace', color: PRIMARY }}>
              {data.risk <= 30 ? 'Conservative' : data.risk <= 60 ? 'Moderate' : data.risk <= 80 ? 'Aggressive' : 'High Risk'}
            </span>
          </div>
          <input type="range" min={0} max={100} value={data.risk}
            onChange={e => onChange('risk', Number(e.target.value))}
            style={{ width: '100%', accentColor: PRIMARY }} />
        </div>

        <div>
          <label style={labelStyle}>Goal</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {['Wealth building','Passive income','Capital protection','Speculation'].map(v => (
              <Chip key={v} label={v} active={(data.goal as string[]).includes(v)} onClick={() => toggle('goal', v)} />
            ))}
          </div>
        </div>

        <div>
          <label style={labelStyle}>Capital range</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {['< ₹50K','₹50K–2L','₹2L–10L','₹10L–50L','₹50L+'].map(v => (
              <Chip key={v} label={v} active={data.capital === v} onClick={() => onChange('capital', v)} />
            ))}
          </div>
        </div>

        {/* Agentic Trading opt-in */}
        <div style={{
          background: 'rgba(251,146,60,0.06)', border: '1px solid rgba(251,146,60,0.18)',
          borderRadius: 12, padding: '14px 16px',
        }}>
          <div
            style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', cursor: 'pointer' }}
            onClick={() => setAgentAccepted(!agentAccepted)}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ShieldAlert size={14} style={{ color: '#fb923c' }} />
              <span style={{ fontSize: 12, fontWeight: 700, color: agentAccepted ? '#fb923c' : 'rgba(255,255,255,0.50)' }}>
                Enable Agentic Trading
              </span>
            </div>
            <div style={{
              width: 36, height: 20, borderRadius: 99, padding: 2,
              background: agentAccepted ? 'rgba(251,146,60,0.65)' : 'rgba(255,255,255,0.10)',
              transition: 'background 0.2s', cursor: 'pointer',
              display: 'flex', alignItems: 'center',
              justifyContent: agentAccepted ? 'flex-end' : 'flex-start',
            }}>
              <div style={{
                width: 16, height: 16, borderRadius: '50%',
                background: agentAccepted ? '#fff' : 'rgba(255,255,255,0.35)',
                transition: 'all 0.2s',
              }} />
            </div>
          </div>
          <p style={{ fontSize: 10, color: 'rgba(255,255,255,0.30)', margin: '8px 0 0', lineHeight: 1.5 }}>
            AI agent auto-executes stop-loss, targets & limit orders.
            Paper trading only — no real broker orders. You can change this in Settings anytime.
          </p>
        </div>

        <button onClick={onNext} disabled={loading} style={loading ? btnDisabled : btnPrimary}>
          {loading ? <RefreshCw size={17} style={{ animation: 'spin 1s linear infinite' }} /> : <>Go to Dashboard <ChevronRight size={17} /></>}
        </button>
        <button onClick={onNext} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.30)', fontSize: 12, padding: '4px 0' }}>
          Skip for now
        </button>
      </div>
    </div>
  );
}

// ── Screen: AGENTIC T&C ─────────────────────────────────────────────────────
function AgenticScreen({ onAccept, onSkip, loading }: {
  onAccept: () => void; onSkip: () => void; loading: boolean;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div>
      <div style={{ marginBottom: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
          <div style={{
            width: 36, height: 36, borderRadius: 10,
            background: 'rgba(251,146,60,0.12)', border: '1px solid rgba(251,146,60,0.30)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            <ShieldAlert size={18} style={{ color: '#fb923c' }} />
          </div>
          <div>
            <h2 style={{ fontSize: 22, fontWeight: 900, color: '#fff', margin: 0, letterSpacing: '-0.03em' }}>
              Agentic Trading
            </h2>
            <p style={{ fontSize: 10, color: 'rgba(255,255,255,0.35)', margin: '2px 0 0', letterSpacing: '0.1em', textTransform: 'uppercase' }}>
              AI-powered auto-execution
            </p>
          </div>
        </div>
        <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.45)', margin: 0, lineHeight: 1.6 }}>
          Enable the AI agent to automatically execute stop-loss, target-sell, and limit-buy orders when your conditions are met.
        </p>
      </div>

      <div style={{
        background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)',
        borderRadius: 12, overflow: 'hidden', marginBottom: 16,
      }}>
        <div style={{ padding: '12px 16px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: 'rgba(251,146,60,0.85)' }}>Key Terms</span>
          <button
            onClick={() => setExpanded(e => !e)}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'rgba(255,255,255,0.35)', fontSize: 11, fontWeight: 600, padding: 0 }}
          >
            {expanded ? 'Collapse' : 'View all'}
          </button>
        </div>
        <div style={{ padding: '0 16px 14px', fontSize: 11, lineHeight: 1.7, color: 'rgba(255,255,255,0.50)' }}>
          <p style={{ margin: '0 0 6px' }}><strong style={{ color: 'rgba(255,255,255,0.65)' }}>Automated Execution:</strong> Orders execute automatically — no manual confirmation.</p>
          <p style={{ margin: '0 0 6px' }}><strong style={{ color: 'rgba(255,255,255,0.65)' }}>Paper Trading:</strong> No real broker orders. Trades modify tracked portfolio data only.</p>
          {expanded && (
            <>
              <p style={{ margin: '0 0 6px' }}><strong style={{ color: 'rgba(255,255,255,0.65)' }}>No Guaranteed Prices:</strong> Actual execution price may differ due to volatility and ~2 min polling intervals.</p>
              <p style={{ margin: '0 0 6px' }}><strong style={{ color: 'rgba(255,255,255,0.65)' }}>Risk:</strong> Automated trading carries inherent risks including partial fills, slippage, and adverse market movements.</p>
              <p style={{ margin: 0 }}><strong style={{ color: '#f87171' }}>No Liability:</strong> FINVY is not responsible for any financial losses from automated execution.</p>
            </>
          )}
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <button onClick={onAccept} disabled={loading} style={loading ? btnDisabled : {
          ...btnPrimary,
          background: 'rgba(251,146,60,0.85)',
          color: '#000',
        }}>
          {loading ? <RefreshCw size={17} style={{ animation: 'spin 1s linear infinite' }} /> : <>I Accept & Enable <ArrowRight size={17} /></>}
        </button>
        <button onClick={onSkip} style={{
          background: 'none', border: 'none', cursor: 'pointer',
          color: 'rgba(255,255,255,0.30)', fontSize: 12, padding: '8px 0',
        }}>
          Skip — I'll enable later from Settings
        </button>
      </div>
    </div>
  );
}

// ── MAIN FLOW ─────────────────────────────────────────────────────────────────
export default function OnboardingFlow({ onComplete, initialStep, onBackToLanding }: OnboardingFlowProps) {
  const [step, setStep] = useState<OnboardingStep>(initialStep ?? 'LOGIN');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [otpPurpose, setOtpPurpose] = useState<OtpPurpose>('register');

  const [googleToken, setGoogleToken] = useState<string | null>(null);
  const [loginToken, setLoginToken] = useState<string | null>(null);
  const [agentAccepted, setAgentAccepted] = useState(false);

  const [data, setData] = useState<OnboardingData>({
    email: '', password: '', confirmPassword: '',
    fullName: '', phone: '', dob: '', city: '',
    experience: '', style: [], risk: 40, goal: [], capital: '',
  });

  // ── FIX: Handle Google OAuth redirect ────────────────────────────────────
  // Backend must return: ?token=XXX&email=YYY&is_new_user=true/false
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const token = params.get('token');
    const email = params.get('email');
    const isNewUser = params.get('is_new_user') === 'true';

    if (token && email) {
      window.history.replaceState({}, document.title, window.location.pathname);
      if (isNewUser) {
        setGoogleToken(token);
        setData(prev => ({ ...prev, email }));
        setStep('PROFILE');
      } else {
        const alreadyAccepted = localStorage.getItem('finvy_agent_terms') === 'accepted';
        if (alreadyAccepted) {
          onComplete(email, token, true);
        } else {
          setLoginToken(token);
          setData(prev => ({ ...prev, email }));
          setStep('AGENTIC');
        }
      }
    }
  }, [onComplete]);

  const update = (key: keyof OnboardingData, value: any) => {
    setData(prev => ({ ...prev, [key]: value }));
    setError('');
  };

  const handleGoogleAuth = () => {
    window.location.href = '/api/auth/google/login';
  };

  const handleLogin = async (email: string, password: string) => {
    if (!email || !password) { setError('Please fill in both fields'); return; }
    setLoading(true); setError('');
    try {
      const res = await axios.post('/api/login', { email, password });
      const alreadyAccepted = localStorage.getItem('finvy_agent_terms') === 'accepted';
      if (alreadyAccepted) {
        onComplete(email, res.data.token, true);
      } else {
        setLoginToken(res.data.token);
        update('email', email);
        setStep('AGENTIC');
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Invalid credentials. Please try again.');
    } finally { setLoading(false); }
  };

  const handleRegisterEmailNext = async () => {
    if (!data.email || !data.email.includes('@')) { setError('Enter a valid email'); return; }
    setLoading(true);
    try {
      await axios.post('/api/auth/send-otp', { email: data.email });
      setOtpPurpose('register');
      setStep('OTP');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to send OTP. Is the backend running?');
    } finally { setLoading(false); }
  };

  const handleForgotClicked = (prefillEmail: string) => {
    update('email', prefillEmail || '');
    setError('');
    setStep('FORGOT_OTP');
  };

  const handleForgotEmailNext = async () => {
    if (!data.email || !data.email.includes('@')) { setError('Enter your registered email'); return; }
    setLoading(true);
    try {
      await axios.post('/api/auth/send-otp', { email: data.email });
      setOtpPurpose('forgot');
      setStep('OTP');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to send OTP. Is the backend running?');
    } finally { setLoading(false); }
  };

  const handleOTP = async (code: string) => {
    setLoading(true); setError('');
    try {
      const res = await axios.post('/api/auth/verify-otp', { email: data.email, otp: code });
      if (otpPurpose === 'forgot') {
        update('password', ''); update('confirmPassword', '');
        setStep('RESET_PASS');
      } else {
        if (res.data.token && !res.data.is_new_user) {
          const alreadyAccepted = localStorage.getItem('finvy_agent_terms') === 'accepted';
          if (alreadyAccepted) {
            onComplete(data.email, res.data.token, true);
          } else {
            setLoginToken(res.data.token);
            setStep('AGENTIC');
          }
          return;
        }
        setStep('PASSWORD');
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Invalid or expired code');
    } finally { setLoading(false); }
  };

  const handleResend = async () => {
    try { await axios.post('/api/auth/send-otp', { email: data.email }); }
    catch { setError('Failed to resend OTP'); }
  };

  const handleSetPassword = async () => {
    if (data.password.length < 8) { setError('Password must be at least 8 characters'); return; }
    if (data.password !== data.confirmPassword) { setError("Passwords don't match"); return; }
    setLoading(true);
    try {
      await axios.post('/api/auth/set-password', { email: data.email, password: data.password });
      setStep('PROFILE');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to set password');
    } finally { setLoading(false); }
  };

  const handleResetPassword = async () => {
    if (data.password.length < 8) { setError('Password must be at least 8 characters'); return; }
    if (data.password !== data.confirmPassword) { setError("Passwords don't match"); return; }
    setLoading(true);
    try {
      await axios.post('/api/auth/set-password', { email: data.email, password: data.password });
      const res = await axios.post('/api/login', { email: data.email, password: data.password });
      const alreadyAccepted = localStorage.getItem('finvy_agent_terms') === 'accepted';
      if (alreadyAccepted) {
        onComplete(data.email, res.data.token, true);
      } else {
        setLoginToken(res.data.token);
        setStep('AGENTIC');
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to reset password');
    } finally { setLoading(false); }
  };

  const handleProfile = () => setStep('TRADER');

  const handleTrader = async () => {
    setLoading(true);
    try {
      // The profile endpoint requires a session, so obtain the token first.
      const token = googleToken
        ?? (await axios.post('/api/login', { email: data.email, password: data.password })).data.token;
      await axios.post('/api/auth/profile', {
        email: data.email, full_name: data.fullName, phone: data.phone,
        dob: data.dob, city: data.city, experience: data.experience,
        style: data.style, risk: data.risk, goal: data.goal, capital: data.capital,
      }, { headers: { Authorization: `Bearer ${token}` } }).catch(() => {});
      onComplete(data.email, token, agentAccepted);
    } catch {
      setError('Login failed. Please try again.');
    } finally { setLoading(false); }
  };

  const handleAgenticAccept = () => {
    const token = loginToken || googleToken || '';
    onComplete(data.email, token, true);
  };

  const handleAgenticSkip = () => {
    const token = loginToken || googleToken || '';
    onComplete(data.email, token, false);
  };

  return (
    <div style={{ minHeight: '100vh', background: '#000', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20, position: 'relative', fontFamily: 'system-ui, sans-serif' }}>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
      <GridBackground />

      <div style={{ position: 'relative', width: '100%', maxWidth: 340 }}>
        <div style={{
          background: 'rgba(255,255,255,0.03)',
          border: '1px solid rgba(255,255,255,0.08)',
          borderRadius: 20, padding: '18px 28px',
          backdropFilter: 'blur(20px)',
          boxShadow: '0 30px 80px rgba(0,0,0,0.4)',
        }}>
          {step === 'LOGIN' && (
            <LoginScreen onLogin={handleLogin}
              onRegister={() => { setError(''); setStep('REGISTER_OTP'); }}
              onForgot={handleForgotClicked}
              onGoogleAuth={handleGoogleAuth}
              onBackToLanding={onBackToLanding}
              loading={loading} error={error} />
          )}
          {step === 'REGISTER_OTP' && (
            <EmailScreen title="Register" subtitle="Create your account"
              emailVal={data.email} setEmailVal={v => update('email', v)}
              onNext={handleRegisterEmailNext}
              onBack={() => { setError(''); setStep('LOGIN'); }}
              onGoogleAuth={handleGoogleAuth}
              onBackToLanding={onBackToLanding}
              loading={loading} error={error} isRegister={true} />
          )}
          {step === 'FORGOT_OTP' && (
            <EmailScreen title="Forgot Password" subtitle="Reset your password"
              emailVal={data.email} setEmailVal={v => update('email', v)}
              onNext={handleForgotEmailNext}
              onBack={() => { setError(''); setStep('LOGIN'); }}
              onGoogleAuth={handleGoogleAuth}
              loading={loading} error={error} />
          )}
          {step === 'OTP' && (
            <OTPScreen
              onNext={handleOTP}
              onResend={handleResend}
              onBack={() => { setError(''); setStep(otpPurpose === 'forgot' ? 'FORGOT_OTP' : 'REGISTER_OTP'); }}
              loading={loading} error={error} email={data.email} purpose={otpPurpose} />
          )}
          {step === 'PASSWORD' && (
            <PasswordScreen data={data} onChange={update}
              onNext={handleSetPassword}
              onBack={() => { setError(''); setStep('OTP'); }}
              loading={loading} error={error} isReset={false} />
          )}
          {step === 'RESET_PASS' && (
            <PasswordScreen data={data} onChange={update}
              onNext={handleResetPassword}
              onBack={() => { setError(''); setStep('OTP'); }}
              loading={loading} error={error} isReset={true} />
          )}
          {step === 'PROFILE' && (
            <ProfileScreen data={data} onChange={update} onNext={handleProfile} />
          )}
          {step === 'TRADER' && (
            <TraderScreen data={data} onChange={update} onNext={handleTrader} loading={loading}
              agentAccepted={agentAccepted} setAgentAccepted={setAgentAccepted} />
          )}
          {step === 'AGENTIC' && (
            <AgenticScreen onAccept={handleAgenticAccept} onSkip={handleAgenticSkip} loading={loading} />
          )}
        </div>

        <p style={{ textAlign: 'center', fontSize: 10, color: 'rgba(255,255,255,0.18)', marginTop: 12, letterSpacing: '0.06em' }}>
          FINVY · Secured with end-to-end encryption
        </p>
      </div>
    </div>
  );
}