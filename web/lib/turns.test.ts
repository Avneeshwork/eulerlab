import test from 'node:test';
import assert from 'node:assert/strict';
import { leaveTurns, takeTurn } from './turns.ts';

test('two charts draw a frame, in turn, and none is starved', () => {
  let frame: (() => void) | null = null;
  const view = { requestAnimationFrame: (cb: () => void) => { frame = cb; return 1; } } as unknown as Window;
  const next = () => { const cb = frame; frame = null; cb?.(); };
  const drew: string[] = [];
  const left: Record<string, number> = { a: 2, b: 1, c: 1 };
  const jobs = Object.keys(left).map((name) => () => { drew.push(name); left[name] -= 1; return left[name] > 0; });
  jobs.forEach((job) => takeTurn(view, job));
  takeTurn(view, jobs[0]); // already waiting
  next();
  assert.deepEqual(drew, ['a', 'b']);
  next();
  assert.deepEqual(drew, ['a', 'b', 'c', 'a']);
  assert.equal(frame, null); // nothing left: no idle loop

  takeTurn(view, jobs[1]);
  leaveTurns(jobs[1]);
  next();
  assert.equal(drew.length, 4);
});
