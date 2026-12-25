/** Strategies on a chart (ADR-253): what the server sends, and where each
 *  trade goes on the candles. Drawing is in `chartEngine`. */

import { dayKey, digitsFor, fmt, fmtMove, indexAt, stampLabel } from './chartBars.ts';
import type { LiveBar } from './live.ts';
import type { Tone } from './studies.ts';

/** A date when only the day is known, else the chart's own key. */
type When = string | number;

export type StrategyChoice = { id: string; title: string; verdict: string; past: number; paper: boolean; live: boolean };
export type StoredTrade = {
  source: 'past' | 'paper';
  symbol: string;
  side: 'long' | 'short';
  in: When;
  in_price: number;
  out: When | null;
  out_price: number | null;
  made: number | null;
};
export type Score = {
  closed: number;
  open: number;
  win_rate: number | null;
  average: number | null;
  period: [string, string] | null;
  costs: boolean;
};
export type StrategyTrades = {
  id: string;
  title: string;
  verdict: string;
  past: Score | null;
  paper: Score | null;
  live: boolean;
  trades: StoredTrade[];
};
export type Signal = {
  state: 'waiting' | 'open' | 'closed' | 'missed';
  at: number;
  entry: number;
  stop: number;
  target: number;
  in: number | null;
  in_price: number | null;
  out: number | null;
  out_price: number | null;
  why: string | null;
  made: number | null;
};
export type Strategy = StrategyTrades & { signals: Signal[] };

/** One arrow or dot. `below` the candle for a buy, above for a sell. */
export type Mark = { index: number; below: boolean; shape: 'arrow' | 'dot'; tone: Tone; faint: boolean; text: string };
export type Level = { price: number; tone: Tone; label: string; dashed: boolean };

/** The server answers for this many at once. */
export const MOST = 12;
export const readPicks = (saved: unknown): string[] =>
  Array.isArray(saved) ? saved.filter((id): id is string => typeof id === 'string' && /^[\w-]+$/.test(id)).slice(0, MOST) : [];

/** Strategies take these in the order they were picked. */
const TONES: Tone[] = ['violet', 'accent', 'teal', 'amber', 'ink'];
export const strategyTone = (order: number): Tone => TONES[order % TONES.length];
/** Past this many trades the percentages would cover each other. */
const LABELLED = 60;

const dayOf = (key: number) => Math.floor(key / 86_400);

/** The candle a time falls on, or -1. A trade known only by its day is drawn on
 *  an intraday chart at that day's first candle going in and its last coming out. */
export function candleOf(bars: LiveBar[], when: When, intraday: boolean, leaving: boolean): number {
  if (!bars.length) return -1;
  const key = typeof when === 'number' ? when : dayKey(when) + (intraday && leaving ? 86_399 : 0);
  let i = indexAt(bars, key);
  if (!intraday) return i;
  if (typeof when === 'string' && !leaving && (i < 0 || bars[i].key < key)) i += 1;
  return i >= 0 && i < bars.length && dayOf(bars[i].key) === dayOf(key) ? i : -1;
}

/** Everything to draw for the picked strategies, oldest first. */
export function marksOf(strategies: Strategy[], bars: LiveBar[], intraday: boolean): Mark[] {
  const out: Mark[] = [];
  strategies.forEach(({ trades, signals }, order) => {
    const tone = strategyTone(order);
    const labelled = trades.length <= LABELLED;
    const put = (when: When | null, leaving: boolean, mark: Omit<Mark, 'index' | 'tone'>) => {
      const index = when === null ? -1 : candleOf(bars, when, intraday, leaving);
      if (index >= 0) out.push({ ...mark, index, tone });
    };
    // A paper trade the live rule also shows is drawn once, by the rule.
    const covered = new Set(signals.map((one) => dayOf(one.at)));
    for (const trade of trades) {
      if (trade.source === 'paper' && typeof trade.in === 'number' && covered.has(dayOf(trade.in))) continue;
      const long = trade.side === 'long';
      const faint = trade.source === 'past';
      const kind = faint ? '' : 'Paper ';
      put(trade.in, false, { below: long, shape: 'arrow', faint, text: faint ? '' : `${kind}${long ? 'buy' : 'sell'}` });
      put(trade.out, true, { below: !long, shape: 'arrow', faint, text: labelled && trade.made !== null ? `${kind}${fmtMove(trade.made)}` : '' });
    }
    for (const one of signals) {
      if (one.in === null) put(one.at, false, { below: true, shape: 'dot', faint: one.state === 'missed', text: one.state === 'missed' ? 'Not filled' : 'Signal' });
      put(one.in, false, { below: true, shape: 'arrow', faint: false, text: 'Buy' });
      put(one.out, false, { below: false, shape: 'arrow', faint: false, text: one.made === null ? '' : fmtMove(one.made) });
    }
  });
  return out.sort((a, b) => a.index - b.index);
}

/** The signal still running, if there is one. */
export const running = ({ signals }: Strategy): Signal | undefined =>
  signals.filter(({ state }) => state === 'open' || state === 'waiting').pop();

/** Entry, stop and target of every signal still running, in the strategy's own
 *  colour: its name is beside that colour in the readout. */
export function levelsOf(strategies: Strategy[]): Level[] {
  return strategies.flatMap((strategy, order) => {
    const one = running(strategy);
    if (!one) return [];
    const tone = strategyTone(order);
    return [
      { price: one.in_price ?? one.entry, tone, label: one.in === null ? 'Buy above' : 'Bought', dashed: one.in === null },
      { price: one.stop, tone, label: 'Stop', dashed: true },
      { price: one.target, tone, label: 'Target', dashed: true },
    ];
  });
}

/** `38 trades, 45% won, average +0.32%`. */
export function scoreWords(score: Score): string {
  if (!score.closed || score.win_rate === null || score.average === null) return score.open ? 'first trade still open' : 'no closed trades';
  const count = `${score.closed} trade${score.closed === 1 ? '' : 's'}`;
  return `${count}, ${Math.round(score.win_rate * 100)}% won, average ${fmtMove(score.average)}${score.costs ? '' : ' before costs'}`;
}

/** What a live rule is saying, for the line beside its name. `now` is a key. */
export function signalWords(strategy: Strategy, venue: string, now: number): string {
  const one = strategy.signals[strategy.signals.length - 1];
  const price = (value: number) => fmt(value, digitsFor(value, venue));
  const clock = (key: number) => stampLabel(key).slice(11);
  // Coins have no session, so their day is UTC's: 05:30 to 05:30 here.
  const shift = venue === 'DELTA' ? 19_800 : 0;
  if (!one || dayOf(one.at - shift) !== dayOf(now - shift)) return 'no signal today';
  if (one.state === 'waiting') return `${clock(one.at)} signal: buy above ${price(one.entry)}, stop ${price(one.stop)}`;
  if (one.state === 'open') return `bought ${clock(one.in as number)} at ${price(one.in_price as number)}, stop ${price(one.stop)}, target ${price(one.target)}`;
  if (one.state === 'closed') return `${clock(one.in as number)} to ${clock(one.out as number)}, ${fmtMove(one.made ?? 0)} after costs`;
  return `${clock(one.at)} signal never reached its price`;
}
