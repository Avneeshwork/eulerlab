import { test } from 'node:test';
import assert from 'node:assert/strict';
import { applyTick, candleKey, freshness, mergeOfficial, tradedSince, type LiveBar } from './live.ts';

const ist = (clock: string) => Date.parse(`2026-12-24T${clock}+05:30`);
const shown = (key: number | null) => (key === null ? null : new Date(key * 1000).toISOString().slice(0, 16));
const bar = (key: number, open: number, high: number, low: number, close: number, volume = 1): LiveBar => ({
  key, open, high, low, close, volume,
});

test('NSE candles start from 09:15, not from the clock hour', () => {
  assert.equal(shown(candleKey(ist('09:15:00'), 1, 'NSE')), '2026-12-24T09:15');
  assert.equal(shown(candleKey(ist('10:14:59'), 60, 'NSE')), '2026-12-24T09:15');
  assert.equal(shown(candleKey(ist('10:15:00'), 60, 'NSE')), '2026-12-24T10:15');
  assert.equal(shown(candleKey(ist('13:20:00'), 240, 'NSE')), '2026-12-24T13:15');
  assert.equal(shown(candleKey(ist('12:00:00'), null, 'NSE')), '2026-12-24T00:00');
});

test('an NSE price from outside the session joins no candle', () => {
  assert.equal(candleKey(ist('09:07:00'), 1, 'NSE'), null);
  assert.equal(candleKey(ist('19:30:00'), 1, 'NSE'), null);
});

test('crypto candles start on UTC boundaries and are labelled in IST', () => {
  assert.equal(shown(candleKey(Date.parse('2026-12-24T14:20:30Z'), 60, 'DELTA')), '2026-12-24T19:30');
  assert.equal(shown(candleKey(Date.parse('2026-12-24T20:00:00Z'), null, 'DELTA')), '2026-12-24T00:00');
});

test('a price moves the forming candle, opens the next, and never edits an older one', () => {
  const tick = { k: 'X', p: 12, t: 0, r: 0 };
  assert.deepEqual(applyTick(bar(60, 10, 11, 9, 10), tick, 60, 5, false), bar(60, 10, 12, 9, 12, 6));
  assert.deepEqual(applyTick(bar(60, 10, 11, 9, 10), tick, 120, 5, false), bar(120, 12, 12, 12, 12, 5));
  assert.equal(applyTick(bar(60, 10, 11, 9, 10), tick, 0, 5, false), null);
});

test("the daily candle uses the venue's own open, high and low", () => {
  const tick = { k: 'X', p: 12, t: 0, r: 0, o: 8, h: 15, l: 7, v: 900 };
  assert.deepEqual(applyTick(undefined, tick, 0, 0, true), bar(0, 8, 15, 7, 12, 900));
});

test('volume is the change in the day total, so a missed price loses none', () => {
  const at = (v?: number, q?: number) => ({ k: 'X', p: 1, t: 0, r: 0, v, q });
  assert.equal(tradedSince(null, at(500)), 0);
  assert.equal(tradedSince(at(500), at(740, 10)), 240);
  assert.equal(tradedSince(null, at(undefined, 3)), 3);
});

test('official candles replace ours; the forming one keeps the newer price', () => {
  const ours = [bar(0, 1, 1, 1, 1), bar(60, 10, 11, 9, 10), bar(120, 10, 14, 10, 13, 8)];
  const official = [bar(60, 10, 12, 8, 10, 50), bar(120, 10, 12, 9, 11, 6)];
  assert.deepEqual(mergeOfficial(ours, official), [
    bar(0, 1, 1, 1, 1),
    bar(60, 10, 12, 8, 10, 50),
    bar(120, 10, 14, 9, 13, 8),
  ]);
  assert.deepEqual(mergeOfficial([...ours, bar(180, 13, 13, 13, 13)], official).length, 4);
});

test('the badge never calls a silent feed live', () => {
  const live = { state: 'live' as const, detail: '', open: true };
  assert.equal(freshness(live, 1000, 1400, true).tone, 'live');
  assert.equal(freshness(live, 1000, 20_000, true).tone, 'late');
  assert.equal(freshness({ ...live, open: false }, 1000, 9e6, true).tone, 'closed');
  assert.equal(freshness({ ...live, state: 'down', detail: 'token expired' }, 1000, 1400, true).text, 'token expired');
  assert.equal(freshness(live, 1000, 1400, false).tone, 'down');
});

test('prices that still arrive after the bell are live, not "Market closed"', () => {
  const shut = { state: 'live', detail: '', open: false } as const;
  assert.equal(freshness(shut, 1_000, 2_000, true).tone, 'live');
  assert.equal(freshness(shut, 1_000, 60_000, true).tone, 'closed');
  assert.equal(freshness(shut, null, 60_000, true).tone, 'closed');
});
