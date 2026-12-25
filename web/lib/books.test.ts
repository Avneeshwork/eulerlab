import assert from 'node:assert/strict';
import test from 'node:test';

import { backtestFigures, booksDue, bookTotals, groupOf, lastDay, noTrades, sayBooks } from './books.ts';

const book = (status: string, state: object) => ({ status, capital: 100, state });

test('only books that have traded count towards the total', () => {
  const books = [
    book('active', { status: 'ok', equity: 110, traded_through: '2026-12-24' }),
    book('active', { status: 'ok', equity: 95, capital: 100, traded_through: '2026-12-24' }),
    book('active', { status: 'waiting' }),
    book('active', { status: 'error', equity: 50, traded_through: '2026-12-01' }),
    book('halted', { equity: 10, traded_through: '2026-12-01' }),
  ];
  assert.deepEqual(books.map(groupOf), ['trading', 'trading', 'waiting', 'stuck', 'ended']);
  assert.deepEqual(bookTotals(books), { trading: 2, waiting: 1, stuck: 1, ended: 1, put: 200, made: 5, back: 0.025 });
});

test('a book that booked nothing is not shown as a 0% result', () => {
  assert.equal(noTrades({ fills_total: 0 }), true);
  assert.equal(noTrades({ fills_total: 2 }), false);
  assert.equal(noTrades({}), false);
});

test('a realistic Sharpe never stands beside a return from another test', () => {
  assert.equal(backtestFigures(-0.556, 0.1156, true), ': Sharpe -0.56 at realistic fills');
  assert.equal(backtestFigures(1.895, 0.1156, false), ': Sharpe 1.90 · +11.6%/yr');
  assert.equal(backtestFigures(1.2, null, false), ': Sharpe 1.20');
  assert.equal(backtestFigures(null, 0.1, false), ' report');
});

test('money added or taken out is not profit', () => {
  const added = book('active', { equity: 148, invested: 150, traded_through: '2026-12-24' });
  const taken = book('active', { equity: 83, invested: 80, traded_through: '2026-12-24' });
  const { put, made } = bookTotals([added, taken]);
  assert.deepEqual([put, made], [230, 1]);
});

test('the last day leaves out money put in that day', () => {
  const curve: [string, number][] = [['2026-12-23', 100], ['2026-12-24', 155]];
  assert.deepEqual(lastDay({ curve, flows: [{ amount: 50, applied_day: '2026-12-24' }] }), { day: '2026-12-24', made: 5 });
  assert.equal(lastDay({ curve: curve.slice(1) }), null);
});

test('no book is not a division by zero', () => {
  assert.equal(bookTotals([]).back, 0);
});

test('the desk names the best and the weakest book, and points at what is stuck', () => {
  const said = sayBooks(
    [
      { ...book('active', { status: 'ok', equity: 110, total_return: 0.1, traded_through: 'x' }), strategy_id: 'good' },
      { ...book('active', { status: 'ok', equity: 95, total_return: -0.05, traded_through: 'x' }), strategy_id: 'poor' },
      { ...book('active', { status: 'error' }), strategy_id: 'broken' },
    ],
    (id) => `The ${id} one`
  );
  assert.equal(said.line, 'Your 2 paper books are up ₹5 (+2.5%) together. The best is The good one at +10.0%.');
  assert.equal(said.tips?.[0], 'The weakest is The poor one at −5.0%.');
  assert.match(said.tips?.[1] ?? '', /^1 stopped on an error/);
});

test('the Update button shows only when a book is behind its day', () => {
  const row = (status: string, last = '2026-12-24', group = 'Paper trading') => ({ group, status, last, expected: '2026-12-24' });
  assert.deepEqual(booksDue([row('ok'), row('ok', '2026-12-23'), row('info', ''), row('missing', ''), row('behind', '2026-12-20', 'NSE')]), { behind: 0, through: '2026-12-24' });
  assert.equal(booksDue([row('ok'), row('behind', '2026-12-22'), row('stale', '2026-12-01')]).behind, 2);
});
