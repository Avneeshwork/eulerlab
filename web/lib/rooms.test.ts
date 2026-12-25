import assert from 'node:assert/strict';
import test from 'node:test';

import { HOSTS, MOVED, ROOMS_NAV, marketHours, whereIs } from './rooms.ts';

test('every address in the bar is there once, and every page knows its room', () => {
  const all = ROOMS_NAV.flatMap((r) => r.pages.map((p) => p.hash));
  assert.equal(new Set(all).size, all.length);
  for (const hash of all) {
    const [page, rest] = hash.split('/');
    assert.equal(whereIs(page, rest).page.hash, hash);
    assert.ok(HOSTS[page], `nobody sits on ${page}`);
  }
});

test('a page inside another keeps its room lit', () => {
  assert.equal(whereIs('report', 'x').page.hash, 'strategies');
  assert.equal(whereIs('deployment', 'paper-x').room.id, 'portfolio');
  assert.equal(whereIs('research', '2401.1').page.hash, 'research');
  assert.equal(whereIs('nonsense').room.id, 'today');
  assert.equal(whereIs('settings', 'data').page.label, 'Data');
});

test('an address that moved opens a page that exists', () => {
  for (const to of Object.values(MOVED)) {
    const [page, rest] = to.split('/');
    assert.equal(whereIs(page, rest).page.hash, to);
  }
});

test('market hours come from the Indian clock', () => {
  const at = (iso: string) => marketHours(Date.parse(iso));
  assert.deepEqual(at('2026-12-24T03:45:00Z'), { open: true, line: 'Market hours, 6 h 15 min left' });
  assert.equal(at('2026-12-24T03:15:00Z').line, 'Market hours start in 30 min');
  assert.equal(at('2026-12-24T10:00:00Z').open, false);
  assert.equal(at('2026-12-26T06:00:00Z').line, 'After market hours');
});
