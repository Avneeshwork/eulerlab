import { test } from 'node:test';
import assert from 'node:assert/strict';

import { ago, filterResults, istDay, openView } from './aiFlow.ts';

test('every old AI view name opens the view that holds it now', () => {
  assert.deepEqual(openView('inbox'), { view: 'results' });
  assert.deepEqual(openView('overview'), { view: 'results' });
  assert.deepEqual(openView('log'), { view: 'results' });
  assert.deepEqual(openView('brief'), { view: 'results', filter: 'brief' });
  assert.deepEqual(openView('content'), { view: 'content' });
  // The agent cards, the org chart and the schedule are on the desks now.
  for (const old of ['', 'live', 'team', 'research', 'ask', 'org', 'calendar', 'nonsense']) {
    assert.deepEqual(openView(old), { view: 'office' });
  }
});

test('filters split research results from agent checks', () => {
  const rows = [
    { kind: 'batch', pipeline: true },
    { kind: 'verdict', pipeline: true },
    { kind: 'paper', pipeline: true },
    { kind: 'check', pipeline: false },
    { kind: 'brief', pipeline: false },
  ];
  assert.equal(filterResults(rows, 'research').length, 3);
  assert.deepEqual(
    filterResults(rows, 'verdicts').map((r) => r.kind),
    ['verdict', 'paper'],
  );
  assert.deepEqual(
    filterResults(rows, 'checks').map((r) => r.kind),
    ['check'],
  );
  assert.deepEqual(
    filterResults(rows, 'brief').map((r) => r.kind),
    ['brief'],
  );
  assert.equal(filterResults(rows, 'all').length, 5);
});

test('the IST day turns over at 18:30 UTC', () => {
  assert.equal(istDay('2026-11-07T18:29:00+00:00'), '2026-11-07');
  assert.equal(istDay('2026-11-07T18:30:00+00:00'), '2026-11-08');
  assert.equal(istDay('bad'), '');
});

test('ago reads in seconds, minutes, hours and days', () => {
  const now = Date.parse('2026-11-07T15:00:00Z');
  assert.equal(ago('2026-11-07T14:59:30Z', now), '30 s ago');
  assert.equal(ago('2026-11-07T14:30:00Z', now), '30 min ago');
  assert.equal(ago('2026-11-07T12:00:00Z', now), '3 h ago');
  assert.equal(ago('2026-11-05T15:00:00Z', now), '2 d ago');
  assert.equal(ago('', now), '');
});
