/** Option structures as the page sees them (ADR-270): the live chain, the legs being put
 *  together, and what the server's book holds. The server does the sums; this file has the
 *  shapes, and the small steps between a click and a set of legs. */

/** Whose money. Each has its own book. */
export type BookMoney = 'paper' | 'real';
export type Right = 'CE' | 'PE';

export type Cell = {
  key: string;
  bid: number | null;
  ask: number | null;
  last: number | null;
  close: number | null;
  oi: number | null;
  oi_change: number | null;
  volume: number | null;
  iv: number | null;
  delta: number | null;
};
export type Row = { strike: number; call: Cell | null; put: Cell | null };
export type Board = {
  ok: true;
  name: string;
  expiry: string;
  open: boolean;
  /** Seconds since the newest price. */
  age: number;
  problem: string;
  lot: number;
  level: number;
  forward: number;
  vol: number | null;
  near: number;
  days: number;
  straddle: number | null;
  put_call: number | null;
  pain: number | null;
  rows: Row[];
  strikes: number[];
};
export type NoBoard = { ok: false; error: string };
export type Shape = { id: string; name: string; view: string };
export type AskedLeg = { key: string; side: 1 | -1; lots: number };
export type Look = {
  level: number;
  /** Rupees received, or paid when below zero, to get in now. */
  net: number;
  /** Null: no limit. */
  most: number | null;
  least: number | null;
  breakevens: number[];
  chance: number | null;
  /** False when legs expire on different days: then the ends are from a model. */
  exact: boolean;
  costs: number;
  greeks: { delta: number; gamma: number; theta: number; vega: number };
  /** Level, profit at expiry, profit now. */
  curve: [number, number, number][];
  strikes: number[];
  prices: number[];
  vols: (number | null)[];
};
export type StructureReview = {
  pass: string;
  net: number;
  worst_net: number;
  least: number | null;
  margin: number | null;
  margin_why: string;
  costs: number;
};
export type HeldLeg = {
  key: string;
  side: 1 | -1;
  lots: number;
  lot: number;
  tick: number;
  filled: number;
  held: number;
  entry: number | null;
  exit: number | null;
  mark: number | null;
  expired: boolean;
  at_dhan: number | null;
};
export type HeldStructure = {
  id: string;
  name: string;
  underlying: string;
  at: string;
  level: number;
  state: 'opening' | 'open' | 'part' | 'closing' | 'closed';
  why: string;
  unsure: boolean;
  closed: string | null;
  never: boolean;
  legs: HeldLeg[];
  made: number;
  costs: number;
  most: number | null;
  least: number | null;
  bounded: boolean;
  breakevens: number[];
  stop: number | null;
  target: number | null;
  before_expiry: boolean;
};
/** Yours to set. Null is no limit. */
export type StructureLimits = { loss: number | null; risk: number | null; count: number | null };
export type StructureBook = {
  ok: true;
  version: number;
  money: BookMoney;
  open: HeldStructure[];
  closed: HeldStructure[];
  today: number;
  limits: StructureLimits;
  stopped: boolean;
  killed: string;
  on: boolean;
  until: string | null;
  missing: string[];
  problem: string;
  free: number | null;
  notes: { id: string; at: string; text: string; tone: string }[];
};

/** What an option's name says. */
export function partsOf(key: string): { name: string; expiry: string; strike: number; right: Right } {
  const [, name, expiry, strike, right] = key.split(':');
  return { name, expiry, strike: Number(strike), right: right as Right };
}
export const keyOf = (name: string, expiry: string, strike: number, right: Right) => `OPT:${name}:${expiry}:${strike}:${right}`;

/** Press a price once to add that leg, again to take it out, the other price to turn it round. */
export function press(legs: AskedLeg[], key: string, side: 1 | -1): AskedLeg[] {
  const there = legs.find((leg) => leg.key === key);
  if (!there) return [...legs, { key, side, lots: 1 }];
  if (there.side === side) return legs.filter((leg) => leg !== there);
  return legs.map((leg) => (leg === there ? { ...leg, side } : leg));
}

/** Change one leg. Null when that contract is already another leg. */
export function change(legs: AskedLeg[], at: number, part: Partial<AskedLeg>): AskedLeg[] | null {
  const next = { ...legs[at], ...part };
  if (legs.some((leg, i) => i !== at && leg.key === next.key)) return null;
  return legs.map((leg, i) => (i === at ? next : leg));
}

/** Every leg times `times`. */
export const scaled = (legs: AskedLeg[], times: number) => legs.map((leg) => ({ ...leg, lots: leg.lots * times }));

/** What to call legs put together by hand. */
export function nameOf(legs: AskedLeg[]): string {
  if (legs.length !== 1) return `${legs.length} legs`;
  return `${legs[0].side > 0 ? 'Buy' : 'Sell'} ${partsOf(legs[0].key).right === 'CE' ? 'call' : 'put'}`;
}

/** A live price laid over the last chain. Volatility and open interest wait for the next one. */
export function fresher(cell: Cell, tick: { p: number; b?: [number, number][]; a?: [number, number][] } | undefined): Cell {
  if (!tick) return cell;
  return { ...cell, last: tick.p || cell.last, bid: tick.b?.[0]?.[0] || cell.bid, ask: tick.a?.[0]?.[0] || cell.ask };
}

/** Where the line crosses zero is a point of its own, so profit and loss are filled apart. */
export function halves(points: [number, number][]): { above: [number, number][]; below: [number, number][] } {
  const all: [number, number][] = [];
  points.forEach(([x, y], i) => {
    const before = points[i - 1];
    if (before && before[1] * y < 0) all.push([before[0] + ((x - before[0]) * before[1]) / (before[1] - y), 0]);
    all.push([x, y]);
  });
  return { above: all.map(([x, y]) => [x, Math.max(y, 0)]), below: all.map(([x, y]) => [x, Math.min(y, 0)]) };
}

/** Round steps for an axis from `low` to `high`, about `count` of them. */
export function steps(low: number, high: number, count: number): number[] {
  const rough = (high - low) / count;
  if (!(rough > 0)) return [low];
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * size).find((n) => n >= rough) ?? 10 * size;
  const out: number[] = [];
  for (let n = Math.ceil(low / step); n * step <= high + step * 1e-9; n += 1) out.push(n * step);
  return out;
}

/** `1.2L`, `35k`: for an axis, where the exact rupee does not matter. */
export function short(value: number): string {
  const size = Math.abs(value);
  const text = size >= 1e7 ? `${+(size / 1e7).toFixed(2)}Cr` : size >= 1e5 ? `${+(size / 1e5).toFixed(2)}L` : size >= 1e3 ? `${+(size / 1e3).toFixed(1)}k` : `${Math.round(size)}`;
  return `${value < 0 ? '−' : ''}${text}`;
}
