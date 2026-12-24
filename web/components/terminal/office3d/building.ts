/**
 * The building and its furniture (ADR-246), from the numbers in `lib/floorPlan.ts`.
 * Everything that never moves is merged into one mesh per material, so a whole office is
 * a couple of dozen draw calls and runs on a laptop without waking its fan.
 */

import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

import { DESK, DOOR, DOORS, FLOOR, LOW, PLANTS, PROPS, ROOMS, WALL, deskAt } from '@/lib/floorPlan';
import type { Area, Point } from '@/lib/floorPlan';
import { canvasTexture } from './paint';
import type { Paints, Palette } from './paint';

/** Collects shapes and hands them over as one mesh per material. */
export class Batch {
  private readonly parts = new Map<THREE.Material, THREE.BufferGeometry[]>();

  add(material: THREE.Material, geometry: THREE.BufferGeometry, x: number, up: number, y: number, turn = 0): this {
    const g = geometry.index ? geometry.toNonIndexed() : geometry;
    if (turn) g.rotateY(turn);
    g.translate(x, up, y);
    const list = this.parts.get(material);
    if (list) list.push(g);
    else this.parts.set(material, [g]);
    return this;
  }

  /** A block by its far corner, like the floor plan has it. `round` softens its edges. */
  box(material: THREE.Material, a: Area, up: number, h: number, round = 0.02): this {
    const g = round > 0 ? new RoundedBoxGeometry(a.w, h, a.d, 2, Math.min(round, a.w / 2.1, h / 2.1, a.d / 2.1)) : new THREE.BoxGeometry(a.w, h, a.d);
    return this.add(material, g, a.x + a.w / 2, up + h / 2, a.y + a.d / 2);
  }

  done(cast = true): THREE.Group {
    const group = new THREE.Group();
    for (const [material, list] of this.parts) {
      const m = new THREE.Mesh(mergeGeometries(list), material);
      const see = material.transparent;
      m.castShadow = cast && !see;
      m.receiveShadow = !see;
      group.add(m);
    }
    return group;
  }
}

const tube = (r: number, h: number, r2 = r, sides = 20) => new THREE.CylinderGeometry(r2, r, h, sides);

function plant(b: Batch, paint: Paints, [x, y, tall]: [number, number, number]): void {
  const [cx, cy] = [x + 0.25, y + 0.25];
  b.add(paint.pot, tube(0.17, 0.4, 0.24), cx, 0.2, cy).add(paint.soil, tube(0.21, 0.02), cx, 0.4, cy);
  for (let i = 0; i < 11; i += 1) {
    const long = (0.55 + ((i * 7) % 5) * 0.11) * tall;
    const leaf = new THREE.SphereGeometry(0.5, 8, 10).scale(0.17, long, 0.03);
    leaf.translate(0, long * 0.48, 0).rotateX(0.16 + (i % 3) * 0.26).rotateY(i * 2.4);
    b.add(paint.leaf, leaf, cx, 0.4, cy);
  }
}

function pendant(b: Batch, paint: Paints, x: number, y: number): void {
  b.add(paint.metal, tube(0.008, WALL - 2.35, 0.008, 6), x, 2.35 + (WALL - 2.35) / 2, y)
    .add(paint.metal, new THREE.ConeGeometry(0.26, 0.2, 24, 1, true), x, 2.3, y)
    .add(paint.lamp, new THREE.SphereGeometry(0.09, 14, 10), x, 2.23, y);
}

function books(b: Batch, paint: Paints, a: Area, h: number): void {
  b.box(paint.woodDark, { ...a, w: 0.04 }, 0, h, 0.01);
  const shelves = Math.round(h / 0.42);
  for (let s = 0; s <= shelves; s += 1) b.box(paint.woodDark, a, (s * (h - 0.04)) / shelves, 0.04, 0.01);
  for (const y of [a.y, a.y + a.d - 0.04]) b.box(paint.woodDark, { ...a, y, d: 0.04 }, 0, h, 0.01);
  for (let s = 0; s < shelves; s += 1) {
    const up = (s * (h - 0.04)) / shelves + 0.04;
    for (let y = a.y + 0.08, i = s * 3; y < a.y + a.d - 0.18; i += 1) {
      const d = 0.045 + ((i * 5) % 4) * 0.012;
      if (i % 9 !== 8) b.box(paint.books[(i * 3 + s) % 5], { x: a.x + 0.08, y, w: 0.22, d: d - 0.005 }, up, 0.24 + ((i * 7) % 5) * 0.02, 0.006);
      y += d;
    }
  }
}

function chair(b: Batch, paint: Paints, x: number, y: number, turn: number): void {
  const at = (g: THREE.BufferGeometry, dx: number, up: number, dy: number, m: THREE.Material) => {
    const [s, c] = [Math.sin(turn), Math.cos(turn)];
    b.add(m, g, x + dx * c + dy * s, up, y - dx * s + dy * c, turn);
  };
  at(new RoundedBoxGeometry(0.5, 0.09, 0.48, 3, 0.04), 0, 0.45, 0, paint.chair);
  at(new RoundedBoxGeometry(0.46, 0.56, 0.08, 3, 0.04).rotateX(-0.1), 0, 0.82, -0.25, paint.chair);
  at(tube(0.03, 0.34), 0, 0.25, 0, paint.leg);
  for (let i = 0; i < 5; i += 1) {
    const a = (i * Math.PI * 2) / 5;
    at(new THREE.BoxGeometry(0.26, 0.03, 0.045).translate(0.13, 0, 0).rotateY(a), 0, 0.07, 0, paint.leg);
    at(new THREE.SphereGeometry(0.03, 8, 6), Math.cos(a) * 0.25, 0.035, -Math.sin(a) * 0.25, paint.metal);
  }
}

/** The angle a desk's monitor stands at: towards its owner, and still readable from the front. */
export const MONITOR = { turn: 1.28, x: 0.24, y: 0.36 };

function desk(b: Batch, paint: Paints, [x, y]: Point, empty: boolean, i: number): void {
  b.box(empty ? paint.woodDark : paint.wood, { x, y, w: DESK.w, d: DESK.d }, DESK.h - 0.05, 0.05, 0.02);
  for (const lx of [x + 0.06, x + DESK.w - 0.1]) {
    b.box(paint.leg, { x: lx, y: y + 0.06, w: 0.04, d: DESK.d - 0.12 }, 0, 0.04, 0.01);
    b.box(paint.leg, { x: lx, y: y + DESK.d / 2 - 0.03, w: 0.04, d: 0.06 }, 0.02, DESK.h - 0.06, 0.01);
  }
  chair(b, paint, x + 0.77, empty ? y + 0.12 : y - 0.32, empty ? 0.5 : 0);
  if (empty) return;
  b.box(paint.leg, { x: x + 1.06, y: y + 0.12, w: 0.36, d: 0.5 }, 0.05, 0.56, 0.02);
  for (const up of [0.24, 0.42]) b.box(paint.metal, { x: x + 1.16, y: y + 0.615, w: 0.16, d: 0.015 }, up, 0.02, 0);
  b.add(paint.metal, new RoundedBoxGeometry(0.66, 0.42, 0.035, 2, 0.015), x + MONITOR.x, DESK.h + 0.36, y + MONITOR.y, MONITOR.turn);
  b.add(paint.metal, tube(0.022, 0.2), x + MONITOR.x - 0.03, DESK.h + 0.1, y + MONITOR.y);
  b.add(paint.metal, tube(0.12, 0.015), x + MONITOR.x - 0.02, DESK.h + 0.008, y + MONITOR.y);
  b.add(paint.key, new RoundedBoxGeometry(0.42, 0.02, 0.15, 2, 0.008), x + 0.74, DESK.h + 0.012, y + 0.15);
  b.add(paint.key, new THREE.SphereGeometry(0.035, 12, 8).scale(0.8, 0.45, 1.2), x + 1.05, DESK.h + 0.012, y + 0.17);
  const mug = [paint.brand, paint.paper, paint.pot][i % 3];
  b.add(mug, tube(0.036, 0.09), x + 0.98, DESK.h + 0.045, y + 0.55).add(mug, new THREE.TorusGeometry(0.026, 0.007, 6, 12), x + 1.02, DESK.h + 0.045, y + 0.55);
  if (i % 3 === 1) {
    b.add(paint.pot, tube(0.045, 0.08, 0.055), x + 0.62, DESK.h + 0.04, y + 0.6);
    for (let k = 0; k < 6; k += 1) b.add(paint.leaf, new THREE.SphereGeometry(0.05, 6, 6).scale(0.35, 1.6, 0.35).translate(0, 0.07, 0).rotateX(0.5).rotateY(k), x + 0.62, DESK.h + 0.07, y + 0.6);
  }
}

/** One outer wall with windows, standing at the origin along x and facing +z. */
function outerWall(paint: Paints, long: number, windows: [number, number][]): THREE.Group {
  const b = new Batch();
  const [low, high] = [0.85, 2.35];
  const panel = (x: number, w: number, up: number, h: number) => w > 0.001 && b.add(paint.wall, new THREE.BoxGeometry(w, h, 0.14), x + w / 2, up + h / 2, -0.07);
  panel(0, long, 0, low);
  panel(0, long, high, WALL - high);
  let x = 0;
  for (const [from, w] of windows) {
    panel(x, from - x, low, high - low);
    b.add(paint.window, new THREE.PlaneGeometry(w, high - low), from + w / 2, (low + high) / 2, -0.12);
    b.add(paint.trim, new THREE.BoxGeometry(w + 0.12, 0.05, 0.26), from + w / 2, low, -0.02);
    b.add(paint.trim, new THREE.BoxGeometry(w + 0.04, 0.05, 0.06), from + w / 2, high, -0.02);
    for (const at of [from, from + w / 2, from + w]) b.add(paint.trim, new THREE.BoxGeometry(0.045, high - low, 0.06), at, (low + high) / 2, -0.03);
    b.add(paint.trim, new THREE.BoxGeometry(w, 0.03, 0.05), from + w / 2, high - 0.45, -0.03);
    x = from + w;
  }
  panel(x, long - x, low, high - low);
  b.add(paint.trim, new THREE.BoxGeometry(long, 0.1, 0.03), long / 2, 0.05, 0.015);
  return b.done(false);
}

export type Building = {
  group: THREE.Group;
  /** The outer walls, each with the test for "the camera is on the inside of it". */
  walls: { group: THREE.Group; inside: (at: THREE.Vector3) => boolean }[];
  desks: Map<string, Point>;
  /** The ceiling and its lamps: only there while you walk inside. */
  roof: THREE.Group;
  hands: { hour: THREE.Mesh; minute: THREE.Mesh };
  wheel: THREE.Group;
  board: { mesh: THREE.Mesh; draw: (big: string, small: string) => void };
};

export function build(p: Palette, paint: Paints, rooms: { id: string; title: string; desks: string[]; open: number }[]): Building {
  const group = new THREE.Group();
  const b = new Batch();
  const slab = new Batch();
  const roof = new Batch();
  const desks = new Map<string, Point>();

  // The floor's own texture coordinates are in metres of the whole floor, so the boards line up.
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(FLOOR.x, FLOOR.y).rotateX(-Math.PI / 2), paint.floor);
  floor.position.set(FLOOR.x / 2, 0, FLOOR.y / 2);
  floor.receiveShadow = true;
  group.add(floor);
  slab.box(paint.slab, { x: -0.2, y: -0.2, w: FLOOR.x + 0.4, d: FLOOR.y + 0.4 }, -0.36, 0.35, 0.08);
  group.add(slab.done(false));
  const under = new THREE.Mesh(new THREE.PlaneGeometry(FLOOR.x * 1.16, FLOOR.y * 1.24).rotateX(-Math.PI / 2), paint.shade);
  under.position.set(FLOOR.x / 2, -0.4, FLOOR.y / 2);
  group.add(under);

  const tints: Record<string, keyof Paints['rugs']> = { you: 'brand', front: 'caveat', research: 'brand', checking: 'up', risk: 'down', portfolio: 'up', cafe: 'caveat' };
  const names: Record<string, string> = { you: 'Your office', meeting: 'Meeting', gate: 'The gate', cafe: 'Café' };
  for (const r of rooms) names[r.id] = r.title;
  const ink = `#${p.ink.getHexString()}`;
  for (const [id, r] of Object.entries(ROOMS)) {
    b.box(paint.rugs[tints[id] ?? 'none'], { x: r.x + 0.14, y: r.y + 0.14, w: r.w - 0.28, d: r.d - 0.28 }, 0, 0.022, 0.01);
    if (r.x > 0) {
      b.box(paint.glass, { x: r.x - 0.02, y: r.y, w: 0.04, d: r.d }, 0.05, LOW + 0.35, 0);
      b.box(paint.trim, { x: r.x - 0.03, y: r.y, w: 0.06, d: r.d }, 0, 0.06, 0.01).box(paint.trim, { x: r.x - 0.03, y: r.y, w: 0.06, d: r.d }, LOW + 0.4, 0.05, 0.01);
    }
    if (r.y > 0) {
      const [l, right] = [DOORS[id] - DOOR / 2, DOORS[id] + DOOR / 2];
      for (const [x, w] of [[r.x, l - r.x], [right, r.x + r.w - right]]) {
        b.box(paint.low, { x, y: r.y - 0.05, w, d: 0.1 }, 0, LOW, 0.01).box(paint.wood, { x, y: r.y - 0.07, w, d: 0.14 }, LOW, 0.035, 0.012);
      }
    }
    // The room's name, laid into its rug near the front.
    const label = canvasTexture(1024, 128, (g) => {
      g.font = '600 84px Inter, system-ui, sans-serif';
      g.textBaseline = 'middle';
      g.fillStyle = ink;
      g.fillText(names[id] ?? '', 6, 68);
    });
    const sign = new THREE.Mesh(
      new THREE.PlaneGeometry(4.4, 0.55).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ map: label, transparent: true, opacity: 0.6, depthWrite: false }),
    );
    sign.position.set(r.x + 0.35 + 2.2, 0.03, r.y + r.d - (r.y > 10 ? 0.5 : 0.95));
    group.add(sign);
  }

  // Desks, taken and still to be filled.
  let i = 0;
  desk(b, paint, [2, 1.75], false, 0);
  for (const room of rooms) {
    const area = ROOMS[room.id];
    if (!area) continue;
    const n = room.desks.length + room.open;
    for (let k = 0; k < n; k += 1, i += 1) {
      const at = deskAt(area, k, n);
      const name = room.desks[k];
      if (name) desks.set(name, at);
      desk(b, paint, at, !name, i);
      if (k % 2 === 0) pendant(roof, paint, at[0] + DESK.w / 2 + (n > 1 ? area.w / n / 2 : 0), at[1] + 0.35);
    }
  }
  desks.set('ceo', [2, 1.75]);
  pendant(roof, paint, 2.75, 2.1);

  books(b, paint, PROPS.books, 1.75);
  books(b, paint, PROPS.shelf, 1.35);
  PLANTS.forEach((at) => plant(b, paint, at));

  // Servers in operations.
  const rack = PROPS.rack;
  b.box(paint.metal, rack, 0, 1.7, 0.02);
  for (let s = 0; s < 9; s += 1) {
    b.box(paint.leg, { x: rack.x + rack.w, y: rack.y + 0.06, w: 0.015, d: rack.d - 0.12 }, 0.12 + s * 0.17, 0.12, 0);
    for (const y of [0.16, 0.24, 0.32]) b.add(paint.up, new THREE.BoxGeometry(0.01, 0.025, 0.035), rack.x + rack.w + 0.02, 0.18 + s * 0.17, rack.y + y);
  }

  // The meeting table and its screen.
  const { table } = PROPS;
  b.box(paint.wood, table, 0.7, 0.06, 0.03);
  for (const x of [0.7, 2.6]) b.box(paint.leg, { x: table.x + x, y: table.y + 0.35, w: 0.2, d: 0.4 }, 0, 0.7, 0.02);
  for (const x of [0.65, 1.75, 2.85]) {
    chair(b, paint, table.x + x, 1.5, 0);
    chair(b, paint, table.x + x, 3.5, Math.PI);
  }
  pendant(roof, paint, table.x + 0.9, table.y + 0.55);
  pendant(roof, paint, table.x + 2.6, table.y + 0.55);

  // The café.
  const { counter, sofa, low } = PROPS;
  b.box(paint.counter, counter, 0, 0.9, 0.02).box(paint.wood, { x: counter.x - 0.05, y: counter.y - 0.04, w: counter.w + 0.1, d: counter.d + 0.12 }, 0.9, 0.05, 0.02);
  b.box(paint.metal, { x: counter.x + 0.25, y: counter.y + 0.14, w: 0.5, d: 0.42 }, 0.95, 0.44, 0.04).box(paint.leg, { x: counter.x + 0.32, y: counter.y + 0.5, w: 0.36, d: 0.14 }, 0.97, 0.05, 0.01);
  for (const x of [1.05, 1.2, 1.35]) b.add(paint.paper, tube(0.036, 0.09), counter.x + x, 0.995, counter.y + 0.3);
  b.add(paint.trim, tube(0.12, 0.05, 0.2), counter.x + 2, 0.975, counter.y + 0.36);
  for (const [x, y] of [[-0.05, 0], [0.06, 0.03], [0, -0.06]]) b.add(paint.books[1], new THREE.SphereGeometry(0.055, 10, 8), counter.x + 2 + x, 1.04, counter.y + 0.36 + y);
  b.box(paint.sofa, { ...sofa, d: 0.28 }, 0.1, 0.72, 0.1).box(paint.sofa, sofa, 0.1, 0.24, 0.08);
  for (const x of [0.2, 1.17]) b.box(paint.sofa, { x: sofa.x + x, y: sofa.y + 0.24, w: 0.94, d: 0.74 }, 0.32, 0.16, 0.07);
  for (const x of [0, sofa.w - 0.2]) b.box(paint.sofa, { x: sofa.x + x, y: sofa.y, w: 0.2, d: sofa.d }, 0.1, 0.48, 0.08);
  b.box(paint.wood, low, 0.34, 0.05, 0.03);
  for (const x of [0.1, low.w - 0.16]) b.box(paint.leg, { x: low.x + x, y: low.y + 0.1, w: 0.06, d: low.d - 0.2 }, 0, 0.34, 0.01);
  b.box(paint.books[0], { x: low.x + 0.3, y: low.y + 0.2, w: 0.3, d: 0.22 }, 0.39, 0.03, 0.005);
  for (const x of [0.6, 1.9]) pendant(roof, paint, counter.x + x, counter.y + 0.4);

  // The safe that holds the gate's rules.
  const { safe } = PROPS;
  b.box(paint.vault, safe, 0, 1.75, 0.07).box(paint.metal, { x: safe.x + 0.12, y: safe.y + safe.d - 0.03, w: safe.w - 0.24, d: 0.05 }, 0.14, 1.48, 0.02);
  b.box(paint.vaultDoor, { x: safe.x + 0.17, y: safe.y + safe.d, w: safe.w - 0.34, d: 0.07 }, 0.19, 1.38, 0.05);
  const wheel = new THREE.Group();
  const w = new Batch();
  w.add(paint.vault, new THREE.TorusGeometry(0.27, 0.032, 10, 32), 0, 0, 0).add(paint.metal, tube(0.09, 0.12).rotateX(Math.PI / 2), 0, 0, 0);
  for (let k = 0; k < 4; k += 1) w.add(paint.vault, tube(0.02, 0.54).rotateZ((k * Math.PI) / 4), 0, 0, 0);
  wheel.add(w.done());
  wheel.position.set(safe.x + safe.w / 2, 0.9, safe.y + safe.d + 0.14);
  group.add(wheel);
  group.add(b.done());

  const pools = new Batch();
  for (const [x, y] of desks.values()) pools.add(paint.pool, new THREE.PlaneGeometry(4, 3.4).rotateX(-Math.PI / 2), x + DESK.w / 2, 0.035, y + 0.4);
  for (const [x, y] of [[ROOMS.meeting.x + ROOMS.meeting.w / 2, 2.5], [12, 12.4]]) pools.add(paint.pool, new THREE.PlaneGeometry(5.5, 4).rotateX(-Math.PI / 2), x, 0.035, y);
  group.add(pools.done(false));

  // Outer walls. The two the camera looks over sink into the floor.
  const along: [number, number][] = [[0.6, 1.9], [2.9, 1.9], [5.8, 1.9], [8.1, 1.9], [10.4, 1.9], [12.7, 1.9]];
  const side: [number, number][] = [[3.6, 1.6], [5.8, 1.6], [12.1, 1.7]];
  const front: [number, number][] = [1, 4.2, 7.4, 10.6, 13.8, 17, 20.2].map((x) => [x, 2.4]);
  const back = outerWall(paint, FLOOR.x, along);
  const left = outerWall(paint, FLOOR.y, side.map(([x, w_]) => [FLOOR.y - x - w_, w_] as [number, number]).reverse());
  left.rotation.y = Math.PI / 2;
  left.position.z = FLOOR.y;
  const right = outerWall(paint, FLOOR.y, [[1.2, 2.4], [6.2, 2.4], [11.2, 2.4]]);
  right.rotation.y = -Math.PI / 2;
  right.position.x = FLOOR.x;
  const near = outerWall(paint, FLOOR.x, front);
  near.rotation.y = Math.PI;
  near.position.set(FLOOR.x, 0, FLOOR.y);
  group.add(back, left, right, near);

  // The clock and the day's totals hang on the back wall and go down with it.
  const dial = new Batch();
  dial.add(paint.metal, tube(0.3, 0.05, 0.3, 40).rotateX(Math.PI / 2), 0, 0, 0).add(paint.trim, tube(0.265, 0.02, 0.265, 40).rotateX(Math.PI / 2), 0, 0, 0.025);
  for (let k = 0; k < 12; k += 1) dial.add(paint.metal, new THREE.BoxGeometry(0.014, k % 3 ? 0.03 : 0.06, 0.01).translate(0, 0.22, 0).rotateZ((k * Math.PI) / 6), 0, 0, 0.035);
  const clock = dial.done(false);
  clock.position.set(15.75, 1.95, 0.03);
  const hand = (long: number, wide: number) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(wide, long, 0.01).translate(0, long / 2 - 0.02, 0.045), paint.metal);
    clock.add(m);
    return m;
  };
  const hands = { hour: hand(0.15, 0.024), minute: hand(0.22, 0.016) };
  back.add(clock);

  const face = canvasTexture(1024, 460, () => undefined);
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(3.9, 1.75), new THREE.MeshBasicMaterial({ map: face, toneMapped: false }));
  const middle = ROOMS.meeting.x + ROOMS.meeting.w / 2;
  mesh.position.set(middle, 1.75, 0.075);
  const frame = new Batch().add(paint.metal, new RoundedBoxGeometry(4.05, 1.9, 0.06, 2, 0.02), middle, 1.75, 0.035).done(false);
  back.add(frame, mesh);
  let shown = '';
  const draw = (big: string, small: string) => {
    if (shown === big + small) return;
    shown = big + small;
    const g = (face.image as HTMLCanvasElement).getContext('2d');
    if (!g) return;
    g.fillStyle = '#10131b';
    g.fillRect(0, 0, 1024, 460);
    g.fillStyle = `#${p.brand.getHexString()}`;
    g.fillRect(56, 76, 12, 300);
    g.fillStyle = '#ffffff';
    g.font = '650 118px Inter, system-ui, sans-serif';
    g.fillText(big, 104, 208);
    g.fillStyle = `#${p.mix(p.brand, '#ffffff', 0.6).getHexString()}`;
    g.font = '500 58px Inter, system-ui, sans-serif';
    g.fillText(small, 106, 326);
    face.needsUpdate = true;
  };

  // A ceiling that only shows from below, for walking around inside.
  roof.add(paint.ceiling, new THREE.PlaneGeometry(FLOOR.x, FLOOR.y).rotateX(Math.PI / 2), FLOOR.x / 2, WALL, FLOOR.y / 2);
  for (let x = 2; x < FLOOR.x; x += 4) for (const y of [2.4, 7.5, 12.6]) roof.add(paint.lamp, new THREE.PlaneGeometry(1.5, 0.3).rotateX(Math.PI / 2), x, WALL - 0.01, y);
  const ceiling = roof.done(false);
  group.add(ceiling);

  return {
    group,
    desks,
    roof: ceiling,
    hands,
    wheel,
    board: { mesh, draw },
    walls: [
      { group: back, inside: (c) => c.z > 0 },
      { group: left, inside: (c) => c.x > 0 },
      { group: right, inside: (c) => c.x < FLOOR.x },
      { group: near, inside: (c) => c.z < FLOOR.y },
    ],
  };
}
