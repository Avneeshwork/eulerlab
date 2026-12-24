/** Candle sizes, and candles as the chart draws them. */

import type { Bar } from './api';
import { rollUp } from './bars.ts';
import type { LiveBar } from './live.ts';

const DAY = 86_400;

export type Frame = '1' | '5' | '15' | '30' | '60' | '240' | 'D' | 'W' | 'M';

export const FRAMES: [Frame, string][] = [
  ['1', '1m'],
  ['5', '5m'],
  ['15', '15m'],
  ['30', '30m'],
  ['60', '1h'],
  ['240', '4h'],
  // Not 1D/1W/1M: those read the same as the 1D and 1M ranges beside them.
  ['D', 'D'],
  ['W', 'W'],
  ['M', 'M'],
];

export const isIntraday = (frame: Frame) => /^\d+$/.test(frame);

/** Seconds a candle covers, a month counted long. */
export const spanOf = (frame: Frame): number =>
  isIntraday(frame) ? Number(frame) * 60 : frame === 'D' ? DAY : frame === 'W' ? 7 * DAY : 31 * DAY;

/** `2026-12-24` as the chart's key: UTC midnight, in seconds. */
export const dayKey = (date: string): number => Date.parse(`${date}T00:00:00Z`) / 1000;
export const isoDay = (key: number): string => new Date(key * 1000).toISOString().slice(0, 10);

/** A key as the axis prints it: the date, with the time when it has one. */
export const stampLabel = (key: number): string => {
  const iso = new Date(key * 1000).toISOString();
  return iso.slice(11, 16) === '00:00' ? iso.slice(0, 10) : iso.slice(0, 16).replace('T', ' ');
};

/** Daily rows as candles of a day, a week or a month. */
export const fromDaily = (daily: Bar[], frame: Frame): LiveBar[] =>
  (frame === 'W' || frame === 'M' ? rollUp(daily, frame) : daily).map(({ time, open, high, low, close, volume }) => ({
    key: dayKey(time), open, high, low, close, volume,
  }));

/** The last candle at or before `key`, or -1. */
export function indexAt(bars: LiveBar[], key: number): number {
  let lo = -1;
  let hi = bars.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (bars[mid].key <= key) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/** Cheap coins move in the fourth decimal; two would draw them flat. */
export const digitsFor = (price: number, venue: string) => (venue !== 'DELTA' || price >= 100 ? 2 : price >= 1 ? 4 : 5);
export const fmt = (value: number, digits = 2) =>
  value.toLocaleString('en-IN', { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const fmtVolume = (value: number) =>
  value >= 1e7 ? `${(value / 1e7).toFixed(2)} Cr` : value >= 1e5 ? `${(value / 1e5).toFixed(2)} L` : value.toFixed(0);
/** `+1.23%`, with a real minus sign. */
export const fmtMove = (share: number) => `${share >= 0 ? '+' : '−'}${Math.abs(share * 100).toFixed(2)}%`;
