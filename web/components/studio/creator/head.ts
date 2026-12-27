/** The creator's head (ADR-257): face, eyes, brows, short beard and wavy hair, and how they move. */

import * as THREE from 'three';

import { dice } from '@/lib/dice';
import { clamp, mix, smooth } from '@/lib/film';

import { WIND } from './scenery';

import { along, ball, carve, egg, front, melt, mesh, rods, slope, stick } from './sculpt';
import type { Shape, Vec } from './sculpt';

/** The middle of the head is between the eyes and a little behind them. */
const EYE: Vec = [0.0485, 0.011, 0.069];
const R = 0.029;
const MOUTH = -0.083;
/** Half the width of the mouth. */
const WIDE = 0.041;
/** How far each lip is from the middle of the mouth as it is sculpted, across the mouth. */
const parted = (x: number) => 0.0075 * Math.sqrt(Math.max(0, 1 - (x / WIDE) ** 2));

export const SKIN = new THREE.Color('#bd8a6d');
const DARK = new THREE.Color('#14100f');
const tone = (a: THREE.Color, b: string, t: number) => a.clone().lerp(new THREE.Color(b), t);

function skull(x: number, y: number, z: number): number {
  let d = egg(x, y, z, [0, 0.05, -0.02], [0.103, 0.115, 0.118]);
  d = melt(d, egg(x, y, z, [0, -0.03, 0.012], [0.097, 0.108, 0.09]), 0.05);
  return melt(d, egg(x, y, z, [0, -0.092, 0.018], [0.068, 0.057, 0.071]), 0.05);
}

/** A point as the ear sees it: out from its face, up, and along it. */
const auricle = (a: number, y: number, z: number): Vec => {
  const [x, ahead] = [a - 0.109, z + 0.012];
  const on = ahead * 0.86 - x * 0.5;
  return [x * 0.86 + ahead * 0.5, y - on * 0.25, on];
};

const face: Shape = (x, y, z) => {
  const a = Math.abs(x);
  let d = skull(x, y, z);
  if (d > 0.09) return d - 0.04;
  d = melt(d, ball(x, y, z, [0, -0.129, 0.057], 0.024), 0.05);
  d = melt(d, ball(a, y, z, [0.052, -0.045, 0.062], 0.033), 0.035);
  d = melt(d, egg(a, y, z, [0.042, 0.043, 0.075], [0.042, 0.011, 0.017]), 0.035);
  // Neck.
  d = melt(d, stick(x, y, z, [0, -0.09, -0.028], [0, -0.27, -0.04], 0.052, 0.058), 0.03);
  // Eye sockets, then the lids round the eyes, open to the front.
  d = carve(d, ball(a, y, z, [0.047, 0.012, 0.124], 0.03), 0.03);
  d = melt(d, ball(a, y, z, EYE, R + 0.0042), 0.012);
  const [u, v] = [a - EYE[0], y - EYE[1] - (a - EYE[0]) * 0.07];
  const bow = 1 - Math.abs(u / 0.0248) ** 2.5;
  d = carve(d, Math.max(v - 0.0152 * bow, -v - 0.0108 * bow, 0.075 - z) * 0.85, 0.003);
  d = carve(d, ball(a, y, z, EYE, R + 0.0006), 0.001);
  // Nose.
  d = melt(d, stick(x, y, z, [0, 0.022, 0.091], [0, -0.03, 0.112], 0.006, 0.011), 0.02);
  d = melt(d, egg(x, y, z, [0, -0.038, 0.115], [0.0205, 0.0162, 0.0195]), 0.014);
  d = melt(d, egg(a, y, z, [0.0212, -0.043, 0.104], [0.0115, 0.0108, 0.0145]), 0.0075);
  d = carve(d, egg(a, y, z, [0.0145, -0.053, 0.114], [0.0076, 0.0046, 0.0085]), 0.003);
  // Lips: two soft rolls that meet at the corners, and the mouth between them.
  const open = parted(x);
  const back = 0.0985 - a * a * 9;
  const k = clamp(1 - (a / (WIDE + 0.004)) ** 2);
  const bowed = 0.0012 * Math.exp(-((a / 0.006) ** 2));
  d = melt(d, Math.hypot((y - MOUTH - open - 0.0032 + bowed) * 0.95, z - back + 0.0005) - 0.0074 * Math.sqrt(k) + (1 - k) * 0.008, 0.008);
  d = melt(d, Math.hypot((y - MOUTH + open + 0.0082) * 0.85, z - back + 0.0015) - 0.009 * Math.sqrt(k) + (1 - k) * 0.008, 0.01);
  d = carve(d, Math.max(Math.abs(y - MOUTH) - open, a - WIDE, 0.06 - z), 0.002);
  // The hollow behind the lips.
  d = carve(d, egg(x, y, z, [0, MOUTH, 0.062], [0.038, 0.02, 0.028]), 0.002);
  // Ears.
  const [out, up, on] = auricle(a, y, z);
  let ear = egg(out, up, on, [0, -0.016, -0.008], [0.0125, 0.047, 0.029]);
  ear = carve(ear, egg(out, up, on, [0.0122, -0.012, -0.001], [0.0135, 0.035, 0.019]), 0.007);
  return melt(d, ear, 0.012);
};

/** What each muscle does to a point of the face, in metres. The names are the morph targets. */
export const MOVES = ['shut', 'jaw', 'smile', 'round', 'browL', 'browR', 'frown'] as const;
type Move = (typeof MOVES)[number];
function pull(move: Move, [x, y, z]: Vec): Vec {
  const a = Math.abs(x);
  const s = Math.sign(x);
  const near = smooth(z, 0.02, 0.07);
  const up = y - MOUTH;
  if (move === 'shut') {
    const open = parted(x);
    const past = Math.abs(up) - open;
    return [0, -Math.sign(up) * (past < 0 ? Math.abs(up) : open) * (past < 0 ? 1 : Math.exp(-((past / 0.02) ** 2))) * smooth(z, 0.045, 0.08), 0];
  }
  if (move === 'jaw') {
    const w = smooth(-up, -0.001, 0.004) * smooth(z, -0.03, 0.055) * (1 - smooth(a, 0.055, 0.098) * 0.8) * (1 - smooth(-y, 0.165, 0.2)) * (a < WIDE ? 1 : mix(1, smooth(-up, 0, 0.03), smooth(a, WIDE, WIDE + 0.01)));
    return [0, -0.021 * w, -0.007 * w];
  }
  if (move === 'smile') {
    const w = Math.exp(-(((a - WIDE) / 0.02) ** 2) - ((up / 0.022) ** 2)) * near;
    const cheek = Math.exp(-(((a - 0.055) / 0.026) ** 2) - (((y + 0.045) / 0.026) ** 2)) * near;
    const mid = Math.exp(-((a / 0.022) ** 2) - ((up / 0.02) ** 2)) * near;
    return [s * (0.0095 * w + 0.002 * cheek), 0.0095 * w + 0.005 * cheek - 0.001 * mid, -0.0045 * w + 0.0035 * cheek - 0.002 * mid];
  }
  if (move === 'round') {
    const w = Math.exp(-((up / 0.022) ** 2) - ((a / 0.05) ** 2)) * near;
    return [-x * 0.42 * w, up * 0.2 * w, 0.007 * w];
  }
  if (move === 'frown') {
    const w = Math.exp(-(((a - 0.022) / 0.016) ** 2) - (((y - 0.038) / 0.017) ** 2)) * near;
    return [-s * 0.005 * w, -0.0075 * w, 0.002 * w];
  }
  if ((move === 'browL') !== x > 0 && a > 0.002) return [0, 0, 0];
  const w = Math.exp(-(((a - 0.05) / 0.036) ** 2) - (((y - 0.05) / 0.022) ** 2)) * near;
  return [0, 0.0098 * w, -0.0015 * w];
}

/** Adds the moves to a mesh; `root` says which point of the face each of its points hangs on. */
function moving(made: THREE.BufferGeometry, root?: (i: number) => Vec, bend = false): THREE.BufferGeometry {
  const at = made.getAttribute('position');
  const flat = made.clone();
  if (bend) flat.computeVertexNormals();
  const still = flat.getAttribute('normal');
  const spots: THREE.BufferAttribute[] = [];
  const turns: THREE.BufferAttribute[] = [];
  for (const move of MOVES) {
    const by = new Float32Array(at.count * 3);
    for (let i = 0; i < at.count; i += 1) by.set(pull(move, root ? root(i) : [at.getX(i), at.getY(i), at.getZ(i)]), i * 3);
    spots.push(new THREE.BufferAttribute(by, 3));
    if (!bend) continue;
    const moved = flat.clone();
    const to = moved.getAttribute('position');
    for (let i = 0; i < to.count; i += 1) to.setXYZ(i, to.getX(i) + by[i * 3], to.getY(i) + by[i * 3 + 1], to.getZ(i) + by[i * 3 + 2]);
    moved.computeVertexNormals();
    const n = moved.getAttribute('normal');
    turns.push(new THREE.BufferAttribute(Float32Array.from({ length: at.count * 3 }, (_, q) => (n.array[q] as number) - (still.array[q] as number)), 3));
  }
  made.morphAttributes.position = spots;
  if (bend) made.morphAttributes.normal = turns;
  made.morphTargetsRelative = true;
  return made;
}

/** The top edge of the beard, from under the lip out to the sideburn. */
const EDGE: [a: number, y: number][] = [[0, -0.129], [0.012, -0.129], [0.028, -0.127], [0.039, -0.115], [0.048, -0.104], [0.056, -0.098], [0.067, -0.095], [0.079, -0.082], [0.09, -0.06], [0.097, -0.024], [0.102, 0.03]];
/** 0 to 1: how much beard grows here. */
function beard([x, y, z]: Vec): number {
  const a = Math.abs(x);
  const up = y - MOUTH - Math.sign(y - MOUTH) * parted(x);
  const jaw = smooth(along(a, EDGE) - y, -0.006, 0.026);
  // Under the lip a small tuft of its own, that fades before the chin.
  const tuft = smooth(along(y, [[-0.12, 0.002], [-0.113, 0.009], [-0.107, 0.0175], [-0.1045, 0.016]]) - a, 0, 0.005) * smooth(y, -0.124, -0.112) * smooth(-0.1045 - y, 0, 0.003);
  const middle = along(a, [[0, 0.0158], [0.012, 0.0166], [0.03, 0.0145], [0.044, 0.0105], [0.056, 0.001]]);
  const tash = smooth(along(a, [[0, 0.0036], [0.006, 0.0058], [0.02, 0.0072], [0.035, 0.0068], [0.05, 0.0056], [0.058, 0.0055]]) - Math.abs(up - middle), 0, 0.0035) * smooth(0.0585 - a, 0, 0.005);
  const join = smooth(0.0048 - Math.abs(a - 0.0545), 0, 0.004) * smooth(0.002 - up, 0, 0.006) * smooth(up + 0.035, 0, 0.01);
  const under = 1 - smooth(-y - 0.152 - clamp(0.06 - z) * 0.05, 0, 0.02);
  const side = smooth(z, -0.012 - y * 0.12, 0.004 - y * 0.12);
  return clamp(Math.max(jaw, tuft, join * 0.22)) * under * side || tash * smooth(z, 0.05, 0.07);
}

function skinTone(p: Vec, n: Vec): THREE.Color {
  const [x, y, z] = p;
  const a = Math.abs(x);
  const up = y - MOUTH;
  let c = SKIN.clone();
  const blush = Math.exp(-(((a - 0.058) / 0.03) ** 2) - (((y + 0.04) / 0.028) ** 2)) * 0.17 + Math.exp(-((a / 0.02) ** 2) - (((y + 0.045) / 0.017) ** 2)) * 0.2 * smooth(z, 0.09, 0.115) + smooth(a, 0.102, 0.12) * 0.32;
  c = tone(c, '#c25538', blush);
  c = tone(c, '#3d1d14', smooth(0.0016 - egg(a, y, z, [0.0145, -0.053, 0.114], [0.0076, 0.0046, 0.0085]), 0, 0.0022) * 0.85);
  c = tone(c, '#8a5236', Math.exp(-(((a - 0.047) / 0.032) ** 2) - (((y - 0.006) / 0.024) ** 2)) * 0.13);
  if (a > 0.098) c = tone(c, '#7d4029', clamp(1.25 - egg(...auricle(a, y, z), [0.006, -0.014, -0.002], [0.012, 0.03, 0.0165]) / 0.004) * 0.55 * Number(z > -0.04));
  // Two small moles on his right cheek.
  for (const [mx, my, r] of [[-0.0646, -0.03, 0.0017], [-0.034, -0.0265, 0.0014]]) c = tone(c, '#5e3626', smooth(r * 1.5 - Math.hypot(x - mx, y - my), 0, r * 1.4) * 0.6 * Number(z > 0));
  if (z > 0.06) {
    const open = parted(x);
    const wide = clamp(1 - (a / (WIDE + 0.004)) ** 2);
    const lip = Math.max(smooth(0.0098 * Math.sqrt(wide) - (up - open), 0, 0.003) * Number(up > 0), smooth(0.017 * Math.sqrt(wide) + (up + open), 0, 0.0035) * Number(up <= 0));
    c = tone(c, up > 0 ? '#8a4b40' : '#ad6257', lip * 0.85);
    if (Math.abs(up) < open + 0.001 && n[2] < 0.75 && a < WIDE + 0.002) c = tone(c, '#5a1c1c', 0.9);
  }
  if (z > 0.02 && z < 0.09 && Math.abs(up) < 0.022 && a < 0.04 && Math.hypot(a / 0.04, up / 0.022, (z - 0.062) / 0.03) < 1.04) c = new THREE.Color('#4a1416');
  return tone(c, '#1e1613', beard(p) * 0.82);
}

/** Every hair of the beard and the brows, each hanging on the skin under it. */
function hairs(): THREE.BufferGeometry {
  const roll = dice(31);
  const lines: Parameters<typeof rods>[0] = [];
  const roots: Vec[] = [];
  /** `full` 0 to 1: hairs at an edge are finer and lighter, so the beard and brows fade into the skin. */
  const grow = (p: Vec, way: Vec, long: number, thick: number, lift: number, full: number) => {
    const n = slope(face, ...p);
    const flat = way[0] * n[0] + way[1] * n[1] + way[2] * n[2];
    const d = way.map((v, i) => v - n[i] * flat) as Vec;
    const size = Math.hypot(...d) || 1;
    const path = [0, 0.4, 0.75, 1].map((u) => p.map((v, i) => v + (d[i] / size) * long * u + n[i] * (long * lift * u * (1.5 - u) - 0.0002)) as Vec);
    lines.push({ path, r: (u) => thick * mix(0.5, 1, full) * (1 - u * 0.85), color: tone(tone(DARK, '#4a3a31', roll() * 0.6), '#80583f', (1 - full) * 0.6) });
    roots.push(p);
  };
  const onto = (x: number, y: number, z: number): Vec => {
    let p: Vec = [x, y, z];
    for (let i = 0; i < 6; i += 1) {
      const [n, d] = [slope(face, ...p), face(...p)];
      p = [p[0] - n[0] * d, p[1] - n[1] * d, p[2] - n[2] * d];
    }
    return p;
  };
  for (let i = 0; i < 220000 && lines.length < 20000; i += 1) {
    const turn = (roll() - 0.5) * 3.4;
    const y = -0.17 + roll() * 0.175;
    const x = Math.sin(turn) * 0.105;
    // In front, straight back onto the face, so the hollow under the lip gets its share.
    const ahead = Math.cos(turn) > 0 && Math.abs(x) < 0.066;
    if (ahead && beard([x, y, 0.09]) < 0.05) continue;
    const p: Vec = ahead ? [x, y, front(face, x, y, 0.15)] : onto(x, y, 0.02 + Math.cos(turn) * 0.1);
    const much = beard(p);
    if (roll() > much * 0.95 || Math.abs(p[1] - y) > 0.03) continue;
    const s = Math.sign(p[0]);
    const tash = p[1] > MOUTH + 0.004 && Math.abs(p[0]) < 0.05;
    grow(p, tash ? [s * 1, -0.5 - smooth(Math.abs(p[0]), 0.03, 0.055) * 1.6 + roll() * 0.3, 0] : [(roll() - 0.5) * 0.4 - s * 0.12, -1, 0.1], (tash ? 0.005 : mix(0.0062, 0.003, smooth(-p[1], 0.135, 0.155))) * (0.7 + roll() * 0.6), 0.00044, tash ? 0.2 : 0.26, smooth(much, 0.1, 0.8));
  }
  for (const s of [-1, 1]) {
    for (let i = 0; i < 1900; i += 1) {
      const u = roll();
      const thick = 0.0056 * Math.min(1, (1 - u) * 1.75 + 0.08) * (0.72 + 0.28 * smooth(u, 0, 0.16));
      const x = mix(0.0175, 0.084, u);
      const off = roll() * 2 - 1;
      const y = along(u, [[0, 0.037], [0.3, 0.0402], [0.6, 0.042], [0.82, 0.0382], [1, 0.0295]]) + off * thick;
      // The inner end is thin and soft.
      if (roll() > 0.3 + smooth(u, 0, 0.16)) continue;
      const p = onto(s * x, y, 0.09);
      grow(p, [s * 1, u < 0.08 ? 0.35 : 0.16 - u * 0.62 + (roll() - 0.5) * 0.12, 0], 0.0085 * (0.75 + roll() * 0.5), 0.0008, 0.22, 1 - smooth(Math.abs(off), 0.6, 1.05));
    }
  }
  const made = rods(lines, 3);
  const each = made.getAttribute('position').count / lines.length;
  return moving(made, (i) => roots[Math.floor(i / each)]);
}

/** Wavy locks on top, combed over from the parting, and short sides. */
function locks(): [locks: THREE.BufferGeometry, strands: THREE.BufferGeometry] {
  const roll = dice(12);
  const lines: Parameters<typeof rods>[0] = [];
  const fine: Parameters<typeof rods>[0] = [];
  /** Keeps a point `clear` above the skull: `firm` 1 lays it exactly there. */
  const hold = (p: THREE.Vector3, clear: number, firm = 1) => {
    for (let i = 0; i < 3; i += 1) {
      const d = skull(p.x, p.y, p.z);
      p.addScaledVector(new THREE.Vector3(...slope(skull, p.x, p.y, p.z)), (clear - d) * (d < clear ? 1 : firm));
    }
  };
  type Lock = { from: Vec; way: Vec; long: number; thick: number; high: [root: number, middle: number, tip: number]; wave?: number; fall?: number; bend?: number };
  const lock = ({ from, way, long, thick, high, wave = 0.1, fall = 0, bend = 6.5 }: Lock) => {
    const p = new THREE.Vector3(...from);
    hold(p, high[0]);
    const d = new THREE.Vector3(...way).normalize();
    // Neighbours bend together, so the hair moves in waves and not in tufts.
    const phase = from[0] * 22 + from[2] * 14 + (roll() - 0.5) * 1.1;
    const steps = 14;
    const path: Vec[] = [];
    let first: Vec = [0, 1, 0];
    for (let i = 0; i <= steps; i += 1) {
      const u = i / steps;
      const n = new THREE.Vector3(...slope(skull, p.x, p.y, p.z));
      if (!i) first = [n.x, n.y, n.z];
      path.push([p.x, p.y, p.z]);
      const side = d.clone().cross(n).normalize();
      d.addScaledVector(side, Math.sin(u * bend + phase) * wave);
      d.y -= fall * u;
      d.addScaledVector(n, -d.dot(n)).normalize();
      p.addScaledVector(d, long / steps);
      // Fuller at the corners than in the middle, so the top is flat and not a dome.
      const full = 0.017 * smooth(Math.abs(p.x), 0.015, 0.07) * smooth(p.y, 0.085, 0.13) * smooth(u, 0, 0.35);
      hold(p, full + (u < 0.45 ? mix(high[0], high[1], smooth(u, 0, 0.45)) : mix(high[1], high[2], smooth(u, 0.45, 1))));
    }
    const wide = (u: number) => thick * Math.min(1, 0.45 + u * 3) * Math.sqrt(Math.max(0.004, 1 - u ** 2.6));
    lines.push({ path, flat: first, r: (u) => wide(u) * 0.86, color: DARK });
    // A lock is a bundle: fine strands lie over it and come together at its tip.
    const up = new THREE.Vector3(...first);
    const spots = path.map((q) => new THREE.Vector3(...q));
    const frames = spots.map((_, i) => {
      const on = spots[Math.min(i + 1, steps)].clone().sub(spots[Math.max(i - 1, 0)]).normalize();
      up.addScaledVector(on, -up.dot(on)).normalize();
      return { up: up.clone(), side: on.clone().cross(up) };
    });
    const count = Math.round(thick * 1150);
    const light = roll() * 0.6;
    for (let n = 0; n < count; n += 1) {
      const a = ((n + roll()) / count) * 2 - 1;
      const [lift, slip] = [0.5 + roll() * 0.24, (roll() - 0.5) * 0.3];
      const lit: Vec[] = [];
      const strand = spots.map((q, i) => {
        const u = i / steps;
        const lean = a * 0.9;
        const { side, up: top } = frames[i];
        lit.push([side.x * lean + top.x, side.y * lean + top.y, side.z * lean + top.z]);
        const across = clamp(a + slip * u, -1, 1) * wide(u);
        const high = Math.sqrt(Math.max(0, 1 - a * a)) * wide(u) * lift + 0.0002;
        return [q.x + frames[i].side.x * across + frames[i].up.x * high, q.y + frames[i].side.y * across + frames[i].up.y * high, q.z + frames[i].side.z * across + frames[i].up.z * high] as Vec;
      });
      const size = 0.0009 + roll() * 0.0005;
      fine.push({ path: strand, r: (u) => size * (1 - u * 0.7), color: tone(new THREE.Color('#080707'), '#2a2423', clamp(light + (roll() - 0.5) * 0.35) * Math.sqrt(1 - a * a * 0.8)), face: lit });
    }
  };
  // Short sides and back, lying close.
  for (let i = 0; i < 720; i += 1) {
    const s = i % 2 ? 1 : -1;
    const turn = s * mix(0.86, Math.PI, roll());
    const up = mix(-0.62, 1.25, roll());
    const low = mix(0.12, -0.62, smooth(Math.abs(turn), 1.25, 2.1));
    if (up < low) continue;
    const near = smooth(up, 0, 0.8);
    lock({
      from: [Math.sin(turn) * Math.cos(up) * 0.12, 0.04 + Math.sin(up) * 0.13, -0.02 + Math.cos(turn) * Math.cos(up) * 0.13],
      way: [0, -1, -0.75], long: 0.036 + near * 0.016, thick: 0.0058 + near * 0.002, high: [0.002, 0.006 + near * 0.015, 0.0025 + near * 0.007], wave: 0.07,
    });
  }
  // Sideburns, down to the beard.
  for (let i = 0; i < 70; i += 1) {
    const s = i % 2 ? 1 : -1;
    lock({ from: [s * 0.1, 0.075 - roll() * 0.085, 0.004 + roll() * 0.024], way: [0, -1, -0.12], long: 0.026, thick: 0.0042, high: [0.001, 0.0035, 0.001], wave: 0.04 });
  }
  // The temples, down from the parting to the sideburns.
  for (let i = 0; i < 90; i += 1) {
    const s = i % 2 ? 1 : -1;
    lock({ from: [s * mix(0.074, 0.098, roll()), 0.055 + roll() * 0.075, 0.03 + roll() * 0.026], way: [s * 0.25, -1, -0.55], long: 0.05 + roll() * 0.016, thick: 0.0068, high: [0.003, 0.0085, 0.002], wave: 0.06 });
  }
  // The top in layers, the lowest first: from the parting on the left, over and forward.
  for (let i = 0; i < 330; i += 1) {
    const layer = i / 330;
    const x = mix(0.082, -0.078, roll());
    const z = mix(-0.1, 0.07, roll());
    const ahead = smooth(z, -0.06, 0.06);
    const rise = 0.004 + layer * 0.011 + ahead * 0.003;
    lock({
      from: [x, 0.16, z], way: [-0.8, 0, mix(-0.55, 0.4, ahead) + (roll() - 0.5) * 0.3], long: 0.085 + roll() * 0.04, thick: 0.0105 + roll() * 0.006,
      high: [rise * 0.6, rise * (0.85 + roll() * 0.35), rise * 0.5], wave: 0.13, bend: 5, fall: 0.05,
    });
  }
  // The fringe: rooted along the hairline, it rises, rolls over and drops across the forehead to one side.
  for (let i = 0; i < 120; i += 1) {
    const u = (i % 60) / 60 + roll() * 0.016;
    const x = mix(0.084, -0.07, u);
    const rise = 0.012 + roll() * 0.009;
    lock({
      from: [x, 0.13 - x * x * 4 + roll() * 0.012, 0.074 - x * x * 6], way: [-1, 0.3 - u * 0.75, 0.16 + roll() * 0.12], long: 0.1 + roll() * 0.034, thick: 0.01 + roll() * 0.005,
      high: [0.006, rise, 0.006 + roll() * 0.006], wave: 0.07, bend: 5, fall: mix(0.07, 0.2, u),
    });
  }
  // And what falls across the forehead, longest at the far side from the parting.
  for (let i = 0; i < 46; i += 1) {
    const u = (i + roll()) / 46;
    lock({
      from: [mix(0.05, -0.058, u), mix(0.114, 0.083, smooth(u, 0.15, 0.85)) + roll() * 0.01, 0.074], way: [-1, mix(-0.1, -0.6, smooth(u, 0.2, 0.7)) - roll() * 0.12, 0.2], long: mix(0.05, 0.07, u) + roll() * 0.024, thick: 0.0078 + roll() * 0.004,
      high: [0.014, 0.015 + roll() * 0.006, 0.004 + roll() * 0.004], wave: 0.06, bend: 5, fall: 0.05,
    });
  }
  // A few loose wisps on the parting's side, curling down towards the temple.
  for (let i = 0; i < 20; i += 1) {
    lock({
      from: [mix(0.026, 0.074, roll()), 0.112 + roll() * 0.01, 0.07], way: [0.1 + roll() * 0.6, -1, 0.1], long: 0.022 + roll() * 0.045, thick: 0.0009 + roll() * 0.0009,
      high: [0.008, 0.007 + roll() * 0.004, 0.002], wave: 0.13, bend: 4, fall: 0.02,
    });
  }
  return [rods(lines, 12, 0.12), rods(fine, 3)];
}

/** The scalp under the locks, so no skin shows between them. */
const cap: Shape = (x, y, z) => {
  const a = Math.abs(x);
  const line = mix(mix(0.112 - 0.06 * smooth(a, 0.06, 0.092), 0.0, smooth(0.03 - z, 0, 0.02)), -0.055, smooth(-z, 0.0, 0.06));
  return carve(skull(x, y, z) - 0.0035, (y - line) * 0.8, 0.012);
};

function iris(): THREE.Texture {
  const c = document.createElement('canvas');
  c.width = 1024;
  c.height = 512;
  const g = c.getContext('2d')!;
  const roll = dice(5);
  g.fillStyle = '#efe6df';
  g.fillRect(0, 0, 1024, 512);
  // The front of the ball is the middle of the picture; both ways across are the same number of degrees a point.
  const [x, y, r] = [256, 256, 74];
  const white = g.createRadialGradient(x, y, r, x, y, 200);
  white.addColorStop(0, '#efe8e2');
  white.addColorStop(1, '#dcb9a8');
  g.fillStyle = white;
  g.fillRect(0, 0, 512, 512);
  const brown = g.createRadialGradient(x, y, 20, x, y, r);
  brown.addColorStop(0, '#120907');
  brown.addColorStop(0.45, '#331a10');
  brown.addColorStop(0.82, '#29140c');
  brown.addColorStop(1, '#100604');
  g.beginPath();
  g.arc(x, y, r, 0, Math.PI * 2);
  g.fillStyle = brown;
  g.fill();
  for (let i = 0; i < 260; i += 1) {
    const a = roll() * Math.PI * 2;
    g.strokeStyle = roll() > 0.5 ? 'rgba(120,66,40,0.26)' : 'rgba(35,12,4,0.34)';
    g.lineWidth = 1.4;
    g.beginPath();
    g.moveTo(x + Math.cos(a) * 32, y + Math.sin(a) * 32);
    g.lineTo(x + Math.cos(a) * r * (0.7 + roll() * 0.24), y + Math.sin(a) * r * (0.7 + roll() * 0.24));
    g.stroke();
  }
  g.beginPath();
  g.arc(x, y, 31, 0, Math.PI * 2);
  g.fillStyle = '#080404';
  g.fill();
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  return map;
}

/** What the face is doing: every number is 0 to 1, or -1 to 1 where it says so. */
export type Look = {
  jaw: number; shut: number; smile: number; round: number;
  /** Each brow, -1 to 1, and how much they are drawn together. */
  brows: [right: number, left: number]; frown: number;
  /** How open the eyes are, 1 as usual; and where they look, sideways and up, -1 to 1. */
  eyes: number; gaze: [x: number, y: number]; glasses: number;
};

export class Head {
  readonly root = new THREE.Group();
  private readonly moved: THREE.Mesh[] = [];
  private readonly balls: THREE.Mesh[];
  private readonly lids: THREE.Mesh[];
  private readonly lashes: THREE.Mesh[];
  private readonly low = new THREE.Group();
  private readonly specs = new THREE.Group();

  constructor() {
    const add = (geometry: THREE.BufferGeometry, material: THREE.Material, to: THREE.Object3D = this.root) => {
      const m = new THREE.Mesh(geometry, material);
      m.castShadow = true;
      m.receiveShadow = true;
      to.add(m);
      return m;
    };
    const skin = new THREE.MeshPhysicalMaterial({
      vertexColors: true, roughness: 0.52,
      sheen: 0.15, sheenColor: new THREE.Color('#a8452e'), sheenRoughness: 0.55,
      thickness: 0.6, transmission: 0.02, ior: 1.3,
      specularIntensity: 0.35, specularColor: new THREE.Color('#ffd6c0'),
    });
    this.moved.push(add(moving(mesh(face, [-0.14, -0.27, -0.16], [0.14, 0.18, 0.145], 0.0021, skinTone, 0.022), undefined, true), skin));
    const hair = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.42, specularIntensity: 0.7, sheen: 0.3, sheenColor: new THREE.Color('#2a1f1a'), sheenRoughness: 0.4 });
    // The locks and the face throw the shadow; the thousands of fine hairs need none of their own.
    const [thick, fine] = locks();
    const swaying = hair.clone();
    swaying.onBeforeCompile = (shader) => {
      shader.uniforms.wind = WIND;
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nuniform float wind;')
        .replace('#include <begin_vertex>', `#include <begin_vertex>
float sway = sin(wind * 2.1 + position.x * 18.0 + position.z * 12.0) * 0.0008 * max(0.0, position.y - 0.06);
transformed.x += sway;
transformed.z += sway * 0.5;`);
    };
    const [grown, over] = [add(hairs(), hair), add(fine, swaying)];
    grown.castShadow = false;
    over.castShadow = false;
    this.moved.push(grown);
    add(thick, hair);
    add(mesh(cap, [-0.14, -0.09, -0.17], [0.14, 0.2, 0.13], 0.005, () => new THREE.Color('#120e0d'), 0.01), hair);

    const glass = new THREE.MeshPhysicalMaterial({ map: iris(), roughness: 0.12, clearcoat: 0.8, clearcoatRoughness: 0.02, envMapIntensity: 0.65, reflectivity: 0.6, ior: 1.45 });
    const round = new THREE.SphereGeometry(R, 48, 32);
    const shine = new THREE.MeshBasicMaterial({ color: '#fff6ea' });
    this.balls = [-1, 1].map((s) => {
      const m = add(round, glass);
      m.position.set(s * EYE[0], EYE[1], EYE[2]);
      // The light in the eye: it stays where the lamp is when the eye turns.
      const spark = add(new THREE.CircleGeometry(0.0021, 20), shine);
      const to = new THREE.Vector3(0.15, 0.19, 1).normalize();
      spark.position.copy(m.position).addScaledVector(to, R + 0.0004);
      spark.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), to);
      spark.castShadow = false;
      return m;
    });
    const lid = new THREE.MeshPhysicalMaterial({ color: tone(SKIN, '#9a5f42', 0.35), roughness: 0.5, side: THREE.DoubleSide, sheen: 0.4, sheenColor: new THREE.Color('#b5432a') });
    const dark = new THREE.MeshBasicMaterial({ color: '#0d0808' });
    const hold = (geometry: THREE.BufferGeometry, material: THREE.Material) => [-1, 1].map((s) => {
      const m = add(geometry.clone(), material);
      m.position.set(s * EYE[0], EYE[1], EYE[2]);
      m.scale.x = s;
      m.frustumCulled = false;
      return m;
    });
    this.lids = hold(new THREE.PlaneGeometry(1, 1, 28, 8), lid);
    this.lashes = hold(new THREE.PlaneGeometry(1, 1, 28, 3), dark);
    dark.side = THREE.DoubleSide;

    const white = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.25, clearcoat: 0.6 });
    const teeth = (top: boolean) => mesh((x, y, z) => {
      const arch = Math.hypot(x / 0.043, (z - 0.052) / 0.04);
      const gap = Math.abs(((Math.abs(x) + 0.0037) % 0.0074) - 0.0037);
      return Math.max(Math.abs(arch - 0.94) * 0.036 - 0.0035 + 0.0009 * smooth(0.0011 - gap, 0, 0.0011), Math.abs(y) - (top ? 0.0065 : 0.005), 0.05 - z) * 0.9;
    }, [-0.044, -0.012, 0.045], [0.044, 0.012, 0.1], 0.0013, () => new THREE.Color('#f4ece2'), 0.004);
    const upper = add(teeth(true), white);
    upper.position.set(0, MOUTH + 0.0095, -0.003);
    const lower = add(teeth(false), white, this.low);
    lower.position.set(0, MOUTH - 0.0125, -0.0065);
    const tongue = add(new THREE.SphereGeometry(1, 24, 16), new THREE.MeshPhysicalMaterial({ color: '#b4504c', roughness: 0.4, clearcoat: 0.4 }), this.low);
    tongue.scale.set(0.022, 0.007, 0.022);
    tongue.position.set(0, MOUTH - 0.0125, 0.062);
    this.root.add(this.low);

    const frame = new THREE.MeshPhysicalMaterial({ color: '#4a4441', roughness: 0.35, clearcoat: 0.6 });
    const pane = new THREE.MeshPhysicalMaterial({ color: '#ffffff', transparent: true, opacity: 0.09, roughness: 0.03, clearcoat: 1 });
    for (const s of [-1, 1]) {
      const rim: Vec[] = Array.from({ length: 49 }, (_, i) => {
        const a = (i / 48) * Math.PI * 2;
        const pow = (v: number) => Math.sign(v) * Math.abs(v) ** 0.62;
        return [s * 0.0505 + pow(Math.cos(a)) * 0.0405, 0.002 + pow(Math.sin(a)) * 0.029, 0.1185 - Math.abs(s * 0.0505 + pow(Math.cos(a)) * 0.0405) ** 2 * 2];
      });
      add(rods([{ path: rim, r: () => 0.0027, color: DARK }], 8), frame, this.specs);
      const shape = new THREE.Shape(rim.map(([x, y]) => new THREE.Vector2(x, y)));
      add(new THREE.ShapeGeometry(shape), pane, this.specs).position.z = 0.1145;
      add(rods([{ path: [[s * 0.091, 0.014, 0.102], [s * 0.106, 0.013, 0.085], [s * 0.116, 0.011, 0.02], [s * 0.118, 0.004, -0.02]], r: () => 0.0023, color: DARK }], 8), frame, this.specs);
    }
    add(rods([{ path: [[-0.0105, 0.011, 0.1185], [0, 0.014, 0.121], [0.0105, 0.011, 0.1185]], r: () => 0.002, color: DARK }], 8), frame, this.specs);
    this.specs.children.forEach((m) => (m.castShadow = false));
    this.root.add(this.specs);
  }

  set({ jaw, shut, smile, round, brows, frown, eyes, gaze, glasses }: Look): void {
    const by: Record<Move, number> = { jaw, shut, smile, round, frown, browR: brows[0], browL: brows[1] };
    for (const m of this.moved) MOVES.forEach((move, i) => (m.morphTargetInfluences![i] = by[move]));
    this.low.position.set(0, -0.018 * jaw, -0.006 * jaw);
    this.balls.forEach((m) => m.rotation.set(-gaze[1] * 0.42, gaze[0] * 0.5 - Math.PI * 0.0, 0));
    this.specs.visible = glasses > 0.5;
    const squint = clamp(smile) * 0.18;
    this.lids.forEach((lid, i) => {
      const at = lid.geometry.getAttribute('position');
      const lash = this.lashes[i].geometry.getAttribute('position');
      const place = (into: THREE.BufferAttribute | THREE.InterleavedBufferAttribute, n: number, az: number, el: number, r: number) =>
        into.setXYZ(n, Math.sin(az) * Math.cos(el) * r, Math.sin(el) * r, Math.cos(az) * Math.cos(el) * r);
      for (let q = 0; q <= 28; q += 1) {
        const u = (q / 28) * 2 - 1;
        const az = u * 1.18 + 0.02;
        const bow = Math.max(0, 1 - u * u * 0.96) ** 0.75;
        const top = mix(-0.36, 0.39 + gaze[1] * 0.1, clamp(eyes - squint * 0.35, 0, 1.45)) * bow + u * 0.05;
        for (let v = 0; v <= 8; v += 1) place(at, v * 29 + q, az, mix(1.15, top, v / 8), R + 0.0011);
        // Lashes: a dark edge, thicker towards the outer corner.
        const [thick, out] = [0.115 + 0.045 * smooth(u, -0.6, 0.9), 0.0018 + 0.0022 * smooth(u, -0.2, 1)];
        for (let v = 0; v <= 3; v += 1) place(lash, v * 29 + q, az + (v / 3) * 0.02 * smooth(u, 0.4, 1), top + thick * (1 - v / 3) - 0.01, R + 0.0014 + (v / 3) * out);
      }
      at.needsUpdate = true;
      lash.needsUpdate = true;
      lid.geometry.computeVertexNormals();
    });
  }
}
