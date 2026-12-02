import axios from 'axios';
import { BrainCircuit, Info, Loader } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { C, css, mono, pillBadge, sectionHead } from '../theme';
import type { InsiderResult, Stock } from '../types';

/* ── InsiderInfoPanel ────────────────────────────────────────────────────── */

const INSIDER_EXAMPLES = [
  'Company just won a ₹2000cr government contract',
  'Promoter sold 3% stake in open market yesterday',
  'Management gave strong Q3 guidance in analyst call',
  'Major institutional investor filed for stake reduction',
];

const INSIDER_HORIZON_ORDER = ['1d', '5d'];
const INSIDER_HORIZON_COLORS: Record<string, string> = { '1d': C.green, '5d': C.yellow };

export function InsiderInfoPanel({ stock, userEmail }: { stock: Stock; userEmail: string }) {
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
