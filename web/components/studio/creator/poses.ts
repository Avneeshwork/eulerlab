/** The creator's poses (ADR-257), taken from the operator's own pictures: six standing or sitting, six from the chest up. */

import { GRIPS, HIP } from './body';
import type { Arm, Foot, Stance } from './body';
import type { Look } from './head';

export type Pose = Stance & { head: [nod: number, turn: number, tilt: number]; look: Look };
export type Corner = 'open' | 'board' | 'lean' | 'desk';
/** Which way he faces at the desk; the desk turns with him. */
export const AT_DESK = 0.72;

const CALM: Look = { jaw: 0, shut: 1, smile: 0.45, round: 0, brows: [0.05, 0.05], frown: 0, eyes: 1, gaze: [0, 0], glasses: 0 };
const TALK: Look = { ...CALM, jaw: 0.32, shut: 0.25, smile: 0.85, brows: [0.4, 0.4] };
const DOWN: Arm = { at: [0.215, 0.8, 0.02], fingers: [0.05, -1, 0.12], palm: [-1, 0, 0.1], elbow: [0.5, 0, -1], grip: GRIPS.rest };
const POCKET: Arm = { at: [0.152, 0.81, 0.035], fingers: [-0.42, -1, 0.05], palm: [-1, 0.1, 0], elbow: [1, 0, -0.7], grip: GRIPS.rest };
const foot = (x: number, z: number, turn: number): Foot => ({ at: [x, 0, z], turn, tip: 0, knee: [0.15, 0, 1] });
const FEET = { right: foot(0.1, 0, 0.22), left: foot(0.1, 0, 0.3) };
const up = { hip: [0, HIP, 0], lean: [0, 0, 0], feet: FEET, head: [0, 0, 0] } satisfies Partial<Pose>;

const ROOM: Look = { ...CALM, smile: 0.75 };
const OFFER: Arm = { at: [0.2, 1.045, 0.25], fingers: [0.32, 0.12, 1], palm: [-0.5, 1, 0.15], elbow: [0.6, -1, -0.5], grip: GRIPS.give };
const THUMB: Arm = { at: [0.2, 1.13, 0.26], fingers: [-1, 0.05, 0.35], palm: [-0.35, 0, -1], elbow: [0.9, -1, -0.2], grip: GRIPS.thumb };

/** Names say what he does. The first six are seen whole, the rest from the chest up. */
export const POSES = {
  stand: { ...up, right: DOWN, left: DOWN, look: CALM },
  wave: { ...up, right: POCKET, left: { at: [0.262, 1.27, 0.12], fingers: [0.16, 1, 0], palm: [0, 0, 1], elbow: [0.5, -1, -0.1], grip: GRIPS.open }, head: [0, 0, 0.05], look: TALK },
  board: {
    ...up, lean: [0, 0.42, 0], head: [0, 0.18, 0.02],
    right: { at: [-0.17, 1.15, 0.31], fingers: [-1, 0.22, 0.3], palm: [0.1, -0.35, -1], elbow: [0.5, -1, 0.2], grip: GRIPS.pen, marker: true },
    left: { at: [0.13, 0.985, 0.27], fingers: [0.35, 0.05, 1], palm: [-0.35, 1, 0.1], elbow: [0.8, -1, -0.3], grip: GRIPS.give },
    feet: { right: foot(0.1, 0, -0.1), left: foot(0.12, 0.02, 0.85) }, look: { ...TALK, gaze: [0.45, 0], brows: [0.6, 0.6] },
  },
  think: {
    ...up, hip: [0, HIP - 0.02, -0.02], lean: [-0.03, 0.1, 0.02], head: [0.07, -0.16, 0.03],
    right: { at: [0.03, 1.27, 0.185], fingers: [-0.42, 0.9, -0.2], palm: [-0.1, -0.2, -1], elbow: [0.6, -1, 0.35], grip: GRIPS.chin },
    left: { at: [-0.03, 1.03, 0.165], fingers: [-1, 0.16, 0], palm: [0, 0.1, -1], elbow: [1, -0.6, -0.1], grip: GRIPS.soft },
    feet: { right: { at: [0.02, 0, 0.03], turn: 0.25, tip: 0, knee: [0.1, 0, 1] }, left: { at: [-0.13, 0.0, 0.12], turn: 0.1, tip: 0.28, knee: [0.1, 0, 1] } },
    look: { ...CALM, smile: -0.1, brows: [-0.1, 0.6], frown: 0.3, eyes: 0.94, gaze: [-0.55, 0.05] },
  },
  offer: { ...up, right: OFFER, left: OFFER, look: TALK },
  sit: {
    hip: [0, 0.545, 0], lean: [0.1, 0.1, 0], head: [0.02, 0.1, 0.04],
    right: { at: [0.05, 1.082, 0.33], fingers: [-0.2, 0.12, 1], palm: [0, -1, -0.05], elbow: [0.9, -1, -0.4], grip: GRIPS.type },
    left: { at: [0.23, 1.16, 0.28], fingers: [0.35, 0.5, 0.85], palm: [-0.5, 0.75, -0.2], elbow: [0.6, -1, -0.4], grip: GRIPS.give },
    feet: { right: { at: [0.11, 0, 0.42], turn: 0.1, tip: 0, knee: [0.05, 1, 0.6] }, left: { at: [0.13, 0, 0.5], turn: 0.2, tip: 0, knee: [0.05, 1, 0.6] } }, look: { ...ROOM, gaze: [0.25, 0.05] },
  },
  thumb: { ...up, right: POCKET, left: THUMB, look: ROOM },
  hello: { ...up, right: { at: [0.262, 1.265, 0.15], fingers: [0.1, 1, 0.02], palm: [0, 0, 1], elbow: [0.6, -1, -0.1], grip: GRIPS.open }, left: DOWN, head: [0, 0, -0.03], look: TALK },
  idea: {
    ...up, head: [-0.02, -0.06, 0.09], right: { at: [0.108, 1.222, 0.205], fingers: [0.08, 1, -0.18], palm: [-0.55, 0.1, -0.7], elbow: [0.7, -1, 0], grip: GRIPS.point }, left: DOWN,
    look: { ...CALM, smile: 0.7, brows: [0.35, 0.8], gaze: [0.55, 0.5] },
  },
  explain: { ...up, right: { ...OFFER, at: [0.15, 1.07, 0.29], fingers: [-0.3, 0.05, 1], palm: [-0.55, 0.9, 0.1] }, left: { ...OFFER, at: [0.15, 1.07, 0.29], fingers: [-0.3, 0.05, 1], palm: [-0.55, 0.9, 0.1] }, head: [0, 0, -0.03], look: TALK },
  detail: {
    ...up, head: [0.05, -0.05, -0.03], right: { at: [0.155, 1.16, 0.25], fingers: [-0.25, 1, 0.12], palm: [-0.8, 0, 0.5], elbow: [0.7, -1, 0], grip: GRIPS.pinch }, left: DOWN,
    look: { ...CALM, jaw: 0.3, shut: 0.3, smile: -0.35, brows: [-0.45, -0.25], frown: 1, eyes: 0.95, glasses: 1 },
  },
  wow: {
    ...up, right: { at: [0.15, 1.09, 0.25], fingers: [-0.05, 0.9, 0.35], palm: [-1, 0, 0.3], elbow: [0.7, -1, -0.1], grip: GRIPS.soft }, left: { at: [0.15, 1.09, 0.25], fingers: [-0.05, 0.9, 0.35], palm: [-1, 0, 0.3], elbow: [0.7, -1, -0.1], grip: GRIPS.soft },
    look: { ...CALM, jaw: 0.45, shut: 0.1, smile: -0.1, round: 0.6, brows: [0.95, 0.95], eyes: 1.25 },
  },
  agree: { ...up, right: THUMB, left: DOWN, head: [0, 0, 0.02], look: CALM },
} satisfies Record<string, Pose>;
