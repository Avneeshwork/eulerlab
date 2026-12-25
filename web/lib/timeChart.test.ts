import assert from 'node:assert/strict';
import test from 'node:test';

import { heldAt, nearest, niceTicks, periodLabel, timeTicks, toPoints } from './timeChart.ts';

test('months and days are both placed on the calendar, oldest first', () => {
  const points = toPoints(['2026-10', '2026-09', '2026-11-28'], [3, 2, 4]);
  assert.deepEqual(points.map((p) => p.value), [2, 3, 4]);
  assert.equal(points[1].at, Date.UTC(2026, 9, 31));
  assert.equal(points[2].label, '28 Nov 2026');
  assert.equal(periodLabel('2026-02'), 'Feb 2026');
});

test('ticks are round numbers that cover the range', () => {
  assert.deepEqual(niceTicks(1.2, 7.8), [0, 2, 4, 6, 8]);
  assert.deepEqual(niceTicks(-3, 3, 3), [-4, -2, 0, 2, 4]);
  assert.ok(niceTicks(5, 5).length >= 2, 'a flat line still gets an axis');
});

test('a long chart is marked in years and a short one in months', () => {
  const day = (iso: string) => Date.parse(iso);
  assert.deepEqual(timeTicks(day('2020-03-01'), day('2025-03-01')).map((t) => t.label), ['2021', '2022', '2023', '2024', '2025']);
  assert.deepEqual(timeTicks(day('2026-08-15'), day('2026-12-20')).map((t) => t.label), ['Sep', 'Oct', 'Nov', 'Dec']);
});

test('the pointer finds the closest reading, a second line the last one said', () => {
  const points = [{ at: 0 }, { at: 10 }, { at: 30 }];
  assert.equal(nearest(points, 19), 1);
  assert.equal(nearest([], 5), -1);
  assert.deepEqual(heldAt(points, 29), { at: 10 });
  assert.equal(heldAt(points, -1), undefined);
});
