import assert from 'node:assert/strict';
import { test } from 'node:test';

import { change, fresher, halves, keyOf, nameOf, partsOf, press, short, steps, type AskedLeg, type Cell } from './structures.ts';

const CALL = keyOf('NIFTY', '2026-12-29', 26000, 'CE');
const PUT = keyOf('NIFTY', '2026-12-29', 26000, 'PE');

test('a name goes to its parts and back', () => {
  const { name, expiry, strike, right } = partsOf(CALL);
  assert.equal(keyOf(name, expiry, strike, right), CALL);
});

test('a press adds a leg, the same press removes it, the other price turns it round', () => {
  const one = press([], CALL, 1);
  assert.deepEqual(one, [{ key: CALL, side: 1, lots: 1 }]);
  assert.deepEqual(press(one, CALL, 1), []);
  assert.equal(press(one, CALL, -1)[0].side, -1);
  assert.equal(press(one, PUT, -1).length, 2);
});

test('one contract cannot be two legs', () => {
  const legs: AskedLeg[] = [{ key: CALL, side: 1, lots: 1 }, { key: PUT, side: 1, lots: 1 }];
  assert.equal(change(legs, 1, { key: CALL }), null);
  assert.equal(change(legs, 1, { lots: 3 })?.[1].lots, 3);
  assert.equal(nameOf(legs), '2 legs');
  assert.equal(nameOf([legs[1]]), 'Buy put');
});

test('a live price moves the bid and offer and leaves the rest', () => {
  const cell = { key: CALL, bid: 9, ask: 11, last: 10, iv: 0.12 } as Cell;
  assert.equal(fresher(cell, undefined), cell);
  assert.deepEqual(fresher(cell, { p: 12, b: [[11.5, 65]], a: [] }), { ...cell, last: 12, bid: 11.5 });
});

test('profit and loss meet at zero', () => {
  const { above, below } = halves([[0, -10], [10, 10]]);
  assert.deepEqual(above, [[0, 0], [5, 0], [10, 10]]);
  assert.deepEqual(below, [[0, -10], [5, 0], [10, 0]]);
});

test('axis steps are round, and their labels short', () => {
  assert.deepEqual(steps(-7300, 9100, 4), [-5000, 0, 5000]);
  assert.deepEqual([short(125000), short(-3500), short(40)], ['1.25L', '−3.5k', '40']);
});
