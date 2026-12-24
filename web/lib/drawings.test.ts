import test from 'node:test';
import assert from 'node:assert/strict';
import { convertOld, DrawingBook, placeable } from './drawings.ts';

const store = new Map<string, string>();
(globalThis as Record<string, unknown>).window = {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) },
};

/** Enough of the drawing library to hold a list. */
class FakeManager {
  list: object[] = [];
  heard: (() => void)[] = [];
  on(_: string, cb: () => void) { this.heard.push(cb); }
  drawings() { return this.list; }
  importJSON(list: object[]) { this.list = list; this.heard.forEach((cb) => cb()); }
  draw(d: object) { this.list = [...this.list, d]; this.heard.forEach((cb) => cb()); }
}
const book = (manager: FakeManager, key: string, first = 0) =>
  new DrawingBook(manager as unknown as ConstructorParameters<typeof DrawingBook>[0], key, `old.${key}`, first, () => undefined);
const line = (id: string, time: number) => ({ id, kind: 'trend-line', points: [{ time, price: 1 }, { time: time + 60, price: 2 }] });

test('lines saved by the old tools still open', () => {
  const day = Date.parse('2026-01-02T00:00:00Z') / 1000;
  const out = convertOld([
    { kind: 'hline', price: 100 },
    { kind: 'vline', time: '2026-01-02' },
    { kind: 'trend', t1: '2026-01-02', p1: 1, t2: day + 60, p2: 2 },
    { kind: 'unknown' },
  ], 5);
  assert.deepEqual(out.map((d) => [d.kind, d.points]), [
    ['horizontal-line', [{ time: 5, price: 100 }]],
    ['vertical-line', [{ time: day, price: 0 }]],
    ['trend-line', [{ time: day, price: 1 }, { time: day + 60, price: 2 }]],
  ]);
});

test('a drawing from before the first candle is kept but not guessed at', () => {
  const level = { id: 'h', kind: 'horizontal-line' as const, points: [{ time: 1, price: 5 }] };
  const old = { ...line('a', 10), kind: 'trend-line' as const };
  const { shown, aside } = placeable([level, old], 100);
  assert.deepEqual([shown, aside], [[level], [old]]);

  store.set('eulerlab.draw.S', JSON.stringify([old]));
  const manager = new FakeManager();
  const b = book(manager, 'S', 100);
  manager.draw(line('new', 200));
  b.close();
  assert.deepEqual(JSON.parse(store.get('eulerlab.draw.S') as string).map((d: { id: string }) => d.id), ['a', 'new']);
});

test('two charts of one symbol share drawings, and undo steps back', () => {
  const a = new FakeManager();
  const b = new FakeManager();
  const first = book(a, 'T');
  const second = book(b, 'T');
  a.draw(line('one', 1));
  first.undo(); // takes in the pending drawing first, then removes it
  assert.deepEqual([a.list.length, b.list.length], [0, 0]);
  first.redo();
  assert.deepEqual([a.list.length, b.list.length], [1, 1]);
  first.close();
  second.close();
});
