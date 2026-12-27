/** The index chart on Today (ADR-258): which candles each range shows, and what the
 *  move is measured from. Times are the chart's keys: IST wall clock as UTC seconds. */

import { candleKey } from './live.ts';
import type { LiveTick } from './live.ts';

const DAY = 86_400;

export type Range = 'today' | '1w' | '1m' | '1y';

/** Minutes a candle, and how many days back to ask for. */
export const RANGES: Record<Range, { label: string; minutes: number; days: number }> = {
  // A week back, so a long holiday still leaves the last session and the one before it.
  today: { label: 'Today', minutes: 1, days: 8 },
  '1w': { label: '1W', minutes: 5, days: 8 },
  '1m': { label: '1M', minutes: 60, days: 31 },
  '1y': { label: '1Y', minutes: 1440, days: 366 },
};

/** NSE's name on a closing record -> the symbol the live line uses. */
const LIVE: Record<string, string> = {
  'Nifty 50': 'NSE:NIFTY 50',
  'Nifty Bank': 'NSE:NIFTY BANK',
  'Nifty 500': 'NSE:NIFTY 500',
  'Nifty Midcap 150': 'NSE:NIFTY MIDCAP 150',
  'Nifty Smallcap 250': 'NSE:NIFTY SMALLCAP 250',
  'India VIX': 'NSE:INDIA VIX',
};
export const liveKeyOf = (name: string): string | null => LIVE[name] ?? null;

export type Point = { time: number; value: number };

export const pointsOf = (bars: { time: number | string; close: number }[]): Point[] =>
  bars.map((b) => ({ time: typeof b.time === 'number' ? b.time : Date.parse(`${b.time}T00:00:00Z`) / 1000, value: b.close }));

const dayOf = (time: number) => Math.floor(time / DAY) * DAY;
export const isoOf = (time: number): string => new Date(time * 1000).toISOString().slice(0, 10);

/** The newest session's points, and the last price of the session before it. */
export function lastSession(points: Point[]): { day: string; points: Point[]; before: number | null } {
  if (!points.length) return { day: '', points: [], before: null };
  const day = dayOf(points[points.length - 1].time);
  const first = points.findIndex((p) => p.time >= day);
  return { day: isoOf(day), points: points.slice(first), before: first > 0 ? points[first - 1].value : null };
}

/** What a range draws, and the level its colour turns at: the close before it starts. */
export function drawn(range: Range, points: Point[]): { day: string; points: Point[]; base: number | null } {
  const last = lastSession(points);
  if (range === 'today') return { day: last.day, points: last.points, base: last.before };
  if (range !== '1w' || !points.length) return { day: last.day, points, base: points[0]?.value ?? null };
  // Five sessions, however many holidays fell between them.
  const days = [...new Set(points.map((p) => dayOf(p.time)))];
  const from = days[Math.max(0, days.length - 5)];
  const kept = points.filter((p) => p.time >= from);
  return { day: last.day, points: kept, base: points[points.length - kept.length - 1]?.value ?? kept[0].value };
}

/** Where a price belongs on a range's line, or null when it is not part of one. */
export function pointOf(range: Range, tick: LiveTick): Point | null {
  const minutes = RANGES[range].minutes;
  const time = candleKey(tick.t, minutes === 1440 ? null : minutes, 'NSE');
  return time === null ? null : { time, value: tick.p };
}

/** Every minute of a session, so a morning's line leaves the afternoon empty. */
export function minutesOf(day: string): number[] {
  const open = Date.parse(`${day}T09:15:00Z`) / 1000;
  return Array.from({ length: 375 }, (_, i) => open + i * 60);
}

const istDay = (ms: number): string => new Date(ms + 330 * 60_000).toISOString().slice(0, 10);

/** The level and the day's move. The closing record answers until a newer day's price comes:
 *  its close is the official one, where the last trade is not. */
export function quoteOf(row: { close: number; as_of: string; change: number | null }, tick: LiveTick | null): { level: number; move: number | null; live: boolean } {
  if (!tick || istDay(tick.t) <= row.as_of) return { level: row.close, move: row.change, live: false };
  const before = tick.c || row.close;
  return { level: tick.p, move: before ? tick.p / before - 1 : null, live: true };
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "27 Dec" from an ISO date string. */
function shortDate(iso: string): string {
  const [, month, date] = iso.split('-').map(Number);
  return `${date} ${MONTHS[month - 1]}`;
}

/** The label for the "today" range button: today's date, e.g. "27 Dec". */
export function todayLabel(now: number): string {
  return shortDate(istDay(now));
}

/** Which session the chart shows: the date, or "Last session, <date>". */
export function sessionLabel(day: string, now: number): string {
  if (!day) return '';
  return day === istDay(now) ? shortDate(day) : `Last session, ${shortDate(day)}`;
}

/** "4 min", "3 h", "2 d". */
export function ageOf(iso: string, now: number): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(iso)) / 60_000));
  if (!Number.isFinite(minutes)) return '';
  return minutes < 60 ? `${minutes} min` : minutes < 48 * 60 ? `${Math.round(minutes / 60)} h` : `${Math.round(minutes / 1440)} d`;
}
