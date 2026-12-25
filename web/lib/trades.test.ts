import assert from 'node:assert/strict';
import { test } from 'node:test';
import { csvOf, heldFor, partOf, sumUp, within, type ClosedTrade } from './trades.ts';

const trade = (net: number, closed = '2026-12-25T10:00:00+05:30'): ClosedTrade => ({
  id: 'a', key: 'DELTA:BTCUSD', way: 'long', quantity: 2, entry: 1, exit: 2, opened: null, closed, how: 'stop', reason: '',
  made: net + 1, costs: 1, funding: null, net, margin: 10, lot: 1, tick: 0.5,
});

test('a day begins at midnight in India', () => {
  const now = Date.parse('2026-12-25T00:10:00+05:30');
  const late = trade(1, '2026-12-24T23:50:00+05:30');
  const early = trade(1, '2026-12-25T00:05:00+05:30');
  const old = trade(1, '2026-12-18T23:59:00+05:30');
  assert.deepEqual(within([early, late, old], 'today', now), [early]);
  assert.deepEqual(within([early, late, old], 'week', now), [early, late]);
  assert.equal(within([early, late, old], 'month', now).length, 3);
});

test('the sums count what is left after charges', () => {
  assert.deepEqual(sumUp([trade(10), trade(-4), trade(20), trade(0)]), { count: 4, net: 26, costs: 4, won: 2, winShare: 0.5, win: 15, loss: -4 });
  assert.equal(sumUp([]).winShare, 0);
});

test('a part of a position is whole lots, and never nothing', () => {
  assert.equal(partOf(-10, 1, 0.25), 3);
  assert.equal(partOf(1, 1, 0.25), 1);
  assert.equal(partOf(130, 65, 0.5), 65);
});

test('time held reads in the two largest units', () => {
  const from = '2026-12-25T10:00:00Z';
  const at = (seconds: number) => Date.parse(from) + seconds * 1000;
  assert.deepEqual([45, 720, 11_100, 187_200].map((s) => heldFor(from, at(s))), ['45s', '12m', '3h 5m', '2d 4h']);
});

test('the file has one line for each trade', () => {
  assert.equal(csvOf([trade(5)]).split('\n')[1], '2026-12-25T10:00:00+05:30,,DELTA:BTCUSD,long,2,1,2,stop,6,1,,5');
});
