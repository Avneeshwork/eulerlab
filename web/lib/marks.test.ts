import assert from 'node:assert/strict';
import { test } from 'node:test';
import { dayKey } from './chartBars.ts';
import type { LiveBar } from './live.ts';
import { candleOf, levelsOf, marksOf, scoreWords, signalWords, type Signal, type Strategy } from './marks.ts';

const bar = (key: number): LiveBar => ({ key, open: 1, high: 1, low: 1, close: 1, volume: 1 });
const [mon, tue] = [dayKey('2026-12-21'), dayKey('2026-12-22')];
const NINE = 9.25 * 3600;
const five = [mon, tue].flatMap((day) => [0, 300, 600].map((s) => bar(day + NINE + s)));
const daily = [mon, tue].map(bar);
const signal: Signal = { state: 'open', at: tue + NINE, entry: 101, stop: 99, target: 105, in: tue + NINE + 320, in_price: 101.5, out: null, out_price: null, why: null, made: null };
const strategy = (part: Partial<Strategy>): Strategy => ({ id: 'a', title: 'Rule', verdict: '', past: null, paper: null, live: true, trades: [], signals: [], ...part });

test('a time lands on the candle that holds it', () => {
  assert.equal(candleOf(five, tue + NINE + 320, true, false), 4);
  assert.equal(candleOf(daily, tue + NINE, false, false), 1);
  assert.equal(candleOf(five, dayKey('2026-12-20') + NINE, true, false), -1);
  assert.equal(candleOf([], tue, true, false), -1);
});

test('a trade known by its day opens on the first candle and closes on the last', () => {
  assert.equal(candleOf(five, '2026-12-22', true, false), 3);
  assert.equal(candleOf(five, '2026-12-21', true, true), 2);
  assert.equal(candleOf(five, '2026-12-23', true, false), -1); // that day is not on the chart
  assert.equal(candleOf(five, '2026-12-20', true, true), -1);
  assert.equal(candleOf(daily, '2026-12-22', false, true), 1);
});

test('a short is sold above the candle and bought back below', () => {
  const trade = { source: 'past' as const, symbol: 'TCS', side: 'short' as const, in: '2026-12-21', in_price: 1, out: '2026-12-22', out_price: 1, made: 0.021 };
  const marks = marksOf([strategy({ trades: [trade] })], daily, false);
  assert.deepEqual(marks.map((m) => [m.index, m.below, m.text]), [[0, false, ''], [1, true, '+2.10%']]);
});

test('a paper trade the live rule also shows is drawn once', () => {
  const trade = { source: 'paper' as const, symbol: 'TCS', side: 'long' as const, in: tue + NINE + 320, in_price: 1, out: null, out_price: null, made: null };
  assert.equal(marksOf([strategy({ trades: [trade] })], five, true).length, 1);
  assert.deepEqual(marksOf([strategy({ trades: [trade], signals: [signal] })], five, true).map((m) => m.text), ['Buy']);
});

test('only a running signal has lines', () => {
  assert.deepEqual(levelsOf([strategy({ signals: [signal] })]).map((l) => l.price), [101.5, 99, 105]);
  assert.deepEqual(levelsOf([strategy({ signals: [{ ...signal, state: 'closed' }] })]), []);
});

test('the words beside a strategy', () => {
  const score = { closed: 38, open: 0, win_rate: 0.447, average: 0.0032, period: null, costs: true };
  assert.equal(scoreWords(score), '38 trades, 45% won, average +0.32%');
  assert.equal(scoreWords({ ...score, closed: 1, costs: false }), '1 trade, 45% won, average +0.32% before costs');
  const one = strategy({ signals: [signal] });
  assert.equal(signalWords(one, 'NSE', tue + NINE + 900), 'bought 09:20 at 101.50, stop 99.00, target 105.00');
  assert.equal(signalWords(one, 'NSE', tue + 86_400), 'no signal today');
});
