import { Eye } from 'lucide-react';
import { useState } from 'react';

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

export function MetricTooltip({ label }: { label: string }) {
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
