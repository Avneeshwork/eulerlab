/**
 * What is drawn on each symbol, kept in this browser. One set per symbol, on
 * every timeframe and every chart that shows it: a line added on one chart
 * appears on the others at once.
 */

import type { Drawing, DrawingKind, DrawingManager, DrawingStyle } from 'lightweight-charts-drawing';

const books = new Map<string, Set<DrawingBook>>();
const storageKey = (key: string) => `eulerlab.draw.${key}`;
/** Drawn across the whole width, so their time does not have to be on the chart. */
const TIMELESS: DrawingKind[] = ['horizontal-line'];
/** A drag reports every movement; it is saved, and undone, as one change. */
const SETTLE_MS = 150;
const UNDO = 50;

type Saved = Pick<Drawing, 'id' | 'kind'> & { points: { time: number; price: number }[]; style?: DrawingStyle };

/** Lines saved before the drawing library (ADR-242), as the library stores them. */
export function convertOld(saved: unknown, now: number): Saved[] {
  if (!Array.isArray(saved)) return [];
  const at = (stamp: unknown) => (typeof stamp === 'number' ? stamp : Date.parse(`${String(stamp)}T00:00:00Z`) / 1000);
  type Old = { kind: string; price: number; time: unknown; t1: unknown; p1: number; t2: unknown; p2: number };
  return (saved as Old[]).flatMap((old, i): Saved[] => {
    const id = `old-${i}`;
    if (old.kind === 'hline') return [{ id, kind: 'horizontal-line', points: [{ time: now, price: old.price }] }];
    if (old.kind === 'vline') return [{ id, kind: 'vertical-line', points: [{ time: at(old.time), price: 0 }] }];
    if (old.kind === 'trend')
      return [{ id, kind: 'trend-line', points: [{ time: at(old.t1), price: old.p1 }, { time: at(old.t2), price: old.p2 }] }];
    return [];
  });
}

export type BookState = { count: number; undo: boolean; redo: boolean };

/** Split off drawings that start before the chart's first candle. The library
 *  would guess where that is, and a guessed trend line is a wrong one. */
export function placeable(all: Saved[], first: number): { shown: Saved[]; aside: Saved[] } {
  const fits = (d: Saved) => TIMELESS.includes(d.kind) || d.points.every((p) => p.time >= first);
  return { shown: all.filter(fits), aside: all.filter((d) => !fits(d)) };
}

/** `oldKey` is where the same symbol's lines were kept before. */
function read(key: string, oldKey: string): string {
  try {
    const saved = window.localStorage.getItem(storageKey(key));
    if (saved) return saved;
    const old: unknown = JSON.parse(window.localStorage.getItem(`eulerlab.drawings.${oldKey}`) ?? '[]');
    return JSON.stringify(convertOld(old, Math.floor(Date.now() / 1000)));
  } catch {
    return '[]'; // storage blocked: drawings last for this view only
  }
}

/** One chart's drawings: saved, undone, and matched with other charts. */
export class DrawingBook {
  private aside: Saved[] = [];
  private now: string;
  private back: string[] = [];
  private ahead: string[] = [];
  private loading = false;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private typing = false;

  private manager: DrawingManager;
  private key: string;
  /** The chart's earliest candle. */
  private first: number;
  private onChange: (state: BookState) => void;

  constructor(manager: DrawingManager, key: string, oldKey: string, first: number, onChange: (state: BookState) => void) {
    this.manager = manager;
    this.key = key;
    this.first = first;
    this.onChange = onChange;
    this.now = read(key, oldKey);
    this.put();
    manager.on('change', () => {
      if (this.loading) return;
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.settle(), SETTLE_MS);
    });
    const set = books.get(key) ?? new Set();
    books.set(key, set.add(this));
  }

  close() {
    this.typing = false;
    this.settle();
    books.get(this.key)?.delete(this);
  }

  /** Words are being typed: the drawing and its text are saved as one change. */
  setTyping(on: boolean) {
    this.typing = on;
    if (!on) this.timer = setTimeout(() => this.settle(), SETTLE_MS);
  }

  /** More history arrived, so more drawings may fit. */
  startsAt(first: number) {
    if (first === this.first) return;
    this.settle();
    this.first = first;
    if (this.aside.length || this.manager.drawings().length) this.put();
  }

  undo() {
    this.settle();
    this.step(this.back, this.ahead);
  }

  redo() {
    this.settle();
    this.step(this.ahead, this.back);
  }

  /** The earliest time any shown drawing needs on the chart. */
  earliest(): number {
    const { shown } = placeable(JSON.parse(this.now) as Saved[], this.first);
    return Math.min(Infinity, ...shown.filter((d) => !TIMELESS.includes(d.kind)).flatMap((d) => d.points.map((p) => p.time)));
  }

  private step(from: string[], to: string[]) {
    const json = from.pop();
    if (json === undefined) return;
    to.push(this.now);
    this.now = json;
    this.put();
    this.share();
  }

  /** Take in what the user just drew. */
  private settle() {
    clearTimeout(this.timer);
    this.timer = undefined;
    if (this.typing) return;
    const json = JSON.stringify([...this.aside, ...this.manager.drawings()]);
    if (json === this.now) return;
    this.back = [...this.back.slice(1 - UNDO), this.now];
    this.ahead = [];
    this.now = json;
    this.tell();
    this.share();
  }

  private share() {
    try {
      window.localStorage.setItem(storageKey(this.key), this.now);
    } catch {
      /* not remembered */
    }
    for (const book of books.get(this.key) ?? []) if (book !== this) book.receive(this.now);
  }

  private receive(json: string) {
    clearTimeout(this.timer);
    this.timer = undefined;
    this.now = json;
    this.put();
  }

  private put() {
    let all: Saved[] = [];
    try {
      all = JSON.parse(this.now) as Saved[];
    } catch {
      /* unreadable: start clean */
    }
    const { shown, aside } = placeable(all, this.first);
    this.aside = aside;
    this.loading = true;
    this.manager.importJSON(shown);
    this.loading = false;
    // The library fills in styles and upgrades old shapes. That is not an edit.
    this.now = JSON.stringify([...aside, ...this.manager.drawings()]);
    this.tell();
  }

  private tell() {
    this.onChange({ count: this.manager.drawings().length, undo: this.back.length > 0, redo: this.ahead.length > 0 });
  }
}
