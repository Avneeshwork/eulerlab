import { test } from 'node:test';
import assert from 'node:assert/strict';

import { DESK, FLOOR, ROOMS, deskAt, iso, look, night } from './iso.ts';

test('the rooms fit on the floor and none stands on another', () => {
  const rooms = Object.entries(ROOMS);
  for (const [name, a] of rooms) {
    assert.ok(a.x >= 0 && a.y >= 0 && a.x + a.w <= FLOOR.x && a.y + a.d <= FLOOR.y, name);
    for (const [other, b] of rooms) {
      if (name === other) continue;
      const apart = a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.d <= b.y || b.y + b.d <= a.y;
      assert.ok(apart, `${name} stands on ${other}`);
    }
  }
});

test('desks stay in their room and keep a gap', () => {
  for (const [name, n] of [['research', 6], ['front', 5], ['operations', 4], ['checking', 1]] as const) {
    const room = ROOMS[name];
    const at = Array.from({ length: n }, (_, i) => deskAt(room, i, n)[0]);
    assert.ok(at[0] >= room.x && at[n - 1] + DESK.w <= room.x + room.w, name);
    for (let i = 1; i < n; i += 1) assert.ok(at[i] - at[i - 1] > DESK.w + 0.5, name);
  }
});

test('nearer the viewer is lower on the screen, and up is up', () => {
  assert.ok(iso(5, 5)[1] > iso(4, 4)[1]);
  assert.ok(iso(5, 5, 1)[1] < iso(5, 5)[1]);
  assert.equal(iso(3, 3)[0], 0);
});

test('a person keeps their looks, and the windows follow the clock', () => {
  assert.deepEqual(look('lab'), look('lab'));
  assert.equal(night('17:31'), false);
  assert.equal(night('23:26'), true);
});
