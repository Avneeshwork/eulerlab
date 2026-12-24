import { test } from 'node:test';
import assert from 'node:assert/strict';

import { first, posts, size } from './content.ts';

test('a thread is counted by post, a script by how long it takes to say', () => {
  const thread = '1/2 One.\n\n2/2 Second one.\n';
  assert.deepEqual(posts(thread), ['1/2 One.', '2/2 Second one.']);
  assert.equal(size(thread, 'thread'), '2 posts, longest 15 of 280');
  assert.equal(size('', 'thread'), '0 posts, longest 0 of 280');
  assert.equal(size('a '.repeat(150), 'script'), '150 words, about 60 seconds aloud');
  assert.equal(size('three plain words', 'post'), '3 words');
});

test('the draft that waits for you opens first', () => {
  const a = { id: 'a', state: 'posted' as const };
  const b = { id: 'b', state: 'waiting' as const };
  assert.equal(first([a, b]), 'b');
  assert.equal(first([a]), 'a');
  assert.equal(first([]), '');
});
