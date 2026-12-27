import assert from 'node:assert/strict';
import { test } from 'node:test';

import { OWN_SCENES, SCENES, candles, captionAt, captions, chapters, pasted, plainReel, shotAt, total } from './film.ts';
import type { Reel, ReelShot, Shape } from './film.ts';

const shot = (frames: number, more: Partial<ReelShot> = {}): ReelShot => ({
  scene: 'presenter', gesture: 'talk', shape: 'rise', title: '', labels: [], say: 'One two.', frames, voiced: false, take: '', mouth: [], chapter: '', ...more,
});
const reel: Reel = { fps: 30, lead: 0.15, title: '', wide: false, style: 'flat', captions: true, pictures: 1, shots: [shot(30), shot(60), shot(10)] };

test('every frame belongs to one shot, and the last one holds at the end', () => {
  assert.equal(total(reel), 100);
  assert.deepEqual(shotAt(reel, 0), { index: 0, into: 0 });
  assert.deepEqual(shotAt(reel, 30), { index: 1, into: 0 });
  assert.deepEqual(shotAt(reel, 89), { index: 1, into: 59 });
  assert.deepEqual(shotAt(reel, 500), { index: 2, into: 9 });
});

test('a style that cannot draw one of the creator’s scenes gets a plain one, with the same words and length', () => {
  const his = { ...reel, shots: (Object.keys(OWN_SCENES) as ReelShot['scene'][]).map((scene, i) => shot(30 + i, { scene, say: `Line ${i}.` })) };
  const plain = plainReel(his);
  assert.ok(plain.shots.every((s) => s.scene in SCENES));
  assert.deepEqual(plain.shots.map((s) => [s.say, s.frames]), his.shots.map((s) => [s.say, s.frames]));
  assert.equal(plainReel(reel).shots[0], reel.shots[0]);
});

test('chapters start where their first line does, with the opening at nought', () => {
  const long: Reel = { ...reel, wide: true, shots: [shot(60), shot(30, { chapter: 'Costs' }), shot(30, { chapter: 'Costs' }), shot(30, { chapter: 'Luck' }), shot(30)] };
  assert.deepEqual(chapters(long), [{ name: 'Introduction', at: 0 }, { name: 'Costs', at: 2 }, { name: 'Luck', at: 4 }]);
  assert.deepEqual(chapters(reel), []);
  const paced: Reel = { ...long, shots: [shot(330), shot(90, { chapter: 'Costs' }), shot(330, { chapter: 'Luck' }), shot(330, { chapter: 'Rules' }), shot(60, { chapter: 'End' })] };
  assert.deepEqual(pasted(paced).map((c) => [c.name, c.at]), [['Introduction', 0], ['Costs', 11], ['Rules', 25]]);
});

test('captions keep every word in order, end at full stops and cover the whole line', () => {
  const say = 'We write the rule down first. We count every test, and check it on days it has never seen.';
  const all = captions(say);
  assert.equal(all.flatMap((c) => c.words).join(' '), say);
  assert.ok(all.every((c) => c.words.join(' ').length <= 29));
  assert.ok(all.some((c) => c.words[c.words.length - 1] === 'first.'));
  assert.equal(all[0].from, 0);
  assert.ok(Math.abs(all[all.length - 1].to - 1) < 1e-9);
  assert.equal(captionAt(all, 0)?.word, 0);
  const end = captionAt(all, 0.9999);
  assert.equal(end?.caption.words[end.word], 'seen.');
  assert.equal(captionAt([], 0.5), null);
});

test('made-up candles stay inside the chart and are the same every time', () => {
  for (const shape of ['rise', 'fall', 'calm', 'wild', 'gap', 'spike'] as Shape[]) {
    const dice = () => {
      let n = 5;
      return () => (n = (n * 16807) % 2147483647) / 2147483647;
    };
    const rows = candles(shape, 15, dice());
    assert.deepEqual(rows, candles(shape, 15, dice()));
    for (const [open, high, low, close] of rows) {
      assert.ok(low >= -1e-9 && high <= 1 + 1e-9 && high >= Math.max(open, close) && low <= Math.min(open, close));
    }
    if (shape === 'rise') assert.ok(rows[14][3] > rows[0][0] + 0.5);
  }
});
