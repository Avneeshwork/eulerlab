/** The creator (ADR-257): one head on one body, put into a pose, or talking and moving for a film. */

import * as THREE from 'three';

import { clamp, mix, settle, smooth } from '@/lib/film';
import { blink } from '@/lib/speech';
import type { Moment, Pose as Gesture } from '@/lib/speech';

import { Body, GRIPS, NECK, blend } from './body';
import type { Arm, Foot } from './body';
import { Head } from './head';
import { AT_DESK, POSES } from './poses';
import type { Corner, Pose } from './poses';
import type { Vec } from './sculpt';

/** Where the head turns, from the middle of the head. */
const PIVOT = new THREE.Vector3(0, -0.155, -0.03);
const HEAD = 1.52;

type Arms = { right: Arm; left: Arm; head?: Vec };
const { stand, wave, think, offer, thumb, idea, detail, hello } = POSES;
const PALM: Arm = { at: [0.2, 1.2, 0.27], fingers: [0.02, 1, -0.05], palm: [0, 0.05, 1], elbow: [0.6, -1, 0], grip: GRIPS.open };
const FISTS: Arm = { at: [0.255, 1.44, 0.14], fingers: [-0.1, 1, 0.1], palm: [-0.3, 0, 1], elbow: [1, -0.7, 0], grip: GRIPS.fist };
const APART: Arm = { at: [0.34, 1.1, 0.2], fingers: [0.75, 0.25, 0.7], palm: [-0.4, 0.75, 0.6], elbow: [0.5, -1, -0.5], grip: GRIPS.open };
const SHRUG: Arm = { at: [0.31, 1.13, 0.16], fingers: [0.95, 0.15, 0.4], palm: [-0.1, 1, 0.2], elbow: [0.3, -1, -0.2], grip: GRIPS.give };
/** What the arms do for each gesture the voice asks for. His left is by the object, on the right of the picture. */
const DOES: Record<Gesture, Arms> = {
  rest: { right: wave.right, left: stand.left },
  offer: { right: offer.right, left: offer.left },
  show: { right: wave.right, left: { at: [0.29, 1.2, 0.22], fingers: [0.75, 0.6, 0.35], palm: [-0.35, 0.45, 0.8], elbow: [0.4, -1, -0.2], grip: GRIPS.give }, head: [-0.02, 0.12, 0] },
  point: { right: wave.right, left: { ...idea.right, at: [0.2, 1.3, 0.2], palm: [-0.2, 0, 1] }, head: [-0.05, 0.08, -0.03] },
  count: { right: stand.right, left: { ...detail.right }, head: [0.03, 0, 0.02] },
  wide: { right: APART, left: APART },
  heart: { right: { at: [0.02, 1.13, 0.17], fingers: [-0.95, 0.3, 0.05], palm: [0, 0.05, -1], elbow: [1, -0.7, 0], grip: GRIPS.soft }, left: stand.left, head: [0.03, -0.05, -0.03] },
  stop: { right: stand.right, left: PALM, head: [0.02, 0, 0] },
  chin: { right: think.right, left: think.left, head: think.head },
  shrug: { right: SHRUG, left: SHRUG, head: [0.02, 0, 0.09] },
  cheer: { right: FISTS, left: FISTS, head: [-0.07, 0, 0] },
};

const between = (a: Vec, b: Vec, t: number) => a.map((v, i) => mix(v, b[i], t)) as Vec;
const slide = (a: Arm, b: Arm, t: number): Arm => ({
  at: between(a.at, b.at, t), fingers: between(a.fingers, b.fingers, t), palm: between(a.palm, b.palm, t), elbow: between(a.elbow, b.elbow, t), grip: blend(a.grip, b.grip, clamp(t)),
});
/** A hand on its way: anticipation pulls back, then it swings out, the wrist trails the arm, and the fingers open last. */
function reach(a: Arm, b: Arm, since: number): Arm {
  const antic = clamp(-since / 0.06) * 0.08;
  const [arm, wrist, fingers] = [settle(since, 0, 0.8), settle(since, 0.07, 0.8), settle(since, 0.12, 0.7)];
  const far = Math.hypot(...a.at.map((v, i) => v - b.at[i]));
  const out = Math.sin(Math.PI * clamp(arm)) * far;
  const overshoot = Math.max(0, 1 - arm) < 0.15 ? Math.sin((1 - arm) / 0.15 * Math.PI) * 0.025 : 0;
  const at = between(a.at, b.at, arm);
  return {
    at: [at[0] + out * 0.16 - antic * (b.at[0] - a.at[0]), at[1] - out * 0.03 - antic * 0.02 + overshoot, at[2] + out * 0.14 - antic * (b.at[2] - a.at[2])],
    fingers: between(a.fingers, b.fingers, wrist), palm: between(a.palm, b.palm, wrist), elbow: between(a.elbow, b.elbow, arm), grip: blend(a.grip, b.grip, clamp(fingers)),
  };
}
/** Between -1 and 1, never the same twice: how a living body drifts when it is not doing anything. */
const drift = (t: number, who: number) => Math.sin(t * 0.73 + who) * 0.45 + Math.sin(t * 1.27 + who * 2.3) * 0.33 + Math.sin(t * 2.11 + who * 4.1) * 0.22;

export type Doing = { walk?: number; object?: boolean; corner?: Corner; /** Seconds since he began to wave. */ wave?: number; /** 0 to 1: his thumb up. */ thumb?: number; glasses?: boolean };

export class Creator {
  readonly root = new THREE.Group();
  private readonly body = new Body();
  private readonly head = new Head();

  constructor() {
    this.root.add(this.body.root);
    this.body.neck.add(this.head.root);
  }

  put(pose: Pose, breath = 0): void {
    this.body.set(pose, breath);
    const [nod, turn, tilt] = pose.head;
    const { root } = this.head;
    root.rotation.set(nod, turn, -tilt, 'YXZ');
    root.position.set(0, HEAD - NECK[1], -NECK[2]).add(PIVOT).sub(PIVOT.clone().applyEuler(root.rotation));
    this.head.set(pose.look);
  }

  /** The same picture for the same time, whatever came before: nothing here is remembered. */
  act(time: number, t0: number, { lips, face, beat, hands: { from, to, since } }: Moment, { walk = 0, object = false, corner = 'open', wave: waving = -1, thumb: up = 0, glasses = false }: Doing = {}): void {
    const t = time;
    const seated = corner === 'desk';
    const base = { open: stand, desk: POSES.sit, board: stand, lean: think }[corner];
    const [was, is] = [DOES[from], DOES[to]];
    const move = (side: 'right' | 'left', late: number): Arm => reach(was[side], is[side], since - late);
    let [right, own] = [move('right', 0.08), move('left', 0)];
    const nod = between(was.head ?? [0, 0, 0], is.head ?? [0, 0, 0], settle(since, 0.05, 0.9));
    if (waving >= 0 && waving < 2.1) {
      const k = smooth(waving, 0.05, 0.55) * (1 - smooth(waving, 1.5, 2.1));
      const swing = Math.sin(waving * 9.5) * 0.3 * smooth(waving, 0.15, 0.6);
      own = slide(own, { ...hello.right, at: [0.262 + swing * 0.05, 1.29, 0.14], fingers: [0.1 + swing, 1, 0] }, k);
    }
    if (up > 0) own = slide(own, thumb.left, up);

    const sway = (Math.sin(t * 0.85) + Math.sin(t * 0.52 + 1) * 0.4) * (seated ? 0.3 : 1);
    const cheers = to === 'cheer' && since < 1.3 && !seated;
    const hop = cheers ? Math.abs(Math.sin((since / 1.3) * Math.PI * 2)) * (1 - since / 1.3) : 0;
    const alive = (arm: Arm, s: number): Arm => {
      const up = smooth(arm.at[1], 0.85, 1.05);
      const swing = Math.sin(time * 8 + (s > 0 ? 0 : Math.PI)) * walk;
      const at: Vec = [
        arm.at[0] + drift(t, s * 3) * 0.013 * up + beat * 0.008 * up,
        arm.at[1] + drift(t, s * 5 + 1) * 0.013 * up - beat * 0.042 * up * (s > 0 ? 1 : 0.6) + (seated ? 0.055 : 0),
        arm.at[2] + drift(t, s * 7 + 2) * 0.01 * up + beat * 0.024 * up + swing * 0.13 * (1 - up),
      ];
      const { fingers: f, thumb: h, spread } = arm.grip;
      const loose = up * 0.05;
      // The wrist gives a little on each beat.
      const wrist: Vec = [arm.fingers[0], arm.fingers[1] - beat * 0.16 * up, arm.fingers[2] + drift(t, s * 9) * 0.05 * up];
      return { ...arm, at, fingers: wrist, grip: { fingers: f.map((v, i) => v + Math.sin(t * 1.7 + i * 0.7 + s) * loose) as typeof f, thumb: h, spread } };
    };

    const step = (s: number): Foot => {
      const rest: Foot = base.feet[s > 0 ? 'left' : 'right'];
      const phase = time * 8 + (s > 0 ? Math.PI : 0);
      const lift = Math.max(0, Math.cos(phase)) * 0.055 * walk + hop * 0.09;
      return { ...rest, at: [rest.at[0], rest.at[1] + lift, rest.at[2] + Math.sin(phase) * 0.17 * walk], turn: rest.turn * (1 - walk), tip: mix(rest.tip, Math.max(0, -Math.sin(phase)) * 0.35, walk) };
    };
    const { hip } = base;
    const talks = clamp(lips.open * 3 + lips.teeth * 0.6 + lips.shut);
    const glance = object ? smooth(t0, 0.25, 0.5) * (1 - smooth(t0, 1.3, 1.6)) + (t0 > 3 ? Math.max(0, Math.sin((t0 - 3) * 1.3)) ** 3 : 0) : 0;
    const spot = Math.floor(t * 0.9);
    const jump = smooth(t * 0.9 - spot, 0, 0.05);
    const dart = (n: number) => mix(Math.sin((spot - 1) * 12.9 + n * 7.7), Math.sin(spot * 12.9 + n * 7.7), jump) * 0.09;
    const squint = beat * 0.08 + clamp(Math.sin(t * 0.4) * 0.04);
    const microBrow = Math.sin(t * 1.1 + 2.3) * 0.04;
    // The chest turns with the higher hand and the weight goes over to that side.
    const [lifted, other] = [clamp((own.at[1] - 0.85) / 0.4, 0, 1.2), clamp((right.at[1] - 0.85) / 0.4, 0, 1.2)];
    const pull = (lifted - other) * (seated ? 0.5 : 1);

    this.root.rotation.y += seated ? AT_DESK : 0;
    const breathCycle = Math.sin(t * 1.9);
    const breathY = breathCycle * 0.002;
    const breathLean = breathCycle * 0.004;
    this.put({
      hip: [hip[0] + sway * 0.016 + pull * 0.014, hip[1] - 0.006 + hop * 0.1 - Math.abs(Math.sin(time * 8)) * 0.02 * walk + Math.sin(t * 1.6) * 0.0015 + breathY, hip[2]],
      lean: [(seated ? 0.09 : 0.015) + beat * 0.035 + breathLean, drift(t, 4) * 0.045 + pull * 0.075 + (object ? 0.05 : 0), -sway * 0.014 - pull * 0.022],
      right: alive(right, -1), left: alive(own, 1), feet: { right: step(-1), left: step(1) },
      head: [
        nod[0] + beat * 0.075 - glance * 0.1 + drift(t, 11) * 0.02,
        nod[1] + drift(t, 12) * 0.06 - pull * 0.05 + glance * 0.38 - (seated ? AT_DESK * 0.72 : 0),
        nod[2] + drift(t, 13) * 0.032 + pull * 0.02 + face.skew * 0.07,
      ],
      look: {
        jaw: clamp(lips.open * 0.72 + lips.teeth * 0.05),
        shut: lips.shut > 0.3 ? 1 : clamp(1 - lips.open * 2.6 - lips.teeth * 0.5, 0, 1),
        smile: 0.3 + mix(face.smile * 0.8, face.smile * 0.45 + Math.max(0, lips.wide) * 0.5, talks),
        round: Math.max(0, -lips.wide) * talks,
        brows: [face.raise * 0.75 - face.skew * 0.35 + beat * 0.12 + 0.05 + microBrow, face.raise * 0.75 + face.skew * 0.6 + beat * 0.12 + 0.05 - microBrow * 0.5],
        frown: clamp(-face.worry * 1.6 + Math.max(0, face.worry) * 0.55 + squint),
        eyes: mix(1, face.eyes, 0.6) * (0.97 - squint * 0.3) * blink(t),
        gaze: [glance * 0.6 + dart(1) - (seated ? AT_DESK * 0.35 : 0), glance * 0.35 + dart(2) * 0.6], glasses: Number(glasses),
      },
    }, Math.sin(t * 1.9));
  }
}
