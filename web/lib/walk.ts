/**
 * Finding a way through the office (ADR-246): the floor as small squares, the shortest
 * path between two of them (A*), and the path pulled straight where nothing is in the
 * way. Agents carrying a folder and you, walking around, use the same floor.
 */

import type { Area, Point } from './floorPlan';

const CELL = 0.2;
/** Half a person's shoulders. */
const BODY = 0.2;

export class Walk {
  private readonly blocks: Area[];
  private readonly size: { x: number; y: number };
  private readonly across: number;
  private readonly down: number;
  private readonly shut: Uint8Array;

  constructor(blocks: Area[], size: { x: number; y: number }) {
    this.blocks = blocks;
    this.size = size;
    this.across = Math.round(size.x / CELL);
    this.down = Math.round(size.y / CELL);
    this.shut = new Uint8Array(this.across * this.down);
    for (let i = 0; i < this.shut.length; i += 1) this.shut[i] = this.free(...this.middle(i)) ? 0 : 1;
  }

  /** Whether somebody can stand here. */
  free(x: number, y: number): boolean {
    if (x < BODY || y < BODY || x > this.size.x - BODY || y > this.size.y - BODY) return false;
    return !this.blocks.some((b) => x > b.x - BODY && x < b.x + b.w + BODY && y > b.y - BODY && y < b.y + b.d + BODY);
  }

  /** The corners to walk, from the first point to the last. Empty when there is no way. */
  route(from: Point, to: Point): Point[] {
    const start = this.nearest(from);
    const end = this.nearest(to);
    if (start < 0 || end < 0) return [];
    const cost = new Float32Array(this.shut.length).fill(Infinity);
    const came = new Int32Array(this.shut.length).fill(-1);
    const open: [number, number][] = [[0, start]];
    cost[start] = 0;
    const [ex, ey] = [end % this.across, Math.floor(end / this.across)];
    while (open.length > 0) {
      const at = pop(open);
      if (at === end) break;
      const [cx, cy] = [at % this.across, Math.floor(at / this.across)];
      for (const [dx, dy] of STEPS) {
        const [nx, ny] = [cx + dx, cy + dy];
        if (nx < 0 || ny < 0 || nx >= this.across || ny >= this.down) continue;
        const next = ny * this.across + nx;
        // No cutting a corner between two shut squares.
        if (this.shut[next] || this.shut[cy * this.across + nx] || this.shut[ny * this.across + cx]) continue;
        const so = cost[at] + Math.hypot(dx, dy);
        if (so >= cost[next]) continue;
        cost[next] = so;
        came[next] = at;
        push(open, [so + Math.hypot(nx - ex, ny - ey), next]);
      }
    }
    if (cost[end] === Infinity) return [];
    const cells: Point[] = [];
    for (let at = end; at >= 0; at = came[at]) cells.push(this.middle(at));
    return this.pull(cells.reverse());
  }

  private middle(i: number): Point {
    return [((i % this.across) + 0.5) * CELL, (Math.floor(i / this.across) + 0.5) * CELL];
  }

  /** The open square nearest a point, within a metre and a half. */
  private nearest([x, y]: Point): number {
    let best = -1;
    let far = 1.5;
    for (let i = 0; i < this.shut.length; i += 1) {
      if (this.shut[i]) continue;
      const [a, b] = this.middle(i);
      const d = Math.hypot(a - x, b - y);
      if (d < far) [best, far] = [i, d];
    }
    return best;
  }

  /** Whether the straight line misses every block, widened by a body. */
  private clear(a: Point, b: Point): boolean {
    return !this.blocks.some((block) => {
      let [enter, leave] = [0, 1];
      const low = [block.x - BODY, block.y - BODY];
      const high = [block.x + block.w + BODY, block.y + block.d + BODY];
      for (const k of [0, 1]) {
        const step = b[k] - a[k];
        if (step === 0) {
          if (a[k] <= low[k] || a[k] >= high[k]) return false;
          continue;
        }
        const [s, t] = [(low[k] - a[k]) / step, (high[k] - a[k]) / step];
        enter = Math.max(enter, Math.min(s, t));
        leave = Math.min(leave, Math.max(s, t));
      }
      return enter < leave;
    });
  }

  private pull(cells: Point[]): Point[] {
    const kept = [cells[0]];
    let at = 0;
    while (at < cells.length - 1) {
      let next = cells.length - 1;
      while (next > at + 1 && !this.clear(cells[at], cells[next])) next -= 1;
      kept.push(cells[next]);
      at = next;
    }
    return kept;
  }
}

const STEPS = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];

/** A binary heap of `[cost, square]`, cheapest first. */
function push(heap: [number, number][], item: [number, number]): void {
  heap.push(item);
  let i = heap.length - 1;
  while (i > 0) {
    const up = (i - 1) >> 1;
    if (heap[up][0] <= heap[i][0]) return;
    [heap[up], heap[i]] = [heap[i], heap[up]];
    i = up;
  }
}

function pop(heap: [number, number][]): number {
  const top = heap[0][1];
  const last = heap.pop() as [number, number];
  if (heap.length === 0) return top;
  heap[0] = last;
  let i = 0;
  for (;;) {
    let least = i;
    for (const child of [2 * i + 1, 2 * i + 2]) if (child < heap.length && heap[child][0] < heap[least][0]) least = child;
    if (least === i) return top;
    [heap[least], heap[i]] = [heap[i], heap[least]];
    i = least;
  }
}
