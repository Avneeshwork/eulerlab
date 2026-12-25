/**
 * The film's people (ADR-255): the office's staff, standing up and talking. Every pose is
 * worked out from the time alone, never from the frame before, so frame 900 drawn on its
 * own is the same picture as frame 900 of the whole film.
 */

import * as THREE from 'three';

import { mix, smooth } from '@/lib/film';
import type { Gesture } from '@/lib/film';

import type { Paints, Palette } from '../terminal/office3d/paint';
import { Person } from '../terminal/office3d/person';

/** Shoulder, elbow, and how far the arm turns inward, left then right; then the head's turn and nod. */
type Limbs = [number, number, number, number, number, number, number, number];
const POSES: Record<Gesture, Limbs> = {
  talk: [-0.55, -1.25, -0.16, -0.7, -1.35, -0.16, 0, 0],
  point: [-0.3, -0.75, -0.12, -2.55, -0.25, -0.42, 0.25, -0.2],
  think: [-0.62, -1.5, 0.42, -1.05, -2.15, 0.3, 0.2, -0.12],
  cheer: [-2.75, -0.35, -0.45, -2.75, -0.35, -0.45, 0, -0.1],
  shrug: [-0.45, -1.45, -0.7, -0.45, -1.45, -0.7, -0.12, 0.05],
  warn: [-0.3, -0.75, -0.12, -1.0, -1.75, -0.3, 0, 0.02],
};

/** 0 to 1 with a swing past the end and back, like an arm thrown into a pose. */
const spring = (t: number) => (t <= 0 ? 0 : 1 - Math.exp(-t * 6.5) * (Math.cos(t * 8) + 0.8 * Math.sin(t * 8)));

/** Hand beats while talking: one every 0.7 s or so, some big, some small, never both hands alike. */
function beat(t: number, arm: number): number {
  const at = t / 0.72 + arm * 0.45;
  const k = Math.floor(at);
  const wild = Math.sin(k * 12.9898 + arm * 78.233) * 43758.5453;
  return Math.sin(Math.PI * (at - k)) ** 2 * (0.25 + 0.75 * (wild - Math.floor(wild)));
}

export class Actor extends Person {
  private readonly lips: THREE.Mesh;
  private readonly brows: THREE.Mesh[];

  constructor(name: string, p: Palette, paint: Paints) {
    super(name, p, paint);
    this.lips = new THREE.Mesh(new THREE.SphereGeometry(0.036, 18, 12), new THREE.MeshStandardMaterial({ color: '#5a1f22', roughness: 0.5 }));
    this.lips.position.set(0, -0.082, 0.176);
    this.head.add(this.lips);
    const dark = new THREE.MeshStandardMaterial({ color: '#2a211d', roughness: 0.9 });
    this.brows = [-1, 1].map((s) => {
      const brow = new THREE.Mesh(new THREE.CapsuleGeometry(0.0085, 0.045, 4, 8).rotateZ(Math.PI / 2), dark);
      brow.position.set(s * 0.072, 0.075, 0.184);
      this.head.add(brow);
      return brow;
    });
  }

  /**
   * `from` springs into `to`; `open` is the mouth, 0 to 1. `walk` is how much of a stride
   * they are in, and `object` says there is something beside them to look at.
   */
  act(time: number, into: number, from: Gesture, to: Gesture, open: number, { walk = 0, object = false } = {}): void {
    const t = time + this.phase;
    // Long lines go back and forth between the pose and plain talking, so nobody stands frozen.
    const held = into < 2.2 ? 1 : 0.5 + 0.5 * Math.cos(((into - 2.2) * Math.PI * 2) / 5);
    const goal = POSES[to].map((v, i) => mix(POSES.talk[i], v, held));
    const start = POSES[from].map((v, i) => mix(POSES.talk[i], v, 0.4));
    // Elbows arrive a little after shoulders, and the head after both.
    const late = [0, 0.07, 0.03, 0, 0.07, 0.03, 0.1, 0.1];
    const now = goal.map((v, i) => mix(start[i], v, spring(into - late[i])));
    const lively = 0.4 + open * 0.6;
    const shift = Math.sin(t * 0.85) + Math.sin(t * 0.52 + 1) * 0.4;
    const hop = to === 'cheer' && into < 1.5 ? Math.abs(Math.sin((into / 1.5) * Math.PI * 3)) * (1 - into / 1.5) : 0;
    const stride = Math.sin(time * 11) * walk;

    // The whole body leans over the feet, so they stay where they are.
    const lean = shift * 0.035;
    this.body.position.set(shift * 0.028, 0.81 + Math.sin(t * 1.7) * 0.005 + open * 0.008 + hop * 0.13 + Math.abs(stride) * 0.03, 0);
    this.body.rotation.set(0.02 + open * 0.035, Math.sin(t * 0.7) * 0.09 + (object ? 0.1 * held : 0), -lean);
    this.body.scale.set(1 - hop * 0.04, 1 + Math.sin(t * 1.7) * 0.008 + hop * 0.06, 1);
    this.arms.forEach(([upper, fore], i) => {
      const side = i === 0 ? 1 : -1;
      const k = i * 3;
      // A raised, pointing arm beats less than one that is only talking.
      const free = to === 'talk' ? 1 : i === 0 ? 0.9 : 1 - 0.65 * held;
      const hit = beat(t, i) * lively * free * (1 - walk);
      upper.rotation.x = mix(now[k], stride * 0.7 * side, walk) - hit * 0.72 + Math.sin(t * 2.1 + i * 2) * 0.05;
      upper.rotation.z = (now[k + 2] - hit * 0.2 + Math.sin(t * 1.3 + i) * 0.03) * side;
      fore.rotation.x = mix(now[k + 1], -0.6, walk) - hit * 0.85 + Math.sin(t * 2.7 + i) * 0.05;
    });
    this.legs.forEach(([thigh, shin], i) => {
      const step = i === 0 ? stride : -stride;
      thigh.rotation.set(-step * 0.55 - hop * 0.3, 0, i === 0 ? -0.05 : 0.05);
      shin.rotation.set(Math.max(0, step) * 0.7 + hop * 0.5, 0, i === 0 ? 0.05 : -0.05);
    });
    // They look over at the object as it lands, then back at you, then over again.
    const glance = object ? smooth(into, 0.25, 0.5) * (1 - smooth(into, 1.3, 1.6)) + (into > 3 ? Math.max(0, Math.sin((into - 3) * 1.3)) ** 3 : 0) : 0;
    const nod = beat(t, 0) * open;
    this.head.rotation.set(now[7] + nod * 0.13 - glance * 0.12, now[6] + Math.sin(t * 0.8) * 0.08 + glance * 0.5, Math.sin(t * 1.1) * 0.05 + lean);
    const blink = t % 3.7 < 0.13 || (t % 7.4 > 0.3 && t % 7.4 < 0.42);
    this.eyes.scale.y = blink ? 0.12 : 1;
    this.lips.visible = open > 0.2;
    this.mouth.visible = !this.lips.visible;
    this.lips.scale.set(1.15 - open * 0.25, 0.15 + open * 0.85, 0.4);
    const lift = { talk: 0.004, point: 0.012, think: 0.006, cheer: 0.018, shrug: 0.022, warn: -0.006 }[to] * held;
    const slant = { talk: 0, point: 0, think: 0.12, cheer: -0.08, shrug: -0.16, warn: 0.24 }[to] * held;
    this.brows.forEach((brow, i) => {
      brow.position.y = 0.075 + lift + nod * 0.016;
      brow.rotation.z = slant * (i === 0 ? -1 : 1);
    });
  }
}
