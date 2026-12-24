import assert from 'node:assert/strict';
import test from 'node:test';
import type { Fleet, FleetStrategy } from './api.ts';
import { drawersOf, isAway, plainTitle, sayLibrary } from './strategyDesk.ts';

const one = (id: string, sharpe: number | null, clears = false, extra = {}) =>
  ({ id, title: `H-0001 · ${id}`, sharpe, clears_bar: clears, table: { period: ['2016-01-01', '2026-01-01'] }, result: { sharpe, total_return: 0.5, max_drawdown: -0.2 }, ...extra }) as unknown as FleetStrategy;
const fleet = (strategies: FleetStrategy[]) => ({ bar: 1.5, bar_note: '', strategies }) as unknown as Fleet;

test('a killed or archived strategy is put away', () => {
  assert.equal(isAway(one('a', 1, false, { gate_verdict: 'KILL' })), true);
  assert.equal(isAway(one('a', 1, false, { archived: true })), true);
  assert.equal(isAway(one('a', 1)), false);
  assert.equal(isAway(one('a', 1, false, { table: undefined })), true);
  assert.equal(isAway(one('mine', null, false, { table: undefined, kind: 'builder' })), false);
});

test('the drawers count every strategy once', () => {
  assert.deepEqual(drawersOf([one('a', 2, true), one('b', 1), one('c', null)]), { beats_bar: 1, positive: 1, loses: 0, not_run: 1 });
});

test('the desk says plainly when nothing beats luck, and leaves out what is put away', () => {
  const said = sayLibrary(fleet([one('a', 1), one('b', null), one('dead', 3, true, { archived: true })]));
  assert.match(said.line, /^1 of 2 strategies have been backtested\. None beats/);
  assert.equal(said.tips?.[0], 'The best one here is a: Sharpe 1.00, total +50%, worst fall -20%.');
});

test('the card number is left out of a name', () => {
  assert.equal(plainTitle('H-0162 · Buy the dip'), 'Buy the dip');
});
