/**
 * One member of staff in 3D (ADR-246). The pose is the desk's state: typing only while a
 * run is open, a raised hand when something waits for you, hands on the face at a
 * problem, eyes shut while paused. They stand up and walk only to carry a real folder.
 * Breathing and blinking mean nothing.
 */

import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

import type { DeskState } from '@/lib/api';
import { look } from '@/lib/floorPlan';
import type { Paints, Palette } from './paint';

export type Pose = DeskState | 'you' | 'carry' | 'walk';

const THIGH = 0.36;
const SHIN = 0.4;
export const ARM = 0.25;
const SEATED = 0.56;
const STANDING = THIGH + SHIN + 0.05;
const R = 0.2;

/** Shoulder and elbow turns, left then right, and how the head is held: `[turn, nod]`. */
type Limbs = { left: number[]; right: number[]; head: [number, number] };
const DESK_HANDS = [-0.72, -0.95, 0.12];
const POSES: Record<Pose, Limbs> = {
  working: { left: DESK_HANDS, right: DESK_HANDS, head: [-0.42, 0.1] },
  waiting: { left: DESK_HANDS, right: [-2.85, -0.2, -0.2], head: [0.12, -0.06] },
  problem: { left: [-1.25, -2.1, 0.32], right: [-1.25, -2.1, 0.32], head: [0, 0.16] },
  paused: { left: [-0.35, -1.25, 0.35], right: [-0.35, -1.25, 0.35], head: [0, 0.3] },
  late: { left: [-0.75, -1.35, 0.5], right: DESK_HANDS, head: [-0.28, 0.24] },
  done: { left: [-0.3, -0.9, 0.15], right: [-0.3, -0.9, 0.15], head: [0.15, -0.08] },
  idle: { left: DESK_HANDS, right: [-0.4, -0.9, 0.15], head: [0.1, 0] },
  off: { left: [-0.35, -1.25, 0.35], right: [-0.35, -1.25, 0.35], head: [0, 0.3] },
  you: { left: DESK_HANDS, right: DESK_HANDS, head: [-0.2, 0] },
  carry: { left: [-0.55, -1.05, 0.25], right: [-0.55, -1.05, 0.25], head: [0, 0] },
  walk: { left: [0, -0.35, -0.05], right: [0, -0.35, -0.05], head: [0, 0] },
};

function painted(geometry: THREE.BufferGeometry, color: THREE.Color, x = 0, y = 0, z = 0): THREE.BufferGeometry {
  const g = geometry.index ? geometry.toNonIndexed() : geometry;
  g.translate(x, y, z);
  const n = g.getAttribute('position').count;
  const colors = new Float32Array(n * 3);
  for (let i = 0; i < n; i += 1) color.toArray(colors, i * 3);
  g.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  g.deleteAttribute('uv');
  return g;
}

const ball = (r: number) => new THREE.SphereGeometry(r, 20, 14);
const limb = (r: number, long: number) => new THREE.CapsuleGeometry(r, long, 5, 12);
/** The top of a ball, tipped back, for hair. */
const cap = (r: number, down: number, tip: number) => new THREE.SphereGeometry(r, 24, 12, 0, Math.PI * 2, 0, down).rotateX(tip);

function hairOf(kind: number, c: THREE.Color): THREE.BufferGeometry[] {
  const top = painted(cap(R * 1.09, 1.45, -0.42), c, 0, 0.012, -0.012);
  if (kind === 1) return [top, painted(new THREE.CapsuleGeometry(R * 0.98, 0.16, 6, 20).scale(1.08, 1, 0.62), c, 0, -0.1, -0.09)];
  if (kind === 2) return [top, painted(ball(0.1).scale(1.5, 0.75, 0.9).rotateZ(-0.35), c, 0.05, R * 0.86, 0.1)];
  if (kind === 3) return [top, painted(ball(0.085), c, 0, R * 1.22, -0.06)];
  if (kind === 4) {
    return [top, ...[-0.12, -0.04, 0.05, 0.13].map((x, i) => painted(new THREE.ConeGeometry(0.055, 0.13, 8).rotateZ(-x * 3), c, x, R * 0.98 - Math.abs(x) * 0.5, 0.06 - (i % 2) * 0.08))];
  }
  if (kind === 5) return [top, painted(limb(0.05, 0.15).rotateX(0.35), c, 0, -0.05, -R * 1.22), painted(ball(0.045), c, 0, 0.06, -R * 1.02)];
  return [top];
}

export class Person {
  readonly root = new THREE.Group();
  readonly folder: THREE.Mesh;
  protected readonly body = new THREE.Group();
  protected readonly head = new THREE.Group();
  protected readonly eyes: THREE.Mesh;
  protected readonly mouth: THREE.Mesh;
  protected readonly arms: [THREE.Group, THREE.Group][];
  protected readonly legs: [THREE.Group, THREE.Group][];
  private pose: Pose = 'idle';
  private stand = 0;
  protected readonly phase: number;
  protected readonly skin: THREE.Color;

  constructor(name: string, p: Palette, paint: Paints) {
    const { hair, skin, shirt } = look(name);
    this.phase = (hair * 1.7 + skin * 2.3 + shirt * 0.9 + name.length) % 7;
    const c = (hex: string) => new THREE.Color(hex);
    const skinC = p.mix(p.caveat, ['#ffe2c9', '#efc39c', '#b57f55', '#7a4f35'][skin], 0.9);
    this.skin = skinC;
    const shirtC = [p.mix(p.brand, '#39424f', 0.3), p.mix(p.up, '#39424f', 0.4), p.mix(p.caveat, '#4f4639', 0.38), c('#4a5160'), p.mix(p.brand, '#e6ebf2', 0.7)][shirt];
    const hairC = c(['#2a211d', '#3d2a1e', '#1b1716', '#5a3b25', '#241d1b', '#30241f'][hair]);
    const trousers = c(p.dark ? '#565d70' : '#363c4a');
    const mesh = (parts: THREE.BufferGeometry[], parent: THREE.Object3D) => {
      const m = new THREE.Mesh(mergeGeometries(parts), paint.people);
      m.castShadow = true;
      m.receiveShadow = true;
      parent.add(m);
      return m;
    };

    this.root.add(this.body);
    mesh(
      [
        painted(new THREE.CapsuleGeometry(0.165, 0.2, 8, 20).scale(1.12, 1, 0.78), shirtC, 0, 0.22, 0),
        painted(ball(0.165).scale(1.05, 0.6, 0.85), trousers, 0, 0.01, 0),
        painted(new THREE.CylinderGeometry(0.06, 0.07, 0.1, 14), skinC, 0, 0.47, 0),
        painted(new THREE.TorusGeometry(0.075, 0.02, 8, 20).rotateX(Math.PI / 2), shirtC.clone().lerp(c('#ffffff'), 0.4), 0, 0.445, 0),
      ],
      this.body,
    );
    this.head.position.set(0, 0.68, 0);
    this.body.add(this.head);
    mesh(
      [
        painted(ball(R).scale(1, 1.04, 0.97), skinC),
        painted(ball(0.026).scale(1, 0.9, 1), skinC.clone().multiplyScalar(0.92), 0, -0.02, R * 0.98),
        ...[-1, 1].map((s) => painted(ball(0.04).scale(0.6, 1, 0.8), skinC, s * R, -0.005, 0)),
        ...hairOf(hair, hairC),
      ],
      this.head,
    );
    this.eyes = mesh([-1, 1].map((s) => painted(ball(0.026).scale(0.85, 1.2, 0.5), c('#17181c'), s * 0.072, 0, 0)), this.head);
    this.eyes.position.set(0, 0.018, R * 0.92);
    this.mouth = mesh([painted(new THREE.TorusGeometry(0.045, 0.0095, 6, 14, Math.PI * 0.8).rotateZ(Math.PI * 1.1), c('#4a2620'))], this.head);
    this.mouth.position.set(0, -0.055, R * 0.925);

    this.arms = [-1, 1].map((s) => {
      const upper = new THREE.Group();
      upper.position.set(s * 0.215, 0.37, 0);
      const fore = new THREE.Group();
      fore.position.y = -ARM;
      upper.add(fore);
      this.body.add(upper);
      mesh([painted(limb(0.052, ARM), shirtC, 0, -ARM / 2, 0)], upper);
      mesh([painted(limb(0.045, ARM * 0.7), shirtC, 0, -ARM * 0.4, 0), painted(ball(0.058), skinC, 0, -ARM, 0)], fore);
      return [upper, fore];
    });
    this.legs = [-1, 1].map((s) => {
      const thigh = new THREE.Group();
      thigh.position.set(s * 0.09, 0, 0);
      const shin = new THREE.Group();
      shin.position.y = -THIGH;
      thigh.add(shin);
      this.body.add(thigh);
      mesh([painted(limb(0.072, THIGH - 0.05), trousers, 0, -THIGH / 2, 0)], thigh);
      mesh([painted(limb(0.058, SHIN - 0.08), trousers, 0, -SHIN / 2, 0), painted(ball(0.075).scale(0.85, 0.6, 1.45), c('#20232b'), 0, -SHIN, 0.045)], shin);
      return [thigh, shin];
    });
    this.folder = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.035, 0.26), paint.brand);
    this.folder.position.set(0, 0.2, 0.4);
    this.folder.castShadow = true;
    this.folder.visible = false;
    this.body.add(this.folder);
    this.move(0, 1, false);
  }

  set(pose: Pose): void {
    this.pose = pose;
    this.mouth.scale.y = pose === 'problem' ? -1 : 1;
  }

  /** One frame. `ease` is how far to move towards the pose, 1 for at once; `alive` allows idle motion. */
  move(time: number, ease: number, alive: boolean): void {
    const { pose } = this;
    const afoot = pose === 'walk' || pose === 'carry';
    const t = time + this.phase;
    const want = POSES[pose];
    const to = (now: number, goal: number) => now + (goal - now) * ease;
    this.stand = to(this.stand, afoot ? 1 : 0);
    const step = afoot ? Math.sin(time * 9) : 0;
    const breath = alive ? Math.sin(t * 1.7) : 0;
    this.body.position.y = SEATED + (STANDING - SEATED) * this.stand + (afoot ? Math.abs(Math.cos(time * 9)) * 0.03 : 0);
    this.body.rotation.x = to(this.body.rotation.x, pose === 'working' ? 0.09 : pose === 'paused' || pose === 'done' ? -0.1 : 0.02);
    this.body.scale.y = 1 + breath * 0.006;

    const glance = alive && (pose === 'idle' || pose === 'done' || pose === 'you') ? Math.sin(t * 0.45) * 0.35 : 0;
    this.head.rotation.y = to(this.head.rotation.y, want.head[0] + glance);
    this.head.rotation.x = to(this.head.rotation.x, want.head[1] + breath * 0.012);
    const shut = pose === 'paused' || pose === 'off' || (alive && t % 4.3 < 0.13);
    this.eyes.scale.y = shut ? 0.14 : 1;

    this.arms.forEach(([upper, fore], i) => {
      const [shoulder, elbow, inward] = i === 0 ? want.left : want.right;
      const side = i === 0 ? 1 : -1;
      const swing = pose === 'walk' ? step * side * 0.55 : 0;
      const tap = pose === 'working' && alive ? Math.sin(t * 13 + i * 2.1) * 0.07 : 0;
      const wave = pose === 'waiting' && i === 1 && alive ? Math.sin(t * 3.2) * 0.16 : 0;
      upper.rotation.x = to(upper.rotation.x, shoulder + swing);
      upper.rotation.z = to(upper.rotation.z, inward * side + wave);
      fore.rotation.x = to(fore.rotation.x, elbow + tap);
    });
    this.legs.forEach(([thigh, shin], i) => {
      const swing = step * (i === 0 ? -1 : 1);
      thigh.rotation.x = to(thigh.rotation.x, afoot ? swing * 0.55 : -1.5);
      shin.rotation.x = to(shin.rotation.x, afoot ? Math.max(0, -swing) * 0.8 : 1.45);
    });
  }
}
