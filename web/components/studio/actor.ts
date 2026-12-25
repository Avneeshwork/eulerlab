/**
 * The film's people (ADR-257): the office's staff, standing up and talking. Every pose is
 * worked out from the time alone, never from the frame before, so frame 900 drawn on its
 * own is the same picture as frame 900 of the whole film.
 */

import * as THREE from 'three';

import { mix, smooth } from '@/lib/film';
import { blink } from '@/lib/speech';
import type { Lips, Moment, Pose } from '@/lib/speech';

import type { Paints, Palette } from '../terminal/office3d/paint';
import { ARM, Person } from '../terminal/office3d/person';

/** Shoulder, elbow, and how far the arm turns inward, left then right; then the head's turn and nod. */
type Limbs = [number, number, number, number, number, number, number, number];
const POSES: Record<Pose, Limbs> = {
  rest: [-0.12, -0.45, -0.1, -0.12, -0.45, -0.1, 0, 0],
  offer: [-0.55, -1.2, -0.22, -0.7, -1.2, -0.26, 0, 0],
  show: [-0.25, -0.8, -0.1, -0.95, -0.75, -0.62, 0.16, 0],
  point: [-0.3, -0.75, -0.12, -2.55, -0.25, -0.42, 0.2, -0.16],
  count: [-0.5, -1.35, 0.16, -0.9, -1.75, -0.1, 0.05, 0.03],
  wide: [-0.8, -0.75, -0.85, -0.8, -0.75, -0.85, 0, -0.06],
  heart: [-0.2, -0.7, -0.1, -0.62, -1.75, 0.5, -0.08, 0.05],
  stop: [-0.3, -0.75, -0.12, -1.0, -1.75, -0.3, 0, 0.02],
  chin: [-0.62, -1.5, 0.42, -1.05, -2.15, 0.3, 0.2, -0.1],
  shrug: [-0.45, -1.45, -0.7, -0.45, -1.45, -0.7, -0.12, 0.05],
  cheer: [-2.75, -0.35, -0.45, -2.75, -0.35, -0.45, 0, -0.1],
};
/** How far the fingers curl in, 0 to 1: the first one, then the other three, then the thumb. Left, then right. */
type Curl = [first: number, others: number, thumb: number];
const OPEN: Curl = [0.05, 0.08, 0];
const LOOSE: Curl = [0.35, 0.42, 0.3];
const FIST: Curl = [1, 1, 0.9];
const HANDS: Record<Pose, [Curl, Curl]> = {
  rest: [LOOSE, LOOSE], offer: [OPEN, OPEN], show: [LOOSE, OPEN], point: [LOOSE, [0, 1, 0.9]], count: [OPEN, [0.55, 0.12, 0.7]], wide: [OPEN, OPEN],
  heart: [LOOSE, [0.15, 0.18, 0.2]], stop: [LOOSE, OPEN], chin: [LOOSE, [0.5, 0.9, 0.2]], shrug: [OPEN, OPEN], cheer: [FIST, FIST],
};

/** 0 to 1 with a swing past the end and back, like an arm thrown into a pose. */
const spring = (t: number) => (t <= 0 ? 0 : 1 - Math.exp(-t * 7.5) * (Math.cos(t * 8) + 0.9 * Math.sin(t * 8)));

export class Actor extends Person {
  private readonly lips = new THREE.Group();
  private readonly gap: THREE.Mesh;
  private readonly rim: THREE.Mesh;
  private readonly teeth: THREE.Mesh;
  private readonly tongue: THREE.Mesh;
  private readonly brows: THREE.Mesh[];
  /** The fingers of each hand: first, three others, thumb. */
  private readonly fingers: THREE.Group[][];

  constructor(name: string, p: Palette, paint: Paints) {
    super(name, p, paint);
    const flat = (color: THREE.ColorRepresentation, roughness = 0.6) => new THREE.MeshStandardMaterial({ color, roughness });
    const part = (r: number, material: THREE.Material, z: number) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(r, 22, 14), material);
      m.position.z = z;
      this.lips.add(m);
      return m;
    };
    this.rim = part(0.044, flat(this.skin.clone().lerp(new THREE.Color('#b8433f'), 0.55), 0.45), -0.004);
    this.gap = part(0.036, flat('#3d1216', 0.5), 0.0045);
    this.teeth = part(0.026, flat('#ffffff', 0.3), 0.0085);
    this.tongue = part(0.02, flat('#d8605f', 0.5), 0.0085);
    this.lips.position.set(0, -0.082, 0.174);
    this.lips.rotation.x = 0.2;
    this.head.add(this.lips);
    const dark = flat('#2a211d', 0.9);
    this.brows = [-1, 1].map((s) => {
      const brow = new THREE.Mesh(new THREE.CapsuleGeometry(0.0095, 0.048, 4, 8).rotateZ(Math.PI / 2), dark);
      brow.position.set(s * 0.072, 0.075, 0.184);
      this.head.add(brow);
      return brow;
    });
    const skin = flat(this.skin, 0.75);
    this.fingers = this.arms.map(([, fore], i) => {
      const inward = i === 0 ? 1 : -1;
      const finger = (x: number, z: number, long: number, r: number, turn: number) => {
        const root = new THREE.Group();
        root.position.set(x, -ARM - 0.034, z);
        root.rotation.z = turn;
        const m = new THREE.Mesh(new THREE.CapsuleGeometry(r, long, 4, 10).translate(0, -long / 2 - r * 0.6, 0), skin);
        m.castShadow = true;
        root.add(m);
        fore.add(root);
        return root;
      };
      return [
        ...[0.036, 0.013, -0.011, -0.034].map((x, k) => finger(x * inward, 0.004, [0.054, 0.062, 0.058, 0.046][k], 0.0172, x * inward * 4)),
        finger(0.05 * inward, 0.012, 0.04, 0.019, 0.85 * inward),
      ];
    });
  }

  /**
   * `t0` is the seconds since the shot began. `walk` is how much of a stride they are in, and
   * `object` says there is something beside them to look at.
   */
  act(time: number, t0: number, { lips, face, beat, hands: { from, to, since } }: Moment, { walk = 0, object = false } = {}): void {
    const t = time + this.phase;
    // Elbows arrive a little after shoulders, wrists after both, and the left hand after the right.
    const late = [0.05, 0.1, 0.08, 0, 0.05, 0.03, 0.08, 0.08];
    const now = POSES[to].map((v, i) => mix(POSES[from][i], v, spring(since - late[i])));
    const shift = Math.sin(t * 0.85) + Math.sin(t * 0.52 + 1) * 0.4;
    const cheers = to === 'cheer' && since < 1.5;
    const hop = cheers ? Math.abs(Math.sin((since / 1.5) * Math.PI * 3)) * (1 - since / 1.5) : 0;
    const stride = Math.sin(time * 11) * walk;
    const shrug = (to === 'shrug' ? spring(since) : from === 'shrug' ? 1 - spring(since) : 0) * 0.035;

    // The whole body leans over the feet, so they stay where they are.
    const lean = shift * 0.035;
    this.body.position.set(shift * 0.028, 0.81 + Math.sin(t * 1.7) * 0.005 + hop * 0.13 + Math.abs(stride) * 0.03, 0);
    this.body.rotation.set(0.02 + beat * 0.045, Math.sin(t * 0.7) * 0.09 + (object ? 0.08 : 0), -lean);
    this.body.scale.set(1 - hop * 0.04, 1 + Math.sin(t * 1.7) * 0.008 + hop * 0.06, 1);
    this.arms.forEach(([upper, fore], i) => {
      const side = i === 0 ? 1 : -1;
      const k = i * 3;
      // Hands come down on the stressed words, the right one harder; an arm held up high knocks less.
      const knock = beat * (i ? 1 : 0.65) * (now[k] < -2 ? 0.4 : 1) * (1 - walk);
      upper.position.y = 0.37 + shrug;
      upper.rotation.x = mix(now[k], stride * 0.7 * side, walk) + knock * 0.16 + Math.sin(t * 1.7 + i * 2) * 0.03;
      upper.rotation.z = (now[k + 2] + Math.sin(t * 1.3 + i) * 0.025) * side;
      fore.rotation.x = Math.min(0, mix(now[k + 1], -0.6, walk) + knock * 0.34 + Math.sin(t * 2.1 + i) * 0.03);
      const u = smooth(since, i ? 0.05 : 0.1, i ? 0.35 : 0.4);
      const curl = HANDS[to][i].map((v, f) => mix(HANDS[from][i][f], v, u));
      this.fingers[i].forEach((finger, f) => {
        const bent = curl[f === 0 ? 0 : f === 4 ? 2 : 1];
        // Each finger a little after the one before it, never quite still.
        finger.rotation.x = -(bent * 2.1 + Math.sin(t * 1.9 + f * 0.6 + i) * 0.05);
        finger.scale.y = 1 - bent * 0.35;
      });
    });
    this.legs.forEach(([thigh, shin], i) => {
      const step = i === 0 ? stride : -stride;
      thigh.rotation.set(-step * 0.55 - hop * 0.3, 0, i === 0 ? -0.05 : 0.05);
      shin.rotation.set(Math.max(0, step) * 0.7 + hop * 0.5, 0, i === 0 ? 0.05 : -0.05);
    });
    // They look over at the object as it lands, then back at you, then over again.
    const glance = object ? smooth(t0, 0.25, 0.5) * (1 - smooth(t0, 1.3, 1.6)) + (t0 > 3 ? Math.max(0, Math.sin((t0 - 3) * 1.3)) ** 3 : 0) : 0;
    this.head.position.y = 0.68 - shrug * 0.4;
    this.head.rotation.set(now[7] + beat * 0.13 - glance * 0.12, now[6] + Math.sin(t * 0.8) * 0.08 + glance * 0.5, Math.sin(t * 1.1) * 0.05 + lean + face.skew * 0.09);
    this.eyes.scale.y = Math.max(0.1, face.eyes * blink(t));
    this.eyes.scale.x = 0.97 + face.eyes * 0.03;
    this.speak(lips, face.smile);
    this.brows.forEach((brow, i) => {
      const s = i === 0 ? -1 : 1;
      brow.position.y = 0.077 + face.raise * 0.02 + (s > 0 ? face.skew * 0.018 : 0);
      brow.rotation.z = -s * face.worry * 0.42;
    });
  }

  /** The mouth: a smile or a frown at rest, and while talking the shape of each sound. */
  private speak({ open, wide, teeth, shut }: Lips, smile: number): void {
    const talks = open > 0.07 || teeth > 0.3 || shut > 0.3;
    this.lips.visible = talks;
    this.mouth.visible = !talks;
    // Turned over, the smile is a frown.
    this.mouth.scale.set(0.85 + Math.abs(smile) * 0.2, (smile < 0 ? -1 : 1) * Math.max(0.25, Math.abs(smile)), 1);
    this.mouth.position.y = smile < 0 ? -0.105 : -0.055;
    const w = 1.02 + wide * 0.34 - open * 0.12;
    const h = 0.1 + open * 0.95 + teeth * 0.14;
    this.gap.scale.set(w, h, 0.4);
    this.rim.scale.set(w * 0.98, h * 0.86 + 0.13, 0.38);
    this.teeth.visible = wide > -0.4 && (open > 0.2 || teeth > 0.3);
    this.teeth.position.y = h * 0.0165;
    this.teeth.scale.set(w * 1.02, 0.12 + Math.min(open, 0.6) * 0.3 + teeth * 0.08, 0.4);
    this.tongue.visible = open > 0.45;
    this.tongue.position.y = -h * 0.019;
    this.tongue.scale.set(w * 0.95, 0.35 + open * 0.2, 0.4);
  }
}
