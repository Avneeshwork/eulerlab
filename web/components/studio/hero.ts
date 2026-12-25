/**
 * The drawn films' one character (ADR-257), played by one of a cast: a dot that grew a body,
 * a trader drawn as a stickman, or a professor. They share bones, hands, lips and moods. Hands go
 * where a scene asks them to, so the hero really holds, turns and points at things.
 */

import { clamp, mix, pop } from '@/lib/film';
import { FACES, blink } from '@/lib/speech';
import type { Face, Feeling, Lips, Moment, Pose } from '@/lib/speech';

import { C } from './skins';
import type { Cast } from './skins';

export type Spot = [x: number, y: number];
export type Grip = 'open' | 'flat' | 'loose' | 'point' | 'pinch' | 'fist';
export type Hero = {
  x: number; y: number; size: number;
  /** How far they lean, in radians; how far through a stride they are; how far off the ground. */
  lean?: number; stride?: number; hop?: number;
  /** Where a hand is wanted, how much (0 leaves it to the talking), and how its fingers are. */
  left?: Spot; right?: Spot; holdLeft?: number; holdRight?: number; gripLeft?: Grip; gripRight?: Grip;
  look?: Spot; mood?: Feeling; color?: string;
  /** Which way their weight is, from -1 to 1, and how full their lungs are: see `stand`. */
  sway?: number; breath?: number;
};
/** What makes them alive at a moment: see `lib/speech.ts`. */
export type Life = Moment & { time: number };

/** Where a hand is for each pose: out from the shoulder and up, in parts of an arm, then its fingers. */
type Reach = [out: number, up: number, grip: Grip];
const REACH: Record<Pose, [left: Reach, right: Reach]> = {
  rest: [[0.42, -0.78, 'loose'], [0.42, -0.78, 'loose']],
  offer: [[0.72, -0.34, 'flat'], [0.78, -0.26, 'flat']],
  show: [[0.4, -0.62, 'loose'], [0.86, 0.02, 'open']],
  point: [[0.4, -0.6, 'loose'], [0.56, 0.74, 'point']],
  count: [[0.36, -0.42, 'flat'], [0.58, 0.16, 'pinch']],
  wide: [[0.92, 0.12, 'open'], [0.92, 0.12, 'open']],
  heart: [[0.46, -0.6, 'loose'], [-0.06, -0.34, 'flat']],
  stop: [[0.4, -0.62, 'loose'], [0.66, 0.3, 'open']],
  chin: [[0.1, -0.46, 'flat'], [0.24, 0.12, 'pinch']],
  shrug: [[0.84, -0.06, 'flat'], [0.84, -0.06, 'flat']],
  cheer: [[0.62, 0.78, 'fist'], [0.62, 0.78, 'fist']],
};
/** Each finger: how far round from straight ahead, and how long. The first is the thumb. */
const FINGERS: Record<Grip, [turn: number, long: number][]> = {
  open: [[-1.25, 15], [-0.52, 21], [-0.17, 24], [0.17, 23], [0.52, 19]],
  flat: [[-1.05, 14], [-0.2, 21], [0, 23], [0.2, 21]],
  loose: [[-0.8, 12], [-0.22, 16], [0.06, 17], [0.34, 15]],
  point: [[-0.95, 10], [0, 28]],
  pinch: [[-0.42, 20], [0.02, 21], [0.6, 17], [0.95, 15]],
  fist: [[-0.75, 9]],
};

/** The bones of each of the cast. Heads are big, so the face can be read on a phone. */
type Bones = { hip: number; torso: number; head: number; leg: number; arm: number; broad: number; neck: number };
const BONES: Record<Cast, Bones> = {
  dot: { hip: 92, torso: 78, head: 55, leg: 49, arm: 50, broad: 13, neck: 0.91 },
  stick: { hip: 90, torso: 82, head: 60, leg: 39, arm: 47, broad: 29, neck: 1.02 },
  professor: { hip: 116, torso: 94, head: 47, leg: 52.3, arm: 55, broad: 39, neck: 1.06 },
};
export const bones = (): Bones => BONES[C.cast];

/**
 * Nobody stands like a post: the weight goes slowly from foot to foot, and the chest rises.
 * The bones of a leg are just long enough to reach the ground, so they stand up straight.
 */
export function stand(h: Hero, time: number): Hero {
  const still = h.stride === undefined && !h.hop;
  return { ...h, sway: still ? Math.sin(time * 0.8) : 0, breath: Math.sin(time * 1.9) };
}

const waist = (h: Hero): Spot => [(h.sway ?? 0) * 6, -bones().hip - (h.hop ?? 0) - (h.stride === undefined ? 0 : Math.abs(Math.sin(h.stride)) * 5)];
const neck = (h: Hero): Spot => {
  const [x, y] = waist(h);
  const { torso } = bones();
  // The chest comes back over the feet as the hips go out.
  return [x - (h.sway ?? 0) * 4 + Math.sin(h.lean ?? 0) * torso, y - Math.cos(h.lean ?? 0) * torso - (h.breath ?? 0) * 1.2];
};
/** The middle of the head, in the picture's own places. */
export const headOf = (h: Hero): Spot => {
  const [x, y] = neck(h);
  const up = bones().head * bones().neck;
  return [h.x + (x + Math.sin(h.lean ?? 0) * up) * h.size, h.y + (y - up) * h.size];
};
const shoulder = (h: Hero): Spot => {
  const [x, y] = neck(h);
  return [x, y + 16];
};
/** Where a hand ends up when it reaches for `to`: an arm is only so long. `side` is 1 for the right. */
export function handOf(h: Hero, to: Spot, side = 1): Spot {
  const [cx, sy] = shoulder(h);
  const { broad, arm } = bones();
  const sx = cx + side * broad;
  const [x, y] = [(to[0] - h.x) / h.size - sx, (to[1] - h.y) / h.size - sy];
  const far = Math.hypot(x, y) || 1;
  const k = Math.min(1, (arm * 2 - 2) / far);
  return [h.x + (sx + x * k) * h.size, h.y + (sy + y * k) * h.size];
}

/** The joint between two bones of `bone` that go from `a` to `b`; `side` says which way it bends. */
function joint(a: Spot, b: Spot, bone: number, side: number): Spot {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const far = Math.max(Math.hypot(dx, dy), 0.001);
  const out = Math.sqrt(Math.max(0, bone * bone - (far * far) / 4));
  return [(a[0] + b[0]) / 2 + (-dy / far) * out * side, (a[1] + b[1]) / 2 + (dx / far) * out * side];
}

/** The elbow: of the two ways an arm can bend, the one that hangs lower and further out. */
function elbow(a: Spot, b: Spot, side: number): Spot {
  const [p, q] = [joint(a, b, bones().arm, 1), joint(a, b, bones().arm, -1)];
  const good = ([x, y]: Spot) => y + x * side * 0.55;
  return good(p) > good(q) ? p : q;
}

/** A hand at the end of an arm that came from `from`: every part inked first, then filled, so they join up. */
function palm(g: CanvasRenderingContext2D, from: Spot, to: Spot, side: number, grip: Grip, color: string, size = 1): void {
  g.save();
  g.translate(...to);
  g.rotate(Math.atan2(to[1] - from[1], to[0] - from[0]));
  // The thumb is on top, whichever hand it is.
  g.scale(size, side * size);
  for (const [grow, ink] of [[5.5, C.ink], [0, color]] as const) {
    g.strokeStyle = ink;
    g.fillStyle = ink;
    g.lineWidth = 6.5 + grow * 1.7;
    for (const [turn, long] of FINGERS[grip]) {
      g.beginPath();
      g.moveTo(Math.cos(turn) * 5, Math.sin(turn) * 5);
      g.lineTo(Math.cos(turn) * long, Math.sin(turn) * long);
      g.stroke();
    }
    g.beginPath();
    g.arc(0, 0, 10.5 + grow, 0, Math.PI * 2);
    g.fill();
  }
  g.restore();
}

/** Draws the hero. `grown` is how much of the body has come out of the dot. */
export function hero(g: CanvasRenderingContext2D, h: Hero, life: Life, grown = 1): void {
  const { time, beat } = life;
  const head = headOf(h);
  const local = ([x, y]: Spot): Spot => [(x - h.x) / h.size, (y - h.y) / h.size];
  const face = local(head);
  const { torso, leg, arm: bone, broad } = bones();
  const cast = C.cast;
  // The head dips a little on each stressed word.
  face[1] += beat * 5;
  g.save();
  g.translate(h.x, h.y);
  g.scale(h.size, h.size);
  g.lineCap = 'round';
  g.lineJoin = 'round';
  g.strokeStyle = C.ink;
  if (grown > 0.02) {
    g.save();
    g.translate(...face);
    g.scale(grown, grown);
    g.translate(-face[0], -face[1]);
    const bend = (a: Spot, m: Spot, b: Spot, width: number) => {
      g.strokeStyle = C.ink;
      g.lineWidth = width;
      g.beginPath();
      g.moveTo(...a);
      // Rounded at the joint, like a line drawn in one go.
      g.quadraticCurveTo(m[0] * 1.35 - (a[0] + b[0]) * 0.175, m[1] * 1.35 - (a[1] + b[1]) * 0.175, ...b);
      g.stroke();
    };
    const hip = waist(h);
    const lift = h.hop ?? 0;
    if (C.shade) {
      g.fillStyle = C.shade;
      g.beginPath();
      g.ellipse(6, 0, (cast === 'professor' ? 62 : 52) * (1 - lift / 120), 11, 0, 0, Math.PI * 2);
      g.fill();
    }
    [1, -1].forEach((s) => {
      const walk = h.stride === undefined ? null : h.stride + (s > 0 ? 0 : Math.PI);
      const apart = cast === 'dot' ? 22 : cast === 'stick' ? 17 : 21;
      const foot: Spot = walk === null ? [s * apart, -6 - lift] : [Math.sin(walk) * 36, -6 - lift - Math.max(0, Math.cos(walk)) * 22];
      const from: Spot = [hip[0] + s * 11, hip[1]];
      if (cast !== 'dot') {
        const ankle: Spot = [foot[0], foot[1] - 7];
        // Standing, a knee gives a little outward; walking, forward.
        const [p, q] = [joint(from, ankle, leg, 1), joint(from, ankle, leg, -1)];
        const knee = walk === null ? (p[0] * s > q[0] * s ? p : q) : q;
        shoe(g, foot, walk === null ? s : 1, cast === 'stick' ? 0.86 : 1);
        limb(g, C.trousers, cast === 'stick' ? [18, 14] : [27, 20], from, knee, ankle);
        return;
      }
      bend(from, joint(from, foot, leg, -1), foot, 9);
      g.lineWidth = 13;
      g.beginPath();
      g.moveTo(...foot);
      g.lineTo(foot[0] + (walk === null ? s * 13 : 15), foot[1]);
      g.stroke();
    });
    const top = neck(h);
    const { from, to, since } = life.hands;
    const shrug = (to === 'shrug' ? pop(since, 0, 0.45) : from === 'shrug' ? 1 - pop(since, 0, 0.45) : 0) * 9;
    const arm = (s: number) => {
      const at: Spot = [shoulder(h)[0] + s * broad, shoulder(h)[1] - shrug];
      const i = s < 0 ? 0 : 1;
      // The left hand follows a moment after the right, and both swing a little past and back.
      const u = pop(since, i ? 0 : 0.07, 0.48);
      const [a, b] = [ease(REACH[from][i]), ease(REACH[to][i])];
      const mid = Math.sin(Math.PI * clamp(since / 0.42)) * 0.12;
      const away = mix(a[0], b[0], u) + mid + Math.sin(time * 1.9 + s) * 0.02;
      const up = mix(a[1], b[1], u) + mid * 0.6 + Math.sin(time * 1.4 + s * 2) * 0.025 - beat * (i ? 0.2 : 0.13);
      const free: Spot = [at[0] + s * away * bone * 2, at[1] - up * bone * 2];
      const [want, hold, grip] = i ? [h.right, h.holdRight ?? 1, h.gripRight] : [h.left, h.holdLeft ?? 1, h.gripLeft];
      const aim = want ? local(handOf(h, want, s)) : free;
      const k = want ? hold : 0;
      const hand: Spot = [mix(free[0], aim[0], k), mix(free[1], aim[1], k)];
      const turn = elbow(at, hand, s);
      if (cast === 'professor') sleeve(g, at, turn, hand, h.color ?? C.cloth);
      else if (cast === 'stick') {
        // Sleeves rolled to the elbow.
        cased(g, C.skin, 10, turn, hand);
        limb(g, C.shirt, [18, 15], at, turn, [mix(turn[0], hand[0], 0.22), mix(turn[1], hand[1], 0.22)]);
      } else bend(at, turn, hand, 9);
      const shape = k > 0.5 ? (grip ?? 'open') : u > 0.4 ? b[2] : a[2];
      palm(g, turn, hand, hand[0] >= turn[0] ? 1 : -1, shape, cast === 'dot' ? (h.color ?? C.skin) : C.skin, cast === 'dot' ? 1 : 0.92);
    };
    arm(-1);
    g.strokeStyle = C.ink;
    g.fillStyle = C.white;
    g.lineWidth = 7;
    g.save();
    g.translate(...hip);
    g.rotate(h.lean ?? 0);
    if (cast === 'dot') {
      g.beginPath();
      g.moveTo(-25, 8);
      g.lineTo(-17, -torso + 6 - shrug);
      g.quadraticCurveTo(0, -torso - 8 - shrug, 17, -torso + 6 - shrug);
      g.lineTo(25, 8);
      g.quadraticCurveTo(0, 18, -25, 8);
      g.fill();
      g.stroke();
    } else (cast === 'stick' ? office : jacket)(g, h, -torso - shrug, Math.sin(h.stride ?? time * 1.3) * (h.stride === undefined ? 1 : 5));
    g.restore();
    g.lineWidth = 8;
    if (cast !== 'dot') cased(g, C.skin, cast === 'professor' ? 22 : 15, [top[0], top[1] + 3], [face[0], face[1] + 20]);
    else {
      g.beginPath();
      g.moveTo(...top);
      g.lineTo(face[0], face[1] + 20);
      g.stroke();
    }
    arm(1);
    g.restore();
  }
  g.strokeStyle = C.ink;
  g.translate(...face);
  g.rotate(Math.sin(time * 0.9) * 0.04 + (h.lean ?? 0) * 0.4 + (life.hands.to === 'chin' ? 0.09 : 0));
  if (cast === 'dot') {
    g.fillStyle = h.color ?? C.skin;
    g.lineWidth = 7;
    g.beginPath();
    g.arc(0, 0, bones().head, 0, Math.PI * 2);
    g.fill();
    g.stroke();
  } else (cast === 'stick' ? trader : scholar)(g, h);
  const [lx, ly] = h.look ? local(h.look) : [face[0], face[1]];
  const far = Math.hypot(lx - face[0], ly - face[1]);
  const gaze: Spot = far < 1 ? [0, 0] : [(lx - face[0]) / far, (ly - face[1]) / far];
  g.globalAlpha *= clamp(grown * 1.4);
  const near = cast === 'professor' ? 0.35 : 1;
  g.translate(gaze[0] * 8 * near, gaze[1] * 5 * near);
  const wide = bones().head / (cast === 'professor' ? 52 : 44);
  g.scale(wide, wide);
  features(g, life.lips, h.mood ? FACES[h.mood] : life.face, gaze, blink(time));
  g.restore();
}

/** Brows, eyes and a mouth that shapes each sound. */
function features(g: CanvasRenderingContext2D, lips: Lips, face: Face, gaze: Spot, open: number): void {
  const dot = C.cast === 'dot';
  const pen = dot ? C.white : C.cast === 'stick' ? C.ink : '#7a2f2b';
  for (const s of [-1, 1]) {
    const tall = Math.max(1.6, 11.5 * face.eyes * open);
    g.fillStyle = C.white;
    g.beginPath();
    g.ellipse(s * 14.5, -5, 9.5, tall, 0, 0, Math.PI * 2);
    g.fill();
    if (!dot) {
      g.strokeStyle = C.ink;
      g.lineWidth = 2.6;
      g.stroke();
    }
    if (tall > 5) {
      g.fillStyle = C.ink;
      g.beginPath();
      g.arc(s * 14.5 + gaze[0] * 3.6, -5 + gaze[1] * 4, 5, 0, Math.PI * 2);
      g.fill();
    }
    // Worry lifts the inner end of a brow; a frown drops it.
    const y = -20.5 - face.raise * 5 - (s > 0 ? face.skew * 6 : 0);
    g.strokeStyle = dot ? C.ink : C.hair;
    g.lineWidth = dot ? 5 : 6;
    g.beginPath();
    g.moveTo(s * 7, y - face.worry * 5);
    g.quadraticCurveTo(s * 15, y - 4, s * 23, y + face.worry * 4 + 1);
    g.stroke();
  }
  if (C.cast === 'professor') {
    g.strokeStyle = '#3a2413';
    g.lineWidth = 3.4;
    for (const s of [-1, 1]) {
      g.beginPath();
      g.arc(s * 14.5, -4, 14, 0, Math.PI * 2);
      g.fillStyle = 'rgba(255,255,255,0.14)';
      g.fill();
      g.moveTo(s * 28.5, -6);
      g.lineTo(s * 37, -9);
      g.stroke();
    }
  }
  const { open: gap, wide, teeth, shut } = lips;
  const y = dot ? 20 : 25;
  if (C.cast === 'professor') {
    // The moustache lifts with the lip.
    const m = 13 - lips.open * 2;
    g.fillStyle = C.hair;
    g.beginPath();
    g.moveTo(0, m - 3);
    g.bezierCurveTo(8, m - 7, 15, m - 2, 21, m + 4);
    g.bezierCurveTo(14, m + 6, 6, m + 6, 0, m + 3);
    g.bezierCurveTo(-6, m + 6, -14, m + 6, -21, m + 4);
    g.bezierCurveTo(-15, m - 2, -8, m - 7, 0, m - 3);
    g.fill();
  }
  if (gap < 0.07 && teeth < 0.3 && shut < 0.3) {
    g.strokeStyle = pen;
    g.lineWidth = dot ? 5 : 4;
    g.beginPath();
    g.moveTo(-12, y - face.smile * 4);
    g.quadraticCurveTo(face.skew * 4, y + face.smile * 8, 12, y - face.smile * 4 - face.skew * 3);
    g.stroke();
    return;
  }
  // The corners go up or down with the mood, and in for O, out for E.
  const w = 14.5 + wide * 6 - gap * 1.5;
  const h = 2.2 + gap * 15 + teeth * 2.4;
  const corner = -face.smile * 3 * (1 - Math.max(0, -wide));
  const edge = new Path2D();
  edge.moveTo(-w, y + corner);
  edge.bezierCurveTo(-w * 0.75, y - h * 0.62, w * 0.75, y - h * 0.62, w, y + corner);
  edge.bezierCurveTo(w * 0.8, y + h * 1.15, -w * 0.8, y + h * 1.15, -w, y + corner);
  edge.closePath();
  g.save();
  g.fillStyle = '#3a1430';
  g.fill(edge);
  g.clip(edge);
  if (wide > -0.4 && (gap > 0.2 || teeth > 0.3)) {
    g.fillStyle = C.white;
    g.fillRect(-w, y - h, w * 2, h * (0.62 + teeth * 0.5));
  }
  if (gap > 0.4) {
    g.fillStyle = C.red;
    g.beginPath();
    g.ellipse(0, y + h * 0.95, w * 0.62, h * 0.45, 0, 0, Math.PI * 2);
    g.fill();
  }
  g.restore();
  g.strokeStyle = pen;
  g.lineWidth = 3.2;
  g.stroke(edge);
}

/** Fills and inks the path that `draw` makes. */
function part(g: CanvasRenderingContext2D, fill: string | CanvasGradient, draw: () => void, width = 6): void {
  g.beginPath();
  draw();
  g.fillStyle = fill;
  g.fill();
  if (!width) return;
  g.strokeStyle = C.ink;
  g.lineWidth = width;
  g.stroke();
}

/** A limb with something round it: inked first, then filled. */
function cased(g: CanvasRenderingContext2D, color: string, width: number, ...spots: Spot[]): void {
  for (const [w, ink] of [[width + 7, C.ink], [width, color]] as const) {
    g.strokeStyle = ink;
    g.lineWidth = w;
    g.beginPath();
    spots.forEach((s) => g.lineTo(...s));
    g.stroke();
  }
}

/** An arm or a leg in cloth, fuller above the joint than below it. */
function limb(g: CanvasRenderingContext2D, color: string, [upper, lower]: [number, number], a: Spot, b: Spot, c: Spot): void {
  for (const [grow, ink] of [[7, C.ink], [0, color]] as const) {
    g.strokeStyle = ink;
    for (const [width, from, to] of [[upper, a, b], [lower, b, c]] as const) {
      g.lineWidth = width + grow;
      g.beginPath();
      g.moveTo(...from);
      g.lineTo(...to);
      g.stroke();
    }
  }
}

/** A shoe that points the way `side` does, its sole on the ground. */
function shoe(g: CanvasRenderingContext2D, [x, y]: Spot, side: number, size: number): void {
  g.save();
  g.translate(x, y + 6);
  g.scale(side * size, size);
  part(g, C.shoe, () => {
    g.moveTo(-13, -3);
    g.quadraticCurveTo(-14, -19, 0, -19);
    g.quadraticCurveTo(9, -16, 18, -13);
    g.quadraticCurveTo(29, -11, 28, -3);
    g.closePath();
  }, 5);
  part(g, C.ink, () => g.roundRect(-15, -5, 45, 6, 3), 0);
  g.restore();
}

/** People let an idle arm hang close to the body, where the dot holds it out to be seen. */
const ease = (reach: Reach): Reach => (C.cast === 'dot' || reach[2] !== 'loose' ? reach : [reach[0] * 0.42, Math.max(-0.93, reach[1] - 0.24), 'loose']);

/** A tie from the knot at `top`, `long` far down, swinging a little. */
function tie(g: CanvasRenderingContext2D, color: string, top: number, long: number, wide: number, swing: number): void {
  part(g, color, () => {
    g.moveTo(-wide * 0.45, top + 9);
    g.lineTo(wide * 0.45, top + 9);
    g.lineTo(wide + swing, top + long * 0.82);
    g.lineTo(swing, top + long);
    g.lineTo(-wide + swing, top + long * 0.82);
    g.closePath();
  }, 3.5);
  part(g, color, () => {
    g.moveTo(-wide * 0.85, top);
    g.lineTo(wide * 0.85, top);
    g.lineTo(wide * 0.45, top + 11);
    g.lineTo(-wide * 0.45, top + 11);
    g.closePath();
  }, 3.5);
}

/** The trader's clothes: a shirt with short sleeves, a tie, a card on a ribbon and dark trousers. */
function office(g: CanvasRenderingContext2D, h: Hero, top: number, swing: number): void {
  part(g, C.trousers, () => {
    g.moveTo(-23, -10);
    g.lineTo(23, -10);
    g.quadraticCurveTo(27, 4, 25, 17);
    g.quadraticCurveTo(0, 6, -25, 17);
    g.quadraticCurveTo(-27, 4, -23, -10);
    g.closePath();
  });
  const shirt = () => {
    g.moveTo(-9, top);
    g.quadraticCurveTo(-34, top + 3, -37, top + 17);
    g.quadraticCurveTo(-30, top + 46, -24, -8);
    g.quadraticCurveTo(0, -1, 24, -8);
    g.quadraticCurveTo(30, top + 46, 37, top + 17);
    g.quadraticCurveTo(34, top + 3, 9, top);
    g.closePath();
  };
  part(g, C.shirt, shirt);
  g.save();
  g.beginPath();
  shirt();
  g.clip();
  part(g, 'rgba(40,60,110,0.14)', () => g.rect(-40, top, 18, 140), 0);
  g.restore();
  part(g, '#5a3420', () => g.rect(-24, -12, 48, 9), 3.5);
  part(g, C.gold, () => g.roundRect(-7, -13, 14, 13, 3), 3);
  tie(g, h.color ?? C.cloth, top + 5, 56, 8, swing * 1.5);
  // The card hangs on its ribbon and swings the other way.
  g.strokeStyle = C.blue;
  g.lineWidth = 3.5;
  g.beginPath();
  g.moveTo(-17, top + 6);
  g.lineTo(-16 - swing, top + 44);
  g.moveTo(-8, top + 3);
  g.lineTo(-16 - swing, top + 44);
  g.stroke();
  part(g, C.white, () => g.roundRect(-26 - swing, top + 43, 20, 25, 3), 3);
  part(g, C.blue, () => g.arc(-16 - swing, top + 52, 4, 0, Math.PI * 2), 0);
  part(g, C.mute, () => g.rect(-22 - swing, top + 60, 12, 3), 0);
  for (const s of [-1, 1]) {
    part(g, C.white, () => {
      g.moveTo(0, top + 6);
      g.lineTo(s * 20, top - 1);
      g.lineTo(s * 15, top + 17);
      g.closePath();
    }, 3.5);
  }
}

/** The trader's head: round and pale, hair combed up and back, and a headset to call the desk. */
function trader(g: CanvasRenderingContext2D, h: Hero): void {
  const r = bones().head;
  const hair = h.color === C.gold ? '#7a4a28' : h.color === C.green ? '#8b8480' : C.hair;
  part(g, C.skin, () => g.arc(0, 0, r, 0, Math.PI * 2), 6);
  g.save();
  g.beginPath();
  g.arc(0, 0, r - 3, 0, Math.PI * 2);
  g.clip();
  part(g, 'rgba(70,90,140,0.13)', () => g.ellipse(-r * 1.2, r * 0.2, r * 0.6, r * 1.2, 0, 0, Math.PI * 2), 0);
  g.restore();
  part(g, hair, () => {
    g.moveTo(-r * 0.98, -r * 0.02);
    g.bezierCurveTo(-r * 1.16, -r * 0.62, -r * 0.8, -r * 1.12, -r * 0.2, -r * 1.16);
    g.bezierCurveTo(r * 0.1, -r * 1.36, r * 0.74, -r * 1.3, r * 0.82, -r * 0.98);
    g.bezierCurveTo(r * 1.08, -r * 0.72, r * 1.08, -r * 0.3, r * 0.97, -r * 0.04);
    g.quadraticCurveTo(r * 0.86, -r * 0.3, r * 0.78, -r * 0.56);
    g.quadraticCurveTo(r * 0.1, -r * 0.5, -r * 0.42, -r * 0.74);
    g.quadraticCurveTo(-r * 0.72, -r * 0.5, -r * 0.98, -r * 0.02);
    g.closePath();
  }, 5);
  g.strokeStyle = 'rgba(255,255,255,0.22)';
  g.lineWidth = 4;
  g.beginPath();
  g.moveTo(-r * 0.3, -r * 0.92);
  g.quadraticCurveTo(r * 0.2, -r * 1.1, r * 0.6, -r * 0.92);
  g.stroke();
  if (!h.color) {
    // The arm of the headset ends beside the mouth, never over it.
    g.strokeStyle = C.ink;
    g.lineWidth = 5;
    g.beginPath();
    g.moveTo(-r * 0.98, r * 0.18);
    g.quadraticCurveTo(-r * 0.98, r * 0.66, -r * 0.58, r * 0.66);
    g.stroke();
    part(g, C.ink, () => g.ellipse(-r * 0.52, r * 0.65, 8, 5.5, 0, 0, Math.PI * 2), 0);
    part(g, C.cloth, () => g.roundRect(-r * 1.14, -r * 0.2, 19, 34, 9), 5);
  }
  g.strokeStyle = C.ink;
}

const lit = (g: CanvasRenderingContext2D, x0: number, y0: number, x1: number, y1: number, ...stops: string[]) => {
  const paint = g.createLinearGradient(x0, y0, x1, y1);
  stops.forEach((stop, i) => paint.addColorStop(i / (stops.length - 1), stop));
  return paint;
};

/** The professor's arm: a jacket sleeve with a patch on the elbow and a white cuff. */
function sleeve(g: CanvasRenderingContext2D, from: Spot, turn: Spot, to: Spot, cloth: string): void {
  const on = (a: Spot, b: Spot, u: number): Spot => [mix(a[0], b[0], u), mix(a[1], b[1], u)];
  cased(g, C.white, 14, on(turn, to, 0.6), on(turn, to, 0.84));
  limb(g, cloth, [25, 19], from, turn, on(turn, to, 0.68));
  g.strokeStyle = 'rgba(255,240,210,0.16)';
  g.lineWidth = 6;
  g.beginPath();
  g.moveTo(...on(from, turn, 0.1));
  g.lineTo(...on(from, turn, 0.85));
  g.stroke();
  part(g, '#7a4a28', () => g.ellipse(...turn, 8, 8, 0, 0, Math.PI * 2), 2.5);
}

/** The professor's jacket, with the shirt, tie and pocket square that go with it. */
function jacket(g: CanvasRenderingContext2D, h: Hero, top: number, swing: number): void {
  const cloth = h.color ?? C.cloth;
  part(g, C.trousers, () => g.roundRect(-27, -14, 54, 30, 8));
  const coat = () => {
    g.moveTo(-14, top);
    g.quadraticCurveTo(-44, top + 3, -52, top + 19);
    g.bezierCurveTo(-46, top + 46, -36, top + 56, -33, -26);
    g.quadraticCurveTo(-36, 0, -41 + swing, 27);
    g.quadraticCurveTo(swing, 36, 41 + swing, 27);
    g.quadraticCurveTo(36, 0, 33, -26);
    g.bezierCurveTo(36, top + 56, 46, top + 46, 52, top + 19);
    g.quadraticCurveTo(44, top + 3, 14, top);
    g.closePath();
  };
  part(g, cloth, coat);
  g.save();
  g.beginPath();
  coat();
  g.clip();
  // Light from the right, and the cross threads of tweed.
  part(g, lit(g, -46, 0, 46, 0, 'rgba(0,0,0,0.34)', 'rgba(0,0,0,0)', 'rgba(255,235,200,0.16)'), () => g.rect(-60, top - 10, 120, 160), 0);
  g.strokeStyle = 'rgba(255,240,215,0.1)';
  g.lineWidth = 1.6;
  g.beginPath();
  for (let i = -14; i < 14; i += 1) {
    g.moveTo(i * 9, top - 10);
    g.lineTo(i * 9 + 60, 40);
    g.moveTo(i * 9 + 60, top - 10);
    g.lineTo(i * 9, 40);
  }
  g.stroke();
  part(g, C.shirt, () => {
    g.moveTo(-16, top - 4);
    g.lineTo(16, top - 4);
    g.lineTo(1, top + 62);
    g.closePath();
  }, 3);
  g.restore();
  tie(g, h.color ? C.gold : C.red, top + 5, 50, 7, 0);
  for (const s of [-1, 1]) {
    part(g, cloth, () => {
      g.moveTo(s * 14, top - 1);
      g.lineTo(s * 27, top + 16);
      g.lineTo(s * 20, top + 26);
      g.lineTo(s * 25, top + 32);
      g.lineTo(1, top + 64);
      g.closePath();
    }, 3.5);
    part(g, C.white, () => {
      g.moveTo(0, top + 6);
      g.lineTo(s * 15, top - 5);
      g.lineTo(s * 12, top + 14);
      g.closePath();
    }, 3);
  }
  part(g, C.gold, () => {
    g.moveTo(23, top + 42);
    g.lineTo(28, top + 33);
    g.lineTo(32, top + 40);
    g.lineTo(37, top + 35);
    g.lineTo(38, top + 43);
    g.closePath();
  }, 2.5);
  g.strokeStyle = C.ink;
  g.lineWidth = 3.5;
  g.beginPath();
  g.moveTo(1, top + 64);
  g.lineTo(3 + swing * 0.7, 26);
  g.stroke();
  part(g, C.gold, () => g.arc(-3, top + 74, 3.4, 0, Math.PI * 2), 2);
}

/** The professor's head: grey hair combed back and a short beard; the glasses go on with the eyes. */
function scholar(g: CanvasRenderingContext2D, h: Hero): void {
  const hair = h.color === C.gold || h.color === C.red ? '#2c1d18' : C.hair;
  part(g, hair, () => g.ellipse(0, -10, 45, 44, 0, 0, Math.PI * 2), 5);
  for (const s of [-1, 1]) part(g, C.skin, () => g.ellipse(s * 40, 1, 7, 11, 0, 0, Math.PI * 2), 4);
  part(g, lit(g, -38, 0, 38, 0, '#93603c', C.skin, '#d59c6d', '#b47a4e'), () => {
    g.moveTo(-39, -6);
    g.bezierCurveTo(-39, -26, -30, -30, -20, -36);
    g.quadraticCurveTo(4, -26, 30, -33);
    g.bezierCurveTo(39, -24, 39, -14, 39, -4);
    g.bezierCurveTo(39, 30, 22, 49, 0, 49);
    g.bezierCurveTo(-22, 49, -39, 30, -39, -6);
    g.closePath();
  }, 4.5);
  part(g, hair, () => {
    g.moveTo(-19, 12);
    g.quadraticCurveTo(0, 4, 19, 12);
    g.bezierCurveTo(24, 32, 16, 55, 0, 57);
    g.bezierCurveTo(-16, 55, -24, 32, -19, 12);
    g.closePath();
  }, 3);
  for (const s of [-1, 1]) {
    part(g, hair, () => {
      g.moveTo(s * 39, -16);
      g.quadraticCurveTo(s * 31, -8, s * 33, 10);
      g.quadraticCurveTo(s * 37, 8, s * 39, 2);
      g.closePath();
    }, 0);
  }
  g.strokeStyle = 'rgba(255,255,255,0.35)';
  g.lineWidth = 3;
  g.beginPath();
  for (const [x, y] of [[-24, -42], [-4, -47], [16, -44]]) {
    g.moveTo(x, y + 8);
    g.quadraticCurveTo(x + 4, y - 2, x + 16, y);
  }
  g.stroke();
  part(g, '#b47a4e', () => g.ellipse(0, 4, 6, 5, 0, 0, Math.PI * 2), 0);
  g.strokeStyle = C.ink;
}
