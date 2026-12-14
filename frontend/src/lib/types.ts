export type RiskProfile = "safe" | "balanced" | "risky" | "custom";

export type PortfolioSummary = {
  id: number;
  name: string;
  initial_investment: number;
  cash_balance: number;
  current_value: number;
  risk_profile: RiskProfile;
  is_active: boolean;
  benchmark_symbol: string;
  daily_gain_loss: number | null;
  total_return_pct: number;
};

export type PortfolioRule = {
  portfolio_id: number;
  max_position_size_pct: number;
  max_daily_trades: number;
  max_weekly_trades: number;
  etf_allowed: boolean;
  rebalance_threshold: number;
  sector_concentration_limit: number;
  cash_reserve_pct: number;
  minimum_liquidity_volume: number;
  allow_queued_after_hours: boolean;
  cooldown_minutes_per_ticker: number;
  allowed_tickers: string[];
  blocked_tickers: string[];
  aggressiveness: number;
  after_hours_news_scanning: boolean;
};

export type Position = {
  id: number;
  ticker: string;
  asset_name: string | null;
  asset_type: string;
  quantity: number;
  average_cost: number;
  market_price: number;
  market_value: number;
  unrealized_pnl: number;
  sector: string | null;
};

export type PortfolioDetail = PortfolioSummary & {
  rules: PortfolioRule | null;
  positions: Position[];
  queued_trades: QueuedTrade[];
  trades: Trade[];
  ai_decisions: AIDecision[];
  daily_reports: DailyReport[];
  benchmark_snapshots: BenchmarkSnapshot[];
};

export type BenchmarkSnapshot = {
  id: number;
  portfolio_id: number;
  benchmark_symbol: string;
  snapshot_date: string;
  provenance: { start_at: string; end_at: string; source: string; portfolio_return_pct: number; daily_return_available: boolean } | null;
  initial_value: number;
  current_value: number;
  daily_return_pct: number;
  total_return_pct: number;
};

export type QueuedTrade = {
  id: number;
  portfolio_id: number;
  ticker: string;
  side: string;
  quantity: number;
  reason: string;
  execute_on_market_open: boolean;
};

export type Order = {
  id: number;
  portfolio_id: number;
  ticker: string;
  side: string;
  quantity: number;
  order_type: string;
  status: string;
  requested_price: number | null;
  broker_order_id: string | null;
  rejection_reason: string | null;
  ai_decision_id: number | null;
  submitted_at: string | null;
  filled_at: string | null;
  accounted_quantity: number;
  accounted_notional: number;
};

export type Trade = {
  id: number;
  portfolio_id: number;
  ticker: string;
  side: string;
  quantity: number;
  fill_price: number;
  realized_pnl: number | null;
  notes: string | null;
};

export type NewsArticle = {
  id: number;
  source: string;
  headline: string;
  url: string;
  published_at: string;
  summary: string | null;
  inferred_tickers: string[] | null;
};

export type AIDecision = {
  id: number;
  portfolio_id: number;
  ticker: string;
  action_suggestion: string;
  confidence_score: number;
  explanation: string;
  provider: "ollama" | "deterministic_fallback" | "legacy";
  model_name: string | null;
  analysis_status: "completed" | "fallback" | "failed";
  failure_category: string | null;
  analysis_run_id: string | null;
  input_snapshot: Record<string, unknown> | null;
  rules_result: Record<string, unknown> | null;
  created_at: string;
};

export type DailyReport = {
  id: number;
  portfolio_id: number;
  report_date: string;
  csv_path: string | null;
  summary: Record<string, unknown>;
  narrative: string | null;
  rows: Array<{
    id: number;
    section: string;
    label: string;
    value: string;
    numeric_value: number | null;
  }>;
};

export type DashboardData = {
  portfolios: PortfolioSummary[];
  queued_trades: QueuedTrade[];
  recent_orders: Order[];
  recent_news: NewsArticle[];
  recent_ai_decisions: AIDecision[];
  latest_reports: DailyReport[];
  benchmarks: BenchmarkSnapshot[];
};

export type UserSession = {
  id: number;
  email: string;
  full_name: string | null;
  broker_mode: "demo-simulation" | "alpaca-paper";
};

export type SystemStatus = {
  ai: { status: "online" | "offline" | "error"; provider: string; model_name: string | null; failure_category?: string | null };
  broker: { status: "connected" | "disconnected" | "demo"; connected: boolean; mode: string; buying_power?: number | null; cash?: number | null; portfolio_value?: number | null; failure_category?: string | null };
  market: { status: "open" | "closed"; timezone: string; checked_at: string };
};
