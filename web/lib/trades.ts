/** Closed trades: what a period added up to, and how long each was held. */

export type ClosedTrade = {
  id: string;
  key: string;
  way: 'long' | 'short';
  quantity: number;
  entry: number;
  exit: number;
  /** Null when it opened before what the exchange still lists. */
  opened: string | null;
  closed: string;
  how: 'close' | 'stop' | 'target' | 'liquidation' | 'entry';
  reason: string;
  /** Rupees: before charges, the charges in and out, funding (null when kept apart), and what is left. */
  made: number;
  costs: number;
  funding: number | null;
  net: number;
  margin: number;
  lot: number;
  tick: number;
};
export type Period = 'today' | 'week' | 'month' | 'all';

const DAY = 86_400_000;
/** Midnight in India, which is when a trading day begins here. */
const IST = 5.5 * 3_600_000;
const dayOf = (at: number) => Math.floor((at + IST) / DAY);

/** `week` is the last seven days with today, `month` the last thirty. */
export function within<T extends { closed: string }>(trades: T[], period: Period, now: number): T[] {
  if (period === 'all') return trades;
  const first = dayOf(now) - { today: 0, week: 6, month: 29 }[period];
  return trades.filter((one) => dayOf(Date.parse(one.closed)) >= first);
}

export function sumUp(trades: ClosedTrade[]) {
  const won = trades.filter((one) => one.net > 0);
  const lost = trades.filter((one) => one.net < 0);
  const total = (list: ClosedTrade[], of: (one: ClosedTrade) => number) => list.reduce((sum, one) => sum + of(one), 0);
  return {
    count: trades.length,
    net: total(trades, (one) => one.net),
    costs: total(trades, (one) => one.costs),
    won: won.length,
    winShare: trades.length ? won.length / trades.length : 0,
    win: won.length ? total(won, (one) => one.net) / won.length : 0,
    loss: lost.length ? total(lost, (one) => one.net) / lost.length : 0,
  };
}

/** `45s`, `12m`, `3h 5m`, `2d 4h`. */
export function heldFor(from: string, to: number): string {
  const seconds = Math.max(0, Math.floor((to - Date.parse(from)) / 1000));
  const [d, h, m] = [Math.floor(seconds / 86_400), Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60];
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  return m ? `${m}m` : `${seconds}s`;
}

/** Whole lots in a share of a position; never none. */
export const partOf = (quantity: number, lot: number, share: number) => Math.max(1, Math.round((Math.abs(quantity) / lot) * share)) * lot;

/** A file any spreadsheet opens. */
export function csvOf(trades: ClosedTrade[]): string {
  const names = ['closed', 'opened', 'key', 'way', 'quantity', 'entry', 'exit', 'how', 'made', 'costs', 'funding', 'net'] as const;
  return [names.join(','), ...trades.map((one) => names.map((name) => one[name] ?? '').join(','))].join('\n') + '\n';
}
