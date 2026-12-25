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

  /** `from` turns into `to` over the first half second; `open` is the mouth, 0 to 1. */
  act(time: number, into: number, from: Gesture, to: Gesture, open: number): void {
    const t = time + this.phase;
    const turn = smooth(into, 0, 0.55);
    const now = POSES[to].map((v, i) => mix(POSES[from][i], v, turn));
    const lively = 0.35 + open * 0.65;
    const beat = [Math.sin(t * 2.9), Math.sin(t * 2.3 + 1.7)];
    const breath = Math.sin(t * 1.7);

    this.body.position.y = 0.81 + breath * 0.004;
    this.body.rotation.set(0.02, Math.sin(t * 0.7) * 0.05, Math.sin(t * 0.9) * 0.012);
    this.arms.forEach(([upper, fore], i) => {
      const side = i === 0 ? 1 : -1;
      const k = i * 3;
      const sway = to === 'talk' || to === 'shrug' ? 0.2 : to === 'cheer' ? 0.12 : 0.05;
      upper.rotation.x = now[k] + beat[i] * sway * 0.6 * lively;
      upper.rotation.z = (now[k + 2] + beat[1 - i] * sway * 0.25) * side;
      fore.rotation.x = now[k + 1] + beat[i] * sway * lively;
    });
    this.legs.forEach(([thigh, shin], i) => {
      thigh.rotation.set(0, 0, i === 0 ? -0.05 : 0.05);
      shin.rotation.set(0, 0, i === 0 ? 0.05 : -0.05);
    });
    this.head.rotation.set(now[7] + Math.sin(t * 2.6) * 0.035 * lively, now[6] + Math.sin(t * 0.8) * 0.07, Math.sin(t * 1.3) * 0.035);
    this.eyes.scale.y = t % 3.7 < 0.13 ? 0.12 : 1;
    this.lips.visible = open > 0.2;
    this.mouth.visible = !this.lips.visible;
    this.lips.scale.set(1.1 - open * 0.25, 0.15 + open * 0.75, 0.4);
    const lift = { talk: 0.004, point: 0.012, think: 0.006, cheer: 0.018, shrug: 0.022, warn: -0.006 }[to] * turn;
    const slant = { talk: 0, point: 0, think: 0.12, cheer: -0.08, shrug: -0.16, warn: 0.24 }[to] * turn;
    this.brows.forEach((brow, i) => {
      brow.position.y = 0.075 + lift + open * 0.004;
      brow.rotation.z = slant * (i === 0 ? -1 : 1);
    });
  }
}
