import assert from 'node:assert/strict';
import { test } from 'node:test';

import { captionAt, captions } from './film.ts';
import type { ReelShot } from './film.ts';
import { blink, sounds, voiceOf } from './speech.ts';

const shot = (say: string, mouth: number[], frames = mouth.length + 15): ReelShot => ({
  say, mouth, frames, scene: 'presenter', gesture: 'talk', shape: 'calm', title: '', labels: [], voiced: mouth.length > 0, take: '', chapter: '',
});

test('a word is read as the shapes a mouth makes', () => {
  assert.deepEqual(sounds('mob').map((s) => s[3]), [1, 0, 1], 'lips meet on M and B');
  assert.ok(sounds('who').every((s) => s[1] < 0.2) && sounds('see')[1][1] > 0.5, 'round for O, wide for E');
  assert.equal(sounds('make').length, 3, 'the last E is silent');
  assert.ok(sounds('50%').length > 10, 'numbers are spoken too');
  assert.deepEqual(sounds('...'), []);
});

test('sounds land where the voice has them', () => {
  // "Ma" said, a pause of 20 frames, then "ma" again.
  const ma = [0.2, 0.3, 0.9, 1, 1, 0.8];
  const v = voiceOf(shot('Ma. Ma.', [...ma, ...Array(20).fill(0), ...ma]), 30, 0);
  assert.ok(v.lips(0).shut > 0.4 && v.lips(3).open > 0.5);
  assert.deepEqual(v.lips(15), { open: 0, wide: 0, teeth: 0, shut: 0 }, 'at rest in the pause');
  assert.ok(v.lips(29).open > 0.5 && v.lips(60).open === 0);
  assert.ok(v.part(4) < 0.5 && v.part(15) < 0.5 && v.part(28) >= 0.5, 'the second word starts after the pause');
});

test('the caption follows the voice, and never runs backwards', () => {
  const say = 'Think of rolling dice, then stop.';
  for (const mouth of [[], Array.from({ length: 80 }, (_, i) => Math.abs(Math.sin(i / 3)))]) {
    const s = shot(say, mouth, 95);
    const v = voiceOf(s, 30, 0.15);
    let last = 0;
    for (let f = 0; f < s.frames; f += 1) {
      assert.ok(v.part(f) >= last && v.part(f) < 1);
      last = v.part(f);
    }
    const end = captionAt(captions(say), last);
    assert.equal(end?.caption.words[end.word], 'stop.');
  }
});

test('a line said too fast, or empty, still has a face and hands', () => {
  for (const s of [shot('Extraordinarily complicated misunderstandings', [0.5, 0.6]), shot('', []), shot('…', [0, 0, 0])]) {
    const v = voiceOf(s, 30, 0.15);
    for (let f = 0; f < s.frames; f += 1) {
      assert.ok([...Object.values(v.lips(f)), ...Object.values(v.face(f)), v.beat(f), v.part(f), v.hands(f).since].every(Number.isFinite));
    }
  }
});

test('the face fits the words, and hands change with them', () => {
  const v = voiceOf(shot('Everything looks simple and clear today. Then a crash takes the lot, and many people lose.', [], 200), 30, 0.15);
  assert.ok(v.face(30).smile > 0 && v.face(150).smile < 0 && v.face(150).worry > 0.5);
  const poses = new Set(Array.from({ length: 200 }, (_, f) => v.hands(f).to));
  assert.ok(poses.size >= 3 && v.hands(199).to === 'rest');
});

test('eyes blink, and are mostly open', () => {
  const open = Array.from({ length: 1800 }, (_, i) => blink(i / 30));
  const shut = open.filter((x) => x < 0.4).length;
  assert.ok(shut > 15 && shut < 150 && open.every((x) => x >= 0 && x <= 1));
});
