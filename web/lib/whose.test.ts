import assert from 'node:assert/strict';
import { test } from 'node:test';

import { choicesFor, isReal, isShares, toneOf } from './whose.ts';

test('a symbol offers only the accounts that trade it', () => {
  assert.deepEqual(choicesFor('NSE:SBIN', 'paper'), ['paper', 'dhan', 'zerodha', 'angel']);
  assert.deepEqual(choicesFor('DELTA:BTCUSD', 'demo'), ['paper', 'demo', 'real']);
  assert.deepEqual(choicesFor('OPT:NIFTY:2026-12-29:26000:CE', 'paper'), ['paper']);
});

test('the account in use never disappears', () => {
  assert.deepEqual(choicesFor('DELTA:BTCUSD', 'zerodha'), ['paper', 'demo', 'real', 'zerodha']);
  assert.deepEqual(choicesFor(null, 'paper'), ['paper']);
});

test('every real account is marked as real', () => {
  for (const money of ['real', 'dhan', 'zerodha', 'angel'] as const) {
    assert.equal(isReal(money), true);
    assert.equal(toneOf(money), 'real');
  }
  assert.equal(toneOf('demo'), 'demo');
  assert.equal(isShares('real'), false);
});
