import assert from 'node:assert/strict';
import test from 'node:test';

import { ageOf, drawn, lastSession, minutesOf, pointOf, pointsOf, quoteOf, sessionLabel } from './indexChart.ts';
import type { LiveTick } from './live.ts';

const at = (iso: string) => Date.parse(`${iso}Z`) / 1000;
/** 24 Dec 2026 is a Thursday; 25 Dec is a holiday. */
const TWO_DAYS = [
  { time: at('2026-12-23T15:28:00'), value: 100 },
  { time: at('2026-12-23T15:29:00'), value: 101 },
  { time: at('2026-12-24T09:15:00'), value: 103 },
  { time: at('2026-12-24T09:16:00'), value: 102 },
];
const tick = (iso: string, p: number, c?: number): LiveTick => ({ k: 'NSE:NIFTY 50', p, t: Date.parse(iso), r: Date.parse(iso), c });

test('today is the newest session, measured from the close before it', () => {
  assert.deepEqual(lastSession(TWO_DAYS), { day: '2026-12-24', points: TWO_DAYS.slice(2), before: 101 });
  assert.equal(drawn('today', TWO_DAYS).base, 101);
  assert.deepEqual(lastSession([]), { day: '', points: [], before: null });
});

test('a week is five sessions, whatever fell between', () => {
  const days = ['15', '16', '17', '18', '21', '22', '23'].map((d) => ({ time: at(`2026-12-${d}T10:00:00`), value: Number(d) }));
  const week = drawn('1w', days);
  assert.equal(week.points.length, 5);
  assert.equal(week.base, 16, 'the price before the five began');
});

test('a holiday shows the last session and says which', () => {
  assert.equal(sessionLabel('2026-12-24', Date.parse('2026-12-25T10:20:00+05:30')), 'Last session, 24 Dec');
  assert.equal(sessionLabel('2026-12-24', Date.parse('2026-12-24T10:20:00+05:30')), '24 Dec');
  assert.equal(sessionLabel('2026-12-24', Date.parse('2026-12-25T00:10:00+05:30')), 'Last session, 24 Dec');
});

test('the official close stands until a newer day trades', () => {
  const row = { close: 25_819, as_of: '2026-12-24', change: 0.01 };
  assert.deepEqual(quoteOf(row, null), { level: 25_819, move: 0.01, live: false });
  assert.equal(quoteOf(row, tick('2026-12-24T15:29:00+05:30', 25_800)).level, 25_819, 'the last trade is not the close');
  const next = quoteOf(row, tick('2026-12-28T09:30:00+05:30', 26_335.38));
  assert.equal(next.live, true);
  assert.ok(Math.abs((next.move ?? 0) - 0.02) < 1e-9);
  const behind = quoteOf(row, tick('2026-12-29T09:30:00+05:30', 110, 100));
  assert.ok(Math.abs((behind.move ?? 0) - 0.1) < 1e-9, 'the venue knows the close we do not hold yet');
});

test('a price lands on its own minute, and none outside the session', () => {
  assert.deepEqual(pointOf('today', tick('2026-12-24T09:16:40+05:30', 7)), { time: at('2026-12-24T09:16:00'), value: 7 });
  assert.deepEqual(pointOf('1y', tick('2026-12-24T11:00:00+05:30', 7)), { time: at('2026-12-24T00:00:00'), value: 7 });
  assert.equal(pointOf('today', tick('2026-12-24T08:00:00+05:30', 7)), null);
  const all = minutesOf('2026-12-24');
  assert.equal(all.length, 375);
  assert.equal(all[374], at('2026-12-24T15:29:00'));
});

test('bars become points, dated or timed', () => {
  assert.deepEqual(pointsOf([{ time: '2026-12-24', close: 5 }, { time: 60, close: 6 }]), [{ time: at('2026-12-24T00:00:00'), value: 5 }, { time: 60, value: 6 }]);
});

test('ages read at a glance', () => {
  const now = Date.parse('2026-12-25T06:00:00Z');
  assert.equal(ageOf('2026-12-25T05:56:00+00:00', now), '4 min');
  assert.equal(ageOf('2026-12-25T03:00:00+00:00', now), '3 h');
  assert.equal(ageOf('2026-12-22T06:00:00+00:00', now), '3 d');
});
