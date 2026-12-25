import assert from 'node:assert/strict';
import test from 'node:test';

import type { IdeaModel, Screener, ScreenerStock, StockIdea } from './api.ts';
import { comparison, dayOf, sayIdeas, sorted } from './ideas.ts';

const idea = (symbol: string, rating: number | null, more: Partial<StockIdea> = {}): StockIdea => ({
  symbol,
  rating,
  reasons: [{ label: 'Trend pace', value: '+80% a year' }],
  ...more,
});
const stock = (pe: number | null) => ({ close: 100, change_1m: 0.1, momentum_12_1: 0.5, pe }) as ScreenerStock;
const names = (list: StockIdea[]) => list.map((i) => i.symbol).join(' ');

test('a column sorts both ways and what is not known stays last', () => {
  const list = [idea('A', 50), idea('B', null), idea('C', 90)];
  assert.equal(names(sorted(list, {}, 'rating', true)), 'C A B');
  assert.equal(names(sorted(list, {}, 'rating', false)), 'A C B');
  assert.equal(names(sorted(list, { A: stock(null), B: stock(12), C: stock(40) }, 'pe', false)), 'B C A');
});

test('a stock says where it stands in its holding only when its model has one', () => {
  assert.equal(dayOf(idea('A', 1)), '');
  assert.equal(dayOf(idea('A', 1, { day: 0, days: 20 })), 'New: buys at the next open');
  assert.equal(dayOf(idea('A', 1, { day: 4, days: 20 })), 'Day 4 of 20');
});

test('the comparison reads as a question', () => {
  assert.equal(comparison(['A', 'B']), 'Compare A and B');
  assert.equal(comparison(['A', 'B', 'C']), 'Compare A, B and C');
});

const model = (kind: 'long' | 'swing', ideas: StockIdea[]): IdeaModel => ({
  id: kind,
  kind,
  title: kind,
  hold: 20,
  what: 'What.',
  how: ['How.'],
  rating: 'Rating words.',
  weak: ['Weak.'],
  gate: '',
  ideas,
  error: '',
  evidence: [{ label: 'x', strategy: 's', error: 'not stored' }],
  paper: null,
  track: { selections: [], complete: 0 },
});

test('the desk leads with the highest rated and names only what is new', () => {
  const swing = model('swing', [idea('NEW', 10, { day: 0, days: 20 }), idea('OLD', 90, { day: 5, days: 20 })]);
  const page: Screener = { as_of: '2026-12-24', built: '', universe: '', caveats: [], models: [model('long', [idea('OLD', 80)]), swing], stocks: { OLD: stock(9) } };
  const say = sayIdeas(page, swing);
  assert.equal(say.line, 'OLD, NEW are rated highest on the swing list, from prices of 2026-12-24. New to buy at the next open: NEW.');
  assert.deepEqual(say.notes, [
    { label: 'On the list', value: '2' },
    { label: 'On both lists', value: '1' },
  ]);
  assert.match(say.facts ?? '', /OLD: 90 rated; \+80% a year; Day 5 of 20; month \+10%, P\/E 9/);
  assert.equal(sayIdeas(page, model('long', [])).line, 'The long-term model holds nothing today.');
});
