/**
 * Live prices turned into candles (ADR-241).
 *
 * `time` keys here are the chart's display keys: IST wall-clock written as UTC
 * seconds. A price goes into the candle its *venue* time falls in, never the
 * time it reached the browser, so a delayed price cannot open a new candle.
 */

export type LiveTick = {
  /** Symbol key, `NSE:RELIANCE`. */
  k: string;
  p: number;
  /** Venue time, epoch milliseconds. */
  t: number;
  /** When our server received it, epoch milliseconds. */
  r: number;
  /** Quantity of this trade; `v` is the day's volume so far. */
  q?: number;
  v?: number;
  o?: number;
  h?: number;
  l?: number;
  /** Previous close. */
  c?: number;
  oi?: number;
  b?: [number, number][];
  a?: [number, number][];
};

export type FeedStatus = {
  state: 'off' | 'connecting' | 'live' | 'down';
  detail: string;
  /** Whether the venue should be sending prices now. */
  open: boolean;
};

/** Any candle keyed by the start of its period. */
export type LiveBar = { key: number; open: number; high: number; low: number; close: number; volume: number };

const IST = 19_800;
const DAY = 86_400;
const NSE_OPEN = 9 * 3600 + 15 * 60;
/** Late enough for options, which trade past 15:30, and for the closing price. */
const NSE_LAST = 15 * 3600 + 45 * 60;

/** The start of the candle a price belongs to, or null when it belongs to none
 *  (an NSE price stamped before 09:15 or in the evening). `minutes` null: daily. */
export function candleKey(venueMs: number, minutes: number | null, venue: string): number | null {
  const utc = Math.floor(venueMs / 1000);
  if (venue === 'DELTA') {
    // Crypto candles start on UTC boundaries, as Delta draws them.
    if (minutes === null) return Math.floor(utc / DAY) * DAY;
    const step = minutes * 60;
    return Math.floor(utc / step) * step + IST;
  }
  const local = utc + IST;
  const day = Math.floor(local / DAY) * DAY;
  const clock = local - day;
  if (clock < NSE_OPEN || clock >= NSE_LAST) return null;
  if (minutes === null) return day;
  const step = minutes * 60;
  return day + NSE_OPEN + Math.floor((clock - NSE_OPEN) / step) * step;
}

/** The last candle after one price: changed, new, or null when the price is
 *  older than it. `traded` is the volume since the price before. */
export function applyTick(last: LiveBar | undefined, tick: LiveTick, key: number, traded: number, daily: boolean): LiveBar | null {
  if (last && key < last.key) return null;
  const same = last && key === last.key ? last : undefined;
  if (daily && tick.o && tick.h && tick.l) {
    // The venue's own day figures include what happened before this page opened.
    return { key, open: tick.o, high: tick.h, low: tick.l, close: tick.p, volume: tick.v ?? same?.volume ?? 0 };
  }
  if (!same) return { key, open: tick.p, high: tick.p, low: tick.p, close: tick.p, volume: traded };
  return {
    key,
    open: same.open,
    high: Math.max(same.high, tick.p),
    low: Math.min(same.low, tick.p),
    close: tick.p,
    volume: same.volume + traded,
  };
}

/** Volume since the previous price. The day's total is used where the venue
 *  sends one: it stays right when a price in between was never sent. */
export function tradedSince(previous: LiveTick | null, tick: LiveTick): number {
  if (tick.v === undefined) return tick.q ?? 0;
  if (!previous || previous.v === undefined) return 0;
  return Math.max(0, tick.v - previous.v);
}

/** The venue's candles laid over ours. The venue wins, except on the candle
 *  still forming, which keeps any newer price and wider range we have seen. */
export function mergeOfficial<B extends LiveBar>(ours: B[], official: B[]): B[] {
  if (!official.length) return ours;
  const first = official[0].key;
  const last = official[official.length - 1];
  const mine = ours[ours.length - 1];
  const out = [...ours.filter((bar) => bar.key < first), ...official];
  if (mine && mine.key === last.key) {
    out[out.length - 1] = {
      ...last,
      high: Math.max(last.high, mine.high),
      low: Math.min(last.low, mine.low),
      close: mine.close,
      volume: Math.max(last.volume, mine.volume),
    };
  }
  return [...out, ...ours.filter((bar) => bar.key > last.key)];
}

export type Freshness = { tone: 'live' | 'late' | 'down' | 'closed'; text: string };

/** After this long without a price in market hours, the chart is marked late. */
export const LATE_MS = 10_000;

const ago = (ms: number) =>
  ms < 10_000 ? `${(ms / 1000).toFixed(1)}s` : ms < 120_000 ? `${Math.round(ms / 1000)}s` : `${Math.round(ms / 60_000)} min`;

/** The badge. `lineUp` is whether our own server is still answering. */
export function freshness(
  status: FeedStatus | undefined,
  receivedMs: number | null,
  nowMs: number,
  lineUp: boolean,
): Freshness {
  if (!lineUp) return { tone: 'down', text: 'No connection to the workbench server' };
  if (!status || status.state === 'off') return { tone: 'late', text: 'Connecting' };
  if (status.state === 'connecting') return { tone: 'late', text: status.detail || 'Connecting' };
  if (status.state === 'down' || status.detail) return { tone: 'down', text: status.detail || 'Disconnected' };
  // Prices still arriving say more than the timetable: options trade past 15:30.
  if (!status.open && (receivedMs === null || nowMs - receivedMs > LATE_MS)) return { tone: 'closed', text: 'Market closed' };
  if (receivedMs === null) return { tone: 'late', text: 'Waiting for the first price' };
  const age = Math.max(0, nowMs - receivedMs);
  return age > LATE_MS ? { tone: 'late', text: `Last price ${ago(age)} ago` } : { tone: 'live', text: `Live · ${ago(age)}` };
}
