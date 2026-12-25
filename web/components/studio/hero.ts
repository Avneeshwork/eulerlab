/**
 * The flat film's one character (ADR-257): a dot that grew a body. The dot is the head, and
 * between shots it travels alone and leads the eye to the next idea. Hands go where a scene
 * asks them to, so the hero really holds, turns and points at things.
 */

import { clamp, mix, pop } from '@/lib/film';
import { FACES, blink } from '@/lib/speech';
import type { Face, Feeling, Lips, Moment, Pose } from '@/lib/speech';

export const C = { paper: '#f4f7fe', ink: '#1d2747', blue: '#3b82f6', gold: '#ffbf3f', green: '#2fbf83', red: '#f2605c', white: '#ffffff', soft: '#d5dff3', mute: '#6d7a9c' };
export type Spot = [x: number, y: number];
export type Grip = 'open' | 'flat' | 'loose' | 'point' | 'pinch' | 'fist';
export type Hero = {
  x: number; y: number; size: number;
  /** How far they lean, in radians; how far through a stride they are; how far off the ground. */
  lean?: number; stride?: number; hop?: number;
  /** Where a hand is wanted, how much (0 leaves it to the talking), and how its fingers are. */
  left?: Spot; right?: Spot; holdLeft?: number; holdRight?: number; gripLeft?: Grip; gripRight?: Grip;
  look?: Spot; mood?: Feeling; color?: string;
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

const HIP = 92;
const TORSO = 78;
/** A big head, so the face can be read on a phone. */
export const HEAD = 55;
const LEG = 49;
const ARM = 50;

const waist = (h: Hero): Spot => [0, -HIP - (h.hop ?? 0) - (h.stride === undefined ? 0 : Math.abs(Math.sin(h.stride)) * 5)];
const neck = (h: Hero): Spot => {
  const [x, y] = waist(h);
  return [x + Math.sin(h.lean ?? 0) * TORSO, y - Math.cos(h.lean ?? 0) * TORSO];
};
/** The middle of the head, in the picture's own places. */
export const headOf = (h: Hero): Spot => {
  const [x, y] = neck(h);
  return [h.x + (x + Math.sin(h.lean ?? 0) * 50) * h.size, h.y + (y - 50) * h.size];
};
const shoulder = (h: Hero): Spot => {
  const [x, y] = neck(h);
  return [x, y + 16];
};
/** How far each shoulder is from the middle. */
const BROAD = 13;
/** Where a hand ends up when it reaches for `to`: an arm is only so long. `side` is 1 for the right. */
export function handOf(h: Hero, to: Spot, side = 1): Spot {
  const [cx, sy] = shoulder(h);
  const sx = cx + side * BROAD;
  const [x, y] = [(to[0] - h.x) / h.size - sx, (to[1] - h.y) / h.size - sy];
  const far = Math.hypot(x, y) || 1;
  const k = Math.min(1, (ARM * 2 - 2) / far);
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
  const [p, q] = [joint(a, b, ARM, 1), joint(a, b, ARM, -1)];
  const good = ([x, y]: Spot) => y + x * side * 0.55;
  return good(p) > good(q) ? p : q;
}

/** A hand at the end of an arm that came from `from`: every part inked first, then filled, so they join up. */
function palm(g: CanvasRenderingContext2D, from: Spot, to: Spot, side: number, grip: Grip, color: string): void {
  g.save();
  g.translate(...to);
  g.rotate(Math.atan2(to[1] - from[1], to[0] - from[0]));
  // The thumb is on top, whichever hand it is.
  g.scale(1, side);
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
    [1, -1].forEach((s) => {
      const walk = h.stride === undefined ? null : h.stride + (s > 0 ? 0 : Math.PI);
      const foot: Spot = walk === null ? [s * 22, -6 - lift] : [Math.sin(walk) * 36, -6 - lift - Math.max(0, Math.cos(walk)) * 22];
      const from: Spot = [hip[0] + s * 11, hip[1]];
      bend(from, joint(from, foot, LEG, -1), foot, 9);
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
      const at: Spot = [shoulder(h)[0] + s * BROAD, shoulder(h)[1] - shrug];
      const i = s < 0 ? 0 : 1;
      // The left hand follows a moment after the right, and both swing a little past and back.
      const u = pop(since, i ? 0 : 0.07, 0.48);
      const [a, b] = [REACH[from][i], REACH[to][i]];
      const mid = Math.sin(Math.PI * clamp(since / 0.42)) * 0.12;
      const away = mix(a[0], b[0], u) + mid + Math.sin(time * 1.9 + s) * 0.02;
      const up = mix(a[1], b[1], u) + mid * 0.6 + Math.sin(time * 1.4 + s * 2) * 0.025 - beat * (i ? 0.2 : 0.13);
      const free: Spot = [at[0] + s * away * ARM * 2, at[1] - up * ARM * 2];
      const [want, hold, grip] = i ? [h.right, h.holdRight ?? 1, h.gripRight] : [h.left, h.holdLeft ?? 1, h.gripLeft];
      const aim = want ? local(handOf(h, want, s)) : free;
      const k = want ? hold : 0;
      const hand: Spot = [mix(free[0], aim[0], k), mix(free[1], aim[1], k)];
      const turn = elbow(at, hand, s);
      bend(at, turn, hand, 9);
      palm(g, turn, hand, hand[0] >= turn[0] ? 1 : -1, k > 0.5 ? (grip ?? 'open') : u > 0.4 ? b[2] : a[2], h.color ?? C.blue);
    };
    arm(-1);
    g.strokeStyle = C.ink;
    g.fillStyle = C.white;
    g.lineWidth = 7;
    g.save();
    g.translate(...hip);
    g.rotate(h.lean ?? 0);
    g.beginPath();
    g.moveTo(-25, 8);
    g.lineTo(-17, -TORSO + 6 - shrug);
    g.quadraticCurveTo(0, -TORSO - 8 - shrug, 17, -TORSO + 6 - shrug);
    g.lineTo(25, 8);
    g.quadraticCurveTo(0, 18, -25, 8);
    g.fill();
    g.stroke();
    g.restore();
    g.lineWidth = 8;
    g.beginPath();
    g.moveTo(...top);
    g.lineTo(face[0], face[1] + 20);
    g.stroke();
    arm(1);
    g.restore();
  }
  g.strokeStyle = C.ink;
  g.translate(...face);
  g.rotate(Math.sin(time * 0.9) * 0.04 + (h.lean ?? 0) * 0.4 + (life.hands.to === 'chin' ? 0.09 : 0));
  g.fillStyle = h.color ?? C.blue;
  g.lineWidth = 7;
  g.beginPath();
  g.arc(0, 0, HEAD, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  const [lx, ly] = h.look ? local(h.look) : [face[0], face[1]];
  const far = Math.hypot(lx - face[0], ly - face[1]);
  const gaze: Spot = far < 1 ? [0, 0] : [(lx - face[0]) / far, (ly - face[1]) / far];
  g.globalAlpha *= clamp(grown * 1.4);
  g.translate(gaze[0] * 8, gaze[1] * 5);
  g.scale(HEAD / 44, HEAD / 44);
  features(g, life.lips, h.mood ? FACES[h.mood] : life.face, gaze, blink(time));
  g.restore();
}

/** Brows, eyes and a mouth that shapes each sound. */
function features(g: CanvasRenderingContext2D, lips: Lips, face: Face, gaze: Spot, open: number): void {
  for (const s of [-1, 1]) {
    const tall = Math.max(1.6, 11.5 * face.eyes * open);
    g.fillStyle = C.white;
    g.beginPath();
    g.ellipse(s * 14.5, -5, 9.5, tall, 0, 0, Math.PI * 2);
    g.fill();
    if (tall > 5) {
      g.fillStyle = C.ink;
      g.beginPath();
      g.arc(s * 14.5 + gaze[0] * 3.6, -5 + gaze[1] * 4, 5, 0, Math.PI * 2);
      g.fill();
    }
    // Worry lifts the inner end of a brow; a frown drops it.
    const y = -20.5 - face.raise * 5 - (s > 0 ? face.skew * 6 : 0);
    g.strokeStyle = C.ink;
    g.lineWidth = 5;
    g.beginPath();
    g.moveTo(s * 7, y - face.worry * 5);
    g.quadraticCurveTo(s * 15, y - 4, s * 23, y + face.worry * 4 + 1);
    g.stroke();
  }
  const { open: gap, wide, teeth, shut } = lips;
  const y = 20;
  if (gap < 0.07 && teeth < 0.3 && shut < 0.3) {
    g.strokeStyle = C.white;
    g.lineWidth = 5;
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
  g.strokeStyle = C.white;
  g.lineWidth = 3.2;
  g.stroke(edge);
}
