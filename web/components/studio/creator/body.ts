/** The creator's body (ADR-257): a zip hoodie over a T-shirt, dark trousers, trainers, and hands with real fingers. */

import * as THREE from 'three';

import { dice } from '@/lib/dice';
import { clamp, mix, smooth } from '@/lib/film';

import { SKIN } from './head';
import { ball, brick, carve, egg, front, melt, mesh, rods, stick } from './sculpt';
import type { Shape, Vec } from './sculpt';

const NAVY = new THREE.Color('#262b3a');
const WHITE = new THREE.Color('#e9e6e1');
const GREY = new THREE.Color('#353433');
/** Where things join, standing straight, in metres from the floor. */
export const HIP = 0.8;
export const NECK: Vec = [0, 1.365, -0.035];
const SHOULDER: Vec = [0.158, 1.262, -0.012];
const [UPPER, FORE] = [0.25, 0.235];
const [THIGH, SHIN] = [0.375, 0.36];
const ANKLE = 0.075;

/** A number that changes with height, from a short list of heights and values. */
function along(y: number, list: [y: number, v: number][]): number {
  for (let i = 1; i < list.length; i += 1) if (y <= list[i][0]) return mix(list[i - 1][1], list[i][1], smooth(y, list[i - 1][0], list[i][0]));
  return list[list.length - 1][1];
}

/** The chest, with the shoulders; `in_` makes it thinner, for what is worn underneath. */
const trunk = (in_: number, low: number): Shape => (x, y, z) => {
  const w = along(y, [[0.78, 0.139], [0.95, 0.137], [1.14, 0.156], [1.24, 0.15], [1.33, 0.1]]) - in_;
  const d = along(y, [[0.78, 0.108], [0.95, 0.103], [1.14, 0.113], [1.24, 0.1], [1.33, 0.065]]) - in_;
  const f = ((Math.abs(x) / w) ** 2.3 + (Math.abs(z + 0.012) / d) ** 2.3) ** (1 / 2.3);
  let r = (f - 1) * Math.min(w, d) * 0.92;
  r = -melt(-r, -(y - 1.33), 0.05);
  r = melt(r, stick(Math.abs(x), y, z, [0.05, 1.31, -0.022], [0.142, 1.262, -0.014], 0.056 - in_, 0.06 - in_), 0.05);
  return carve(r, y - low, 0.012);
};
/** How wide the hoodie hangs open. */
const gap = (y: number) => along(y, [[0.78, 0.066], [0.95, 0.054], [1.12, 0.05], [1.27, 0.057], [1.4, 0.075]]);
const outer = trunk(0, 0.8);
const inner = trunk(0.011, 0.77);
const folds = (x: number, y: number, z: number) =>
  0.0022 * Math.sin(y * 48 + Math.abs(x) * 30 + Math.sin(x * 23)) * smooth(1.05 - y, 0, 0.2) + 0.0026 * Math.sin((y - Math.abs(x) * 1.3) * 60 + z * 20) * smooth(Math.abs(x), 0.07, 0.13) * smooth(y, 1.05, 1.18);

const hoodie: Shape = (x, y, z) => {
  const a = Math.abs(x);
  let d = outer(x, y, z);
  if (d > 0.16) return d - 0.09;
  d += folds(x, y, z);
  d = carve(d, Math.max(a - gap(y), 0.0 - z), 0.008);
  // The hood lies round the neck: thin at the zip, thick at the sides, a soft bag behind.
  const ring = Math.min(
    stick(a, y, z, [0.062, 1.235, 0.094], [0.081, 1.325, 0.066], 0.008, 0.02),
    stick(a, y, z, [0.081, 1.325, 0.066], [0.095, 1.38, 0.012], 0.02, 0.031),
    stick(a, y, z, [0.094, 1.383, 0.012], [0.066, 1.388, -0.075], 0.031, 0.036),
    stick(a, y, z, [0.066, 1.388, -0.075], [0, 1.384, -0.104], 0.036, 0.038),
  );
  d = melt(d, ring + 0.0018 * Math.sin(y * 70 + a * 40), 0.028);
  d = melt(d, egg(x, y, z, [0, 1.31, -0.128], [0.115, 0.085, 0.042]), 0.04);
  return carve(d, stick(x, y, z, [0, 1.25, -0.03], [0, 1.45, -0.03], 0.062, 0.068), 0.01);
};
const shirt: Shape = (x, y, z) => {
  const d = inner(x, y, z) + 0.0016 * Math.sin(y * 34 + x * 46) * smooth(1.1 - y, 0, 0.2) + 0.0014 * Math.sin(x * 90 + y * 12) * smooth(1.0 - y, 0, 0.2);
  return carve(d, stick(x, y, z, [0, 1.37, -0.05], [0, 1.332, 0.12], 0.07, 0.062), 0.006);
};
const seat: Shape = (x, y, z) => {
  const a = Math.abs(x);
  let d = egg(x, y, z, [0, 0.8, -0.018], [0.132, 0.085, 0.086]);
  d = melt(d, stick(a, y, z, [0.066, 0.79, -0.01], [0.073, 0.72, -0.004], 0.069, 0.069), 0.03);
  return d;
};

const shoe: Shape = (x, y, z) => {
  const t = clamp((z + 0.08) / 0.27);
  const wide = 0.036 + 0.0135 * Math.sin(clamp(t * 1.15 - 0.1) * Math.PI);
  const mid = -0.004 * Math.sin(t * Math.PI);
  // The sole: a long oval, flat above and below.
  const zc = clamp(z, -0.043, 0.138);
  const flat = Math.hypot(x - mid, (z - zc) * (z < 0 ? 0.95 : 0.9)) - wide;
  const sole = -melt(-flat, -(Math.abs(y - 0.0135) - 0.0135), 0.006);
  let up = melt(egg(x - mid, y, z, [0, 0.024, 0.112], [0.043, 0.036, 0.068]), stick(x, y, z, [0, 0.035, 0.075], [0, 0.078, -0.012], 0.037, 0.038), 0.05);
  up = melt(up, egg(x, y, z, [0, 0.052, -0.035], [0.036, 0.055, 0.042]), 0.03);
  up = carve(up, y - 0.098 - z * 0.08, 0.006);
  up = carve(up, stick(x, y, z, [0, 0.08, -0.018], [0, 0.16, -0.022], 0.026, 0.03), 0.006);
  return Math.min(sole, Math.max(up, 0.02 - y));
};

type Finger = { at: Vec; way: Vec; bones: [number, number, number]; r: [number, number] };
/** The right hand: fingers down, palm to the front, thumb to the left of the picture. */
const FINGERS: Finger[] = [
  { at: [-0.0295, -0.08, 0], way: [-0.2, -1, 0], bones: [0.035, 0.024, 0.018], r: [0.0094, 0.0082] },
  { at: [-0.0095, -0.087, 0], way: [-0.055, -1, 0], bones: [0.039, 0.027, 0.019], r: [0.0096, 0.0084] },
  { at: [0.0108, -0.083, 0], way: [0.1, -1, 0], bones: [0.036, 0.025, 0.018], r: [0.0093, 0.0081] },
  { at: [0.0296, -0.073, 0], way: [0.28, -1, 0], bones: [0.028, 0.019, 0.016], r: [0.0084, 0.0074] },
  { at: [-0.023, -0.022, 0.006], way: [-0.66, -0.72, 0.2], bones: [0.036, 0.03, 0.022], r: [0.0135, 0.0103] },
];
const joints = FINGERS.map(({ at, way, bones }) => {
  const d = new THREE.Vector3(...way).normalize();
  let far = 0;
  return [0, ...bones].map((b) => {
    far += b;
    return at.map((v, i) => v + d.getComponent(i) * far) as Vec;
  });
});
const digit = (i: number, x: number, y: number, z: number) => {
  const [a, b, c, e] = joints[i];
  const [r, s] = FINGERS[i].r;
  const m = mix(r, s, 0.55);
  // A little thicker at each joint, softer between them.
  return Math.min(stick(x, y, z, a, b, r, m * 1.03), stick(x, y, z, b, c, m * 1.03, m), stick(x, y, z, c, e, m, s));
};
const palmOf: Shape = (x, y, z) => {
  let d = brick(x, y, z, [0, -0.046, -0.001], [0.0385, 0.042, 0.0135], 0.0125);
  d = melt(d, egg(x, y, z, [-0.021, -0.036, 0.0075], [0.0165, 0.029, 0.014]), 0.014);
  d = melt(d, egg(x, y, z, [0.022, -0.045, 0.006], [0.014, 0.032, 0.0115]), 0.012);
  d = carve(d, egg(x, y, z, [0.002, -0.052, 0.0265], [0.02, 0.026, 0.0145]), 0.012);
  const w = Math.hypot(x / 1.18, z) - 0.0215;
  return melt(d, Math.max(w, -0.03 - y, y - 0.02), 0.022);
};
const hand: Shape = (x, y, z) => {
  const palm = palmOf(x, y, z);
  let d = palm;
  for (let i = 0; i < 5; i += 1) d = Math.min(d, melt(palm, digit(i, x, y, z), i === 4 ? 0.014 : 0.007));
  return d;
};

/** Which finger bones move a point of the hand, and how much. Bone 0 is the palm. */
function held(x: number, y: number, z: number): [bones: number[], shares: number[]] {
  let best = 0;
  let near = Infinity;
  for (let i = 0; i < 5; i += 1) {
    const d = digit(i, x, y, z);
    if (d < near) [best, near] = [i, d];
  }
  const d = new THREE.Vector3(...FINGERS[best].way).normalize();
  const at = joints[best][0];
  const far = (x - at[0]) * d.x + (y - at[1]) * d.y + (z - at[2]) * d.z;
  const [one, two] = FINGERS[best].bones;
  const soft = 0.006;
  const inPalm = near > 0.004 ? 1 : 0;
  const a = smooth(far, best === 4 ? -0.004 : -0.005, best === 4 ? 0.02 : 0.009) * (1 - inPalm * (1 - smooth(far, 0.002, 0.014)));
  const b = smooth(far, one - soft, one + soft);
  const c = smooth(far, one + two - soft, one + two + soft);
  const first = 1 + best * 3;
  return [[0, first, first + 1, first + 2], [1 - a, a * (1 - b), a * b * (1 - c), a * b * c]];
}

/** Curl of each finger, 0 straight to 1 closed; then the thumb: its curl, how far it is across the palm, and out to the side. */
export type Grip = { fingers: [number, number, number, number]; thumb: [curl: number, across: number, out: number]; spread: number };
export const GRIPS = {
  open: { fingers: [0.02, 0, 0.02, 0.05], thumb: [0.05, 0, 0.1], spread: 1 },
  soft: { fingers: [0.16, 0.22, 0.28, 0.34], thumb: [0.12, 0.15, 0], spread: 0.55 },
  give: { fingers: [0.1, 0.2, 0.26, 0.3], thumb: [0, -0.1, 0.35], spread: 0.6 },
  rest: { fingers: [0.3, 0.38, 0.44, 0.5], thumb: [0.2, 0.35, -0.2], spread: 0.2 },
  fist: { fingers: [1, 1, 1, 1], thumb: [0.55, 0.95, -0.35], spread: 0 },
  thumb: { fingers: [1, 1, 1, 1], thumb: [-0.12, -0.25, 0.42], spread: 0 },
  point: { fingers: [0.05, 0.92, 0.98, 1], thumb: [0.55, 0.9, -0.3], spread: 0.1 },
  pinch: { fingers: [0.5, 0.52, 0.58, 0.66], thumb: [0.3, 0.75, 0.05], spread: 0.3 },
  pen: { fingers: [0.5, 0.56, 0.72, 0.8], thumb: [0.3, 0.7, 0], spread: 0.1 },
  chin: { fingers: [0.55, 0.8, 0.9, 0.95], thumb: [0.05, 0.25, 0.2], spread: 0 },
  type: { fingers: [0.34, 0.36, 0.38, 0.4], thumb: [0.15, 0.3, 0], spread: 0.4 },
} satisfies Record<string, Grip>;

export function blend(a: Grip, b: Grip, t: number): Grip {
  const each = <T extends number[]>(p: T, q: T) => p.map((v, i) => mix(v, q[i], t)) as T;
  return { fingers: each(a.fingers, b.fingers), thumb: each(a.thumb, b.thumb), spread: mix(a.spread, b.spread, t) };
}

class Hand {
  readonly root = new THREE.Group();
  private readonly bones: THREE.Bone[];

  constructor(made: THREE.BufferGeometry, skin: THREE.Material) {
    const palm = new THREE.Bone();
    this.bones = [palm];
    joints.forEach((spots) => {
      let parent: THREE.Bone = palm;
      spots.slice(0, 3).forEach((p, k) => {
        const bone = new THREE.Bone();
        bone.position.set(...(k ? (p.map((v, q) => v - spots[k - 1][q]) as Vec) : p));
        parent.add(bone);
        parent = bone;
        this.bones.push(bone);
      });
    });
    const m = new THREE.SkinnedMesh(made, skin);
    m.add(palm);
    m.bind(new THREE.Skeleton(this.bones));
    m.castShadow = true;
    m.receiveShadow = true;
    m.frustumCulled = false;
    this.root.add(m);
  }

  set({ fingers, thumb, spread }: Grip, alive = 0): void {
    const turn = new THREE.Quaternion();
    FINGERS.forEach(({ way }, i) => {
      const d = new THREE.Vector3(...way).normalize();
      const [a, b, c] = [1, 2, 3].map((k) => this.bones[i * 3 + k]);
      if (i < 4) {
        const across = d.clone().cross(new THREE.Vector3(0, 0, 1)).normalize();
        const curl = fingers[i] + alive * Math.sin(i * 1.3 + alive * 40) * 0.5;
        a.quaternion.setFromAxisAngle(across, curl * 1.42);
        // Closing, the fingers come together.
        a.quaternion.premultiply(turn.setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.atan2(d.x, -d.y) * -(1 - spread)));
        b.quaternion.setFromAxisAngle(across, curl * 1.75);
        c.quaternion.setFromAxisAngle(across, curl * 1.05);
        return;
      }
      const axis = new THREE.Vector3(0, 0, 1).cross(d).normalize();
      a.quaternion.setFromAxisAngle(new THREE.Vector3(0, 1, 0), thumb[1] * 1.25);
      a.quaternion.premultiply(turn.setFromAxisAngle(new THREE.Vector3(0, 0, 1), -thumb[2]));
      const bend = axis.clone().multiplyScalar(0.35).add(new THREE.Vector3(0, 0, 1).multiplyScalar(0.9)).normalize();
      b.quaternion.setFromAxisAngle(bend, thumb[0] * 1.1);
      c.quaternion.setFromAxisAngle(bend, thumb[0] * 1.2);
    });
  }
}

const RINGS = 56;
const SIDES = 36;
/** A sleeve or a trouser leg: cloth swept along a bent limb, with folds where it bends. */
class Tube {
  readonly mesh: THREE.Mesh;
  private readonly at: THREE.BufferAttribute;
  private readonly facing: THREE.BufferAttribute;

  constructor(material: THREE.Material, color: THREE.Color, private readonly wide: (u: number) => number, private readonly loose: number, private readonly seed: number) {
    const made = new THREE.BufferGeometry();
    const count = (RINGS + 1) * (SIDES + 1);
    this.at = new THREE.BufferAttribute(new Float32Array(count * 3), 3);
    this.facing = new THREE.BufferAttribute(new Float32Array(count * 3), 3);
    made.setAttribute('position', this.at);
    made.setAttribute('normal', this.facing);
    made.setAttribute('color', new THREE.BufferAttribute(Float32Array.from({ length: count * 3 }, (_, i) => color.toArray()[i % 3]), 3));
    made.setAttribute('uv', new THREE.BufferAttribute(Float32Array.from({ length: count * 2 }, (_, i) => (i % 2 ? Math.floor(i / 2 / (SIDES + 1)) * 0.0095 : ((i / 2) % (SIDES + 1)) * 0.0095)), 2));
    const faces: number[] = [];
    for (let i = 0; i < RINGS; i += 1) {
      for (let s = 0; s < SIDES; s += 1) {
        const a = i * (SIDES + 1) + s;
        faces.push(a, a + 1, a + SIDES + 1, a + 1, a + SIDES + 2, a + SIDES + 1);
      }
    }
    made.setIndex(faces);
    this.mesh = new THREE.Mesh(made, material);
    this.mesh.castShadow = true;
    this.mesh.receiveShadow = true;
    this.mesh.frustumCulled = false;
  }

  set(a: THREE.Vector3, b: THREE.Vector3, c: THREE.Vector3, side: THREE.Vector3): void {
    const [ab, bc] = [b.clone().sub(a), c.clone().sub(b)];
    const [la, lb] = [ab.length(), bc.length()];
    ab.divideScalar(la);
    bc.divideScalar(lb);
    const bend = Math.acos(clamp(ab.dot(bc), -1, 1));
    const inside = bc.clone().sub(ab);
    if (inside.length() > 0.01) inside.normalize();
    const round = Math.min(0.085, la * 0.45, lb * 0.45);
    const spine = (u: number) => {
      const s = u * (la + lb) - la;
      if (s < -round) return a.clone().addScaledVector(ab, s + la);
      if (s > round) return b.clone().addScaledVector(bc, s);
      const t = (s + round) / (2 * round);
      return b.clone().addScaledVector(ab, -round * (1 - t) ** 2).addScaledVector(bc, round * t ** 2);
    };
    const middle = la / (la + lb);
    const pts = Array.from({ length: RINGS + 1 }, (_, i) => spine(i / RINGS));
    const x = side.clone();
    const ring = new THREE.Vector3();
    pts.forEach((p, i) => {
      const u = i / RINGS;
      const t = pts[Math.min(i + 1, RINGS)].clone().sub(pts[Math.max(i - 1, 0)]).normalize();
      x.addScaledVector(t, -x.dot(t)).normalize();
      const y = t.clone().cross(x);
      const near = Math.exp(-(((u - middle) / 0.13) ** 2)) * bend;
      for (let s = 0; s <= SIDES; s += 1) {
        const q = (s / SIDES) * Math.PI * 2;
        ring.copy(x).multiplyScalar(Math.cos(q)).addScaledVector(y, Math.sin(q));
        const pinch = Math.max(0, ring.dot(inside));
        const fold = Math.sin(u * 47 + this.seed + Math.sin(q + this.seed) * 1.7) * 0.5 + Math.sin(u * 29 - Math.cos(q * 2 + this.seed) * 1.4) * 0.5;
        const r = this.wide(u) + this.loose * fold * (0.35 + smooth(u, 0.55, 1) * 0.65) + near * pinch * (Math.sin((u - middle) * 105) * 0.0045 - 0.006) + near * (1 - pinch) * 0.002;
        this.at.setXYZ(i * (SIDES + 1) + s, p.x + ring.x * r, p.y + ring.y * r, p.z + ring.z * r);
      }
    });
    const [p, q, n] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
    const get = (i: number, s: number, into: THREE.Vector3) => into.fromBufferAttribute(this.at, i * (SIDES + 1) + ((s + SIDES) % SIDES));
    for (let i = 0; i <= RINGS; i += 1) {
      for (let s = 0; s <= SIDES; s += 1) {
        get(i, s + 1, p).sub(get(i, s - 1, n));
        get(Math.min(i + 1, RINGS), s, q).sub(get(Math.max(i - 1, 0), s, n));
        n.copy(p).cross(q).normalize();
        this.facing.setXYZ(i * (SIDES + 1) + s, n.x, n.y, n.z);
      }
    }
    this.at.needsUpdate = true;
    this.facing.needsUpdate = true;
  }
}

/** A ribbed band of cloth: `ring` gives its outline, seen from above. */
function band(ring: (a: number) => [x: number, z: number], tall: number, ribs: number, color: THREE.Color): THREE.BufferGeometry {
  const lines = 7;
  const count = ribs * 4;
  const [spots, colors, faces]: number[][] = [[], [], []];
  for (let j = 0; j <= lines; j += 1) {
    const v = j / lines;
    const puff = Math.sqrt(Math.max(0, 1 - (v * 2 - 1) ** 6)) * 0.004;
    for (let i = 0; i <= count; i += 1) {
      const a = (i / count) * Math.PI * 2;
      const [x, z] = ring(a);
      const rib = Math.cos((i / 4) * Math.PI * 2) * 0.0009;
      const long = Math.hypot(x, z);
      const k = (long + puff + rib + 0.003) / long;
      spots.push(x * k, v * tall, z * k);
      const shade = 0.72 + 0.28 * ((rib / 0.0009 + 1) / 2);
      colors.push(color.r * shade, color.g * shade, color.b * shade);
      if (j && i) {
        const o = j * (count + 1) + i;
        faces.push(o - count - 2, o - count - 1, o - 1, o - count - 1, o, o - 1);
      }
    }
  }
  const made = new THREE.BufferGeometry();
  made.setAttribute('position', new THREE.Float32BufferAttribute(spots, 3));
  made.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  made.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array((spots.length / 3) * 2), 2));
  made.setIndex([...faces].reverse());
  made.computeVertexNormals();
  return made;
}

/** The weave of the cloth: small soft bumps that repeat. */
function weave(size: number, deep: number): THREE.Texture {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const g = c.getContext('2d')!;
  const roll = dice(77);
  g.fillStyle = '#808080';
  g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 9000; i += 1) {
    const [x, y, v] = [roll() * 256, roll() * 256, Math.floor(128 + (roll() - 0.5) * deep)];
    g.strokeStyle = `rgba(${v},${v},${v},0.5)`;
    g.lineWidth = 1.5;
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x + (roll() - 0.5) * 7, y + (roll() - 0.5) * 7);
    g.stroke();
  }
  const map = new THREE.CanvasTexture(c);
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(1 / size, 1 / size);
  return map;
}

/** One arm, as if it were the left: x is out to the side, y up from the floor, z to the front, standing straight. */
export type Arm = { at: Vec; fingers: Vec; palm: Vec; elbow: Vec; grip: Grip; marker?: boolean };
/** Where a foot is and which way it points: out to the side, and heel up. */
export type Foot = { at: Vec; turn: number; tip: number; knee: Vec };
export type Stance = {
  hip: Vec; /** Forward, round to the left, and over to the left, in radians. */ lean: Vec;
  right: Arm; left: Arm; feet: { right: Foot; left: Foot };
};

/** The bend of a limb with two bones between `a` and `c`, towards `way`; and where its end really is. */
function reach(a: THREE.Vector3, c: THREE.Vector3, one: number, two: number, way: THREE.Vector3): [THREE.Vector3, THREE.Vector3] {
  const d = c.clone().sub(a);
  const far = clamp(d.length(), Math.abs(one - two) + 0.01, (one + two) * 0.999);
  d.normalize();
  const end = a.clone().addScaledVector(d, far);
  const k = (one * one - two * two + far * far) / (2 * far);
  const out = way.clone().addScaledVector(d, -way.dot(d)).normalize();
  return [a.clone().addScaledVector(d, k).addScaledVector(out, Math.sqrt(Math.max(0, one * one - k * k))), end];
}

export class Body {
  readonly root = new THREE.Group();
  /** Turns with the hips and carries the chest; put the head in `neck`. */
  readonly chest = new THREE.Group();
  readonly neck = new THREE.Group();
  private readonly seat: THREE.Mesh;
  private readonly sleeves: Tube[];
  private readonly legs: Tube[];
  private readonly cuffs: THREE.Mesh[];
  private readonly socks: THREE.Mesh[];
  readonly hands: Hand[];
  private readonly shoes: THREE.Group[];
  /** The marker in his right hand, when he writes. */
  private readonly marker: THREE.Mesh;

  constructor() {
    const solid = (geometry: THREE.BufferGeometry, material: THREE.Material, to: THREE.Object3D) => {
      const m = new THREE.Mesh(geometry, material);
      m.castShadow = true;
      m.receiveShadow = true;
      to.add(m);
      return m;
    };
    const fleece = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.95, bumpMap: weave(0.05, 150), bumpScale: 1.1, sheen: 0.35, sheenColor: new THREE.Color('#5f6679'), sheenRoughness: 0.6, side: THREE.DoubleSide });
    const cotton = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.92, bumpMap: weave(0.03, 90), bumpScale: 0.6, sheen: 0.2 });
    const twill = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.9, bumpMap: weave(0.025, 130), bumpScale: 0.9, side: THREE.DoubleSide });
    const metal = new THREE.MeshStandardMaterial({ color: '#8d8f96', roughness: 0.35, metalness: 0.9 });
    const cord = new THREE.MeshStandardMaterial({ color: '#1b2238', roughness: 0.9 });

    const inside = new THREE.Group();
    inside.position.y = -HIP;
    this.chest.add(inside);
    this.root.add(this.chest);
    solid(mesh(hoodie, [-0.25, 0.77, -0.2], [0.25, 1.44, 0.16], 0.0048, (p) => (hoodieIn(p) ? NAVY.clone().multiplyScalar(0.7) : NAVY), 0.035), fleece, inside);
    solid(mesh(shirt, [-0.2, 0.75, -0.16], [0.2, 1.36, 0.14], 0.0055, () => WHITE, 0.03), cotton, inside);
    // The neckband of the T-shirt.
    solid(rods([{ path: Array.from({ length: 41 }, (_, i) => {
      const a = (i / 40) * Math.PI * 2;
      const [x, z] = [Math.sin(a) * 0.069, Math.cos(a) * 0.071];
      const y = 1.318 - z * 0.42;
      return [x, y, z - 0.021] as Vec;
    }), r: () => 0.0095, color: WHITE }], 10), cotton, inside);
    // The band round the bottom, open at the front, and the zip up both edges.
    const round = (a: number): [number, number] => {
      let r = 0.25;
      for (let i = 0; i < 40; i += 1) r -= outer(Math.sin(a) * r, 0.86, Math.cos(a) * r) * 0.8;
      return [Math.sin(a) * r, Math.cos(a) * r];
    };
    const open = Math.asin(gap(0.8) / 0.125);
    const hem = solid(band((a) => round(mix(open, Math.PI * 2 - open, a / (Math.PI * 2))), 0.05, 74, NAVY), fleece, inside);
    hem.position.y = 0.782;
    for (const s of [-1, 1]) {
      const edge: Vec[] = Array.from({ length: 41 }, (_, i) => {
        const y = mix(0.785, 1.262, i / 40);
        return [s * (gap(y) + 0.001), y, front(outer, gap(y) + 0.006, Math.max(y, 0.818)) + 0.0005];
      });
      solid(rods([{ path: edge.map(([x, y, z]) => [x + s * 0.004, y, z]), r: () => 0.0042, color: NAVY }], 8), fleece, inside);
      const tooth = new THREE.InstancedMesh(new THREE.BoxGeometry(0.0052, 0.0022, 0.0036), metal, 118);
      const m = new THREE.Matrix4();
      for (let i = 0; i < 118; i += 1) {
        const u = (i / 117) * 40;
        const [p, q] = [edge[Math.floor(u)], edge[Math.min(40, Math.floor(u) + 1)]];
        const k = u % 1;
        tooth.setMatrixAt(i, m.makeTranslation(mix(p[0], q[0], k) - s * 0.0015, mix(p[1], q[1], k), mix(p[2], q[2], k)));
      }
      tooth.receiveShadow = true;
      inside.add(tooth);
      // A cord from the hood, with a knot at its end, and the slanted mouth of a pocket.
      const hang: Vec[] = Array.from({ length: 12 }, (_, i) => {
        const [x, y] = [0.079 + Math.sin(i * 0.5) * 0.0015, 1.272 - i * (s > 0 ? 0.0132 : 0.0118)];
        return [s * x, y, front(hoodie, x, y) + 0.003];
      });
      solid(rods([{ path: hang, r: (u) => (u > 0.93 ? 0.0046 : 0.0029), color: NAVY }], 8), cord, inside);
      const slit: Vec[] = Array.from({ length: 12 }, (_, i) => {
        const [x, y] = [mix(0.084, 0.106, i / 11), mix(0.985, 0.85, i / 11)];
        return [s * x, y, front(hoodie, x, y) + 0.0006];
      });
      solid(rods([{ path: slit, r: () => 0.0026, color: NAVY }], 6), cord, inside);
    }

    this.seat = solid(mesh(seat, [-0.18, 0.62, -0.15], [0.18, 0.93, 0.13], 0.008, () => GREY, 0.03), twill, this.root);
    this.seat.geometry.translate(0, -HIP, 0);
    const sleeve = (u: number) => along(u, [[0, 0.02], [0.09, 0.055], [0.2, 0.0585], [0.5, 0.05], [0.8, 0.045], [0.93, 0.045], [1, 0.034]]);
    this.sleeves = [1, 4].map((seed) => new Tube(fleece, NAVY, sleeve, 0.0024, seed));
    const leg = (u: number) => along(u, [[0, 0.073], [0.2, 0.075], [0.5, 0.062], [0.75, 0.0575], [1, 0.0605]]);
    this.legs = [2, 6].map((seed) => new Tube(twill, GREY, leg, 0.0021, seed));
    [...this.sleeves, ...this.legs].forEach((t) => this.root.add(t.mesh));
    this.cuffs = [0, 1].map(() => solid(band((a) => [Math.sin(a) * 0.0305, Math.cos(a) * 0.0285], 0.052, 34, NAVY), fleece, this.root));
    this.socks = [0, 1].map(() => solid(new THREE.CylinderGeometry(0.031, 0.029, 0.12, 24), new THREE.MeshStandardMaterial({ color: '#d8d6d2', roughness: 0.95 }), this.root));

    const skin = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.58, sheen: 0.35, sheenColor: new THREE.Color('#a8452e'), sheenRoughness: 0.6 });
    const made = mesh(hand, [-0.1, -0.2, -0.036], [0.08, 0.034, 0.054], 0.0022, ([x, y, z], n) => {
      const c = SKIN.clone().lerp(new THREE.Color('#dc9f7c'), smooth(n[2], 0.1, 0.8) * 0.55);
      let nail = 0;
      let tip = 0;
      joints.forEach((spots, i) => {
        const [p, q] = [spots[2], spots[3]];
        const k = clamp(((x - p[0]) * (q[0] - p[0]) + (y - p[1]) * (q[1] - p[1]) + (z - p[2]) * (q[2] - p[2])) / Math.hypot(q[0] - p[0], q[1] - p[1], q[2] - p[2]) ** 2, 0, 1.5);
        if (digit(i, x, y, z) > 0.002) return;
        tip = Math.max(tip, k);
        const back = i === 4 ? n[0] * -0.35 - n[2] * 0.9 : -n[2];
        nail = Math.max(nail, smooth(back, 0.72, 0.8) * smooth(k, 0.42, 0.5));
      });
      return c.lerp(new THREE.Color('#c96f52'), tip * 0.12).lerp(new THREE.Color('#e9b9a2'), nail * 0.8);
    }, 0.012);
    const at = made.getAttribute('position');
    const [which, share]: number[][] = [[], []];
    for (let i = 0; i < at.count; i += 1) {
      const [b, w] = held(at.getX(i), at.getY(i), at.getZ(i));
      which.push(...b);
      share.push(...w);
    }
    made.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(which, 4));
    made.setAttribute('skinWeight', new THREE.Float32BufferAttribute(share, 4));
    this.hands = [0, 1].map(() => new Hand(made, skin));
    this.hands.forEach((h) => this.root.add(h.root));

    this.marker = solid(new THREE.CapsuleGeometry(0.0068, 0.105, 6, 14), new THREE.MeshStandardMaterial({ color: '#1d1f24', roughness: 0.4 }), this.hands[0].root);
    this.marker.position.set(-0.033, -0.108, 0.036);
    this.marker.rotation.set(0.5, 0, -0.35);

    const leather = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.55, clearcoat: 0.12 });
    const upper = mesh(shoe, [-0.07, -0.01, -0.1], [0.07, 0.13, 0.21], 0.0031, ([x, y, z]) => {
      const side = Math.abs(x) > 0.02 && y > 0.03 && y < 0.088 - z * 0.22;
      const bar = side && Math.abs(z - 0.052 + (y - 0.05) * 0.55) < 0.025;
      const heel = z < -0.06 && y > 0.066;
      if (bar || heel) return new THREE.Color('#1f2a4a');
      if (y < 0.0265) return new THREE.Color(Math.abs(y - 0.0245) < 0.0018 ? '#b9b4ac' : '#efece6');
      return new THREE.Color('#e4e0d9');
    }, 0.014);
    this.shoes = [0, 1].map(() => {
      const g = new THREE.Group();
      solid(upper, leather, g);
      const lace = [0, 1, 2, 3, 4].map((i) => {
        const z = 0.092 - i * 0.0165;
        return { path: Array.from({ length: 9 }, (_, k) => {
          const x = (k / 8 - 0.5) * 0.046;
          let y = 0.16;
          for (let n = 0; n < 40; n += 1) y -= shoe(x, y, z + (i % 2 ? x : -x) * 0.12) * 0.8;
          return [x, y + 0.0012, z + (i % 2 ? x : -x) * 0.12] as Vec;
        }), r: () => 0.0029, color: new THREE.Color('#f4f2ee') };
      });
      solid(rods(lace, 8), leather, g);
      this.root.add(g);
      return g;
    });
    this.root.add(this.neck);
  }

  /** Puts every part where a stance says. `right` is his own right, on the left of the picture. */
  set({ hip, lean, right, left, feet }: Stance, breath = 0): void {
    const middle = new THREE.Vector3(...hip);
    this.chest.position.copy(middle);
    this.chest.rotation.set(lean[0], lean[1], -lean[2], 'YXZ');
    this.chest.scale.set(1 + breath * 0.006, 1 + breath * 0.004, 1 + breath * 0.014);
    this.chest.updateMatrix();
    this.seat.position.copy(middle);
    this.seat.rotation.set(lean[0] * 0.3, lean[1] * 0.6, -lean[2] * 0.4, 'YXZ');
    this.seat.updateMatrix();
    const onChest = (p: Vec, s: number) => new THREE.Vector3(p[0] * s, p[1] - HIP, p[2]).applyMatrix4(this.chest.matrix);
    this.neck.position.copy(onChest(NECK, 1));
    this.neck.rotation.copy(this.chest.rotation);
    this.marker.visible = Boolean(right.marker);
    const turned = (v: Vec, s: number) => new THREE.Vector3(v[0] * s, v[1], v[2]).normalize().applyQuaternion(this.chest.quaternion);

    [right, left].forEach((arm, i) => {
      const s = i ? 1 : -1;
      const from = onChest([SHOULDER[0], SHOULDER[1] + smooth(arm.at[1], 1.2, 1.5) * 0.02, SHOULDER[2]], s);
      const [elbow, wrist] = reach(from, onChest(arm.at, s), UPPER, FORE, turned(arm.elbow, s));
      const fore = wrist.clone().sub(elbow).normalize();
      const start = from.clone().addScaledVector(elbow.clone().sub(from).normalize(), -0.052);
      this.sleeves[i].set(start, elbow, wrist.clone().addScaledVector(fore, -0.03), new THREE.Vector3(0, 0, 1).applyQuaternion(this.chest.quaternion));
      this.cuffs[i].position.copy(wrist).addScaledVector(fore, -0.046);
      this.cuffs[i].quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), fore);
      const h = this.hands[i];
      h.root.position.copy(wrist).addScaledVector(fore, -0.004);
      const y = turned(arm.fingers, s).negate();
      const z = turned(arm.palm, s);
      z.addScaledVector(y, -z.dot(y)).normalize();
      const x = y.clone().cross(z).multiplyScalar(-s);
      h.root.matrixAutoUpdate = false;
      h.root.matrix.makeBasis(x, y, z).setPosition(h.root.position);
      h.set(arm.grip);
    });

    [feet.right, feet.left].forEach((foot, i) => {
      const s = i ? 1 : -1;
      const g = this.shoes[i];
      g.position.set(foot.at[0] * s, foot.at[1], foot.at[2]);
      g.scale.setScalar(1.18);
      g.rotation.set(foot.tip, foot.turn * s, 0, 'YXZ');
      g.updateMatrix();
      const ankle = new THREE.Vector3(0, ANKLE, -0.018).applyMatrix4(g.matrix);
      const top = new THREE.Vector3(s * 0.071, 0, 0).applyMatrix4(this.seat.matrix);
      const [knee, end] = reach(top, ankle, THIGH, SHIN, new THREE.Vector3(foot.knee[0] * s, foot.knee[1], foot.knee[2]).normalize());
      const shin = end.clone().sub(knee).normalize();
      this.legs[i].set(top.clone().addScaledVector(knee.clone().sub(top).normalize(), -0.02), knee, end.clone().addScaledVector(shin, 0.03), new THREE.Vector3(1, 0, 0));
      this.socks[i].position.copy(ankle).addScaledVector(shin, -0.02);
      this.socks[i].quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), shin);
    });
  }
}

/** The inside of the hood and of the open front, in shadow. */
const hoodieIn = ([x, y, z]: Vec) => ball(x, y, z, [0, 1.38, -0.02], 0.085) < 0 || (z > 0 && Math.abs(x) < gap(y) + 0.002 && y < 1.26);
