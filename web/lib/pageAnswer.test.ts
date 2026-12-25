import assert from 'node:assert/strict';
import test from 'node:test';

import { fromThePage } from './pageAnswer.ts';

const said = {
  line: '1 of 70 backtested strategies does better than luck would.',
  tips: ['The bar is a Sharpe of 1.55.'],
  facts: 'momentum: Sharpe 1.30\nSize effect: Sharpe 1.43',
};

test('the page answers with its own sentence, the closest first', () => {
  assert.equal(fromThePage('How many strategies beat luck?', said), said.line);
  assert.equal(fromThePage('What is the Sharpe of the size effect?', said).split('\n')[0], 'Size effect: Sharpe 1.43');
});

test('a question the page knows nothing about gets nothing, not a guess', () => {
  assert.equal(fromThePage('Why did gold fall?', said), '');
  assert.equal(fromThePage('How many strategies beat luck?', undefined), '');
});

test('one shared word is not an answer', () => {
  const today = {
    line: 'The market is calm.',
    tips: ["Trend: uptrend. Faber's rule. By convention 20% or more is a Bear market."],
    facts: 'Fear: calm. India VIX is the 30-day implied volatility of Nifty.',
  };
  for (const asked of ['Hello Tara can you tell me is market closed today', 'Is the market open?', 'Who are you?'])
    assert.equal(fromThePage(asked, today), '');
});
