import assert from 'node:assert/strict';
import { test } from 'node:test';
import { contractsFor, digitsOf, gain, kindAt, leverOf, liquidationAt, onTick, rupeeMove, rupees, sizeOf } from './paperMath.ts';

test('a price lands on the exchange grid, with the decimals the grid needs', () => {
  assert.equal(digitsOf(0.05), 2);
  assert.equal(digitsOf(0.5), 1);
  assert.equal(digitsOf(1), 0);
  assert.equal(digitsOf(0.000001), 6);
  assert.equal(onTick(1300.07, 0.05), 1300.05);
  assert.equal(onTick(1300.08, 0.05), 1300.1);
  assert.equal(onTick(0.01, 0.05), 0.05); // never nought
});

test('a share of the wallet buys what its margin and charges allow', () => {
  assert.equal(contractsFor(1000, 0.5, 1000, 10, 0), 5);
  assert.equal(contractsFor(1000, 1, 1000, 10, 0.001), 9); // the charges take the tenth
  assert.equal(contractsFor(50, 1, 1000, 10, 0), 0);
  assert.equal(contractsFor(-5, 1, 1000, 10, 0), 0);
});

test('profit counts the side and the size of a contract', () => {
  assert.equal(gain(10, 100, 98, 1), -20);
  assert.equal(gain(-10, 100, 98, 1), 20);
  assert.equal(Math.round(gain(5, 60_000, 61_000, 0.001 * 85)), 425);
});

test('money and sizes read as words', () => {
  assert.equal(rupees(-1234567), '−₹12,34,567');
  assert.equal(rupees(12.5), '₹12.50');
  assert.equal(rupeeMove(12.5), '+₹12.50');
  assert.equal(rupeeMove(0), '₹0.00');
  assert.equal(sizeOf('OPT:NIFTY:2026-12-29:26000:CE', -130, 65), '2 lots');
  assert.equal(sizeOf('NSE:TCS', 1, 1), '1 share');
  assert.equal(sizeOf('DELTA:BTCUSD', 5, 1), '5 contracts');
});

test('which side of the market a click falls on decides the kind of order', () => {
  assert.equal(kindAt('buy', 99, 100), 'limit');
  assert.equal(kindAt('buy', 101, 100), 'stop');
  assert.equal(kindAt('sell', 101, 100), 'limit');
  assert.equal(kindAt('sell', 99, 100), 'stop');
});

test('leverage and the price at which Delta closes a position', () => {
  assert.equal(Math.round(liquidationAt('buy', 50_000, 10, 0.0025)), 45_125);
  assert.equal(Math.round(liquidationAt('sell', 50_000, 10, 0.0025)), 54_875);
  assert.equal(leverOf({ quantity: -20, average: 50_000, worth: 0.085, margin: 1700 }), '50x');
});
