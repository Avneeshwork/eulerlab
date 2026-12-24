import { test } from 'node:test';
import assert from 'node:assert/strict';

import { clock, conversation, dayBounds, newFolders, nextMark, place, rupees, STATES } from './office.ts';

test('no two states share a word, so colour is never the only sign', () => {
  const words = Object.values(STATES).map((s) => s.word);
  assert.equal(new Set(words).size, words.length);
});

test('opening the page walks no folder; a new record walks one', () => {
  const day = [
    { id: 'a', from: 'research', to: 'ceo' },
    { id: 'b', from: 'lab', to: 'head_research' },
  ];
  assert.deepEqual(newFolders(null, day), []);
  assert.deepEqual(newFolders(new Set(['a', 'b']), day), []);
  assert.deepEqual(
    newFolders(new Set(['a']), day).map((f) => f.id),
    ['b'],
  );
});

test('times are shown in IST', () => {
  assert.equal(clock('2026-12-24T17:09:14+00:00'), '22:39');
  assert.equal(clock(''), '');
  const [start, end] = dayBounds('2026-12-14');
  assert.equal(new Date(start).toISOString(), '2026-12-13T18:30:00.000Z');
  assert.equal(clock(new Date(end).toISOString()), '23:59');
});

test('the replay steps from one event to the next and stops at the last', () => {
  const marks = ['2026-12-14T03:30:00+00:00', '2026-12-14T05:00:00+00:00'];
  assert.equal(nextMark(marks, '2026-12-14T00:00:00Z'), marks[0]);
  assert.equal(nextMark(marks, marks[0]), marks[1]);
  assert.equal(nextMark(marks, marks[1]), '');
});

test('names and money read as words', () => {
  const titles = new Map([['lab', 'Idea lab']]);
  assert.equal(place('ceo', titles), 'You');
  assert.equal(place('lab', titles), 'Idea lab');
  assert.equal(place('gone_agent', titles), 'gone agent');
  assert.equal(rupees(0), '₹0');
  assert.equal(rupees(0.4), 'under ₹1');
});

test('questions, answers and instructions read as one conversation', () => {
  const lines = conversation(
    [
      { id: 'q', at: '2026-12-24T10:00:00.100+00:00', by: 'ceo', text: 'Well?', how: '' },
      { id: 'a', at: '2026-12-24T10:00:02.000+00:00', by: 'lab', text: 'One passed.', how: 'model' },
    ],
    [{ id: 'n', at: '2026-12-24T10:00:01+00:00', text: 'Only banks', read_at: '' }],
  );
  assert.deepEqual(
    lines.map((l) => [l.id, l.mine, l.instruction]),
    [
      ['q', true, false],
      ['n', true, true],
      ['a', false, false],
    ],
  );
});
