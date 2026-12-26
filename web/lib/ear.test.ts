import assert from 'node:assert/strict';
import test from 'node:test';

import { LONGEST, listener, NOBODY } from './ear.ts';
import { PAUSE } from './voice.ts';

/** When it stopped, for a loudness at each moment. */
function run(loud: (at: number) => number): [string, number] {
  const hears = listener(0);
  for (let at = 0; ; at += 60) {
    const now = hears(loud(at), at);
    if (now !== 'go') return [now, at];
  }
}

test('a question ends after a pause, not at a breath', () => {
  const [how, at] = run((t) => (t > 1000 && t < 5000 && !(t > 2500 && t < 3700) ? 0.1 : 0.002));
  assert.equal(how, 'done');
  assert.ok(at > 5000 + PAUSE - 100 && at < 5000 + PAUSE + 200, String(at));
});

test('a noisy room is not taken for speech, and speech is heard over it', () => {
  assert.deepEqual(run(() => 0.03)[0], 'nobody');
  assert.ok(run(() => 0.03)[1] <= NOBODY + 60);
  assert.equal(run((t) => (t > 1000 && t < 3000 ? 0.2 : 0.03))[0], 'done');
  assert.ok(run((t) => (Math.floor(t / 300) % 2 ? 0.2 : 0.01))[1] <= LONGEST + 60);
});
