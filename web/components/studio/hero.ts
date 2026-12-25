/**
 * The flat film's one character (ADR-257): a dot that grew a body. The dot is the head, and
 * between shots it travels alone and leads the eye to the next idea. Hands go where a scene
 * asks them to, so the hero really holds, turns and points at things.
 */

import { clamp, mix } from '@/lib/film';

export const C = { paper: '#f4f7fe', ink: '#1d2747', blue: '#3b82f6', gold: '#ffbf3f', green: '#2fbf83', red: '#f2605c', white: '#ffffff', soft: '#d5dff3', mute: '#6d7a9c' };
export type Spot = [x: number, y: number];
export type Hero = {
  x: number; y: number; size: number;
  /** How far they lean, in radians; how far through a stride they are; how far off the ground. */
  lean?: number; stride?: number; hop?: number;
  left?: Spot; right?: Spot;
  look?: Spot; mood?: 'happy' | 'flat' | 'sad'; color?: string;
};

const HIP = 92;
const TORSO = 78;
const HEAD = 44;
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
  return [h.x + (x + Math.sin(h.lean ?? 0) * 40) * h.size, h.y + (y - 40) * h.size];
};
const shoulder = (h: Hero): Spot => {
  const [x, y] = neck(h);
  return [x, y + 16];
};
/** Where a hand ends up when it reaches for `to`: an arm is only so long. */
export function handOf(h: Hero, to: Spot): Spot {
  const [sx, sy] = shoulder(h);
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

/** Draws the hero. `grown` is how much of the body has come out of the dot; `open` is the mouth. */
export function hero(g: CanvasRenderingContext2D, h: Hero, time: number, open = 0, grown = 1): void {
  const head = headOf(h);
  const local = ([x, y]: Spot): Spot => [(x - h.x) / h.size, (y - h.y) / h.size];
  const face = local(head);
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
    const at = shoulder(h);
    const arm = (to: Spot | undefined, s: number) => {
      const rest: Spot = [at[0] + s * (46 + Math.sin(time * 2 + s) * 3), at[1] + 74 - Math.abs(Math.sin(time * 3.1 + s)) * open * 34];
      const hand = to ? local(handOf(h, to)) : rest;
      bend(at, joint(at, hand, ARM, hand[0] >= at[0] ? 1 : -1), hand, 9);
      g.fillStyle = h.color ?? C.blue;
      g.lineWidth = 6;
      g.beginPath();
      g.arc(...hand, 10, 0, Math.PI * 2);
      g.fill();
      g.stroke();
    };
    arm(h.left, -1);
    g.fillStyle = C.white;
    g.lineWidth = 7;
    g.save();
    g.translate(...hip);
    g.rotate(h.lean ?? 0);
    g.beginPath();
    g.moveTo(-25, 8);
    g.lineTo(-17, -TORSO + 6);
    g.quadraticCurveTo(0, -TORSO - 8, 17, -TORSO + 6);
    g.lineTo(25, 8);
    g.quadraticCurveTo(0, 18, -25, 8);
    g.fill();
    g.stroke();
    g.restore();
    arm(h.right, 1);
    g.lineWidth = 8;
    g.beginPath();
    g.moveTo(...top);
    g.lineTo(face[0], face[1] + 20);
    g.stroke();
    g.restore();
  }
  g.translate(...face);
  g.fillStyle = h.color ?? C.blue;
  g.lineWidth = 7;
  g.beginPath();
  g.arc(0, 0, HEAD, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  const [lx, ly] = h.look ? local(h.look) : [face[0], face[1]];
  const far = Math.hypot(lx - face[0], ly - face[1]);
  const turn: Spot = far < 1 ? [0, 0] : [((lx - face[0]) / far) * 13, ((ly - face[1]) / far) * 9];
  const shown = clamp(grown * 1.4);
  g.globalAlpha *= shown;
  g.translate(turn[0], turn[1]);
  g.fillStyle = C.white;
  const blink = time % 3.4 < 0.12 ? 0.12 : 1;
  for (const x of [-13, 13]) {
    g.beginPath();
    g.ellipse(x, -6, 6, 8.5 * blink, 0, 0, Math.PI * 2);
    g.fill();
  }
  g.strokeStyle = C.white;
  g.lineWidth = 5;
  g.beginPath();
  if (open > 0.18) {
    g.ellipse(0, 15, 8.5, mix(2, 9, open), 0, 0, Math.PI * 2);
    g.fill();
  } else {
    const curve = { happy: 7, flat: 0, sad: -7 }[h.mood ?? 'happy'];
    g.moveTo(-10, 14 - curve / 2);
    g.quadraticCurveTo(0, 14 + curve, 10, 14 - curve / 2);
    g.stroke();
  }
  g.restore();
}
