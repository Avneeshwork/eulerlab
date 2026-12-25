/**
 * The drawn films' one character (ADR-257), played by one of a cast: a dot that grew a body,
 * a stickman in a waistcoat, or a king. They share bones, hands, lips and moods. Hands go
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
type Bones = { hip: number; torso: number; head: number; leg: number; arm: number; broad: number };
const BONES: Record<Cast, Bones> = {
  dot: { hip: 92, torso: 78, head: 55, leg: 49, arm: 50, broad: 13 },
  stick: { hip: 66, torso: 88, head: 66, leg: 36, arm: 50, broad: 25 },
  royal: { hip: 112, torso: 84, head: 41, leg: 58, arm: 56, broad: 37 },
};
export const bones = (): Bones => BONES[C.cast];

const waist = (h: Hero): Spot => [0, -bones().hip - (h.hop ?? 0) - (h.stride === undefined ? 0 : Math.abs(Math.sin(h.stride)) * 5)];
const neck = (h: Hero): Spot => {
  const [x, y] = waist(h);
  const { torso } = bones();
  return [x + Math.sin(h.lean ?? 0) * torso, y - Math.cos(h.lean ?? 0) * torso];
};
/** The middle of the head, in the picture's own places. */
export const headOf = (h: Hero): Spot => {
  const [x, y] = neck(h);
  const up = bones().head * 0.91;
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
      g.ellipse(6, 0, (cast === 'royal' ? 74 : 52) * (1 - lift / 120), 11, 0, 0, Math.PI * 2);
      g.fill();
    }
    [1, -1].forEach((s) => {
      const walk = h.stride === undefined ? null : h.stride + (s > 0 ? 0 : Math.PI);
      const foot: Spot = walk === null ? [s * 22, -6 - lift] : [Math.sin(walk) * 36, -6 - lift - Math.max(0, Math.cos(walk)) * 22];
      const from: Spot = [hip[0] + s * 11, hip[1]];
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
      const [a, b] = [REACH[from][i], REACH[to][i]];
      const mid = Math.sin(Math.PI * clamp(since / 0.42)) * 0.12;
      const away = mix(a[0], b[0], u) + mid + Math.sin(time * 1.9 + s) * 0.02;
      const up = mix(a[1], b[1], u) + mid * 0.6 + Math.sin(time * 1.4 + s * 2) * 0.025 - beat * (i ? 0.2 : 0.13);
      const free: Spot = [at[0] + s * away * bone * 2, at[1] - up * bone * 2];
      const [want, hold, grip] = i ? [h.right, h.holdRight ?? 1, h.gripRight] : [h.left, h.holdLeft ?? 1, h.gripLeft];
      const aim = want ? local(handOf(h, want, s)) : free;
      const k = want ? hold : 0;
      const hand: Spot = [mix(free[0], aim[0], k), mix(free[1], aim[1], k)];
      const turn = elbow(at, hand, s);
      if (cast === 'royal') sleeve(g, at, turn, hand);
      else bend(at, turn, hand, 9);
      const shape = k > 0.5 ? (grip ?? 'open') : u > 0.4 ? b[2] : a[2];
      palm(g, turn, hand, hand[0] >= turn[0] ? 1 : -1, shape, cast === 'dot' ? (h.color ?? C.skin) : cast === 'stick' ? C.ink : C.skin, cast === 'royal' ? 0.92 : 1);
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
    } else (cast === 'stick' ? kurta : robes)(g, h, -torso - shrug, Math.sin(h.stride ?? time * 1.3) * (h.stride === undefined ? 1.5 : 7));
    g.restore();
    g.lineWidth = 8;
    if (cast === 'royal') {
      g.lineWidth = 27;
      g.strokeStyle = C.skin;
    }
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
  if (cast === 'dot') {
    g.fillStyle = h.color ?? C.skin;
    g.lineWidth = 7;
    g.beginPath();
    g.arc(0, 0, bones().head, 0, Math.PI * 2);
    g.fill();
    g.stroke();
  } else (cast === 'stick' ? hairy : crowned)(g, h, time);
  const [lx, ly] = h.look ? local(h.look) : [face[0], face[1]];
  const far = Math.hypot(lx - face[0], ly - face[1]);
  const gaze: Spot = far < 1 ? [0, 0] : [(lx - face[0]) / far, (ly - face[1]) / far];
  g.globalAlpha *= clamp(grown * 1.4);
  const near = cast === 'royal' ? 0.45 : 1;
  g.translate(gaze[0] * 8 * near, gaze[1] * 5 * near);
  const wide = bones().head / (cast === 'royal' ? 50 : 44);
  g.scale(wide, wide);
  features(g, life.lips, h.mood ? FACES[h.mood] : life.face, gaze, blink(time));
  g.restore();
}

/** Brows, eyes and a mouth that shapes each sound. */
function features(g: CanvasRenderingContext2D, lips: Lips, face: Face, gaze: Spot, open: number): void {
  const dot = C.cast === 'dot';
  const pen = dot ? C.white : C.cast === 'stick' ? C.ink : '#d98d74';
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
  const { open: gap, wide, teeth, shut } = lips;
  const y = dot ? 20 : 25;
  if (!dot) {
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

/** The stickman's clothes: a long kurta that swings, and a waistcoat over it. */
function kurta(g: CanvasRenderingContext2D, h: Hero, top: number, swing: number): void {
  const body = () => {
    g.moveTo(-25, top + 12);
    g.quadraticCurveTo(0, top - 4, 25, top + 12);
    g.bezierCurveTo(33, top + 40, 33, 6, 35 + swing, 26);
    g.quadraticCurveTo(swing, 36, -35 + swing, 26);
    g.bezierCurveTo(-33, 6, -33, top + 40, -25, top + 12);
    g.closePath();
  };
  part(g, '#f6eedd', body);
  g.save();
  g.beginPath();
  body();
  g.clip();
  part(g, 'rgba(120,80,60,0.18)', () => g.rect(-40, top, 17, 160), 0);
  for (const s of [-1, 1]) {
    part(g, h.color ?? C.cloth, () => {
      g.moveTo(s * 8, top - 6);
      g.lineTo(s * 10, -4);
      g.lineTo(s * 20, 8);
      g.lineTo(s * 44, 6);
      g.lineTo(s * 44, top - 6);
      g.closePath();
    }, 4.5);
  }
  g.restore();
  part(g, 'rgba(0,0,0,0)', body);
  for (const y of [0.35, 0.58, 0.81]) part(g, C.ink, () => g.arc(0, top * (1 - y), 2.6, 0, Math.PI * 2), 0);
}

/** The stickman's head: round and pale, with a side parting. */
function hairy(g: CanvasRenderingContext2D, h: Hero): void {
  const r = bones().head;
  const hair = h.color === C.gold || h.color === C.green ? '#8b8480' : C.hair;
  part(g, hair, () => g.ellipse(0, -5, r + 3, r + 1, 0, 0, Math.PI * 2), 6);
  const face = () => {
    g.moveTo(-r * 0.93, -r * 0.12);
    g.bezierCurveTo(-r * 0.8, -r * 0.5, -r * 0.5, -r * 0.42, -r * 0.3, -r * 0.72);
    g.bezierCurveTo(0, -r * 0.42, r * 0.5, -r * 0.6, r * 0.93, -r * 0.1);
    g.bezierCurveTo(r * 1.08, r * 0.55, r * 0.62, r, 0, r);
    g.bezierCurveTo(-r * 0.62, r, -r * 1.08, r * 0.55, -r * 0.93, -r * 0.12);
    g.closePath();
  };
  part(g, C.skin, face, 5);
  g.save();
  g.beginPath();
  face();
  g.clip();
  part(g, 'rgba(120,90,110,0.14)', () => g.ellipse(-r * 1.25, r * 0.2, r * 0.6, r * 1.2, 0, 0, Math.PI * 2), 0);
  g.restore();
  g.strokeStyle = C.ink;
}

const lit = (g: CanvasRenderingContext2D, x0: number, y0: number, x1: number, y1: number, ...stops: string[]) => {
  const paint = g.createLinearGradient(x0, y0, x1, y1);
  stops.forEach((stop, i) => paint.addColorStop(i / (stops.length - 1), stop));
  return paint;
};
const GILT = ['#fff0b0', '#eeb53a', '#9a5f14'];

/** A king's arm: bare, with an armlet and bangles. */
function sleeve(g: CanvasRenderingContext2D, from: Spot, turn: Spot, to: Spot): void {
  const line = (width: number, color: string, ...spots: Spot[]) => {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.beginPath();
    spots.forEach((s) => g.lineTo(...s));
    g.stroke();
  };
  const on = (a: Spot, b: Spot, u: number): Spot => [mix(a[0], b[0], u), mix(a[1], b[1], u)];
  line(27, C.ink, from, turn, to);
  line(21, C.skin, from, turn, to);
  line(6, 'rgba(255,205,150,0.35)', on(from, turn, 0.1), on(from, turn, 0.85));
  g.lineCap = 'butt';
  line(28, C.ink, on(from, turn, 0.42), on(from, turn, 0.66));
  line(24, '#eeb53a', on(from, turn, 0.46), on(from, turn, 0.62));
  line(26, C.ink, on(turn, to, 0.6), on(turn, to, 0.84));
  line(22, '#eeb53a', on(turn, to, 0.64), on(turn, to, 0.8));
  g.lineCap = 'round';
}

/** A king's chest, sash, belt and pleated silk. */
function robes(g: CanvasRenderingContext2D, h: Hero, top: number, swing: number): void {
  const silk = h.color ?? C.cloth;
  const hem = bones().hip - 14;
  part(g, silk, () => {
    g.moveTo(-30, -4);
    g.quadraticCurveTo(-52, hem * 0.55, -48 + swing, hem);
    g.quadraticCurveTo(swing, hem + 12, 48 + swing, hem);
    g.quadraticCurveTo(52, hem * 0.55, 30, -4);
    g.closePath();
  });
  for (let i = -3; i <= 3; i += 1) {
    g.strokeStyle = i % 2 ? 'rgba(0,0,0,0.3)' : 'rgba(255,235,190,0.28)';
    g.lineWidth = 3;
    g.beginPath();
    g.moveTo(i * 6, 6);
    g.quadraticCurveTo(i * 13, hem * 0.5, i * 13 + swing, hem - 2);
    g.stroke();
  }
  g.strokeStyle = '#eeb53a';
  g.lineWidth = 8;
  g.beginPath();
  g.moveTo(-46 + swing, hem - 5);
  g.quadraticCurveTo(swing, hem + 6, 46 + swing, hem - 5);
  g.stroke();
  const chest = () => {
    g.moveTo(-16, top + 2);
    g.quadraticCurveTo(-46, top + 4, -49, top + 24);
    g.quadraticCurveTo(-36, top + 54, -29, 2);
    g.quadraticCurveTo(0, 10, 29, 2);
    g.quadraticCurveTo(36, top + 54, 49, top + 24);
    g.quadraticCurveTo(46, top + 4, 16, top + 2);
    g.closePath();
  };
  part(g, lit(g, -46, 0, 46, 0, '#7d4524', C.skin, '#c98652', '#91552f'), chest);
  g.save();
  g.beginPath();
  chest();
  g.clip();
  g.strokeStyle = 'rgba(60,20,10,0.4)';
  g.lineWidth = 3;
  g.beginPath();
  g.moveTo(-30, top + 40);
  g.quadraticCurveTo(-14, top + 50, 0, top + 40);
  g.quadraticCurveTo(14, top + 50, 30, top + 40);
  g.moveTo(0, top + 40);
  g.lineTo(0, 0);
  g.stroke();
  for (const [width, color] of [[24, C.ink], [18, C.red], [4, '#eeb53a']] as const) {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.beginPath();
    g.moveTo(-40, top - 4);
    g.lineTo(34, 6);
    g.stroke();
  }
  g.restore();
  for (const [deep, r, color] of [[20, 2.8, '#fff7e0'], [31, 3.4, '#eeb53a']] as const) {
    for (let i = -5; i <= 5; i += 1) part(g, color, () => g.arc(i * (deep * 0.17 + 1.2), top + 2 + deep * (1 - (i / 5.6) ** 2), r, 0, Math.PI * 2), 1.4);
  }
  part(g, lit(g, 0, -9, 0, 9, ...GILT), () => g.roundRect(-33, -8, 66, 17, 7), 4.5);
  part(g, C.red, () => g.arc(0, 0, 6.5, 0, Math.PI * 2), 3);
}

/** A king's head: a beard, earrings and a tall crown. */
function crowned(g: CanvasRenderingContext2D, h: Hero, time: number): void {
  for (const s of [-1, 1]) {
    part(g, C.hair, () => g.ellipse(s * 27, 16, 13, 27, s * -0.15, 0, Math.PI * 2), 0);
    part(g, C.skin, () => g.ellipse(s * 35, 2, 6.5, 10, 0, 0, Math.PI * 2), 3.5);
    part(g, '#eeb53a', () => g.arc(s * 36 + Math.sin(time * 2.2) * 1.2, 17, 6.5, 0, Math.PI * 2), 3);
  }
  part(g, lit(g, -34, 0, 34, 0, '#8a4f2b', C.skin, '#c98652', '#95582f'), () => g.ellipse(0, 0, 34, 42, 0, 0, Math.PI * 2), 5);
  part(g, C.hair, () => {
    g.moveTo(-34, 0);
    g.bezierCurveTo(-28, 14, -22, 7, 0, 8);
    g.bezierCurveTo(22, 7, 28, 14, 34, 0);
    g.bezierCurveTo(36, 34, 20, 52, 0, 60);
    g.bezierCurveTo(-20, 52, -36, 34, -34, 0);
  }, 0);
  const gilt = lit(g, 0, -118, 0, -20, ...GILT);
  part(g, gilt, () => {
    g.moveTo(-37, -20);
    g.quadraticCurveTo(-46, -50, -39, -64);
    g.lineTo(-25, -50);
    g.quadraticCurveTo(-20, -84, -8, -94);
    g.lineTo(0, -116);
    g.lineTo(8, -94);
    g.quadraticCurveTo(20, -84, 25, -50);
    g.lineTo(39, -64);
    g.quadraticCurveTo(46, -50, 37, -20);
    g.quadraticCurveTo(0, -36, -37, -20);
  }, 5);
  part(g, h.color ?? C.green, () => g.ellipse(0, -60, 8, 12, 0, 0, Math.PI * 2), 3);
  for (const s of [-1, 1]) part(g, C.red, () => g.arc(s * 25, -38, 5, 0, Math.PI * 2), 2.5);
  part(g, C.red, () => g.ellipse(0, -21, 2.6, 7, 0, 0, Math.PI * 2), 0);
  g.strokeStyle = C.ink;
}
