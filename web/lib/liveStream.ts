/**
 * One stream of live prices for the whole page, shared by every chart and
 * watchlist row (ADR-244).
 *
 * A browser opens at most six connections to one server, so a stream per chart
 * would leave a six-chart screen unable to load anything else. This keeps one,
 * asks it for every symbol in use, and hands each price to whoever wants it.
 */

import type { FeedStatus, LiveTick } from './live.ts';

export type Listener = {
  onTicks: (ticks: LiveTick[]) => void;
  /** The stream (re)opened for this symbol. Prices in the gap were missed. */
  onOpen?: () => void;
  onStatus?: (status: FeedStatus | undefined, lineUp: boolean) => void;
};

/** Long enough to gather a screenful of charts opening together. */
const GATHER_MS = 30;
/** Symbols nobody shows any more are dropped lazily: going back is common. */
const DROP_MS = 60_000;
const RETRY_MS = 3000;

const listeners = new Map<string, Set<Listener>>();
const newest = new Map<string, LiveTick>();
const statuses = new Map<string, FeedStatus>();
const orderWatchers = new Set<() => void>();
let source: EventSource | null = null;
let asked = new Set<string>();
/** The symbols the open stream is delivering; empty while there is none. */
let live = new Set<string>();
let lineUp = true;
let timer: ReturnType<typeof setTimeout> | undefined;
let dueAt = Infinity;

/** Runs when the paper order book changes, and when the stream (re)opens. */
export function onOrders(run: () => void): () => void {
  orderWatchers.add(run);
  return () => void orderWatchers.delete(run);
}

function tell(keys: Iterable<string>, what: (listener: Listener, key: string) => void) {
  for (const key of keys) for (const listener of [...(listeners.get(key) ?? [])]) what(listener, key);
}

function later(ms: number) {
  if (Date.now() + ms >= dueAt) return;
  clearTimeout(timer);
  dueAt = Date.now() + ms;
  timer = setTimeout(() => {
    dueAt = Infinity;
    open();
  }, ms);
}

function open() {
  const keys = new Set(listeners.keys());
  if (source && source.readyState !== EventSource.CLOSED && keys.size === asked.size && [...keys].every((k) => asked.has(k))) return;
  const old = source;
  asked = keys;
  if (!keys.size) {
    old?.close();
    source = null;
    live = new Set();
    newest.clear();
    statuses.clear();
    return;
  }
  const next = new EventSource(`/api/live/stream?keys=${encodeURIComponent([...keys].join(','))}`);
  source = next;
  next.onopen = () => {
    if (source !== next) return next.close();
    // The old stream runs until the new one is up, so no chart misses a price.
    old?.close();
    const fresh = [...keys].filter((key) => !live.has(key));
    live = keys;
    lineUp = true;
    tell(keys, (l, key) => l.onStatus?.(statuses.get(key), true));
    tell(fresh, (l) => l.onOpen?.());
  };
  next.onerror = () => {
    if (source !== next) return;
    if (live !== keys && old && old.readyState === EventSource.OPEN) old.close();
    live = new Set();
    lineUp = false;
    tell(keys, (l, key) => l.onStatus?.(statuses.get(key), false));
    // The browser retries a dropped line by itself, but gives up for good on an
    // error page, which is what the proxy sends while the API restarts.
    if (next.readyState === EventSource.CLOSED) later(RETRY_MS);
  };
  next.addEventListener('status', (event) => {
    const all = JSON.parse((event as MessageEvent<string>).data) as Record<string, FeedStatus>;
    for (const [key, status] of Object.entries(all)) statuses.set(key, status);
    tell(Object.keys(all), (l, key) => l.onStatus?.(all[key], lineUp));
  });
  next.addEventListener('orders', () => orderWatchers.forEach((run) => run()));
  next.addEventListener('ticks', (event) => take(JSON.parse((event as MessageEvent<string>).data) as LiveTick[]));
}

function take(ticks: LiveTick[]) {
  const by = new Map<string, LiveTick[]>();
  for (const tick of ticks) {
    // A new stream starts by repeating the newest price, and two streams overlap
    // for a moment. Counting a trade twice would double its volume.
    if (tick.r <= (newest.get(tick.k)?.r ?? 0)) continue;
    newest.set(tick.k, tick);
    const list = by.get(tick.k);
    if (list) list.push(tick);
    else by.set(tick.k, [tick]);
  }
  tell(by.keys(), (l, key) => l.onTicks(by.get(key) as LiveTick[]));
}

/** Follow one symbol. Returns how to stop. */
export function follow(key: string, listener: Listener): () => void {
  const set = listeners.get(key);
  if (set) set.add(listener);
  else listeners.set(key, new Set([listener]));
  if (asked.has(key)) {
    // Already streaming for another chart: start from what is known.
    listener.onStatus?.(statuses.get(key), lineUp);
    const tick = newest.get(key);
    if (tick) listener.onTicks([tick]);
  } else later(GATHER_MS);
  return () => {
    const left = listeners.get(key);
    left?.delete(listener);
    if (left && !left.size) {
      listeners.delete(key);
      later(DROP_MS);
    }
  };
}
