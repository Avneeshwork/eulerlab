/**
 * Sculpting for the 3D creator (ADR-257): a shape is a function that says how far any point is
 * from its surface, shapes melt into each other, and `mesh` wraps the result in a skin of
 * small triangles. Nothing is downloaded: the character is made on this computer from numbers.
 */

import * as THREE from 'three';

import { clamp, mix, smooth } from '@/lib/film';

export const WIND = { value: 0 };

/** How far a point is from a surface, in metres: below zero is inside. */
export type Shape = (x: number, y: number, z: number) => number;
export type Vec = [x: number, y: number, z: number];

/** `Math.hypot`, many times faster: a face asks for it millions of times. */
const long = (x: number, y: number, z: number) => Math.sqrt(x * x + y * y + z * z);

export const ball = (x: number, y: number, z: number, c: Vec, r: number) => long(x - c[0], y - c[1], z - c[2]) - r;
export function egg(x: number, y: number, z: number, c: Vec, r: Vec): number {
  const [a, b, d] = [(x - c[0]) / r[0], (y - c[1]) / r[1], (z - c[2]) / r[2]];
  const k = long(a, b, d);
  if (k < 1e-6) return -Math.min(...r);
  return (k * (k - 1)) / long(a / r[0], b / r[1], d / r[2]);
}
/** A rounded stick from `a` to `b`, `r` thick at one end and `s` at the other. */
export function stick(x: number, y: number, z: number, a: Vec, b: Vec, r: number, s = r): number {
  const [ux, uy, uz] = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  const [px, py, pz] = [x - a[0], y - a[1], z - a[2]];
  const h = clamp((px * ux + py * uy + pz * uz) / (ux * ux + uy * uy + uz * uz));
  return long(px - ux * h, py - uy * h, pz - uz * h) - (r + (s - r) * h);
}
export function brick(x: number, y: number, z: number, c: Vec, half: Vec, r: number): number {
  const [a, b, d] = [Math.abs(x - c[0]) - half[0] + r, Math.abs(y - c[1]) - half[1] + r, Math.abs(z - c[2]) - half[2] + r];
  return long(Math.max(a, 0), Math.max(b, 0), Math.max(d, 0)) + Math.min(Math.max(a, b, d), 0) - r;
}
/** Two shapes melted together over `k` metres; and one cut out of the other. */
export function melt(a: number, b: number, k: number): number {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - h * h * k * 0.25;
}
export const carve = (a: number, b: number, k: number) => -melt(-a, b, k);

/** A number that changes with height, from a short list of heights and values. */
export function along(y: number, list: [y: number, v: number][]): number {
  for (let i = 1; i < list.length; i += 1) if (y <= list[i][0]) return mix(list[i - 1][1], list[i][1], smooth(y, list[i - 1][0], list[i][0]));
  return list[list.length - 1][1];
}

/** Where a line from in front meets the shape, looking back along z. */
export function front(shape: Shape, x: number, y: number, from = 0.4): number {
  let z = from;
  for (let i = 0; i < 90; i += 1) {
    const d = shape(x, y, z);
    if (d < 0.0003) return z;
    z -= d * 0.8;
    if (z < -0.5) break;
  }
  return z;
}

export function slope(shape: Shape, x: number, y: number, z: number, e = 0.0008): Vec {
  const [a, b, c, d] = [shape(x + e, y - e, z - e), shape(x - e, y - e, z + e), shape(x - e, y + e, z - e), shape(x + e, y + e, z + e)];
  const n: Vec = [a - b - c + d, -a - b + c + d, -a + b - c + d];
  const size = long(...n) || 1;
  return [n[0] / size, n[1] / size, n[2] / size];
}

const CORNERS = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => [i & 1, (i >> 1) & 1, i >> 2]);
const EDGES = CORNERS.flatMap((_, i) => [1, 2, 4].filter((bit) => !(i & bit)).map((bit) => [i, i | bit]));

/** A mesh of a shape inside a box, with triangles about `cell` wide; `paint` colours each point. */
export function mesh(shape: Shape, low: Vec, high: Vec, cell: number, paint: (p: Vec, n: Vec) => THREE.Color, shadeOver = 0.03): THREE.BufferGeometry {
  const [nx, ny, nz] = low.map((v, i) => Math.ceil((high[i] - v) / cell) + 2);
  const at = (i: number, j: number, k: number) => i + nx * (j + ny * k);
  const field = new Float32Array(nx * ny * nz);
  const B = 8;
  const far = B * cell * 0.87 * 1.7;
  for (let k0 = 0; k0 < nz; k0 += B) {
    for (let j0 = 0; j0 < ny; j0 += B) {
      for (let i0 = 0; i0 < nx; i0 += B) {
        // A block nowhere near the surface is not worth looking into.
        const mid = shape(low[0] + (i0 + B / 2) * cell, low[1] + (j0 + B / 2) * cell, low[2] + (k0 + B / 2) * cell);
        const skip = Math.abs(mid) > far;
        for (let k = k0; k < Math.min(k0 + B, nz); k += 1) {
          for (let j = j0; j < Math.min(j0 + B, ny); j += 1) {
            for (let i = i0; i < Math.min(i0 + B, nx); i += 1) field[at(i, j, k)] = skip ? mid : shape(low[0] + i * cell, low[1] + j * cell, low[2] + k * cell);
          }
        }
      }
    }
  }
  const which = new Int32Array(field.length).fill(-1);
  const steps = CORNERS.map(([a, b, c]) => at(a, b, c));
  const spots: number[] = [];
  const faces: number[] = [];
  for (let k = 0; k < nz - 1; k += 1) {
    for (let j = 0; j < ny - 1; j += 1) {
      for (let i = 0; i < nx - 1; i += 1) {
        const o = at(i, j, k);
        const own = field[o] < 0;
        let crossed = false;
        for (let q = 1; q < 8 && !crossed; q += 1) crossed = field[o + steps[q]] < 0 !== own;
        if (!crossed) continue;
        const v = steps.map((s) => field[o + s]);
        const sum = [0, 0, 0];
        let n = 0;
        for (const [a, b] of EDGES) {
          if (v[a] < 0 === v[b] < 0) continue;
          const t = v[a] / (v[a] - v[b]);
          for (let q = 0; q < 3; q += 1) sum[q] += mix(CORNERS[a][q], CORNERS[b][q], t);
          n += 1;
        }
        which[o] = spots.length / 3;
        spots.push(low[0] + (i + sum[0] / n) * cell, low[1] + (j + sum[1] / n) * cell, low[2] + (k + sum[2] / n) * cell);
      }
    }
  }
  const [dx, dy, dz] = [1, nx, nx * ny];
  const quad = (a: number, b: number, c: number, d: number, flip: boolean) => {
    if (Math.min(a, b, c, d) < 0) return;
    faces.push(...(flip ? [a, c, b, a, d, c] : [a, b, c, a, c, d]));
  };
  for (let k = 1; k < nz - 1; k += 1) {
    for (let j = 1; j < ny - 1; j += 1) {
      for (let i = 1; i < nx - 1; i += 1) {
        const o = at(i, j, k);
        const own = field[o] < 0;
        if (own !== field[o + dx] < 0) quad(which[o - dy - dz], which[o - dz], which[o], which[o - dy], !own);
        if (own !== field[o + dy] < 0) quad(which[o - dx - dz], which[o - dx], which[o], which[o - dz], !own);
        if (own !== field[o + dz] < 0) quad(which[o - dx - dy], which[o - dy], which[o], which[o - dx], !own);
      }
    }
  }
  const [normals, colors, uvs] = [new Float32Array(spots.length), new Float32Array(spots.length), new Float32Array((spots.length / 3) * 2)];
  for (let i = 0; i < spots.length; i += 3) {
    let p: Vec = [spots[i], spots[i + 1], spots[i + 2]];
    let n = slope(shape, ...p);
    const off = clamp(shape(...p), -cell, cell);
    p = [p[0] - n[0] * off, p[1] - n[1] * off, p[2] - n[2] * off];
    n = slope(shape, ...p);
    // Folds and corners are darker, where less of the room's light gets in.
    let open = 0;
    for (const [step, share] of [[0.25, 0.5], [0.6, 0.3], [1, 0.2]]) {
      const s = shadeOver * step;
      open += share * clamp(shape(p[0] + n[0] * s, p[1] + n[1] * s, p[2] + n[2] * s) / s);
    }
    const c = paint(p, n);
    const light = mix(0.32, 1, smooth(open, 0.05, 0.85));
    for (let q = 0; q < 3; q += 1) spots[i + q] = p[q];
    normals.set(n, i);
    colors.set([c.r * light, c.g * light, c.b * light], i);
    uvs.set([Math.atan2(p[0], p[2]) * 0.14, p[1]], (i / 3) * 2);
  }
  const made = new THREE.BufferGeometry();
  made.setAttribute('position', new THREE.Float32BufferAttribute(spots, 3));
  made.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
  made.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  made.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  made.setIndex(faces);
  return made;
}

/** Thin tapered rods, one for each line of points: hairs, locks and strings in one mesh. */
export function rods(lines: { path: Vec[]; r: (u: number) => number; color: THREE.Color; flat?: Vec; face?: Vec[] }[], sides: number, ridges = 0): THREE.BufferGeometry {
  const [spots, normals, colors, faces]: number[][] = [[], [], [], []];
  for (const { path, r, color, flat, face } of lines) {
    const base = spots.length / 3;
    const pts = path.map((p) => new THREE.Vector3(...p));
    let side = new THREE.Vector3();
    pts.forEach((p, i) => {
      const u = i / (pts.length - 1);
      const along = pts[Math.min(i + 1, pts.length - 1)].clone().sub(pts[Math.max(i - 1, 0)]).normalize();
      if (!i) side = flat ? new THREE.Vector3(...flat) : new THREE.Vector3(Math.abs(along.y) > 0.9 ? 1 : 0, Math.abs(along.y) > 0.9 ? 0 : 1, 0);
      side.addScaledVector(along, -side.dot(along)).normalize();
      const up = along.clone().cross(side);
      const wide = r(u);
      for (let s = 0; s < sides; s += 1) {
        const a = (s / sides) * Math.PI * 2;
        const dent = ridges ? 1 - ridges * (s % 2) : 1;
        const [ca, sa] = [Math.cos(a), Math.sin(a) * (flat ? 0.5 : 1)];
        const n = side.clone().multiplyScalar(sa).addScaledVector(up, ca);
        spots.push(p.x + n.x * wide * dent, p.y + n.y * wide * dent, p.z + n.z * wide * dent);
        n.normalize();
        // A strand in a lock is lit as part of the lock, so the lock shines as one.
        if (face) n.multiplyScalar(0.35).add(new THREE.Vector3(...face[i])).normalize();
        normals.push(n.x, n.y, n.z);
        const shade = ridges && s % 2 ? 0.55 : 1;
        colors.push(color.r * shade, color.g * shade, color.b * shade);
        if (i) {
          const [a0, a1] = [base + (i - 1) * sides + s, base + (i - 1) * sides + ((s + 1) % sides)];
          faces.push(a0, a1, a0 + sides, a1, a1 + sides, a0 + sides);
        }
      }
    });
  }
  const made = new THREE.BufferGeometry();
  made.setAttribute('position', new THREE.Float32BufferAttribute(spots, 3));
  made.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  made.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  made.setIndex(faces);
  return made;
}
