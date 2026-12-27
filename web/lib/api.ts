// Every call the interface makes. Typed here so a change to the Python API
// surfaces as a compile error rather than as `undefined` in the UI.

import type { DraftState, Form } from './content';
import type { Direction, Reel, Style } from './film';
import type { Signal, StrategyChoice, StrategyTrades } from './marks';
import type { Money, PaperBook, Review, Terms } from './paper';
import type { AskedLeg, Board, BookMoney, Look, NoBoard, StructureBook, StructureReview } from './structures';
import { isShares } from './whose.ts';
import type { ClosedTrade } from './trades';

export type Feature = { name: string; description: string };

export type Library = {
  features: Feature[];
  example_code: string;
  sandbox_rules: string[];
};

export type Provider = {
  name: string;
  model: string;
  free: boolean;
  needs_key: boolean;
  ready: boolean;
  reason: string;
  note: string;
  is_default: boolean;
};

/** A strategy run once on the parameters it actually uses, on the market its
 *  paper tested. For a swept strategy this is the result the library shows —
 *  `FleetStrategy.result` is the daily engine's, which for an intraday signal
 *  is a stale run on a different market with the published parameters. */
export type AdoptedResult = {
  strategy_id: string;
  symbol: string;
  market: string;
  start: string;
  end: string;
  params: Record<string, number>;
  adopted: boolean;
  net_pnl: number;
  gross_pnl: number;
  costs: number;
  fills: number;
  wins: number;
  sessions: number;
  sharpe: number | null;
  /** Cumulative P&L by session, starting at zero. Includes flat days, so the
   *  line does not compress time for a signal that rarely fires. */
  curve: number[];
  max_drawdown: number;
  best_session: number;
  worst_session: number;
  exits: Record<string, number>;
  rejections: Record<string, number>;
  at: string;
};

/** Walk-forward evidence: does the setting chosen in sample survive on days it
 *  was not chosen on? The only out-of-sample number this platform produces. */
export type WalkResult = {
  strategy_id: string;
  symbol: string;
  splits: number;
  pbo: number;
  pbo_verdict: string;
  verdict: string;
  modal_winner: Record<string, number>;
  winner_oos_sharpe: number | null;
  winner_oos_pnl: number;
  median_oos_pnl: number;
  oos_positive_splits: number;
  settings_profitable_oos: number;
  settings_total: number;
  /** True when most of the grid works, which makes a high PBO benign — the
   *  parameter does not matter rather than the search picking noise. */
  most_settings_work: boolean;
};

export type OptimizeSetting = {
  params: Record<string, number>;
  net_pnl: number;
  fills: number;
  wins: number;
  sessions: number;
};

export type OptimizeRow = {
  strategy_id: string;
  title: string;
  source: string;
  tested_on: string;
  paper_url?: string;
  paper_pdf?: string;
  market: string;
  symbol: string;
  candidates: number;
  best_pnl: number;
  median_pnl: number;
  fills: number;
  win_rate: number;
  sessions: number;
  best_params: Record<string, number>;
  // Every setting tried, not just the winner — the grid is what shows whether
  // the best was a peak or a plateau.
  settings: OptimizeSetting[];
  error: string;
  profitable: boolean;
  beats_its_median_by: number;
  // Null whenever the median is not positive. A ratio against a losing median
  // is arithmetic without meaning, and the API sends null rather than a number
  // the UI would have to know not to trust.
  spread_ratio: number | null;
};

export type Optimize = {
  ran: boolean;
  note?: string;
  at?: string;
  start?: string;
  end?: string;
  // A dry run produces identical numbers and spends no trials, so the flag has
  // to reach the screen: a figure from a dry run is not in the ledger.
  dry_run?: boolean;
  // False while a sweep is still running. Partial results are shown, labelled.
  complete?: boolean;
  trials_before?: number;
  trials_after?: number;
  required_t?: number;
  skipped?: string[];
  rows: OptimizeRow[];
};

export type TuningStats = {
  sharpe: number;
  cagr: number;
  total_return: number;
  max_drawdown: number;
  days: number;
};

export type TuningSide = {
  setting: string;
  /** [window, names held, rebalance], in sessions and names. */
  params: number[];
  in_sample: TuningStats;
  holdout: TuningStats;
  whole: TuningStats;
  fills: number;
  costs: number;
  plateau_sharpe: number;
  holdout_rank: number;
  at_2x_costs?: { in_sample: TuningStats; holdout: TuningStats };
};

/** A recorded parameter sweep, chosen on in-sample years and tested once on a
 *  holdout (research 067). */
export type Tuning = {
  ran: true;
  strategy: string;
  grid: { window: number[]; top: number[]; rebalance: number[] };
  settings_run: number;
  in_sample: [string, string];
  holdout_from: string;
  chosen: TuningSide;
  paper: TuningSide | null;
  best_single_point: TuningSide;
  walk_forward: {
    folds: { year: number; chosen: string; next_year: number }[];
    stitched: TuningStats;
    paper_same_years: TuningStats | null;
  };
  pbo: { value: number; splits: number; verdict: string };
  deflated_sharpe: { probability: number; trials: number; noise_bar_sharpe: number };
  rank_correlation_in_sample_vs_holdout: number;
  table: {
    setting: string;
    params: number[];
    in_sample_sharpe: number;
    plateau_sharpe: number;
    holdout_sharpe: number;
    fills: number;
  }[];
  curves: Partial<Record<'chosen' | 'paper' | 'nifty', [string, number][]>>;
};

export type Health = {
  ok: boolean;
  panel_loaded: boolean;
  trials_logged: number;
  noise_bar: number;
  // The bar is scaled by a dispersion of Sharpes that has never been measured
  // (A-021). Carried in the payload so the caveat travels with the number.
  noise_bar_sigma_measured: boolean;
  noise_bar_sigma: number | null;
  noise_bar_note: string;
};

export type Result = {
  label: string;
  mode: string;
  tier: string;
  strategy: string;
  days: string[];
  equity: number[];
  starting_cash: number;
  final_equity: number;
  total_return: number;
  annualised: number;
  sharpe: number;
  max_drawdown: number;
  fills: number;
  rejections: number;
  costs: number;
  period: [string, string];
  warmup: number;
  noise_bar: number;
  resampled: Resampled | null;
  caveats: string[];
};

// Monte Carlo resampling of the realised returns (ADR-034). Shuffling measures
// path risk only — it cannot move the Sharpe — so the drawdown and the Sharpe
// interval come from two different operations and are labelled separately.
export type Resampled = {
  drawdown_p05: number;
  drawdown_p50: number;
  sharpe_p05: number;
  sharpe_p95: number;
  drawdown_is_understated: boolean;
  sharpe_could_be_zero: boolean;
};

export type Job = {
  ok: boolean;
  id: string;
  status: 'queued' | 'running' | 'done' | 'failed';
  message: string;
  elapsed: number;
  result: Result;
  error: string;
  /** Stop was pressed and the run has not ended yet. */
  stopping?: boolean;
};

export type Draft = {
  ok: boolean;
  mode?: 'composed' | 'code';
  spec?: Record<string, unknown>;
  source?: string;
  explanation?: string;
  warnings?: string[];
  provider?: string;
  model?: string;
  error?: string;
};

export type StrategyInput = {
  mode: 'composed' | 'code';
  source: string;
  feature: string;
  top_n: number;
  rebalance: number;
  min_turnover: number;
};

// --- the fleet ------------------------------------------------------------

export type Stage =
  | 'registered'
  | 'backtested'
  | 'promoted'
  | 'paper_candidate'
  | 'paper_evaluation'
  | 'forward_testing'
  | 'live'
  | 'retired';

export type StrategyResult = {
  sharpe: number | null;
  total_return?: number;
  max_drawdown?: number;
  fills?: number;
  tier?: string;
  window_days?: number;
  // How many distinct configurations have been tried. The headline is the most
  // recent of them, not the best — a maximum over N is a biased estimate of any
  // one of them, and the latest run is simply a measurement.
  runs: number;
  // The best across configurations, carried beside the latest so a better run
  // does not silently disappear now that the headline is not a maximum.
  best_sharpe?: number | null;
  configuration?: string;
  // Which instruments the run could choose from, and how many actually traded.
  // A result without its universe is ambiguous: the same strategy over nifty50
  // and over four thousand names are different answers.
  universe?: string;
  symbols?: number;
  // Which panel the run was pointed at. The declaration says what a strategy is
  // designed for; this says what it was actually run on, and they can differ.
  asset_class?: string;
  // "replication" means no cost model covered that class, so the figure is
  // gross of costs and not comparable to a net one.
  cost_mode?: string;
  // The real equity curve of the best run, downsampled by the server. Empty
  // when nothing has been run — the sparkline renders nothing rather than a
  // flat line, because a flat line is a claim about a run that did not happen.
  curve?: number[];
  unrecorded?: number;
  is_a_maximum?: boolean;
  at?: string;
  caveat: string;
};

/** `/api/risk/book`: the deployed book's risk (ADR-071). Money in rupees, shares as fractions. */
export type RiskVarMethod = { method: string; label: string; var95: number; var99: number; es95: number; es99: number };
export type RiskDrawdown = { now: number; deepest: number; deepest_day: string | null; peak_day: string | null; path: [string, number][] };
export type RiskAgainstBacktest = {
  live: { day: number; value: number }[];
  band: { day: number; low: number; mid: number; high: number }[];
  verdict: 'inside' | 'below' | 'above' | 'too_early' | 'no_backtest' | 'not_started';
  expected: number | null;
};
/** A position held only from a close to the next open (ADR-072). */
export type RiskGap = {
  contract: string;
  lots: number;
  lot_size: number;
  notional: number;
  nights: number;
  nights_held: number;
  held_share: number;
  enough: boolean;
  var95_when_held: number;
  es95_when_held: number;
  worst_night: { day: string; pnl: number } | null;
  holds_tonight: boolean;
  held_now: number;
  worst_ever: { day: string; gap: number; pnl: number } | null;
};
export type RiskWhatIf =
  | {
      ok: true;
      deployments: number;
      enough_history: boolean;
      history_days: number;
      var_before?: number;
      var_after?: number;
      var_added?: number;
      var_own?: number;
      var_before_pct?: number;
      var_after_pct?: number;
      correlation_with_book?: number | null;
      most_alike?: { title: string; correlation: number } | null;
      coverage?: number;
      names?: number;
      gap?: RiskGap | null;
    }
  | { ok: false; error: string };
export type RiskDeployment = {
  id: string;
  strategy_id: string;
  title: string;
  status: string;
  /** Its place in the order deployments were created; its colour follows this. */
  slot: number;
  /** The book's VaR if this deployment were stopped. */
  var_without: number | null;
  gap: RiskGap | null;
  /** Starting capital plus deposits, less withdrawals. */
  capital: number;
  starting_capital: number;
  /** Net deposits (+) or withdrawals (−) so far. */
  moved: number;
  equity: number;
  cash: number;
  invested: number;
  positions: number;
  /** Rupees: equity less the money put in. */
  made: number;
  /** Time-weighted: deposits and withdrawals are not returns. */
  since_start: number;
  /** `made` over the money put in, the % shown beside the rupees. */
  made_pct: number;
  today: number;
  volatility: number | null;
  var95: number | null;
  var_share: number;
  var_component: number;
  capital_share: number;
  beta: number | null;
  drawdown_now: number;
  drawdown_deepest: number;
  backtest_worst_drawdown: number | null;
  days_live: number;
  coverage: number;
  flat: boolean;
  against_backtest: RiskAgainstBacktest;
};
export type RiskLimit = {
  name: string;
  now: number;
  limit: number;
  unit: string;
  used: number;
  state: 'ok' | 'near' | 'over';
  kind: 'enforced' | 'watch';
  when: string;
};
export type RiskBook = {
  as_of: string | null;
  history_days: number;
  enough_history: boolean;
  window: [string, string] | null;
  book: {
    deployments: number;
    capital: number;
    equity: number;
    cash: number;
    invested: number;
    exposure: number;
    today: number;
    moved: number;
    today_pct: number;
    since_start: number;
    /** `since_start` over the money put in. */
    since_start_pct: number;
    /** Time-weighted growth since the start; deposits are not returns. */
    since_start_twr: number;
    var95: number;
    var95_pct: number;
    es95: number;
    var99: number;
    standalone_sum: number;
    diversification: number;
    beta: number | null;
    volatility: number | null;
    drawdown: RiskDrawdown;
    curve: [string, number][];
    names: number;
    shared_names: number;
    coverage: number;
  };
  var: {
    methods: RiskVarMethod[];
    histogram: { from: number; to: number; days: number }[];
    worst_day: { day: string; pnl: number; pct: number } | null;
  };
  deployments: RiskDeployment[];
  names: { symbol: string; value: number; share: number; held_by: number; sector: string }[];
  sectors: { sector: string; value: number; share: number }[];
  correlation: { ids: string[]; titles: string[]; matrix: (number | null)[][] };
  alike: { a: string; b: string; correlation: number }[];
  stress: { key: string; label: string; note: string; loss: number; share: number }[];
  stopped: { id: string; title: string; slot: number; capital: number; equity: number; made: number; made_pct: number; days_live: number; last_day: string | null }[];
  limits: RiskLimit[];
  watch_note: string;
};
export type RiskBookResponse =
  | ({ ok: true; empty: false } & RiskBook)
  | { ok: true; empty: true; reason: string }
  | { ok: false; error: string };

export type Recommended = {
  start: string;
  end: string;
  window_days: number;
  universe: string;
  tier: 'A' | 'B';
  asset_class: string;
  timeframe: string;
  capital: number;
};

export type FleetStrategy = {
  /** The run on the parameters this strategy actually uses, on the market its
   *  paper tested. Null when no recorded sweep has covered it. */
  adopted?: AdoptedResult | null;
  /** The same strategy on QQQ, whatever market its paper used. For the ten
   *  crypto signals this is the only US evidence there is. */
  on_us?: AdoptedResult | null;
  /** Walk-forward and PBO for this strategy, when one has been run. */
  walk?: WalkResult | null;
  /** The market this signal does best on, of those it has been run on.
   *  Derived server-side from the stored runs, never a stored verdict. */
  best_asset?: {
    market: string;
    symbol: string;
    sharpe: number;
    net_pnl: number;
    /** True when the best market is not the one its paper tested — the case
     *  worth surfacing, and invisible from the row before this existed. */
    is_away: boolean;
    beats: number;
  } | null;
  id: string;
  title: string;
  summary: string;
  kind: string;
  shape: string;
  asset_class: string;
  timeframe: string;
  emits: string;
  lookback: number;
  risk_manager: string;
  trade_manager: string;
  is_strategy_subclass: boolean;
  // Whether the interface can run it. Distinct from is_strategy_subclass: an
  // intraday signal cannot be expressed as target weights (ADR-037) and still
  // runs fine through the minute-bar scanner.
  runnable: boolean;
  /** Why it cannot be backtested here; empty when it can. */
  run_blocker?: string;
  /** `overnight`: a close-to-next-open hold, run as a calculation (research 072). */
  engine: 'daily' | 'intraday' | 'overnight' | 'study';
  /** Why paper trading cannot run it; empty when it can (`deploy.runner.paper_blocker`). */
  deploy_blocker?: string;
  /** Put away by the operator: hidden from the default list, nothing else (ADR-069). */
  archived?: boolean;
  source: string;
  published: string;
  /** The latest gate verdict for a hypothesis (PROMOTE, PAPER or KILL); empty otherwise (ADR-141). */
  gate_verdict?: string;
  /** The backtest setting filled in when this strategy is opened (ADR-143). */
  recommended?: Recommended | null;
  stage: Stage;
  // null means never measured. It is NOT zero and must never render as zero.
  sharpe: number | null;
  /** The Sharpe at fills an order could get, the row's headline (ADR-205). */
  realistic?: RealisticSharpe | null;
  trials: number;
  clears_bar: boolean;
  result: StrategyResult;
  /** The rules, one sentence each. */
  logic?: string[];
  /** What one row of the Strategies table shows, in plain terms. */
  table?: StrategyTableFigures;
};

export type StrategyVerdict = 'beats_bar' | 'positive' | 'loses' | 'not_run';

export type StrategyTableFigures = {
  annual_return: number | null;
  trades: number | null;
  win_rate: number | null;
  period: [string | null, string | null];
  /** NIFTYBEES held over the same period, before costs. Equity strategies only. */
  nifty_return: number | null;
  verdict: StrategyVerdict;
};

/** `data/derived/realistic_sharpe.json`, one card's (ADR-205). For a daily intraday
 *  card it is the 09:25 -> 15:10 reprice with spread and impact; for the rest the
 *  gate's own Sharpe. `official_sharpe` is the official-fill figure on `official_window`. */
export type RealisticSharpe = {
  id: string;
  sharpe: number;
  basis: '0925_1510_spread_impact' | 'gated';
  label: string;
  window: string;
  coverage: number | null;
  official_sharpe: number | null;
  official_window: string;
  gate_sharpe: number | null;
  gate_window: string;
  verdict: string;
};

/** The Sharpe a row leads with: realistic fills where measured, else the stored one. */
export function headlineSharpe(s: { sharpe: number | null; realistic?: RealisticSharpe | null }): number | null {
  return s.realistic ? s.realistic.sharpe : s.sharpe;
}

export type StrategySources = {
  citation: string;
  links: { label: string; url: string }[];
  note: { number: string; title: string; text: string } | null;
  written_by: string;
  day: string;
};

export type Fleet = {
  market?: { symbol: string; since: string; total_return: number | null };
  bar: number;
  /** "luck bar (realistic fills)" when the bar counts realistic Sharpes (ADR-205). */
  bar_label?: string;
  /** The count the bar was actually computed from — both ledgers summed. Not
   *  the same as summing each strategy's own trial count, which is what the
   *  header used to show beside a bar derived from a much larger number. */
  bar_trials: number;
  /** The gate's basis since ADR-108: idea families among the stored
   *  strategies. Null when too few reports exist and the bar is the ledger's. */
  bar_families: number | null;
  bar_strategies: number | null;
  bar_sigma_measured: boolean;
  bar_note: string;
  strategies: FleetStrategy[];
};

export type PreflightCheck = {
  name: string;
  passed: boolean;
  detail: string;
  blocking: boolean;
};

export type Preflight = {
  ok: boolean;
  mode: 'paper' | 'live';
  strategy: string;
  checks: PreflightCheck[];
  blockers: number;
};

export type DeploymentPosition = {
  symbol: string;
  quantity: number;
  average_price: number | null;
  last_price: number;
  value: number;
  weight: number;
  last_traded: string | null;
};

export type DeploymentState = {
  status?: 'ok' | 'halted' | 'waiting' | 'error';
  reason?: string;
  ran_at?: string;
  traded_through?: string | null;
  as_of?: string;
  capital?: number;
  invested?: number;
  equity?: number;
  cash?: number;
  total_return?: number;
  flows?: { amount: number; last_decided: string; entered_at: string; decision_day?: string; applied_day?: string }[];
  pending?: { amount: number; last_decided: string; entered_at: string }[];
  costs?: number;
  curve?: [string, number][];
  book?: DeploymentPosition[];
  fills?: { day: string; symbol: string; side: string; quantity: number; price: number; cost: number }[];
  fills_total?: number;
  rejections?: { day: string; symbol: string; reason: string }[];
  sent_this_run?: number;
  rebalance_every?: number;
  next_rebalance?: string;
  intended?: { wanted?: number; affordable?: number; names?: string[]; cut?: string[]; error?: string };
  warnings?: string[];
  refused_reducing?: number;
  /** The loss limits as the last run saw them (ADR-092). Shares, not percent. */
  loss_limit?: {
    drawdown: number;
    worst: number;
    reduce_at: number | null;
    halt_at: number | null;
    reducing: boolean;
    action: '' | 'reducing' | 'halted';
  };
};

/** One strategy trading forward with its own money (paper only for now). */
export type Deployment = {
  id: string;
  /** The strategy's name, so a book is never shown by its code. */
  title?: string;
  strategy_id: string;
  mode: 'paper' | 'live';
  capital: number;
  start: string;
  created_at: string;
  status: 'active' | 'stopped' | 'halted';
  status_reason: string;
  slippage_bps: number;
  running: string;
  state: DeploymentState;
  reducing: { from: string; to: string | null; why: string; by: string }[];
  reducing_now: boolean;
  limits: { reduce_at: number | null; halt_at: number | null };
};

export type RealBot = {
  strategy: string;
  deploy: { status?: string; for_session?: string; settings?: { capital: number } };
  days: Record<string, { watch?: { net: number; at: string; rows: { closed: boolean }[] } }>;
};

export type DeployPreview = {
  ok: boolean;
  as_of?: string;
  wanted?: number;
  affordable?: number;
  names?: string[];
  cut?: string[];
  error?: string;
};

export type PanelStatus = {
  loaded: boolean;
  rows: number;
  symbols?: number;
  days?: number;
  first?: string | null;
  last?: string | null;
  thinnest?: number;
  fattest?: number;
  error?: string;
};

export type DataSource = {
  name: string;
  present: boolean;
  files: number;
  bytes?: number;
  newest: string | null;
};

export type DataStatus = {
  panel: PanelStatus;
  universes: { name: string; symbols: number; error?: string }[];
  universe_caveat: string;
  sources: DataSource[];
};

export type Universe = {
  name: string;
  symbols: number;
  recommended: boolean;
  note: string;
};

export type UniverseList = {
  universes: Universe[];
  default: string;
  caveat: string;
};

// --- the full report ------------------------------------------------------

export type Constituent = {
  symbol: string;
  fills: number;
  bought_qty: number;
  sold_qty: number;
  bought_value: number;
  sold_value: number;
  costs: number;
  open_qty: number;
  mark: number;
  open_value: number;
  contribution: number;
  traded_value: number;
  first_day: string;
  last_day: string;
};

export type OrderRow = {
  day: string;
  symbol: string;
  side: string;
  quantity: number;
  price: number;
  notional: number;
  cost: number;
  client_order_id: string;
};

export type Drawdown = {
  depth: number;
  peak_day: string | null;
  trough_day: string | null;
  recovered_day: string | null;
  still_underwater: boolean;
};

export type Metrics = {
  sharpe: number;
  sortino: number | null;
  total_return: number;
  annualised: number | null;
  volatility: number;
  trading_days: number;
  years: number;
  flat_days: number;
  // How much of the run was actually invested. A Sharpe over a mostly-flat
  // series is not comparable to one from a fully-invested run.
  invested_fraction: number;
  first_move_day: string | null;
  hit_rate: number | null;
  hit_rate_invested: number | null;
  best_day: number | null;
  worst_day: number | null;
  average_gain: number | null;
  average_loss: number | null;
  skew: number;
  kurtosis: number;
  costs: number;
  traded_value: number;
  cost_drag: number | null;
  turnover_x: number | null;
  drawdown: Drawdown;
};

export type Reconciliation = {
  equity_change: number;
  attributed: number;
  residual: number;
  // False means the per-instrument decomposition does not add up to the
  // headline result, and the reader must know before trusting either.
  exact: boolean;
  unmarked_symbols: string[];
};

export type FullReport = {
  strategy_id: string;
  configuration: string;
  universe: string;
  instruments: string[];
  tier: string;
  /** The market this run was on. Decides the currency the report is written
   *  in — a QQQ report labelled in rupees is off by the exchange rate. */
  asset_class?: string;
  window_days: number;
  /** The window the scan *saw*, which is not the window it traded. Two runs can
   *  trade the same days and fill identically while seeing different leading
   *  history — which changes indicator warmup and therefore the result. */
  /** Holding the instrument over the same sessions. Null where the run touched
   *  more than one name — a basket is a different claim than "holding this". */
  benchmark?: {
    symbol: string;
    net_pnl: number;
    total_return: number;
    sharpe: number | null;
    max_drawdown: number;
    costs: number;
  } | null;
  data_window?: string[];
  sessions_seen?: number;
  requested_days?: number;
  period: [string | null, string | null];
  starting_cash: number;
  final_equity: number;
  metrics: Metrics;
  warnings: string[];
  constituents: Constituent[];
  reconciliation: Reconciliation;
  orders: OrderRow[];
  rejections: { day: string; symbol: string; reason: string }[];
  equity: { days: string[]; values: number[] };
  /** Set on a paper or live deployment's report (`deploy/analysis.py`). Its
   *  `equity` is time-weighted; rupees made are here. */
  deployment?: {
    id: string;
    mode: 'paper' | 'live';
    status: string;
    status_reason: string;
    start: string;
    starting_capital: number;
    put_in: number;
    equity: number;
    made: number;
    time_weighted_return: number;
    flows: { day: string; amount: number }[];
    slippage_bps: number;
    actual_equity: number[];
  };
  /** The strategy's longest stored backtest, beside a deployment's figures. */
  backtest?: {
    period: [string, string] | null;
    metrics: Partial<Record<'total_return' | 'annualised' | 'sharpe' | 'sortino' | 'volatility' | 'hit_rate' | 'best_day' | 'worst_day' | 'cost_drag' | 'turnover_x', number | null>>;
    max_drawdown: number | null;
  } | null;
};

export type OptionHistoryPoint = {
  day: string;
  expiry: string;
  days_to_expiry: number;
  forward: number | null;
  atm_strike: number;
  call: number;
  put: number;
  straddle: number;
  atm_iv: number | null;
  pcr_oi: number | null;
  max_pain: number | null;
  traded: boolean;
};

export type OptionHistory = {
  ok: boolean;
  error?: string;
  underlying?: string;
  points?: OptionHistoryPoint[];
  skipped: string[];
};

/** One chain as the options endpoint returns it. */
export type OptionChain = Awaited<ReturnType<(typeof api)['optionChain']>>;

export type RunChoice = {
  configuration: string;
  sharpe: number;
  tier: string;
  window_days: number;
  universe: string;
  symbols: number;
  at: string;
};

export type ReportResponse = {
  ok: boolean;
  error?: string;
  report?: FullReport;
  runs?: RunChoice[];
  attribution?: Attribution;
  /** The strategy's Sharpe at realistic fills, beside this run's (ADR-205). */
  realistic?: RealisticSharpe | null;
};

type Num = number | null;

/** The detailed attribution (`attribution_detail.py`, research 115). */
export type AttributionDetail = {
  seconds: number;
  market_label: string;
  rebuild: { max_gap: Num; trusted: boolean; note: string };
  exposure: {
    invested_mean: Num;
    invested_max: Num;
    by_year: { year: number; invested: Num; holdings: Num; effective_holdings: Num }[];
    frozen: { symbol: string; last_price: string; held_until: string; value: number }[];
    note: string;
  } | null;
  brinson: {
    months: number;
    benchmark: string;
    portfolio_buy_hold: Num;
    benchmark_total: Num;
    benchmark_annual: Num;
    actual_total: Num;
    active: Num;
    allocation: Num;
    selection: Num;
    interaction: Num;
    trading: Num;
    sectors: { sector: string; allocation: Num; selection: Num; interaction: Num; total: Num; average_weight: Num; benchmark_weight: Num }[];
  } | null;
  factors: {
    months: number;
    period_from: string | null;
    period_through: string | null;
    market_label: string;
    model_name: string;
    source_url: string | null;
    r_squared: Num;
    adjusted_r_squared: Num;
    alpha_annual: Num;
    alpha_t: Num;
    strategy_annual: Num;
    risk_free_annual: Num;
    inference: string;
    yearly: { year: number; months: number; strategy_annual: Num; contributions: Record<string, Num> }[];
    exposures: Record<string, { beta: Num; t: Num; factor_annual: Num; contribution_annual: Num }>;
    factors: string;
  } | null;
  factor_note: string | null;
  brinson_note: string | null;
  rolling: { month: string; beta: Num; alpha_annual: Num }[];
  risk: {
    as_of: string;
    volatility_annual: Num;
    invested: Num;
    holdings: { symbol: string; weight: Num; share_of_risk: Num }[];
    sectors: { sector: string; share_of_risk: Num }[];
  } | null;
  drawdowns: { peak: string; trough: string; recovered: string | null; depth: Num; days_to_trough: number; worst: { symbol: string; loss: number; share: Num }[] }[];
  months: Record<'best' | 'worst', { month: string; return: Num; drivers: { symbol: string; profit: number }[] }[]>;
  trades: {
    closed: number;
    best_1pct_trades?: number;
    best_1pct_share_of_gross_profit?: Num;
    payoff_ratio?: Num;
    by_holding_period?: { holding: string; trades: number; net: number; win_rate: Num; average_return: Num }[];
    by_sector?: { sector: string; trades: number; net: number; win_rate: Num }[];
  };
  capacity: {
    entries: number;
    participation: number;
    note?: string;
    median_days_to_trade: Num;
    p90_days_to_trade: Num;
    capital_where_90pct_trade_in_a_day: number;
    capital_where_median_trades_in_a_day: number;
    tightest: { symbol: string; day: string; capital_for_one_day: number }[];
  } | null;
};

/** Where a report's return came from (`attribution.py`). */
export type Attribution = {
  holdings: {
    net_profit: number;
    names: number;
    winners: number;
    losers: number;
    share_of_profit: Record<'top_1' | 'top_5' | 'top_10', number | null>;
    share_of_gross_profit: Record<'top_1' | 'top_5' | 'top_10', number | null>;
    names_for_half: number | null;
    names_for_four_fifths: number | null;
    without_top_1: { total_return: number | null; annualised: number | null };
    without_top_5: { total_return: number | null; annualised: number | null };
    best: { symbol: string; contribution: number }[];
    worst: { symbol: string; contribution: number }[];
  };
  sectors: Record<'sector' | 'industry', { name: string; contribution: number; share: number | null; names: number; winners: number }[]> | null;
  years: { year: string; return: number | null; trading_profit: number; top_symbol: string | null; top_profit: number | null; top_share: number | null }[];
  market: {
    beta: number | null;
    alpha_annual: number | null;
    r_squared: number | null;
    correlation: number | null;
    strategy_total: number | null;
    market_total: number | null;
    from: string;
    through: string;
    strategy_mean_annual: number | null;
    market_mean_annual: number | null;
    from_market_annual: number | null;
    days: number;
    index: string;
  } | null;
  note: string;
};

export type WindowInfo = {
  ok: boolean;
  error?: string;
  requested_days: number;
  available_days: number;
  window_days: number;
  truncated: boolean;
  panel_first: string | null;
  panel_last: string | null;
  window_first: string | null;
  window_last: string | null;
  // The leading stretch is never traded. Showing "1200 days" while the
  // strategy trades 947 of them invites reading a result as covering a period
  // it does not.
  warmup_days: number;
  asset_class?: string;
  // "replication" means no cost model covers this class, so the run paid
  // nothing to trade and the result is an upper bound.
  cost_mode?: string;
  traded_first: string | null;
  traded_last: string | null;
  traded_days: number;
  universe: string;
};

export type ExplainSection = { title: string; body: string };

export type Explain = {
  procedure: ExplainSection[];
  asset_classes: Capability[];
  strategy: {
    id: string;
    title: string;
    summary: string;
    kind: string;
    shape: string;
    asset_class: string;
    timeframe: string;
    emits: string;
    lookback: number;
    is_strategy_subclass: boolean;
    risk_manager: string;
    trade_manager: string;
    how_it_decides: string;
    source: string;
    published: string;
    // What the PAPER tested, which is not what we run it on. Every intraday
    // signal here was published against MNQ futures or US equities and runs on
    // NSE minute bars.
    tested_on: string;
    /** Where the source can be read. A citation says what to look for; a link
     *  is what a reader actually follows. */
    paper_url?: string;
    /** API path serving the fetched PDF, empty when it is not downloaded. */
    paper_pdf?: string;
    /** What a recorded sweep changed, if anything. Null means no recorded sweep
     *  has covered this strategy — a different fact from a sweep that ran and
     *  found nothing worth adopting, which returns a record with adopted:false. */
    tuning?: {
      adopted: boolean;
      reason: string;
      symbol: string;
      market: string;
      swept_at: string;
      candidates: number;
      fills: number;
      sessions: number;
      best_pnl: number;
      median_pnl: number;
      tail_share: number;
      changed: { name: string; paper: number; adopted: number }[];
      params: Record<string, number>;
      paper_params: Record<string, number>;
      caveat: string;
    } | null;
    recommended_class: string;
    logic: string[];
    example: {
      headline: string;
      rows: { symbol: string; score: number; held: boolean }[];
      held_count: number;
      weight_pct: number;
      footer: string;
      real_note: string;
    } | null;
    runs_here: number;
    latest_sharpe: number | null;
    best_sharpe: number | null;
    best_window_days: number | null;
    best_universe: string;
    best_period_note: string;
    bar: number;
    clears_bar: boolean;
  } | null;
  starting_cash: number;
  rebalance_days: number;
};

// --- the trader snapshot --------------------------------------------------

export type Tile = {
  symbol: string;
  return: number;
  turnover: number;
  close: number;
  // Today's turnover against its own recent median. Null when there is too
  // little history to say — not zero, which would read as "no interest".
  relative_volume: number | null;
  sector: string;
  industry: string;
  market_cap: number | null;
  pe: number | null;
};

export type IndexLevel = {
  symbol: string;
  name: string;
  last: number;
  change_pct: number;
  region: string;
  source: string;
};

export type WorldMover = {
  symbol: string;
  name: string;
  price: number;
  change_pct: number;
  exchange: string;
  /** `gainer` | `loser` | `active` */
  kind: string;
};

export type Bar = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type History = {
  ok: boolean;
  error?: string;
  symbol?: string;
  asset_class?: string;
  bars: Bar[];
  /** Where the bars came from — "price panel", "crypto archive". */
  source?: string;
  first?: string;
  last?: string;
  /** Equity bars back-adjusted for splits and bonuses. */
  adjusted?: boolean;
};

export type MacroReading = {
  symbol: string;
  name: string;
  unit: string;
  last: number;
  change_pct: number;
  /** `energy` | `metals` | `risk` | `yields` */
  group: string;
};

export type Story = {
  title: string;
  publisher: string;
  link: string;
  symbols: string[];
  /** Every listed company the headline names, not just the one queried. A
   *  sector piece naming four lenders is one event with four exposures. */
  affects?: string[];
  /** Sectors those companies sit in. */
  sectors?: string[];
  /** Hours since publication. Shown on every headline, because a story with no
   *  visible age is indistinguishable from a stale one. */
  age_hours: number;
};

export type Snapshot = {
  ok: boolean;
  error?: string;
  as_of: string;
  previous: string;
  regime: {
    advancers: number;
    decliners: number;
    unchanged: number;
    breadth_ratio: number | null;
    proxy_return_20d: number;
    volatility: number;
    volatility_before: number | null;
    volatility_rising: boolean;
    proxy_note: string;
  };
  map: {
    tiles: Tile[];
    sized_by: string;
    note: string;
    grouped: boolean;
    covered?: number;
    missing: string;
  };
  movers: { gainers: Tile[]; losers: Tile[]; unusual_volume: Tile[] };
  freshness?: {
    live: boolean;
    quoted: number;
    of: number;
    taken_at: string;
    /** Which broker priced the live figures: `zerodha` or `angel`. */
    source?: string;
    /** Not live, but newer than the panel: the last prices this machine saw. */
    last_seen?: boolean;
    panel_date: string;
    reason?: string;
  };
  us?: {
    available: boolean;
    reason?: string;
    as_of?: string;
    previous?: string;
    advancers?: number;
    decliners?: number;
    unchanged?: number;
    proxy_return?: number;
    movers: { gainers: Tile[]; losers: Tile[] };
    tiles: Tile[];
    symbols?: number;
    sectors_known?: number;
    source?: string;
  };
  world: {
    available: boolean;
    india: IndexLevel[];
    world: IndexLevel[];
    crypto?: IndexLevel[];
    fx?: IndexLevel[];
    movers: WorldMover[];
    sectors?: { sector: string; change_pct: number; exchange: string }[];
    macro?: MacroReading[];
    macro_2s10s?: number | null;
    taken_at?: string;
    /** Groups carrying values older than `taken_at`, and how old. */
    stale_groups?: string[];
    stale_since?: string;
    errors?: Record<string, string>;
  };
  quotes: {
    available: boolean;
    reason?: string;
    /** Which source priced most of them — `zerodha`, `angel` or `yahoo`. */
    source?: string;
    sources?: Record<string, number>;
    errors?: Record<string, string>;
    asked?: number;
    quotes: Record<
      string,
      { last: number; previous_close: number; change_pct: number; source: string; at: string }
    >;
    note?: string;
  };
  news: {
    available: boolean;
    reason?: string;
    /** Freshest qualifying story per symbol. Absent means no story, not no check. */
    stories: Record<string, Story>;
    tape: Story[];
    covered?: number;
    asked?: number;
    window?: string;
    note?: string;
  };
  catalysts: {
    available: boolean;
    reason: string;
    events?: {
      title: string;
      country: string;
      at: string;
      impact: string;
      forecast: string;
      previous: string;
      past: boolean;
    }[];
    total?: number;
    high_impact?: number;
  };
  cross_asset: {
    asset_class: string;
    label: string;
    instruments: number;
    as_of: string;
    detail: string;
  }[];
  evidence: {
    bar: number;
    strategies: number;
    clearing: number;
    clearing_names: string[];
    trials: number;
    /** Idea families the bar is computed from; null when it is the ledger's. */
    families: number | null;
  };
  gaps: string[];
};

export type CloudStatus = {
  configured: boolean;
  reason: string;
  workspace: string;
  bucket: string;
  prefix: string;
  local_files: string[];
  remote_files: string[];
  reachable: boolean;
  listed_at?: string;
};

export type MirrorResult = {
  ok: boolean;
  pushed: number;
  pulled: number;
  merged_rows: number;
  failed: string[];
};

export type Capability = {
  asset_class: string;
  timeframe: string;
  supported: boolean;
  detail: string;
};

export type Instrument = {
  symbol: string;
  asset_class: string;
  has_daily: boolean;
  has_minute: boolean;
  rank: number;
  // A scheme code is not a name. Empty for equities and crypto, where the
  // ticker already is one.
  name?: string;
  detail?: string;
};

export type InstrumentList = {
  ok: boolean;
  error?: string;
  batches: string[];
  batch_caveat: string;
  // Classes with data on disk. Anything absent here has no instruments to show.
  asset_classes: string[];
  instruments: Instrument[];
};

export type BatchResult = {
  total: number;
  cached: number;
  computed: number;
  failed: number;
  // Configurations evaluated that the trial ledger will never know about.
  unrecorded: number;
  spent_trials: number;
  note: string;
  // Whether the results reached the bucket. Present because a run that
  // succeeded locally but did not mirror is a real state the UI must be able
  // to show, rather than one it silently reports as a clean success.
  cloud?: { ok: boolean; pushed: number; pulled: number; failed: string[] };
  results: {
    strategy: string;
    cached: boolean;
    error: string;
    result?: { sharpe: number; total_return: number; max_drawdown: number; fills: number };
  }[];
};

/** `/api/market-context` (research 120): context a trader reads before the
 *  open. Each section can be unavailable on its own, with a reason. */
export type Unavailable = { available: false; reason: string };
export type Horizon = '1d' | '1w' | '1m' | '3m' | '1y';
export type IndexTrend = {
  name: string;
  as_of: string;
  close: number;
  change: Record<Horizon, number | null>;
  spark: number[];
};
export type ValuationCell = {
  value: number;
  percentile: number | null;
  median: number | null;
  low: number | null;
  high: number | null;
  since: string;
} | null;
/** One verdict card. The gauge fields depend on `key`: Trend draws `spark`
 *  against `spark_average`; Participation and Fear draw `value` on a 0-100
 *  dial with `zones`; Big money draws `value` (0-1) with its `usual` tick. */
export type PulseCard = {
  key: 'trend' | 'participation' | 'fear' | 'money';
  title: string;
  word: string;
  direction: 'up' | 'down' | 'flat';
  tone: 'good' | 'bad' | 'neutral';
  info: string;
  value: number;
  zones?: [number, number];
  spark?: number[];
  spark_average?: number[];
  close?: number;
  average?: number;
  new_highs?: number;
  new_lows?: number;
  level?: number;
  median?: number;
  usual?: number | null;
  percentile?: number;
  /** Trend (Faber): the month-end the word was read on, today's fall from the
   *  52-week high, and its band ("Correction", "Bear market") if any. */
  month_end?: string;
  drawdown?: number;
  badge?: string | null;
  /** Participation: the High-Low Index that confirms it, the 50-day share
   *  and its extreme tag ("Washed out", "Stretched") if any. */
  high_low?: number;
  above_50?: number | null;
  tag?: string | null;
};
/** `/api/market-reports`: the Deals & filings tab (ADR-096). Each section
 *  either carries its data or says why it is missing. */
type Section<T> = ({ available: true } & T) | { available: false; reason: string };
export type Deal = {
  date: string;
  kind: 'bulk' | 'block';
  symbol: string;
  client: string;
  side: string;
  qty: number;
  price: number;
  value_cr: number;
};
export type DealClient = { client: string; buy_cr: number; sell_cr: number; net_cr: number };
export type MtfRow = { symbol: string; cr: number; change: number | null };
export type SastFiling = {
  time: string;
  symbol: string;
  company: string;
  who: string;
  promoter: boolean;
  side: string;
  shares: number;
  pct: number;
  after_pct: number;
  mode: string;
};
export type InsiderFiling = {
  time: string;
  symbol: string;
  company: string;
  regulation: string;
  type: string;
  link: string;
};
export type MarketReports = {
  ok: boolean;
  reason?: string;
  built_at?: string;
  deals?: Section<{
    as_of: string;
    since: string;
    today: Deal[];
    today_count: number;
    largest: Deal[];
    buyers: DealClient[];
    sellers: DealClient[];
    count: number;
  }>;
  ban?: Section<{ as_of: string; symbols: string[]; added: string[]; removed: string[] }>;
  mtf?: Section<{
    as_of: string;
    compared_with: string;
    totals_cr: Record<string, number>;
    largest: MtfRow[];
    rising: MtfRow[];
    falling: MtfRow[];
  }>;
  shorts?: Section<{
    as_of: string;
    short_sold: { symbol: string; qty: number }[];
    short_count: number;
    slbm_as_of: string | null;
    lent: { symbol: string; qty: number; fee: number }[];
  }>;
  filings?: Section<{ days: number; sast: SastFiling[]; insider: InsiderFiling[]; insider_count: number }>;
  pledges?: Section<{
    as_of: string;
    count: number;
    top: {
      company: string;
      of_promoter_pct: number;
      of_company_pct: number;
      promoter_pct: number;
      quarter: string;
    }[];
  }>;
  ipos?: Section<{
    as_of: string;
    open: {
      symbol: string;
      company: string;
      opens: string;
      closes: string;
      price: string;
      subscribed: number;
      series: string;
    }[];
    listed: { symbol: string; company: string; listed: string; price: string; series: string }[];
  }>;
};

export type MarketContext = {
  ok: boolean;
  pulse: { available: true; cards: PulseCard[]; note: string } | Unavailable;
  strip:
    | {
        available: true;
        indices: IndexTrend[];
        vix: { level: number; percentile_1y: number | null; median_1y: number; note: string } | null;
        gsec_note: string;
      }
    | Unavailable;
  valuation:
    | {
        available: true;
        indices: { name: string; as_of: string; since: string; pe: ValuationCell; pb: ValuationCell; dy: ValuationCell }[];
        note: string;
      }
    | Unavailable;
  sectors:
    | {
        available: true;
        benchmark: string;
        sectors: {
          name: string;
          change_1d: number | null;
          relative: { '1w': number | null; '1m': number | null; '3m': number | null };
          momentum: number | null;
          rising: boolean;
          phase: 'leading' | 'weakening' | 'lagging' | 'improving' | null;
          /** Weekly [3M vs Nifty, momentum] points, oldest first; the last is today. */
          trail?: [number | null, number | null][];
        }[];
        note: string;
      }
    | Unavailable;
  breadth:
    | {
        available: true;
        as_of: string;
        stocks: number;
        latest: {
          above_20: number | null;
          above_50: number | null;
          above_200: number | null;
          new_highs: number;
          new_lows: number;
          record_high_percent: number | null;
          high_low_index: number | null;
        };
        series: {
          days: string[];
          above_20: (number | null)[];
          above_50: (number | null)[];
          above_200: (number | null)[];
          new_highs: number[];
          new_lows: number[];
          high_low_index: (number | null)[];
        };
        new_high_names: BreadthName[];
        new_low_names: BreadthName[];
        note: string;
      }
    | Unavailable;
  positioning:
    | {
        available: true;
        as_of: string;
        filling: boolean;
        participants: {
          participant: 'FII' | 'DII' | 'Pro' | 'Client';
          index_futures_long_share: number | null;
          change_1d: number | null;
          change_5d: number | null;
          percentile: number | null;
          usual: number | null;
          history_days: number;
          index_calls_net: number;
          index_puts_net: number;
        }[];
        series: { days: string[] } & Record<'FII' | 'DII' | 'Pro' | 'Client', (number | null)[]>;
        note: string;
      }
    | (Unavailable & { filling?: boolean });
  options:
    | {
        available: true;
        as_of: string;
        expiry: string;
        days_to_expiry: number | null;
        spot_forward: number | null;
        pcr_oi: number | null;
        pcr_oi_before: number | null;
        max_pain: number | null;
        atm_iv: number | null;
        atm_iv_before: number | null;
        straddle: number | null;
        since: string;
        note: string;
        expected_move?: { points: number; share: number; low: number; high: number };
      }
    | Unavailable;
  delivery:
    | {
        available: true;
        as_of: string;
        sessions: number;
        found: number;
        stocks: {
          symbol: string;
          delivery_pct: number;
          usual_pct: number;
          ratio: number;
          change_1d: number | null;
          turnover_cr: number;
        }[];
        note: string;
      }
    | Unavailable;
};
export type BreadthName = { symbol: string; close: number; change_1d: number | null; turnover_cr: number };

/** `/api/fii-dii` (ADR-098): NSE's provisional cash flows, ₹ crore. */
export type FiiDiiGroup = {
  buy: number;
  sell: number;
  net: number;
  net_5d: number;
  net_month: number;
  /** Sessions in a row on the latest side: +3 buying, −2 selling. */
  streak: number;
};
export type FiiDiiMonth = { month: string; fii: number; dii: number; days: number };
export type FiiDiiFlows =
  | {
      available: true;
      as_of: string;
      known_at: string;
      days_held: number;
      first_day: string;
      fii: FiiDiiGroup;
      dii: FiiDiiGroup;
      series: { days: string[]; fii: number[]; dii: number[] };
      months: FiiDiiMonth[];
      note: string;
    }
  | { available: false; reason: string };

/** India → Economy (ADR-225): macro signals as of the request, from `/api/india-macro`. */
export type MacroCard = {
  name: string;
  /** The name a person reads; comes with the signal, so a new one needs no page change. */
  label: string;
  /** Which way is broadly good for Indian equities, or '' when it depends. */
  good: '' | 'up' | 'down';
  available: boolean;
  about: string;
  sectors: string;
  period?: string;
  value?: number;
  unit?: string;
  change_1m?: number | null;
  change_3m?: number | null;
  known_at?: string;
  history: { periods: string[]; values: number[] };
};
export type MacroGroup = { key: string; label: string; cards: MacroCard[] };
export type ReleaseMoveIndex = {
  mean_abs_pct: number;
  normal_abs_pct: number;
  ratio: number;
  ratio_same_weekdays: number | null;
  share_over_1pct: number;
};
export type ReleaseMove = {
  events: number;
  'Nifty 50'?: ReleaseMoveIndex;
  'Nifty Bank'?: ReleaseMoveIndex;
  nifty_by_direction: Record<string, { n: number; mean_pct: number | null; t: number | null }>;
  vix_change_pts: number | null;
  /** The same move ratio for each NSE sector index, when the study had its closes. */
  sectors?: Record<string, ReleaseMoveIndex>;
};
export type IndiaMacro =
  | {
      available: true;
      as_of: string;
      regime: {
        inflation: {
          cpi: number | null;
          band: 'above' | 'inside' | 'below' | 'unknown';
          trend: string;
          target: number;
          band_low: number;
          band_high: number;
          wpi_minus_cpi: number | null;
        };
        growth: { gdp: number | null; iip: number | null; trend: string; capex: number | null };
        money: {
          repo: number | null;
          real_repo: number | null;
          credit: number | null;
          deposits: number | null;
          credit_minus_deposits: number | null;
        };
        external: { reserves_usd_bn: number | null; reserves_3m_usd_bn: number | null; trend: string };
      };
      groups: MacroGroup[];
      /** Past their due time and not held: `late` from 09:00 the next day. */
      overdue: { release: string; period: string; due: string; signal: string; status: 'late' | 'waiting' }[];
      upcoming: { release: string; period: string; due: string; signal: string }[];
      /** The half-hourly release job (ADR-259): its last look, and the sources that did not answer. */
      checks: { at: string | null; problems: string[] };
      release_moves: {
        generated_at: string;
        window: [string, string];
        sessions: number;
        releases: Record<string, ReleaseMove>;
      } | null;
    }
  | { available: false; reason: string };

// GETs for the same path already on the wire are shared. The shell and the
// page asked for `/api/agents/activity?steps=1` together on every page, and
// the chart page sent two identical snapshot requests (2026-11-08). Only the
// request is shared: each caller parses its own copy of the body, so no two
// components hold the same object. Nothing is cached once the request ends.
const inFlight = new Map<string, Promise<string>>();

// With accounts on (ADR-168) the API answers 401 until someone logs in. Every
// helper below sends that to the login page, once, rather than leaving each
// screen to show its own error.
function toLogin(response: Response): void {
  if (response.status !== 401 || typeof window === 'undefined') return;
  if (window.location.pathname.startsWith('/login')) return;
  const next = encodeURIComponent(window.location.pathname + window.location.hash);
  window.location.assign(`/login?next=${next}`);
}

async function get<T>(path: string): Promise<T> {
  let body = inFlight.get(path);
  if (!body) {
    body = fetch(path, { cache: 'no-store' })
      .then((response) => {
        toLogin(response);
        if (!response.ok) throw new Error(`${path} returned ${response.status}`);
        return response.text();
      })
      .finally(() => inFlight.delete(path));
    inFlight.set(path, body);
  }
  return JSON.parse(await body) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  toLogin(response);
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return (await response.json()) as T;
}

/** Like `get` and `post`, but a refusal throws the server's own words. */
async function ask<T>(path: string, init: RequestInit = { cache: 'no-store' }): Promise<T> {
  const response = await fetch(path, init);
  toLogin(response);
  if (response.ok) return (await response.json()) as T;
  const reply = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  throw new Error(typeof reply?.detail === 'string' ? reply.detail : `The workbench server answered ${response.status}`);
}
const tell = <T,>(path: string, body: unknown) =>
  ask<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

/* ---------------- strategy builder ---------------- */

export type BuilderParam = {
  name: string;
  label: string;
  default: number;
  min: number;
  max: number;
  integer: boolean;
};

export type BuilderIndicator = {
  name: string;
  label: string;
  group: string;
  description: string;
  unit: 'price' | 'percent' | 'ratio' | 'volume';
  params: BuilderParam[];
};

export type BuilderOperand = {
  kind: 'indicator' | 'value';
  name: string;
  params: Record<string, number>;
  multiplier: number;
  value: number;
};

export type BuilderComparator = 'above' | 'below' | 'crosses_above' | 'crosses_below';

export type BuilderRule = { left: BuilderOperand; op: BuilderComparator; right: BuilderOperand };

export type BuilderRuleGroup = { match: 'all' | 'any'; rules: BuilderRule[] };

export type BuilderSpec = {
  id: string;
  name: string;
  description: string;
  universe: {
    asset_class: string;
    universe: string;
    instruments: string[];
    min_price: number;
    max_price: number;
    min_turnover: number;
  };
  entry: BuilderRuleGroup;
  exit: BuilderRuleGroup;
  sizing: {
    method: 'equal' | 'volatility_scaled';
    max_positions: number;
    vol_target_pct: number;
    ranking: { by: BuilderOperand; order: 'highest' | 'lowest' } | null;
  };
  risk: {
    stop_loss_pct: number;
    take_profit_pct: number;
    trailing_stop_pct: number;
    max_hold_days: number;
  };
};

export type BuilderCatalog = {
  indicators: BuilderIndicator[];
  comparators: { name: BuilderComparator; label: string }[];
  templates: BuilderSpec[];
  limits: { max_rules: number; max_positions: number };
  caveats: string[];
};

export type BuilderCheck =
  | { ok: true; id: string; summary: string[]; warmup: number; digest: string }
  | { ok: false; errors: string[] };

export type SavedBuilderStrategy = {
  spec: BuilderSpec;
  summary: string[];
  result: { sharpe: number | null; runs: number; caveat: string; total_return?: number; max_drawdown?: number; fills?: number };
};

/* ---------------- research library ---------------- */

export type ResearchLinkKind = 'builder' | 'registered' | 'tweezer';

export type ResearchLink = { kind: ResearchLinkKind; id: string; note: string; timeframe: number };

export type ResearchStats = {
  trades: number;
  win_rate: number | null;
  profit_factor: number | null;
  avg_win_pct: number | null;
  avg_loss_pct: number | null;
  expectancy_pct: number | null;
  total_pct: number;
  max_drawdown_pct: number;
};

export type ResearchLinkView = ResearchLink & {
  title: string;
  exists: boolean;
  runnable: boolean;
  result: SavedBuilderStrategy['result'] | null;
  measured?: {
    window: [string, string];
    universe: string;
    hold_sessions: number;
    signals: number;
    triggered: number;
    gross: ResearchStats;
    net: ResearchStats;
  }[];
};

export type Paper = {
  id: string;
  title: string;
  authors: string;
  year: number | null;
  kind: 'paper' | 'report' | 'book' | 'note';
  source_url: string;
  pdf: string;
  added: string;
  status: 'idea' | 'specified' | 'backtested' | 'rejected' | 'adopted';
  markets: string[];
  summary: string;
  trade_idea: string;
  implementation: string;
  red_flags: string[];
  reported_results: string;
  hypothesis: string;
  strategies: ResearchLink[];
};

export type PaperView = { paper: Paper; links: ResearchLinkView[] };

export type PaperDraft = Pick<Paper, 'summary' | 'trade_idea' | 'implementation' | 'red_flags' | 'reported_results' | 'markets'>;

async function del<T>(path: string): Promise<T> {
  const response = await fetch(path, { method: 'DELETE' });
  toLogin(response);
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return (await response.json()) as T;
}

const STRUCTURES = '/api/manual/structures';
const manual = (money: Money) => (money === 'paper' ? '/api/manual' : `/api/manual/${isShares(money) ? 'shares' : 'delta'}/${money}`);

export const api = {
  builderCatalog: () => get<BuilderCatalog>('/api/builder/catalog'),
  papers: () => get<{ papers: PaperView[] }>('/api/research/papers'),
  draftPaper: (input: { title: string; authors: string; year: number | null; source_url: string; source_text: string; provider: string; model: string }) =>
    post<{ ok: true; draft: PaperDraft; provider: string; model: string } | { ok: false; error: string }>('/api/research/draft', input),
  paperStrategy: (paperId: string, provider: string, model: string) =>
    post<Draft>(`/api/research/papers/${encodeURIComponent(paperId)}/strategy`, { provider, model }),
  savePaper: (paper: Partial<Paper>) =>
    post<({ ok: true } & PaperView) | { ok: false; errors: string[] }>('/api/research/papers', { paper }),
  linkPaper: (paperId: string, link: Partial<ResearchLink>) =>
    post<{ ok: boolean; errors?: string[] }>(`/api/research/papers/${encodeURIComponent(paperId)}/links`, { link }),
  builderValidate: (spec: BuilderSpec) => post<BuilderCheck>('/api/builder/validate', { spec }),
  builderSave: (spec: BuilderSpec) =>
    post<
      | { ok: true; id: string; summary: string[]; spec: BuilderSpec }
      | { ok: false; errors: string[] }
    >('/api/builder/save', { spec }),
  builderStrategies: () => get<{ strategies: SavedBuilderStrategy[] }>('/api/builder/strategies'),
  builderDelete: (id: string) =>
    del<{ ok: boolean; error?: string }>(`/api/builder/strategies/${encodeURIComponent(id)}`),
  health: () => get<Health>('/api/health'),
  library: () => get<Library>('/api/library'),
  fleet: () => get<Fleet>('/api/fleet'),
  /** Where a strategy came from: links that open, and its research note. */
  strategySources: (id: string) =>
    get<({ ok: true } & StrategySources) | { ok: false; error: string }>(`/api/research/sources/${encodeURIComponent(id)}`),
  archiveStrategies: (ids: string[], archived: boolean) =>
    post<{ ok: true; archived: string[] } | { ok: false; error: string }>('/api/strategies/archive', { ids, archived }),
  /** Gone from every list for good, with their finished paper books. Trials stay counted. */
  deleteStrategies: (ids: string[]) =>
    post<{ ok: true; deleted: string[]; books: number } | { ok: false; error: string }>('/api/strategies/delete', { ids }),
  capabilities: () => get<{ matrix: Capability[] }>('/api/capabilities'),
  instruments: (q: string, batch: string, assetClass = '', limit = 60) =>
    get<InstrumentList>(
      `/api/instruments?q=${encodeURIComponent(q)}&batch=${encodeURIComponent(batch)}` +
        `&asset_class=${encodeURIComponent(assetClass)}&limit=${limit}`
    ),
  universes: () => get<UniverseList>('/api/universes'),
  runBatch: (
    strategies: string[],
    days: number,
    tier: 'A' | 'B',
    universe: string,
    instruments: string[] = [],
    assetClass = 'equity',
    // An options bag rather than a seventh and eighth positional argument.
    // `runBatch(ids, 800, 'B', 'all', [], 'us', '2022-01-01', '2022-12-31', 500000)`
    // is a line nobody can read, and a call that transposes two of them is a
    // different backtest that still runs.
    options: { start?: string; end?: string; startingCash?: number } = {}
  ) =>
    post<{ ok: boolean; job?: string; error?: string }>('/api/run/batch', {
      strategies,
      days,
      tier,
      universe,
      instruments,
      asset_class: assetClass,
      start: options.start ?? '',
      end: options.end ?? '',
      starting_cash: options.startingCash ?? 1_000_000,
    }),
  report: (strategy: string, workspace = '', configuration = '') =>
    get<ReportResponse>(
      `/api/report?strategy=${encodeURIComponent(strategy)}` +
        `&workspace=${encodeURIComponent(workspace)}` +
        `&configuration=${encodeURIComponent(configuration)}`
    ),
  window: (days: number, universe = 'all', assetClass = 'equity') =>
    get<WindowInfo>(
      `/api/window?days=${days}&universe=${encodeURIComponent(universe)}` +
        `&asset_class=${encodeURIComponent(assetClass)}`
    ),
  /** One point per landed day: the nearest-expiry ATM straddle, its IV and the forward. */
  optionHistory: (underlying: string, days = 30) =>
    get<OptionHistory>(
      `/api/options/history?underlying=${encodeURIComponent(underlying)}&days=${days}`
    ),
  optionDays: () => get<{ ok: boolean; days: string[]; total: number }>('/api/options/days'),
  optionChain: (underlying: string, expiry = '', day = '') =>
    get<{
      ok: boolean;
      underlying: string;
      day: string;
      expiry: string;
      expiries: string[];
      days_to_expiry: number;
      forward: number | null;
      forward_source: string;
      discount: number;
      strikes: {
        strike: number;
        call_price: number | null;
        call_oi: number | null;
        call_iv: number | null;
        call_traded: boolean;
        put_price: number | null;
        put_oi: number | null;
        put_iv: number | null;
        put_traded: boolean;
        call_delta: number | null;
        call_gamma: number | null;
        call_vega: number | null;
        call_theta: number | null;
        put_delta: number | null;
        put_gamma: number | null;
        put_vega: number | null;
        put_theta: number | null;
        lot_size: number | null;
      }[];
      atm_strike: number | null;
      max_pain: { strike: number; payout: number; curve: [number, number][] } | null;
      put_call_ratio: {
        by_open_interest: number | null;
        by_volume: number | null;
        call_open_interest: number;
        put_open_interest: number;
        call_volume: number;
        put_volume: number;
      };
      gamma: {
        total: number;
        flip: number | null;
        convention: string;
        points: { strike: number; exposure: number }[];
      };
      smile: {
        strike: number;
        moneyness: number;
        call_iv: number | null;
        put_iv: number | null;
      }[];
      findings: { check: string; severity: string; detail: string }[];
      findings_note: string;
      error?: string;
      available?: string[];
    }>(
      `/api/options/chain?underlying=${encodeURIComponent(underlying)}` +
        (expiry ? `&expiry=${encodeURIComponent(expiry)}` : '') +
        (day ? `&day=${encodeURIComponent(day)}` : '')
    ),
  mode: () =>
    get<{
      ok: boolean;
      mode: string;
      live_possible: boolean;
      why: string;
      kill_switch_tripped: boolean;
    }>('/api/mode'),
  riskBook: () => get<RiskBookResponse>('/api/risk/book'),
  riskWhatIf: (strategy: string, capital: number) => post<RiskWhatIf>('/api/risk/what-if', { strategy, capital }),
  explain: (strategy = '') => get<Explain>(`/api/explain?strategy=${encodeURIComponent(strategy)}`),
  optimize: () => get<Optimize>('/api/optimize'),
  tuning: (strategy: string) =>
    get<Tuning | { ran: false; strategy: string }>(`/api/tuning?strategy=${encodeURIComponent(strategy)}`),
  batchJob: (id: string) => get<Omit<Job, 'result'> & { result: BatchResult }>(`/api/jobs/${id}`),
  providers: () => get<{ ok: boolean; providers: Provider[]; error?: string }>('/api/providers'),
  validate: (input: StrategyInput) =>
    post<{ ok: boolean; label?: string; error?: string }>('/api/validate', input),
  draft: (description: string, mode: 'composed' | 'code', provider: string | null) =>
    post<Draft>('/api/draft', { description, mode, provider }),
  backtest: (input: StrategyInput & { days: number; tier: 'A' | 'B'; starting_cash: number }) =>
    post<{ ok: boolean; job?: string; error?: string }>('/api/backtest', input),
  job: (id: string) => get<Job>(`/api/jobs/${id}`),
  cloudStatus: (workspace = '', refresh = false) =>
    get<CloudStatus>(
      `/api/cloud/status?workspace=${encodeURIComponent(workspace)}${refresh ? '&refresh=true' : ''}`
    ),
  mirror: (workspace = '') => post<MirrorResult>('/api/cloud/mirror', { workspace }),
  preflight: (strategy: string, mode: 'paper' | 'live', workspace = '') =>
    post<Preflight>('/api/deploy/preflight', { strategy, mode, workspace }),
  deployments: () => get<{ deployments: Deployment[] }>('/api/deployments'),
  reportAttribution: (strategy: string, workspace = '', configuration = '') =>
    get<{ ok: boolean; detail?: AttributionDetail; error?: string }>(
      `/api/report/attribution?strategy=${encodeURIComponent(strategy)}&workspace=${encodeURIComponent(workspace)}&configuration=${encodeURIComponent(configuration)}`,
    ),
  deploymentAttribution: (id: string, workspace = '') =>
    get<{ ok: boolean; detail?: AttributionDetail; error?: string }>(
      `/api/deployments/${encodeURIComponent(id)}/attribution?workspace=${encodeURIComponent(workspace)}`,
    ),
  deploymentReport: (id: string, workspace = '') =>
    get<{ ok: boolean; report?: FullReport; error?: string; attribution?: Attribution }>(
      `/api/deployments/${encodeURIComponent(id)}/report?workspace=${encodeURIComponent(workspace)}`,
    ),
  deployPreview: (strategy: string, capital: number) =>
    post<DeployPreview>('/api/deployments/preview', { strategy, capital }),
  deploy: (strategy: string, mode: 'paper' | 'live', capital: number) =>
    post<{ ok: boolean; error?: string; deployment?: Deployment }>('/api/deployments', {
      strategy,
      mode,
      capital,
    }),
  runDeployment: (id: string) =>
    post<{ ok: boolean; error?: string }>(`/api/deployments/${encodeURIComponent(id)}/run`, {}),
  /** `archived`: its strategy went to the archive with it. */
  stopDeployment: (id: string) =>
    post<{ ok: boolean; archived?: boolean; error?: string }>(`/api/deployments/${encodeURIComponent(id)}/stop`, {}),
  /** Delete stopped or halted paper books for good. */
  deleteDeployments: (ids: string[]) =>
    post<{ ok: boolean; deleted: string[]; error?: string }>('/api/deployments/delete', { ids }),
  reduceOnly: (id: string, on: boolean) =>
    post<{ ok: boolean; error?: string }>(`/api/deployments/${encodeURIComponent(id)}/reduce`, { on }),
  deploymentLimits: (id: string, reduce_at: number | null, halt_at: number | null) =>
    post<{ ok: boolean; error?: string }>(`/api/deployments/${encodeURIComponent(id)}/limits`, {
      reduce_at,
      halt_at,
    }),
  deploymentFlow: (id: string, action: 'add' | 'withdraw', amount: number) =>
    post<{ ok: boolean; error?: string; flow?: { amount: number; last_decided: string; entered_at: string } }>(
      `/api/deployments/${encodeURIComponent(id)}/flow`,
      { action, amount },
    ),
  data: () => get<DataStatus>('/api/data'),
  /** Every macro series as this platform's sweeps recorded it (HISTORY #52). */
  macroHistory: (days = 180) =>
    get<{ ok: boolean; series: Record<string, { at: string; value: number }[]> }>(
      `/api/macro/history?days=${days}`,
    ),
  /** Intraday candles from the minute archive. `time` is IST wall-clock
   *  written as UTC epoch seconds, so the chart's axis reads in IST. */
  historyIntraday: (symbol: string, minutes = 5, days = 30) =>
    get<{
      ok: boolean;
      error?: string;
      bars: { time: number; open: number; high: number; low: number; close: number; volume: number }[];
      source?: string;
      last?: string;
    }>(`/api/history/intraday?symbol=${encodeURIComponent(symbol)}&minutes=${minutes}&days=${days}`),
  /** The venue's own candles up to now, for a live chart (ADR-241). `time` is
   *  a display key as in `historyIntraday`, or a date for daily candles. `held` answers
   *  at once with what the server kept from last time. */
  liveRecent: (key: string, minutes: number, since = 0, held = false) =>
    get<{
      ok: boolean;
      error?: string;
      bars: { time: number | string; open: number; high: number; low: number; close: number; volume: number }[];
    }>(`/api/live/recent?key=${encodeURIComponent(key)}&minutes=${minutes}&since=${since}${held ? '&held=true' : ''}`),
  /** Indian market news from Google News; `live` false means the stored stories (ADR-258). */
  indiaHeadlines: () => get<IndiaHeadlines>('/api/live/headlines'),
  /** Strategies with something to draw on a charted symbol (ADR-253). */
  chartStrategies: (key: string) => get<{ strategies: StrategyChoice[] }>(`/api/live/strategies?key=${encodeURIComponent(key)}`),
  chartTrades: (key: string, ids: string[]) =>
    get<{ strategies: StrategyTrades[] }>(`/api/live/trades?key=${encodeURIComponent(key)}&ids=${encodeURIComponent(ids.join(','))}`),
  chartSignals: (key: string, ids: string[]) =>
    get<{ signals: Record<string, Signal[]>; problem: string }>(
      `/api/live/signals?key=${encodeURIComponent(key)}&ids=${encodeURIComponent(ids.join(','))}`,
    ),
  /** The hand-traded books: paper (ADR-249), and a Delta account (ADR-265). */
  paperBook: (money: Money) => get<PaperBook>(`${manual(money)}/book`),
  closedTrades: (money: Money) => get<{ trades: ClosedTrade[] }>(`${manual(money)}/closed`),
  paperTerms: (money: Money, key: string) => get<Terms>(`${manual(money)}/instrument?key=${encodeURIComponent(key)}`),
  paperCost: (money: Money, query: { key: string; side: string; quantity: number; price: number; product: string }) =>
    get<{ cost: number; round_trip: number; value: number }>(
      `${isShares(money) ? manual(money) : '/api/manual'}/cost?${new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)]))}`,
    ),
  /** The one bot that trades real money, H-0194, as `LiveMoney` shows it in full. */
  realBot: () => get<RealBot>('/api/live-money'),
  /** Trips the machine's kill switch, and closes that bot's positions. */
  kill: (reason: string) => post<{ tripped: boolean; closing?: string }>('/api/live-money/kill', { reason }),
  paperAct: <T extends PaperBook | Review = PaperBook>(money: Money, what: string, body: unknown) => tell<T>(`${manual(money)}/${what}`, body),
  /** The live option chain, and structures traded from it (ADR-282). */
  optionBoard: (name: string, expiry: string, around: number) =>
    get<Board | NoBoard>(`${STRUCTURES}/board?name=${encodeURIComponent(name)}&expiry=${expiry}&around=${around}`),
  optionExpiries: (name: string) =>
    get<{ ok: boolean; error?: string; expiries: string[] }>(`${STRUCTURES}/expiries?name=${encodeURIComponent(name)}`),
  structureLook: (legs: AskedLeg[]) => tell<Look>(`${STRUCTURES}/look`, { legs }),
  structureMargin: (legs: AskedLeg[]) => tell<{ margin: number | null; why: string }>(`${STRUCTURES}/margin`, { legs }),
  structureBook: (money: BookMoney) => ask<StructureBook>(`${STRUCTURES}/${money}/book`),
  structureReview: (money: BookMoney, body: { name: string; legs: AskedLeg[]; keep: boolean; before_expiry: boolean }) =>
    tell<StructureReview>(`${STRUCTURES}/${money}/review`, body),
  structureAct: (money: BookMoney, what: string, body: unknown) => tell<StructureBook>(`${STRUCTURES}/${money}/${what}`, body),
  /** Expiry date to strikes, soonest first. */
  liveOptions: (underlying: string) =>
    get<{ ok: boolean; error?: string; expiries: Record<string, number[]> }>(
      `/api/live/options?underlying=${encodeURIComponent(underlying)}`,
    ),
  /** `adjusted` back-adjusts equity bars for splits and bonuses (the SIP needs it). */
  history: (symbol: string, assetClass = 'equity', days = 400, adjusted = false) =>
    get<History>(
      `/api/history?symbol=${encodeURIComponent(symbol)}&asset_class=${assetClass}&days=${days}${adjusted ? '&adjusted=true' : ''}`,
    ),
  syncData: () => post<{ ok: boolean; job?: string; error?: string }>('/api/data/sync', {}),
  /** Fetch today's data from every source, then mirror it. Different from
   *  `syncData`, which uploads whatever is already on disk — that can mirror a
   *  stale landing zone to the cloud and report success. */
  feedPlan: () =>
    get<{
      ok: boolean;
      sources: string[];
      excluded: string[];
      keeps_local: boolean;
      busy: { what?: string; since?: string } | null;
    }>('/api/data/feed/plan'),
  /** Every dataset: last day held, the day it should reach, and the fix. */
  coverage: () => get<DataCoverage>('/api/data/coverage'),
  /** Ask the running fetch to stop at its next safe point (ADR-258). */
  stopFeed: () => post<{ ok: boolean; job?: string; error?: string }>('/api/data/feed/stop', {}),
  /** Run feed steps: every step by default, or only `only` (one dataset's
   *  button), with or without the B2 mirror at the end. */
  refreshFeed: (only: string[] = [], mirror = true) =>
    post<{ ok: boolean; job?: string; error?: string }>('/api/data/feed', { only, mirror }),
  /** Count (dry run) or delete local landing files B2 holds at the same size. */
  pruneData: (dryRun: boolean) =>
    post<{ ok: boolean; job?: string; error?: string }>('/api/data/prune', { dry_run: dryRun }),
  /** `live` false answers from held data alone, without waiting on a broker. */
  marketContext: () => get<MarketContext>('/api/market-context'),
  fiiDii: () => get<FiiDiiFlows>('/api/fii-dii'),
  indiaMacro: (fresh = false) => get<IndiaMacro>(`/api/india-macro${fresh ? '?fresh=1' : ''}`),
  marketReports: () => get<MarketReports>('/api/market-reports'),
  snapshot: (workspace = '', live = true) =>
    get<Snapshot>(`/api/snapshot?workspace=${encodeURIComponent(workspace)}&live=${live}`),
  tweezer: (input: {
    symbols: string[];
    start: string;
    end: string;
    universe?: string;
    timeframe?: number;
  }) =>
    post<{ ok: boolean; job?: string; error?: string }>('/api/tweezer', input),
};

// A Tweezer job returns a different result shape from a backtest job, so it is
// read through its own accessor rather than widening `Job.result`.
export type TweezerJob = Omit<Job, 'result'> & { result: TweezerResult };

export const tweezerJob = (id: string) => get<TweezerJob>(`/api/jobs/${id}`);

export const pct = (value: number) =>
  `${value >= 0 ? '+' : ''}${(value * 100).toFixed(2)}%`;

export const rupees = (value: number) =>
  `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

// --- Tweezer Bottom -------------------------------------------------------
// A separate shape from BacktestResult on purpose. Tweezer is intraday with a
// conditional entry and a bracket exit; it has no equity curve of target
// weights and no Sharpe, and pretending otherwise would invite comparison
// between two things that are not comparable.

export type TweezerExit = { reason: string; price: number; shares: number };

export type TweezerTrade = {
  symbol: string;
  entry_ts: string | null;
  entry: number;
  stop: number;
  target_1: number;
  target_2: number;
  risk_pct: number;
  shares: number;
  net_pnl: number;
  r_multiple: number;
  exits: TweezerExit[];
};

export type TweezerSymbol = {
  symbol: string;
  sessions: number;
  candles: number;
  setups: number;
  filled: number;
  net_pnl: number;
  costs: number;
};

export type TweezerResult = {
  symbols: TweezerSymbol[];
  trades: TweezerTrade[];
  rejections: [string, number][];
  candles: number;
  sessions: number;
  setups: number;
  filled: number;
  wins: number;
  net_pnl: number;
  period: [string, string];
  caveats: string[];
};

export type CoverageRow = {
  group: string;
  name: string;
  last: string;
  expected: string;
  behind: number;
  status: 'ok' | 'behind' | 'stale' | 'missing' | 'info';
  detail: string;
  fix: string;
  /** The feed steps its own Update button runs; empty when no button can. */
  steps: string[];
};

export type DataCoverage = {
  ok: boolean;
  rows: CoverageRow[];
  summary: Record<string, number>;
  busy: { what?: string; since?: string } | null;
  /** The fetch this server is running, which its Stop button can end. */
  job?: string;
  checked_at: string;
};

/* ---------------- assistant ---------------- */

export type AssistantTool = { name: string; description: string };

/** Whether the assistant can answer, and which host a question would go to. */
export type AssistantStatus = {
  ready: boolean;
  reason: string;
  provider?: string;
  model?: string;
  host?: string;
  local?: boolean;
  /** How retention is handled on that host, in words. */
  policy?: string;
  tools: AssistantTool[];
  choices: AssistantChoice[];
};

/** One configured model. `ready` false means a lock refuses it; `reason` says why. */
export type AssistantChoice = {
  name: string;
  model: string;
  host: string;
  free: boolean;
  ready: boolean;
  reason: string;
  /** The reason in two or three words, for the list. Empty when ready. */
  blocked: string;
  policy: string;
  is_default: boolean;
};

export type AssistantLiveModel = { id: string; name: string };

export type AssistantTurn = { role: 'user' | 'assistant'; content: string };

/** One tool the model called: this, and the question, is all that was sent. */
export type AssistantUse = { tool: string; arguments: string; characters: number };

export type AssistantReply =
  | { ok: true; text: string; provider: string; model: string; host: string; used: AssistantUse[]; /** Our own data answered, not a model; `why` is what stopped the model. */ ours?: boolean; why?: string }
  | { ok: false; error: string };

/** Mark an answer wrong. It is remembered for a question like it, and tested (ADR-283). */
export const correctAnswer = (wrong: { question: string; answer: string; right: string; desk: string }) =>
  post<{ ok: boolean; id?: string; error?: string }>('/api/assistant/corrections', wrong);

export const assistantStatus = (provider = '', model = '') =>
  get<AssistantStatus>(`/api/assistant/status?provider=${encodeURIComponent(provider)}&model=${encodeURIComponent(model)}`);
export const assistantModels = () =>
  get<{ ok: boolean; models: AssistantLiveModel[]; error?: string }>('/api/assistant/models');
/** `page` and `facts` are what is on screen, so a question about it needs no lookup (ADR-250). */
export const assistantChat = (messages: AssistantTurn[], provider = '', model = '', page = '', facts = '', desk = '', aloud = false) =>
  post<AssistantReply>('/api/assistant/chat', { messages, provider, model, page, facts, desk, aloud });

/* ---------------- company pages ---------------- */

/** One statement: periods oldest first, rows in the source's order. */
export type CompanyTable = {
  periods: string[];
  rows: { label: string; values: (number | null)[] }[];
};

export type CompanyPeer = {
  symbol: string;
  name: string;
  market_cap: number | null;
  pe: number | null;
  roce: number | null;
  roe: number | null;
};

export type FairValue = {
  status: 'available' | 'unavailable';
  symbol?: string;
  model_version?: string;
  run_id?: string;
  confidence?: string;
  confidence_reason?: string;
  reason?: string;
  fair_value_per_share?: number | null;
  current_price?: number | null;
  upside?: number | null;
  range_type?: 'roe_persistence_scenarios' | 'none';
  valuation_method?: string;
  price_as_of?: string;
  fundamentals_as_of?: string;
  fundamentals_path?: string;
  sector_model?: string;
  models?: Record<string, number | null>;
  model_range?: { low: number; high: number } | null;
  cost_of_equity?: {
    rate: number;
    uncapped_rate: number;
    risk_free_rate: number;
    risk_free_source: string;
    risk_free_as_of: string;
    risk_free_fallback: boolean;
    premia: { market: number; size: number; value: number };
    market_erp_as_of?: string;
    premia_sources?: { market: string; size: string; value: string };
    betas: { MF: number; SMB: number; HML: number };
    raw_betas?: { MF: number; SMB: number; HML: number } | null;
    beta_observations: number;
    beta_fallback: boolean;
    clamped?: boolean;
    method?: string;
    factor_release: string;
    factor_through: string;
    factor_premium_observations: Record<string, number>;
    factor_source: string;
    factor_sha256: string;
    beta_source: string;
    beta_sha256: string;
  };
  assumptions?: {
    book_value_per_share: number;
    reported_eps_per_share: number;
    current_roe?: number;
    historical_roe?: { period: string; roe: number }[];
    terminal_roe_source?: string;
    payout_ratio: number;
    payout_assumed: boolean;
    forecast_method: string;
    forecast_roe: { year_1: number; year_2: number; year_3: number; year_5?: number; year_10?: number };
    forecast_eps: { year_1: number; year_2?: number; year_5?: number; year_10?: number };
    valuation_scenarios?: Record<string, {
      value: number;
      year_5_roe_anchor: number;
      long_run_roe: number;
      terminal_mode: string;
      terminal_growth: number;
      terminal_payout: number;
      terminal_book_value: number;
      terminal_value: number;
      year_1_eps: number;
      year_5_eps: number;
      year_10_eps: number;
      year_1_roe: number;
      year_5_roe: number;
      year_10_roe: number;
      explicit_years: number;
    }>;
    book_value_roll_forward?: { year_1: number; year_2: number };
    sector_model: string;
    sensitivity: Record<string, number>;
  };
  warnings?: string[];
};

/** Everything held about one company. Statement figures are in ₹ crore;
 *  prices and per-share figures in ₹; `market_cap` in ₹. */
export type CompanyPage = {
  ok: true;
  symbol: string;
  name: string;
  /** Date of the fundamentals file the page was built from. */
  as_of: string;
  consolidated: boolean | null;
  profile: {
    sector: string;
    industry: string;
    sector_levels: string[];
    market_cap: number | null;
    price: number | null;
    pe: number | null;
    roce: number | null;
    roe: number | null;
    book_value: number | null;
    dividend_yield: number | null;
    indices: string[];
  };
  /** Computed from the statements; null when an input is missing. */
  metrics: {
    annual_period: string | null;
    quarter_period: string | null;
    debt_to_equity: number | null;
    net_margin: number | null;
    operating_margin: number | null;
    eps: number | null;
    eps_ttm: number | null;
    sales_growth: number | null;
    profit_growth: number | null;
    quarter_sales_growth: number | null;
    quarter_profit_growth: number | null;
    free_cash_flow: number | null;
    promoter_holding: number | null;
  };
  tables: Record<string, CompanyTable>;
  peers: {
    industry: string;
    count: number;
    median_pe: number | null;
    pe_count?: number;
    valuation_median_pe?: number | null;
    valuation_median_pb?: number | null;
    median_roe?: number | null;
    rows: CompanyPeer[];
  };
  price: {
    /** Adjusted closes, oldest first. */
    series: [string, number][];
    /** Dividend-reinvested closes used for risk estimation. */
    total_return_series?: [string, number][];
    total_return_factor_through?: string;
    day?: string;
    close?: number;
    previous_close?: number | null;
    open?: number | null;
    volume?: number | null;
    high_52w?: number;
    low_52w?: number;
    /** A session the bhavcopy has not reached yet, built from Kite minute bars. */
    provisional?: {
      d: string;
      open: number;
      high: number;
      low: number;
      close: number;
      volume: number;
      source: string;
    };
  };
  news: { title: string; link: string; publisher: string; time: string; tone?: string; rule?: string }[];
  /** The last week's news tone for this stock (ADR-135); absent when none is held. */
  news_tone?: {
    days: number;
    as_of: string;
    model: string;
    n: number;
    mean: number;
    positive: number;
    negative: number;
  } | null;
  fair_value?: FairValue;
  /** What a stock page usually shows and no landed file holds. */
  not_held: string[];
};

/** One stock's reasons on the screener (ADR-136). */
export type ScreenerStock = {
  close: number;
  change_1m: number | null;
  momentum_12_1: number | null;
  near_high: number | null;
  above_200d: number | null;
  rsi2: number | null;
  turnover_cr: number | null;
  fscore?: number | null;
  roe?: number | null;
  pe?: number | null;
  pb?: number | null;
  debt_equity?: number | null;
  quality_pct?: number | null;
  value_pct?: number | null;
  news_tone?: { mean: number; n: number };
  sector?: string;
  /** The day its results are due, when that is within a week. */
  results_on?: string;
  /** Which of the page's models hold it. */
  models: string[];
};

export type ScreenerSelection = {
  as_of: string;
  n: number;
  from: string;
  to: string;
  sessions: number;
  complete: boolean;
  return: number;
  nifty: number;
  excess: number;
  beat_nifty: number;
};

/** One stock a model holds today (ADR-263). */
export type StockIdea = {
  symbol: string;
  /** 0 to 100 on what the model itself ranks by. */
  rating: number | null;
  reasons: { label: string; value: string }[];
  weight?: number;
  /** For a model that holds for a set time: the session it is in, 0 when it buys at the next open. */
  day?: number;
  days?: number;
  bought_on?: string | null;
  bought_at?: number | null;
  since?: number | null;
};

/** One stored report of a model, year by year against Nifty. */
export type IdeaEvidence = {
  label: string;
  strategy: string;
  error?: string;
  window?: [string, string];
  sharpe?: number | null;
  total_return?: number | null;
  annualised?: number | null;
  max_drawdown?: number | null;
  years?: { year: number; return: number; nifty: number | null; to: string }[];
  years_up?: number;
  years_ahead?: number;
  years_compared?: number;
};

/** One of the page's two models, as `config/screener.yaml` describes it. */
export type IdeaModel = {
  id: string;
  kind: 'long' | 'swing';
  title: string;
  hold: number;
  what: string;
  how: string[];
  rating: string;
  weak: string[];
  gate: string;
  ideas: StockIdea[];
  error: string;
  /** The last day whose promoter disclosures were read. */
  disclosures_to?: string;
  evidence: IdeaEvidence[];
  paper: { id: string; since: string; as_of: string; total_return: number } | null;
  track: {
    selections: ScreenerSelection[];
    complete: number;
    mean_excess?: number | null;
    beat_nifty_share?: number | null;
  };
};

export type Screener = {
  as_of: string;
  built: string;
  universe: string;
  models: IdeaModel[];
  stocks: Record<string, ScreenerStock>;
  caveats: string[];
};

export type CompanyHit = {
  symbol: string;
  name: string;
  industry: string;
  market_cap: number | null;
};

export const companyPage = (symbol: string) =>
  get<CompanyPage | { ok: false; error: string }>(`/api/company/${encodeURIComponent(symbol)}`);

export const screener = () =>
  get<({ ok: true } & Screener) | { ok: false; error: string }>('/api/screener');
export const companySearch = (q: string, limit = 8) =>
  get<{ total: number; rows: CompanyHit[] }>(
    `/api/companies?q=${encodeURIComponent(q)}&limit=${limit}`,
  );

/* ---------------- broker logins ---------------- */

/** Whether a broker is connected. Never carries a token or a key. */
export type BrokerState = {
  configured: boolean;
  fresh: boolean;
  user?: string;
  expires_at?: string;
  /** The broker's own login page for this app. */
  login_url?: string;
  reason: string;
};
type LoginReply = { ok: true; user: string; expires_at: string } | { ok: false; error: string };

export const kiteStatus = () => get<BrokerState>('/api/kite/status');
/** `pasted` is the address Zerodha redirected to, or the request_token alone. */
export const kiteLogin = (pasted: string) => post<LoginReply>('/api/kite/login', { pasted });
export const fyersStatus = () => get<BrokerState>('/api/fyers/status');
/** The full redirect address contains the one-time auth code and state. */
export const fyersLogin = (pasted: string) => post<LoginReply>('/api/fyers/login', { pasted });
/** Angel One and Dhan, which need no login on a page (ADR-258). */
export const brokerStatus = () => get<{ angel: BrokerState; dhan: BrokerState }>('/api/brokers/status');
export const angelLogin = () => post<{ ok: true } | { ok: false; error: string }>('/api/brokers/angel/login', {});

/* ---------------- agent network (ADR-085) ---------------- */

export type AgentRow = {
  name: string;
  title: string;
  job: string;
  enabled: boolean;
  switched: 'definition' | 'operator';
  schedule: string;
  uses_model: boolean;
  daily_requests: number;
  ceiling: number;
  used_today: number;
  never: string[];
  running: boolean;
  brief: string;
  latest: {
    run_id: string;
    status: string;
    summary: string;
    started: string;
    items: number;
    model: string;
  } | null;
};

export type AgentsResponse = {
  ok: boolean;
  agents: AgentRow[];
  trials: { per_week: number | null; spent: number };
  brief_all: string;
  inbox: number;
  log_ok: boolean;
  log_problem: string;
};

export type Promotion = {
  item: string;
  card: string;
  hypothesis: string;
  verdict: string;
  started: string;
  finished: string;
  /** Each rule the gate printed, read back from its own output, failures and passes alike. */
  findings?: GateFinding[];
};

export type GateFinding = { rule: string; passed: boolean; detail: string };

export type AgentItem = {
  id: string;
  agent: string;
  run: string;
  at: string;
  kind: string;
  title: string;
  body: string;
  severity: 'info' | 'warn' | 'critical';
  needs_approval: boolean;
  ref: string;
  data: Record<string, unknown>;
  /** How many of the agent's recent runs said the same thing, and since when (ADR-242). */
  repeats?: number;
  first_at?: string;
};

/** The research pipeline and its results (`agents/flow.py`, ADR-151). */
export type FlowOutcome = 'pass' | 'partial' | 'fail' | 'info';
export type FlowRow = { id: string; label: string; tag: string; status: string; tone: FlowOutcome; detail: string; ref: string };
export type FlowResult = {
  id: string;
  agent: string;
  at: string;
  status: string;
  kind: 'batch' | 'test' | 'ideas' | 'attack' | 'verdict' | 'paper' | 'brief' | 'check' | 'problem';
  title: string;
  outcome: FlowOutcome;
  summary: string;
  meaning: string;
  rows: FlowRow[];
  model: string;
  notes: string[];
  ref?: string;
  pipeline: boolean;
};
export type FlowStage = {
  key: 'find' | 'write' | 'test' | 'gate' | 'paper';
  title: string;
  agents: string[];
  what: string;
  number: string;
  label: string;
  last: { at: string; status: string; summary: string; agent: string };
};
export type FlowResponse = { ok: boolean; days: number; stages: FlowStage[]; results: FlowResult[] };

export type AgentOutput = {
  agent: string;
  run_id: string;
  started: string;
  finished: string;
  status: string;
  summary: string;
  items: AgentItem[];
  briefs: string[];
  model: string;
  requests: number;
  notes: string[];
  data: Record<string, unknown>;
};

export type QualityCheck = { name: string; state: 'pass' | 'warn' | 'fail' | 'info'; detail: string };
export type DatasetGrade = {
  name: string;
  grade: 'A' | 'B' | 'C' | 'D';
  freshness: string;
  critical: boolean;
  min_grade: string;
  usable: boolean;
  point_in_time: boolean;
  checks: QualityCheck[];
};

export type DeskTicket = {
  id: string;
  deployment: string;
  strategy: string;
  mode: string;
  rebalance: string;
  equity: number;
  sells: { symbol: string; quantity: number; value: number }[];
  buys: { symbol: string; target_value: number }[];
  holds: string[];
  est_cost: number;
  checks: { name: string; ok: boolean; detail: string }[];
  reason: string;
  decision: string;
  blocked: boolean;
};

export type AgentStep = { at: string; kind: string; text: string };

/** One agent's newest run as it stands: `/api/agents/activity` (ADR-091). */
export type AgentActivity = {
  name: string;
  title: string;
  job: string;
  enabled: boolean;
  uses_model: boolean;
  cli_only: boolean;
  schedule?: string;
  state: 'idle' | 'running' | 'paused' | 'stopped' | 'ok' | 'skipped' | 'over_budget' | 'refused' | 'failed';
  run_id: string;
  started: string;
  summary: string;
  now: string;
  steps: AgentStep[];
  /** The last run's items, worst first. */
  findings?: AgentFinding[];
  findings_total?: number;
};

/** The market brief as data (ADR-105): `agents/workers/market_brief.build_brief`. */
export type MarketBrief = {
  mode: 'pre-open' | 'after-close' | 'weekend';
  day: string;
  as_of: string | null;
  headline: string;
  tone: 'weak' | 'supportive' | 'mixed' | 'incomplete';
  missing: string[];
  matters: {
    key: string;
    score: number;
    title: string;
    fact: string;
    meaning: string;
    why?: string;
    watch?: string;
    page: string;
  }[];
  range: { close?: number; low?: number; high?: number; move?: number };
  levels: string[];
  scenarios: string[];
  coming_up: { items: { when: string; what: string; why: string }[]; not_covered: string[] };
  attention: { book: string; why: string }[];
  books: string[];
  rows: { signal: string; value: string; normal: string; word: string; why: string }[];
  underneath: {
    leading: string[];
    lagging: string[];
    new_highs: string[];
    new_lows: string[];
    delivery: string[];
    deals: string[];
    deals_as_of?: string | null;
    flows?: string;
  };
  review: string[];
  review_title?: string;
  history?: string[];
  books_history?: string[];
  story?: string[];
  forecast?: { title: string; lines: string[] }[];
  news?: { title: string; lines: string[] }[];
  /** Stock ideas from the screener page (research 182): sectors, lists, likely movers. */
  ideas?: {
    available: boolean;
    why?: string;
    as_of?: string;
    sections?: { title: string; lines: string[] }[];
    caveat?: string;
  };
  left_out: string[];
  note?: string;
  detail: [string, string[]][];
};

export type AgentFinding = {
  kind: string;
  severity: 'info' | 'warn' | 'critical';
  title: string;
  body: string;
  ref: string;
};

export type SkepticTarget = { strategy: string; report: string; at: string };

export type ActivityResponse = {
  ok: boolean;
  running: number;
  agents: AgentActivity[];
  feed: (AgentStep & { agent: string; title: string })[];
};

/** The agent company (ADR-123): `/api/agents/org`. */
export type OrgGoal = { id: string; text: string; measure: string; status: 'proposed' | 'approved' | 'retired' };
/** One kind of task an agent can be given (ADR-124). `auto: false` waits for you. */
export type AgentSkill = {
  kind: string;
  what: string;
  arg: string;
  choices: string[];
  fixed: Record<string, string>;
  auto: boolean;
  words: string[];
};
export type OrgPerson = {
  name: string;
  title: string;
  /** One of the nine roles (ADR-181). */
  role: string;
  job: string;
  enabled: boolean;
  schedule: string;
  uses_model: boolean;
  duties: string[];
  can_do: AgentSkill[];
  never: string[];
};
export type OrgDepartment = {
  id: string;
  title: string;
  head: OrgPerson & { running: boolean; assigns: string; passes_up: string };
  goals: OrgGoal[];
  agents: OrgPerson[];
};
export type OrgChart = {
  ok: boolean;
  error?: string;
  ceo: string;
  company: string;
  goals: OrgGoal[];
  departments: OrgDepartment[];
  outside: { id: string; title: string; note: string }[];
  /** The nine roles (ADR-181), with the last 30 days' paid-model spend of each. */
  roles: OrgRole[];
  problems: string[];
};
export type OrgRole = {
  role: string;
  decision: string;
  tier: string;
  routed: string;
  agents: string[];
  inr_30d: number;
  requests_30d: number;
  own_provider: Record<string, string>;
};

/** Tasks (ADR-124): `/api/agents/tasks`. A task's state is the fold of its history. */
export type TaskStatus = 'open' | 'assigned' | 'doing' | 'review' | 'done' | 'blocked' | 'closed' | 'cancelled';
export type TaskEvent = { at: string; event: string; by: string; note?: string; summary?: string; [key: string]: unknown };
export type AgentTask = {
  id: string;
  title: string;
  detail: string;
  owner: string;
  department: string;
  created_by: string;
  created: string;
  due: string;
  kind: string;
  parent: string;
  args: Record<string, string>;
  status: TaskStatus;
  returns: number;
  run_id: string;
  run_status: string;
  summary: string;
  planned_by: string;
  assists: number;
  help_wanted: boolean;
  updated: string;
  history: TaskEvent[];
};
export type TasksResponse = {
  ok: boolean;
  error?: string;
  tasks: AgentTask[];
  checklist: string[];
  max_returns: number;
  busy: string[];
};
export type TaskAction = 'run' | 'retry' | 'send_back' | 'close' | 'cancel' | 'assist';
export type PlanTask = {
  id: string;
  title: string;
  kind: string;
  status: TaskStatus;
  due: string;
  parent: string;
  created_by: string;
  returns: number;
  summary: string;
  run_id: string;
  auto: boolean;
  args: Record<string, string>;
};
export type PlanSlot = { time: string; job: string; what: string; state: string; run_id: string; status: string };
export type AgentPlan = {
  agent: string;
  title: string;
  day: string;
  enabled: boolean;
  duties: string[];
  scheduled: PlanSlot[];
  tasks: PlanTask[];
  to_check: PlanTask[];
  done_today: PlanTask[];
  overdue: number;
};
export type PlansResponse = { ok: boolean; note: string; plans: Record<string, AgentPlan> };
export type CapabilityCheck = { who: string; check: string; ok: boolean; detail: string };
export type CapabilitiesResponse = {
  ok: boolean;
  error?: string;
  checks: CapabilityCheck[];
  gaps: string[];
  accepted: { gap: string; why: string }[];
  doctor: { kind: string; owner: string; skill: string; how: string }[];
};

/** The company calendar (ADR-123): `/api/agents/calendar`, times in IST. */
export type CalendarSlotState = 'ran' | 'partial' | 'due' | 'missed' | 'upcoming' | 'feed';
export type CalendarSlot = {
  day: string;
  time: string;
  job: string;
  what: string;
  agents: { name: string; department: string; run_id: string; status: string }[];
  departments: string[];
  state: CalendarSlotState;
};
export type CalendarRun = {
  agent: string;
  department: string;
  run_id: string;
  day: string;
  time: string;
  status: string;
  summary: string;
  scheduled: boolean;
};
export type AgentCalendar = {
  ok: boolean;
  error?: string;
  rows: { id: string; title: string }[];
  start: string;
  days: string[];
  today: string;
  now: string;
  slots: CalendarSlot[];
  runs: CalendarRun[];
};

/** The office (ADR-243): `/api/agents/office`, every desk now or at a past moment. */
export type DeskState = 'working' | 'paused' | 'waiting' | 'problem' | 'late' | 'done' | 'idle' | 'off';
export type OfficeDesk = {
  name: string;
  title: string;
  state: DeskState;
  /** A run is open here, moving or paused: somebody is in the chair. */
  seated: boolean;
  /** One line under the desk: the step it is on, or where it stands. */
  line: string;
  since: string;
  run: string;
  runs_today: number;
  asks: number;
  notes: number;
  paused: boolean;
  today: boolean;
  requests: number;
  inr: number;
  tasks: number;
  /** Its newest skill test: the share of hidden cases it got right (ADR-283). Null before the first. */
  skill: { share: number; at: string; weak: boolean } | null;
};
export type Handoff = {
  id: string;
  at: string;
  from: string;
  to: string;
  what: string;
  title: string;
  task: string;
  run: string;
  note: string;
};
export type OfficeView = {
  ok: boolean;
  at: string;
  day: string;
  replay: boolean;
  stopped: string;
  halted: string;
  rooms: { id: string; title: string; desks: OfficeDesk[]; open: string[] }[];
  you: { decisions: number; stuck: number; yours: { id: string; title: string; from: string }[] };
  gate: Handoff[];
  handoffs: Handoff[];
  working: number;
  requests: number;
  inr: number;
  runs: number;
  nothing_ran: boolean;
  /** Every moment of the day something happened, for the replay. */
  marks: string[];
};
export type OfficeRun = {
  run: string;
  started: string;
  finished: string;
  state: string;
  summary: string;
  steps: AgentStep[];
  requests: number;
  model: string;
  tokens: number;
  notes: string[];
  traces: string[];
  items: {
    id: string;
    kind: string;
    severity: string;
    title: string;
    body: string;
    ref: string;
    needs_approval: boolean;
  }[];
};
export type OfficeTask = {
  id: string;
  title: string;
  detail: string;
  status: TaskStatus;
  owner: string;
  created_by: string;
  kind: string;
  due: string;
  run: string;
  summary: string;
  last: string;
  taken_from: string;
  parent: string;
};
export type OfficeNote = { id: string; text: string; at: string; run: string; read_at: string };
/** `how`: 'model', or 'records' when code wrote the answer from the desk's records. */
export type TalkLine = { id: string; desk: string; at: string; by: string; text: string; how: string };
export type DeskDetail = Omit<OfficeDesk, 'tasks'> & {
  ok: boolean;
  error?: string;
  job: string;
  duties: string[];
  never: string[];
  schedule: string;
  uses_model: boolean;
  cli_only: boolean;
  enabled: boolean;
  daily_requests: number;
  reports_to: string;
  paused_for: string;
  rule: { off: boolean; words: string; daily_requests?: number; reason: string } | null;
  said: OfficeNote[];
  /** What you and this desk said to each other (ADR-245), oldest first. */
  talk: TalkLine[];
  runs: OfficeRun[];
  tasks: OfficeTask[];
  folders: Handoff[];
  replay: boolean;
};
export type OfficeAction =
  | 'pause'
  | 'resume'
  | 'stop_all'
  | 'start_all'
  | 'note'
  | 'unsay'
  | 'today'
  | 'today_over'
  | 'send_back'
  | 'take_over'
  | 'hand_back'
  | 'finish';
export type OfficeControl = {
  action: OfficeAction;
  desk?: string;
  reason?: string;
  task?: string;
  run?: string;
  note?: string;
  start?: boolean;
  lesson?: boolean;
  off?: boolean;
  daily_requests?: number;
};

/** The content agent (ADR-248): `/api/agents/content/drafts`. */
export type ContentDraft = {
  id: string;
  at: string;
  title: string;
  text: string;
  edited: boolean;
  state: DraftState;
  source: string;
  form: Form;
  kind: string;
  by: string;
  facts: string;
  /** What you asked for, word for word. */
  request: string;
  /** What the writer could not cover, or what is still short of the standard. */
  notes: string[];
  style: Style | '';
  problems: string[];
};
export type ContentResponse = {
  ok: boolean;
  running: boolean;
  last: { at: string; status: string; summary: string } | null;
  drafts: ContentDraft[];
  week: { day: string; weekday: string; form: Form; kind: string; title: string }[];
};

/** The video of a script (ADR-257): `/api/agents/content/film/{draft}`. */
export type FilmResponse = {
  ok: boolean;
  refused: string;
  stale: boolean;
  by: string;
  reel: Reel | null;
  job: { running: boolean; done: number; total: number; error: string; path: string } | null;
  busy: boolean;
  videos: { name: string; path: string; mb: number }[];
  free_gb: number;
};
const film = (draft: string, rest = '') => `/api/agents/content/film/${encodeURIComponent(draft)}${rest}`;
type Done = { ok: boolean; error?: string };

export const filmApi = {
  read: (draft: string) => get<FilmResponse>(film(draft)),
  shots: (draft: string, shots: Direction[]) => post<Done>(film(draft, '/shots'), { shots }),
  style: (draft: string, style: Style) => post<Done>(film(draft, '/style'), { style }),
  make: (draft: string) => post<Done>(film(draft, '/make'), {}),
  stop: (draft: string) => post<Done>(film(draft, '/stop'), {}),
  removeTake: (draft: string, shot: number) => post<Done>(film(draft, `/voice/${shot}/remove`), {}),
  record: async (draft: string, shot: number, sound: Blob): Promise<Done> => {
    const response = await fetch(film(draft, `/voice/${shot}`), { method: 'POST', body: sound });
    toLogin(response);
    if (!response.ok) throw new Error(`The recording was not kept (${response.status})`);
    return (await response.json()) as Done;
  },
  takeUrl: (draft: string, shot: number, take: string) => film(draft, `/voice/${shot}?take=${take}`),
  videoUrl: (draft: string, name: string) => film(draft, `/video/${encodeURIComponent(name)}`),
};

export const agentsApi = {
  content: () => get<ContentResponse>('/api/agents/content/drafts'),
  saveDraft: (id: string, change: { text?: string; posted?: boolean }) =>
    post<{ ok: boolean; error?: string }>(`/api/agents/content/drafts/${encodeURIComponent(id)}`, change),
  office: (at = '') => get<OfficeView>(`/api/agents/office${at ? `?at=${encodeURIComponent(at)}` : ''}`),
  desk: (name: string, at = '') =>
    get<DeskDetail>(
      `/api/agents/office/desk/${encodeURIComponent(name)}${at ? `?at=${encodeURIComponent(at)}` : ''}`,
    ),
  talk: (desk: string, text: string, aloud = false) =>
    post<{ ok: boolean; error?: string; answer?: TalkLine; why?: string }>('/api/agents/office/ask', { desk, text, aloud }),
  control: (what: OfficeControl) =>
    post<{ ok: boolean; error?: string; said?: string }>('/api/agents/office/control', what),
  list: () => get<AgentsResponse>('/api/agents'),
  org: () => get<OrgChart>('/api/agents/org'),
  tasks: () => get<TasksResponse>('/api/agents/tasks'),
  createTask: (task: { department: string; title: string; detail?: string; due?: string }) =>
    post<{ ok: boolean; error?: string; task?: AgentTask; woke?: boolean }>('/api/agents/tasks', task),
  actOnTask: (id: string, action: TaskAction, note = '') =>
    post<{ ok: boolean; error?: string; task?: AgentTask; started?: boolean }>(
      `/api/agents/tasks/${encodeURIComponent(id)}`,
      { action, note },
    ),
  plansToday: () => get<PlansResponse>('/api/agents/plans/today'),
  capabilities: () => get<CapabilitiesResponse>('/api/agents/capabilities'),
  calendar: (start = '', days = 7) =>
    get<AgentCalendar>(`/api/agents/calendar?start=${encodeURIComponent(start)}&days=${days}`),
  activity: (steps = 40) => get<ActivityResponse>(`/api/agents/activity?steps=${steps}`),
  inbox: () => get<{ ok: boolean; items: AgentItem[] }>('/api/agents/inbox'),
  promotions: () => get<{ ok: boolean; promotions: Promotion[] }>('/api/agents/promotions'),
  flow: (days = 7) => get<FlowResponse>(`/api/agents/flow?days=${days}`),
  skepticTargets: () => get<{ ok: boolean; targets: SkepticTarget[] }>('/api/agents/skeptic/targets'),
  decide: (id: string, decision: 'approved' | 'dismissed', note = '') =>
    post<{ ok: boolean; error?: string; gate?: string }>(`/api/agents/inbox/${encodeURIComponent(id)}`, {
      decision,
      note,
    }),
  setting: (name: string, change: { enabled?: boolean; daily_requests?: number }) =>
    post<{ ok: boolean; error?: string }>(`/api/agents/${encodeURIComponent(name)}/settings`, change),
  brief: (name: string, text: string) =>
    post<{ ok: boolean; error?: string }>(`/api/agents/${encodeURIComponent(name)}/brief`, { text }),
  run: (name: string, args: Record<string, string> = {}) =>
    post<{ ok: boolean; error?: string }>(`/api/agents/${encodeURIComponent(name)}/run`, { args }),
  outputs: (name: string, limit = 5) =>
    get<{ ok: boolean; running: boolean; outputs: AgentOutput[] }>(
      `/api/agents/${encodeURIComponent(name)}/outputs?limit=${limit}`,
    ),
  log: (limit = 60) =>
    get<{
      ok: boolean;
      verified: boolean;
      problem: string;
      entries: { seq: number; at: string; kind: string; agent: string; detail: Record<string, unknown> }[];
    }>(`/api/agents/log?limit=${limit}`),
  ask: (question: string, history: { role: string; content: string }[] = []) =>
    post<{ ok: boolean; answer?: string; error?: string; model?: string; requests?: number; notes?: string[] }>(
      '/api/agents/knowledge/ask',
      { question, history },
    ),
  marketBrief: () =>
    get<{ ok: boolean; text?: string; brief?: MarketBrief | null; mode?: string; at?: string; error?: string }>(
      '/api/agents/market_brief/latest',
    ),
  quality: () =>
    get<{
      ok: boolean;
      grades: DatasetGrade[];
      held: { dataset: string; path: string; reason: string; at: string; by: string }[];
    }>('/api/quality'),
  tickets: () => get<{ ok: boolean; tickets: DeskTicket[]; error?: string }>('/api/desk/tickets'),
  decideTicket: (id: string, decision: 'approved' | 'rejected', note = '') =>
    post<{ ok: boolean; error?: string }>(`/api/desk/tickets/${encodeURIComponent(id)}`, { decision, note }),
};

/** The stock research agent's ranked ideas (ADR-222). */
export type IndiaHeadlines = {
  live: boolean;
  as_of: string;
  refreshing: boolean;
  problem: string;
  topics: string[];
  items: { title: string; link: string; publisher: string; at: string; topics: string[] }[];
};
