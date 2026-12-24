import { test } from 'node:test';
import assert from 'node:assert/strict';

import { DESK, FLOOR, PLANTS, PROPS, ROOMS, YOURS, blocks, deskAt, look, night, spots } from './floorPlan.ts';
import type { Point } from './floorPlan.ts';
import { Walk } from './walk.ts';

const SEATS = { front: 6, research: 6, checking: 1, risk: 1, operations: 4, portfolio: 2 };
const DESKS: Point[] = [
  YOURS,
  ...Object.entries(SEATS).flatMap(([id, n]) => Array.from({ length: n }, (_, i) => deskAt(ROOMS[id], i, n))),
];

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
  for (const [name, n] of [['research', 6], ['front', 6], ['operations', 4], ['checking', 1]] as const) {
    const room = ROOMS[name];
    const at = Array.from({ length: n }, (_, i) => deskAt(room, i, n)[0]);
    assert.ok(at[0] >= room.x && at[n - 1] + DESK.w <= room.x + room.w, name);
    for (let i = 1; i < n; i += 1) assert.ok(at[i] - at[i - 1] > DESK.w + 0.5, name);
  }
});

test('the furniture stands in one room and off the desks', () => {
  for (const p of [...Object.values(PROPS), ...PLANTS.map(([x, y]) => ({ x, y, w: 0.5, d: 0.5 }))]) {
    const inside = Object.values(ROOMS).filter((r) => p.x >= r.x && p.y >= r.y && p.x + p.w <= r.x + r.w && p.y + p.d <= r.y + r.d);
    assert.equal(inside.length, 1, JSON.stringify(p));
    for (const [x, y] of DESKS) {
      const apart = p.x + p.w <= x || x + DESK.w <= p.x || p.y + p.d <= y - 0.72 || y + DESK.d <= p.y;
      assert.ok(apart, `${JSON.stringify(p)} stands on the desk at ${x}, ${y}`);
    }
  }
});

test('everyone can walk from their desk to every other desk and the safe, through nothing', () => {
  const walk = new Walk(blocks(DESKS), FLOOR);
  const ends: Point[] = [...DESKS.map((d) => spots(d).visitor), [18.4, 7.7]];
  for (const desk of DESKS) {
    const { up } = spots(desk);
    assert.ok(walk.free(...up), `no room to stand up at ${desk}`);
    for (const end of ends) {
      assert.ok(walk.free(...end), `no room to stop at ${end}`);
      const way = walk.route(up, end);
      assert.ok(way.length >= 2, `no way from ${desk} to ${end}`);
      for (let i = 1; i < way.length; i += 1) {
        for (let k = 0; k <= 10; k += 1) {
          const [x, y] = [0, 1].map((j) => way[i - 1][j] + ((way[i][j] - way[i - 1][j]) * k) / 10);
          assert.ok(walk.free(x, y), `walks into something at ${x}, ${y}`);
        }
      }
    }
  }
});

test('a person keeps their looks, and the windows follow the clock', () => {
  assert.deepEqual(look('lab'), look('lab'));
  assert.equal(night('17:31'), false);
  assert.equal(night('23:26'), true);
});
