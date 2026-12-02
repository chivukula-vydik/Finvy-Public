/* ═══════════════════════════════════════════════════════════════════════════
   5. TYPES
   ═══════════════════════════════════════════════════════════════════════════ */

interface HistoryPoint    { date: string; price: number; predicted?: number | null; }
interface ComparisonPoint { date: string; stockVal: number; marketVal: number; }
interface Headline        { title: string; score: number; date: string; }
export interface ChatMsg         { role: 'user' | 'assistant'; content: string; sources?: any[]; }
export interface RagStatus       { ready: boolean; chunks: number; reason: string; qdrant_cloud: boolean; }

export interface HorizonPrediction {
  horizon: '1d' | '5d';
  label: 'EOD' | '1 Week';
  price: number;
  return_pct: number;
  upper: number | null;
  lower: number | null;
  signal: string;
  uncertainty_pct: number | null;
}

export interface Stock {
  id: number; ticker: string; qty: number; buyPrice: number; buyDate: string | null;
  currentPrice: number; prevClose: number | null; forecastPrice: number; isProfit: boolean;
  newsReason: string; newsHeadlines: Headline[]; aiReasonLog: string; sentimentScore: number;
  reviewDate: string; history: HistoryPoint[]; comparisonData: ComparisonPoint[];
  canAnalyze: boolean; secondsRemaining: number; lastAnalyzedAt: string | null;
  beta: number | null; rsi: number | null; sharpe_proxy: number | null;
  ai_confidence: number | null; volume_buy_pct: number | null;

  preferred_horizons:    ('1d' | '5d')[];
  horizon_predictions:   HorizonPrediction[];
  primary_horizon:       '1d' | '5d';
  primary_horizon_label: 'EOD' | '1 Week';

  preferred_horizon: '1d' | '5d';
  horizon_label:     'EOD' | '1 Week';
  lstm_prediction_level3: number | null;
  prediction_return_pct:  number | null;
  prediction_upper:       number | null;
  prediction_lower:       number | null;
  prediction_signal:      string | null;
  uncertainty_pct:        number | null;
}

export interface ConditionalOrder {
  id: number; ticker: string; order_type: string;
  trigger_price: number; qty: number; status: string;
  paired_id: number | null; notes: string | null; created_via: string;
  created_at: string | null; triggered_at: string | null;
  trigger_price_actual: number | null; pnl: number | null;
}

export interface TradingConfigState {
  is_configured: boolean;
  virtual_cash: number;
  initial_cash: number;
  authorized_tickers: string[];
  max_concurrent_trades: number;
  terms_accepted_at: string | null;
  last_review_at: string | null;
}

export interface TickerFactorsState {
  rsi_buy_below: number | null;
  rsi_sell_above: number | null;
  limit_buy_price: number | null;
  limit_sell_price: number | null;
  min_sentiment_score: number | null;
  min_ai_confidence: number | null;
  take_profit_pct: number | null;
  stop_loss_pct: number | null;
  trailing_stop_pct: number | null;
  capital_mode: string | null;
  capital_pct: number | null;
  capital_fixed: number | null;
  fixed_qty: number | null;
}

export interface InsiderResult {
  ticker: string;
  current_price: number;
  news_text: string;
  sentiment_score: number;
  sentiment_label: string;
  finbert_confidence: number;
  scored_by: string;
  user_weight: number;
  predictions: Record<string, {
    label: string; price: number; return_pct: number;
    upper: number; lower: number; signal: string;
    decay_factor: number; weight_applied: number;
  }>;
}


/* ═══════════════════════════════════════════════════════════════════════════
   12f. WATCHLIST CARD
   ═══════════════════════════════════════════════════════════════════════════ */

export interface WatchlistAnalysis {
  sentiment_score?: number;
  news_summary?: string;
  prediction_signal?: string;
  ai_confidence?: number;
  target_price?: number;
  return_pct?: number;
  pred_price_5d?: number;
  pred_return_5d?: number;
  pred_signal_5d?: string;
}
