import test, { mock } from 'node:test';
import assert from 'node:assert/strict';

class FakeSource {
  static CLOSED = 2;
  static OPEN = 1;
  static all: FakeSource[] = [];
  readyState = 0;
  onopen?: () => void;
  onerror?: () => void;
  heard: Record<string, (event: { data: string }) => void> = {};
  url: string;
  constructor(url: string) {
    this.url = decodeURIComponent(url);
    FakeSource.all.push(this);
  }
  addEventListener(name: string, fn: (event: { data: string }) => void) { this.heard[name] = fn; }
  close() { this.readyState = 2; }
  up() { this.readyState = 1; this.onopen?.(); }
  ticks(...ticks: object[]) { this.heard.ticks({ data: JSON.stringify(ticks) }); }
}
(globalThis as Record<string, unknown>).EventSource = FakeSource;
const { follow } = await import('./liveStream.ts');
mock.timers.enable({ apis: ['setTimeout', 'Date'] });
const wait = (ms: number) => mock.timers.tick(ms);
const watcher = () => {
  const seen: number[] = [];
  const log = { seen, opens: 0, ups: [] as boolean[] };
  return { log, listener: { onTicks: (t: { p: number }[]) => seen.push(...t.map((x) => x.p)), onOpen: () => { log.opens += 1; }, onStatus: (_: unknown, up: boolean) => log.ups.push(up) } };
};

test('charts share one stream; a new symbol joins without a gap or a repeat', () => {
  const a = watcher();
  const b = watcher();
  const c = watcher();
  const stop = [follow('X:A', a.listener), follow('X:B', b.listener)];
  wait(50);
  assert.deepEqual(FakeSource.all.map((s) => s.url), ['/api/live/stream?keys=X:A,X:B']);
  const [first] = FakeSource.all;
  first.up();
  first.ticks({ k: 'X:A', p: 1, r: 1 }, { k: 'X:B', p: 5, r: 2 });
  assert.deepEqual([a.log.seen, b.log.seen, a.log.opens], [[1], [5], 1]);

  // A second chart on a symbol already streaming starts at once, with no new stream.
  stop.push(follow('X:A', c.listener));
  wait(50);
  assert.deepEqual([c.log.seen, FakeSource.all.length], [[1], 1]);

  // A new symbol opens a second stream; the first runs until that one is up.
  stop.push(follow('X:C', watcher().listener));
  wait(50);
  const second = FakeSource.all[1];
  assert.equal(second.url, '/api/live/stream?keys=X:A,X:B,X:C');
  first.ticks({ k: 'X:A', p: 2, r: 3 });
  second.up();
  assert.equal(first.readyState, 2);
  second.ticks({ k: 'X:A', p: 2, r: 3 }, { k: 'X:A', p: 3, r: 4 });
  assert.deepEqual([a.log.seen, a.log.opens], [[1, 2, 3], 1]);

  // A dropped line is reported, and coming back asks for the missed candles.
  second.onerror?.();
  assert.equal(a.log.ups.at(-1), false);
  second.up();
  assert.deepEqual([a.log.ups.at(-1), a.log.opens], [true, 2]);
  // Nobody watching: the stream closes, but only after a minute.
  stop.forEach((end) => end());
  wait(59_000);
  assert.equal(second.readyState, 1);
  wait(2_000);
  assert.equal(second.readyState, 2);
});
