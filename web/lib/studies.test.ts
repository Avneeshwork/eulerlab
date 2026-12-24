import test from 'node:test';
import assert from 'node:assert/strict';
import { addStudy, adx, atr, obv, pivots, readStudies, STUDIES, stochastic, supertrend, vwap, type StudyKind } from './studies.ts';
import type { LiveBar } from './live.ts';

const DAY = 86_400;
const bar = (key: number, high: number, low: number, close: number, volume = 1): LiveBar => ({ key, open: close, high, low, close, volume });

test('VWAP weighs by volume and starts again each day', () => {
  const bars = [bar(0, 11, 9, 10, 1), bar(60, 21, 19, 20, 3), bar(DAY, 31, 29, 30, 5)];
  assert.deepEqual(vwap(bars), [10, 17.5, 30]);
  assert.deepEqual(vwap([bar(0, 11, 9, 10, 0)]), [null]); // an index has no volume
});

test('ATR counts the gap from the close before', () => {
  // True ranges 2, 6 (from 10 up to 16), 3: mean of two is 4, then (4+3)/2.
  assert.deepEqual(atr([bar(0, 11, 9, 10), bar(1, 16, 14, 15), bar(2, 16, 13, 14)], 2), [null, 4, 3.5]);
});

test('Supertrend holds under a rise and flips after a close through it', () => {
  const rise = Array.from({ length: 12 }, (_, i) => bar(i, 101 + i, 99 + i, 100 + i));
  const s = supertrend([...rise, bar(12, 100, 90, 91)], 3, 2);
  assert.equal(s.rising[11], true);
  assert.ok((s.values[11] as number) < 111 && (s.values[11] as number) >= (s.values[10] as number));
  assert.equal(s.rising[12], false);
  assert.ok((s.values[12] as number) > 91);
});

test('stochastic is the place of the close in the range', () => {
  const s = stochastic([bar(0, 10, 0, 5), bar(1, 10, 0, 10), bar(2, 10, 0, 0)], 2, 1, 2);
  assert.deepEqual(s.k, [null, 100, 0]);
  assert.deepEqual(s.d, [null, null, 50]);
});

test('ADX is 100 when every candle moves the same way', () => {
  const a = adx(Array.from({ length: 20 }, (_, i) => bar(i, 10 + i, 9 + i, 10 + i)), 5);
  assert.equal(a.adx[8], null);
  assert.ok(Math.abs((a.adx[9] as number) - 100) < 1e-9);
  assert.equal(a.minus[19], 0);
});

test('OBV adds volume on a rise, takes it off on a fall, ignores no change', () => {
  assert.deepEqual(obv([bar(0, 1, 1, 1, 5), bar(1, 1, 1, 2, 7), bar(2, 1, 1, 2, 9), bar(3, 1, 1, 1, 2)]), [0, 7, 7, 5]);
});

test('pivots use the whole day before and nothing of today', () => {
  const [p, r1, s1, r2, s2] = pivots([bar(0, 12, 8, 9), bar(60, 14, 9, 13), bar(DAY, 99, 1, 50)]);
  const mid = (14 + 8 + 13) / 3;
  assert.deepEqual([p[1], p[2], r1[2], s1[2], r2[2], s2[2]], [null, mid, 2 * mid - 8, 2 * mid - 14, mid + 6, mid - 6]);
});

test('every study returns one value a candle, and its last value never needs the future', () => {
  const bars = Array.from({ length: 120 }, (_, i) => {
    const c = 100 + 10 * Math.sin(i / 5) + i / 10;
    return bar(i * 3600, c + 1, c - 1, c, 10 + (i % 7));
  });
  for (const kind of Object.keys(STUDIES) as StudyKind[]) {
    const values = STUDIES[kind].settings.map((s) => s.value);
    const whole = STUDIES[kind].compute(bars, values);
    const cut = STUDIES[kind].compute(bars.slice(0, 90), values);
    whole.forEach((plot, i) => {
      assert.equal(plot.values.length, bars.length, kind);
      assert.deepEqual(plot.values.slice(0, 90), cut[i].values, `${kind} changed the past`);
    });
  }
});

test('indicators saved before settings existed are read', () => {
  const read = readStudies(['volume', 'sma200', 'macd', 'nonsense', { id: 'a', kind: 'ema', values: [9] }, { kind: 'rsi', id: 'b', values: [-3] }]);
  assert.deepEqual(read.map((s) => [s.kind, s.values]), [['volume', []], ['sma', [200]], ['macd', [12, 26, 9]], ['ema', [9]], ['rsi', [14]]]);
  assert.equal(readStudies(null).length, 2);
});

test('a second average gets a colour of its own, and keeps it', () => {
  const [first, second, third] = addStudy(addStudy(addStudy([], 'ema'), 'ema'), 'sma');
  assert.deepEqual([first.tone, second.tone], [undefined, 'amber']);
  assert.equal(third.tone, 'violet'); // amber, its usual colour, is now taken
  assert.equal(readStudies([second])[0].tone, 'amber');
  assert.equal(readStudies([{ ...second, tone: 'red' }])[0].tone, undefined);
});
