/**
 * The creator's own scenes (ADR-257): a place, what happens in it, and where he stands.
 * Things move on the words they belong to, read from the voice, never on a fixed second.
 */

import * as THREE from 'three';

import { dice } from '@/lib/dice';
import { candles as prices, clamp, mix, settle, smooth } from '@/lib/film';
import type { OwnScene, ReelShot } from '@/lib/film';
import { chatter, voiceOf } from '@/lib/speech';
import type { Pose as Gesture } from '@/lib/speech';

import { Actor } from '../actor';
import { FONT } from '../over';
import { TONES, box, card, mesh, sized, solid } from '../props';
import type { Kit } from '../props';
import { candles, picture, put, timber } from './den';
import type { Corner } from './poses';
import { campus, farm, field, hall, office } from './scenery';
import { rods } from './sculpt';
import type { Vec } from './sculpt';

/** Where he is at a moment, and what he does besides talking. */
export type Part = { at: [x: number, z: number]; turn: number; walk?: number; /** Seconds since he began to wave. */ wave?: number; thumb?: number; looks?: boolean };
export type Story = {
  root: THREE.Object3D;
  /** The studio's corner it plays in; '' is a place of its own. */
  corner: Corner | '';
  view: number[];
  /** Things behind the first z are a little out of focus, behind the second a lot, as through a real lens. */
  soft?: [near: number, far: number];
  /** How bright the studio's main light is here, 1 as usual. */
  key: number;
  does: [at: number, what: Gesture][];
  move: (t: number, long: number) => Part;
};
/** How things come in: with weight, not with a jump. */
const pop = (t: number, at = 0, long = 0.5) => settle(t, at, long * 1.35);
type When = (words: string, otherwise: number) => number;

const bare = (word: string) => word.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
/** The second of the shot at which `words` begin to be said. */
export function spoken(shot: ReelShot, fps: number, lead: number): When {
  const all = shot.say.split(/\s+/).filter(Boolean);
  const size = all.map((w) => w.length + 2);
  const whole = size.reduce((a, b) => a + b, 0) || 1;
  const voice = voiceOf(shot, fps, lead);
  return (words, otherwise) => {
    const look = words.split(' ').map(bare);
    const at = all.findIndex((_, i) => look.every((w, k) => bare(all[i + k] ?? '') === w));
    if (at < 0) return otherwise;
    const part = size.slice(0, at).reduce((a, b) => a + b, 0) / whole;
    for (let f = Math.round(lead * fps); f < shot.frames; f += 1) if (voice.part(f) >= part - 1e-6) return f / fps;
    return otherwise;
  };
}

const glow = (color: string, strength = 1.6) => new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: strength, roughness: 0.4 });
const board = (w: number, h: number, draw: (g: CanvasRenderingContext2D) => void, clear = false) =>
  new THREE.MeshBasicMaterial({ map: picture(w, h, draw), toneMapped: false, transparent: clear, depthWrite: !clear });
function print(g: CanvasRenderingContext2D, text: string, x: number, y: number, size: number, color: string, room: number, weight = 800): void {
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillStyle = color;
  g.font = `${weight} ${size}px ${FONT}`;
  g.font = `${weight} ${Math.min(size, (size * room) / Math.max(g.measureText(text).width, 1))}px ${FONT}`;
  g.fillText(text, x, y);
}
function sheet(to: THREE.Object3D, w: number, h: number, material: THREE.Material, at: Vec): THREE.Mesh {
  const m = put(to, new THREE.PlaneGeometry(w, h), material, at);
  m.castShadow = false;
  m.receiveShadow = false;
  return m;
}
const group = (to: THREE.Object3D, at: Vec = [0, 0, 0]) => {
  const g = new THREE.Group();
  g.position.set(...at);
  to.add(g);
  return g;
};
/** A light that only this scene has, near him, so his face is easy to see. */
function facing(to: THREE.Object3D, strong: number, color = '#ffe9d2', at: Vec = [-0.5, 1.9, 2.6]): void {
  const lamp = new THREE.PointLight(color, strong, 7, 1.4);
  lamp.position.set(...at);
  to.add(lamp);
}
/** Made-up prices on their way up, with the falls a real chart has: open, high, low, close from 0 to 1. */
function climbing(n: number, seed: number): [number, number, number, number][] {
  const roll = dice(seed);
  let at = 0.1;
  const raw = Array.from({ length: n }, (_, i) => {
    const open = at;
    at += i % 4 === 2 ? -(0.4 + roll() * 0.3) : 0.55 + roll() * 0.45;
    return [open, Math.max(open, at) + 0.08 + roll() * 0.16, Math.min(open, at) - 0.08 - roll() * 0.16, at];
  });
  const [low, high] = [Math.min(...raw.map((c) => c[2])), Math.max(...raw.map((c) => c[1]))];
  return raw.map((c) => c.map((v) => (v - low) / (high - low)) as [number, number, number, number]);
}
/** Real candles, not a picture: they pop up one by one. */
function row(to: THREE.Object3D, n: number, wide: number, high: number, seed: number): (t: number, at: number, pace: number) => void {
  const [green, red] = [glow(TONES.up, 0.35), glow(TONES.down, 0.35)];
  const step = wide / n;
  const all = climbing(n, seed).map(([open, top, low, close], i) => {
    const g = group(to, [(i - (n - 1) / 2) * step, ((open + close) / 2) * high, 0]);
    const paint = close >= open ? green : red;
    g.add(mesh(box(step * 0.66, Math.max(Math.abs(close - open) * high, 0.012), step * 0.6, step * 0.1), paint));
    g.add(mesh(new THREE.CylinderGeometry(step * 0.06, step * 0.06, (top - low) * high, 8), paint, 0, ((top + low) / 2 - (open + close) / 2) * high, 0));
    return g;
  });
  return (t, at, pace) => all.forEach((g, i) => sized(g, pop(t, at + i * pace, 0.35)));
}

function nametag(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const tag = group(root, [0.17, 1.09, 0.98]);
  const plate = sheet(tag, 0.62, 0.2, board(1240, 400, (g) => {
    g.fillStyle = '#1557ff';
    g.beginPath();
    g.roundRect(0, 0, 1240, 400, 90);
    g.fill();
    g.fillStyle = TONES.gold;
    g.beginPath();
    g.roundRect(0, 0, 60, 400, [90, 0, 0, 90]);
    g.fill();
    print(g, shot.labels[0] ?? '', 650, 210, 250, '#ffffff', 980);
  }, true), [0, 0, 0]);
  plate.renderOrder = 6;
  const at = when('naam', 1);
  facing(root, 2.6);
  facing(root, 7, '#ffb070', [0.9, 2.5, -0.6]);
  facing(root, 5, '#6f8dff', [-1.3, 2.4, -0.7]);
  return {
    root, corner: 'open', view: [0.12, 1.5, 4.2, 0.02, 1.36, 0], key: 1.15, does: [[0, 'rest'], [at - 0.2, 'heart'], [at + 1.4, 'offer']],
    move: (t) => {
      const u = pop(t, at, 0.55);
      tag.position.x = 0.17 + (1 - u) * 0.9;
      tag.rotation.y = -(1 - clamp(u)) * 1.1 - 0.06;
      tag.visible = t > at;
      return { at: [-0.13, 0.6], turn: 0.1, wave: t };
    },
  };
}

function plane(to: THREE.Object3D): THREE.Group {
  const g = group(to);
  const white = solid('#f7f9fd', 0.3, 0.1);
  const blue = solid('#1f62e6', 0.35);
  put(g, new THREE.CapsuleGeometry(0.052, 0.42, 8, 24), white, [0, 0, 0], [0, 0, Math.PI / 2]);
  put(g, new THREE.ConeGeometry(0.05, 0.16, 24), white, [-0.31, 0.012, 0], [0, 0, Math.PI / 2 - 0.1]);
  const wing = new THREE.Shape([[0.07, 0], [-0.03, 0.42], [-0.1, 0.42], [-0.09, 0]].map(([x, y]) => new THREE.Vector2(x, y)));
  const flat = (shape: THREE.Shape) => new THREE.ExtrudeGeometry(shape, { depth: 0.012, bevelEnabled: false });
  for (const s of [-1, 1]) {
    put(g, flat(wing), blue, [0.03, -0.012, 0], [s * (Math.PI / 2 - 0.1), 0, 0]);
    put(g, new THREE.CapsuleGeometry(0.022, 0.07, 6, 14), white, [0.02, -0.045, s * 0.17], [0, 0, Math.PI / 2]);
    const small = put(g, flat(wing), blue, [-0.27, 0.02, 0], [s * (Math.PI / 2), 0, 0]);
    small.scale.setScalar(0.42);
  }
  const fin = put(g, flat(new THREE.Shape([[0.05, 0], [-0.09, 0.17], [-0.15, 0.17], [-0.12, 0]].map(([x, y]) => new THREE.Vector2(x, y)))), blue, [-0.24, 0.03, -0.006]);
  fin.castShadow = false;
  for (let i = 0; i < 7; i += 1) put(g, new THREE.SphereGeometry(0.009, 10, 8), solid('#22304f', 0.2), [-0.13 + i * 0.045, 0.018, 0.05]);
  return g;
}

function campusScene(_shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  root.add(campus());
  const sky = group(root, [0.08, 1.86, -1.1]);
  const jet = plane(sky);
  jet.scale.setScalar(1.25);
  const chart = group(sky, [0, 0, 0]);
  const show = row(chart, 13, 1.34, 0.62, 8);
  const cloud = new THREE.MeshStandardMaterial({ color: '#ffffff', emissive: '#ffd9c0', emissiveIntensity: 0.35, roughness: 1, transparent: true, opacity: 0.92 });
  const path = (u: number): Vec => [mix(-1.05, 1.25, u), 0.12 + 0.52 * u + Math.sin(u * 7) * 0.05, 0];
  const roll = dice(12);
  const puffs = Array.from({ length: 44 }, (_, i) => ({ m: put(sky, new THREE.SphereGeometry(0.026 + roll() * 0.022, 14, 10), cloud, path((i + 0.5) / 44)), u: (i + 0.5) / 44 }));
  const [fly, turn] = [when('Aerospace', 1.4) - 0.5, when('financial', 4)];
  const pace = 0.1;
  facing(root, 3, '#ffd9b8');
  return {
    root, corner: '', soft: [-1.6, -5.2], view: [0.15, 1.5, 4.9, 0.03, 1.56, 0], key: 1, does: [[0, 'heart'], [fly, 'show'], [turn - 0.3, 'point'], [turn + 1.9, 'offer']],
    move: (t) => {
      const u = (t - fly) / 2.5;
      jet.visible = u > -0.05 && u < 1.25;
      const [a, b] = [path(u), path(u + 0.01)];
      jet.position.set(...a);
      jet.rotation.set(Math.sin(t * 2) * 0.12 + 0.35, 0, Math.atan2(b[1] - a[1], b[0] - a[0]));
      puffs.forEach(({ m, u: at }, i) => {
        const gone = smooth(t, turn + (i / 44) * 1.2 - 0.1, turn + (i / 44) * 1.2 + 0.25);
        sized(m, smooth(u, at + 0.07, at + 0.17) * (1 + 0.35 * smooth(u, at + 0.2, at + 1.2)) * (1 - gone));
      });
      show(t, turn, pace);
      return { at: [-0.2, 0.35], turn: 0.16, looks: t > fly && t < turn + 1.8 };
    },
  };
}

function coinStack(to: THREE.Object3D, at: Vec, n: number, r: number): THREE.Group[] {
  const [gold, edge] = [solid('#f6b73c', 0.24, 0.7), solid('#c98516', 0.3, 0.7)];
  return Array.from({ length: n }, (_, i) => {
    const c = group(to, [at[0] + Math.sin(i * 2.1) * r * 0.06, at[1] + i * r * 0.27, at[2]]);
    c.add(mesh(new THREE.CylinderGeometry(r, r, r * 0.24, 36), gold), mesh(new THREE.TorusGeometry(r * 0.76, r * 0.05, 8, 30).rotateX(Math.PI / 2), edge, 0, r * 0.12, 0));
    return c;
  });
}

function officeScene(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  root.add(office());
  const starts = [when('hedge', 1.4), when('wealth', 2.4)];
  const panels = starts.map((_, i) => {
    const g = group(root, [i ? 0.37 : -0.37, 2.13, -0.35]);
    const glass = new THREE.MeshPhysicalMaterial({ color: '#7fb0ff', transparent: true, opacity: 0.28, roughness: 0.08, clearcoat: 1, emissive: '#2c5cff', emissiveIntensity: 0.35, depthWrite: false });
    put(g, box(0.66, 0.74, 0.03, 0.05), glass, [0, 0, 0]).castShadow = false;
    const line = glow(i ? TONES.gold : '#59a2ff', 1.5);
    for (const s of [-1, 1]) {
      put(g, box(0.672, 0.012, 0.035, 0.005), line, [0, s * 0.37, 0]);
      put(g, box(0.012, 0.74, 0.035, 0.005), line, [s * 0.33, 0, 0]);
    }
    const tag = card(shot.labels[i] ?? '', 0.62, TONES.ink, 'rgba(8,14,34,0.88)', 0.088);
    tag.position.set(0, -0.37 + tag.userData.high / 2 + 0.03, 0.05);
    g.add(tag);
    return g;
  });
  const inside = group(panels[0], [0, -0.1, 0.06]);
  const show = row(inside, 9, 0.54, 0.4, 5);
  const stacks = [[-0.19, 3], [0, 6], [0.19, 10]].map(([x, n]) => coinStack(panels[1], [x, -0.08, 0.1], n, 0.08)).flat();
  facing(root, 3.4);
  return {
    root, corner: '', soft: [-1.6, -2.8], view: [-0.04, 1.56, 5.15, 0, 1.6, 0], key: 0.95, does: [[0, 'offer'], [starts[0] - 0.1, 'show'], [starts[1], 'wide'], [starts[1] + 1.6, 'heart']],
    move: (t) => {
      panels.forEach((g, i) => {
        const u = pop(t, starts[i] - 0.15, 0.6);
        g.position.y = 2.13 - (1 - u) * 0.7 + Math.sin(t * 1.3 + i * 2) * 0.012;
        g.rotation.y = (i ? -1 : 1) * 0.14 + (1 - clamp(u)) * (i ? 1.4 : -1.4);
        sized(g, u);
      });
      show(t, starts[0] + 0.15, 0.09);
      stacks.forEach((c, i) => {
        const at = starts[1] + 0.25 + i * 0.07;
        c.children.forEach((m, k) => (m.position.y = (k ? 0.0102 : 0) + (1 - smooth(t, at, at + 0.22)) * 0.4));
        sized(c, smooth(t, at, at + 0.1));
      });
      return { at: [0.02, 0.45], turn: 0.42 * (1 - smooth(t, 0.1, 0.8)) + 0.02, looks: t > starts[0] && t < starts[0] + 1 };
    },
  };
}

/** `₹2 lakh saved` on its way up: the rupees counted out, then the words as they stand. */
function counted(label: string, u: number): string {
  const found = /(\d+(?:\.\d+)?)\s*(crore|lakh)/i.exec(label);
  if (!found || u >= 1) return label;
  const whole = Number(found[1]) * (found[2].toLowerCase() === 'crore' ? 1e7 : 1e5);
  return `₹${Math.round((whole * u) / 1000 < 1 ? 0 : Math.round((whole * u) / 1000) * 1000).toLocaleString('en-IN')}`;
}

function crate(to: THREE.Object3D, at: Vec): THREE.Group {
  const g = group(to, at);
  const wood = [timber('#c8955a', false, 0.8), timber('#b98447', false, 0.8)];
  for (let i = 0; i < 3; i += 1) for (const s of [-1, 1]) {
    put(g, box(0.52, 0.075, 0.016, 0.004), wood[i % 2], [0, 0.045 + i * 0.088, s * 0.17]);
    put(g, box(0.016, 0.075, 0.34, 0.004), wood[(i + 1) % 2], [s * 0.26, 0.045 + i * 0.088, 0]);
  }
  put(g, box(0.5, 0.02, 0.33, 0.005), wood[1], [0, 0.02, 0]);
  const roll = dice(6);
  for (let i = 0; i < 26; i += 1) {
    const [x, z, y] = [(roll() - 0.5) * 0.42, (roll() - 0.5) * 0.25, 0.23 + roll() * 0.08];
    const kind = i % 4;
    if (kind === 3) {
      put(g, new THREE.ConeGeometry(0.026, 0.17, 16), solid('#f0852b', 0.6), [x, y + 0.035, z], [roll() * 2, 0, 1.2 + roll()]);
    } else {
      put(g, new THREE.SphereGeometry(kind === 2 ? 0.055 : 0.046, 22, 16), solid(['#dc3527', '#e8482e', '#5fae3a'][kind], 0.32), [x, y, z]).scale.y = 0.86;
      put(g, new THREE.ConeGeometry(0.016, 0.018, 6), solid('#3b7a2c', 0.7), [x, y + 0.044, z]);
    }
  }
  return g;
}

function farmScene(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const crop = field();
  root.add(farm(), crop.root);
  const [name, number] = [shot.labels[0] ?? '', shot.labels[1] ?? ''];
  const starts = { name: when(name, 3), crate: when('build', 3.4), number: when('Crore', 5) };
  const sign = group(root, [0.29, 0, -0.75]);
  const post = timber('#7d5632', true, 0.85);
  for (const s of [-1, 1]) put(sign, new THREE.CylinderGeometry(0.03, 0.035, 2.2, 14), post, [s * 0.42, 1.1, -0.03]);
  put(sign, box(1.08, 0.4, 0.05, 0.02), timber('#a5733f', false, 0.75), [0, 2.02, 0]);
  sheet(sign, 1.02, 0.34, board(1224, 408, (g) => {
    g.fillStyle = '#f7f1dd';
    g.beginPath();
    g.roundRect(0, 0, 1224, 408, 40);
    g.fill();
    g.strokeStyle = '#3d8a35';
    g.lineWidth = 16;
    g.beginPath();
    g.roundRect(22, 22, 1180, 364, 30);
    g.stroke();
    print(g, name, 612, 212, 210, '#2b6e2a', 1030);
  }, true), [0, 2.02, 0.028]);
  const box_ = crate(root, [0.42, 0, 0.55]);
  const stand = put(root, new THREE.CylinderGeometry(0.2, 0.24, 0.62, 28), timber('#8b5d36', true, 0.85), [0.42, 0.31, 0.55]);
  put(root, new THREE.CylinderGeometry(0.19, 0.19, 0.01, 28), timber('#d8ab72', false, 0.85), [0.42, 0.625, 0.55]);
  stand.receiveShadow = true;
  const till = group(root, [0.02, 2.38, 0.1]);
  const paint = document.createElement('canvas');
  [paint.width, paint.height] = [1200, 300];
  const map = new THREE.CanvasTexture(paint);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  sheet(till, 1.08, 0.27, new THREE.MeshBasicMaterial({ map, transparent: true, toneMapped: false, depthWrite: false }), [0, 0, 0]).renderOrder = 7;
  let shown = '';
  const write = (text: string, done: boolean) => {
    if (shown === text + String(done)) return;
    shown = text + String(done);
    const g = paint.getContext('2d')!;
    g.clearRect(0, 0, 1200, 300);
    g.fillStyle = done ? '#12843f' : '#10204a';
    g.beginPath();
    g.roundRect(6, 6, 1188, 288, 74);
    g.fill();
    g.strokeStyle = done ? '#ffd257' : '#5ea0ff';
    g.lineWidth = 12;
    g.stroke();
    print(g, text, 600, 158, 176, '#ffffff', 1060);
    map.needsUpdate = true;
  };
  const roll = dice(9);
  const bits = Array.from({ length: 34 }, (_, i) => ({ m: put(root, new THREE.BoxGeometry(0.03, 0.045, 0.004), solid(['#ffd257', '#30c463', '#ffffff', '#3d8bff'][i % 4], 0.5), [0, 0, 0]), a: roll() * Math.PI * 2, v: 0.35 + roll() * 0.75, s: roll() * 6 }));
  facing(root, 2, '#fff3df');
  return {
    root, corner: '', soft: [-1.9, -6.8], view: [0.05, 1.5, 4.95, 0.05, 1.56, 0], key: 1.25,
    does: [[0, 'rest'], [1.2, 'wide'], [starts.name, 'show'], [starts.crate + 0.5, 'offer'], [starts.number + 0.35, 'cheer']],
    move: (t, long) => {
      const [begin, end] = [starts.number - 0.45, starts.number + 0.6];
      crop.grow(clamp(t / 2.6));
      const u = pop(t, starts.name - 0.35, 0.7);
      sign.scale.set(1, Math.max(u, 0.0001), 1);
      const fall = smooth(t, starts.crate - 0.3, starts.crate + 0.12);
      const after = Math.max(0, t - starts.crate - 0.12);
      box_.position.y = 0.63 + (1 - fall * fall) * 1.9 + Math.abs(Math.sin(after * 9)) * 0.05 * Math.exp(-after * 5);
      box_.visible = fall > 0;
      box_.rotation.y = -0.25 + (1 - fall) * 1.2;
      const count = smooth(t, begin, end);
      write(counted(number, count), count >= 1);
      sized(till, pop(t, begin - 0.15, 0.5) * (1 + 0.1 * Math.exp(-Math.max(0, t - end) * 6) * Number(t > end)));
      bits.forEach(({ m, a, v, s }) => {
        const d = t - end;
        m.visible = d > 0 && d < 2.2;
        m.position.set(Math.cos(a) * v * Math.min(1, d * 1.6) * 0.8, 2.4 + Math.sin(a) * v * 0.5 * Math.min(1, d * 2) - d * d * 0.55, 0.05);
        m.rotation.set(d * 5 + s, d * 4, s);
      });
      const go = smooth(t, 0, 1.25);
      return { at: [mix(-0.95, -0.24, go), 0.62], turn: mix(1.15, 0.1, smooth(t, 0.75, 1.35)), walk: Math.sin(Math.PI * clamp(t / 1.25)), looks: t > starts.name - 0.2 && t < starts.crate + 0.7 && long > 3 };
    },
  };
}

/** A small round robot; its eyes blink and its arms wave from the time alone. */
function robot(to: THREE.Object3D, color: string): { root: THREE.Group; live: (t: number, who: number) => void } {
  const root = group(to);
  const [white, tint, dark, eye] = [solid('#eef2fa', 0.28, 0.1), solid(color, 0.35, 0.1), solid('#10182e', 0.15, 0.3), glow('#7ff0ff', 2.4)];
  const head = group(root, [0, 0.2, 0]);
  put(head, box(0.27, 0.21, 0.21, 0.085), white, [0, 0, 0]);
  put(head, box(0.215, 0.13, 0.03, 0.05), dark, [0, 0, 0.098]);
  const eyes = [-1, 1].map((s) => put(head, new THREE.CapsuleGeometry(0.016, 0.022, 6, 14), eye, [s * 0.05, 0.004, 0.113]));
  put(head, new THREE.CylinderGeometry(0.006, 0.006, 0.07, 10), dark, [0, 0.135, 0]);
  const tip = put(head, new THREE.SphereGeometry(0.02, 18, 12), glow(color, 2), [0, 0.18, 0]);
  for (const s of [-1, 1]) put(head, new THREE.CylinderGeometry(0.036, 0.036, 0.022, 22), tint, [s * 0.142, 0, 0], [0, 0, Math.PI / 2]);
  put(root, new THREE.SphereGeometry(0.115, 28, 20), white, [0, 0, 0]).scale.set(1, 1.02, 0.85);
  put(root, new THREE.CylinderGeometry(0.042, 0.042, 0.02, 26), tint, [0, 0.012, 0.094], [Math.PI / 2, 0, 0]);
  const arms = [-1, 1].map((s) => {
    const arm = group(root, [s * 0.12, 0.045, 0]);
    put(arm, new THREE.CapsuleGeometry(0.02, 0.1, 6, 14), tint, [s * 0.02, -0.06, 0.01]);
    put(arm, new THREE.SphereGeometry(0.028, 18, 12), white, [s * 0.026, -0.13, 0.015]);
    return arm;
  });
  return {
    root,
    live: (t, who) => {
      const wink = Math.abs(((t * 0.45 + who * 0.31) % 1) - 0.5) < 0.02 ? 0.1 : 1;
      eyes.forEach((e) => (e.scale.y = wink));
      arms.forEach((arm, i) => (arm.rotation.z = (i ? 1 : -1) * (0.5 + 0.45 * Math.sin(t * 4 + who * 2 + i))));
      head.rotation.set(Math.sin(t * 1.7 + who) * 0.08, Math.sin(t * 1.1 + who * 2) * 0.3, Math.sin(t * 1.4 + who) * 0.08);
      tip.scale.setScalar(1 + Math.sin(t * 6 + who) * 0.25);
    },
  };
}

function wheel(to: THREE.Object3D, teeth: number, color: string, at: Vec): THREE.Mesh {
  const r = teeth * 0.017;
  const shape = new THREE.Shape();
  for (let i = 0; i < teeth; i += 1) for (const [k, far] of [[0, r - 0.018], [0.24, r - 0.018], [0.34, r + 0.022], [0.66, r + 0.022], [0.76, r - 0.018]]) {
    const a = ((i + k) / teeth) * Math.PI * 2;
    shape[i || k ? 'lineTo' : 'moveTo'](Math.cos(a) * far, Math.sin(a) * far);
  }
  shape.holes.push(new THREE.Path().absarc(0, 0, r * 0.36, 0, Math.PI * 2, true));
  return put(to, new THREE.ExtrudeGeometry(shape, { depth: 0.05, bevelEnabled: true, bevelSize: 0.005, bevelThickness: 0.005, bevelSegments: 2 }), solid(color, 0.3, 0.5), at);
}

function agents(_shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const start = when('AI', 2);
  const early = when('saara', 0.9);
  const screen = group(root, [0.02, 2.09, -0.55]);
  screen.scale.setScalar(0.9);
  put(screen, box(1.1, 0.66, 0.035, 0.03), solid('#0b1330', 0.3, 0.3), [0, 0, -0.02]);
  sheet(screen, 1.05, 0.61, board(1050, 610, (g) => {
    g.fillStyle = '#0a1536';
    g.fillRect(0, 0, 1050, 610);
    g.strokeStyle = 'rgba(110,150,255,0.2)';
    for (let i = 1; i < 9; i += 1) {
      g.strokeRect(0, i * 68, 1050, 0);
      g.strokeRect(i * 117, 0, 0, 610);
    }
    print(g, 'Made-up prices', 905, 578, 30, '#a9b6d3', 260, 600);
  }), [0, 0, 0.001]);
  for (const s of [-1, 1]) {
    put(screen, box(1.14, 0.014, 0.02, 0.005), glow('#4d8dff', 2.6), [0, s * 0.335, 0.01]);
    put(screen, box(0.014, 0.67, 0.02, 0.005), glow('#4d8dff', 2.6), [s * 0.562, 0, 0.01]);
  }
  const chart = group(screen, [0, -0.24, 0.03]);
  const show = row(chart, 14, 0.96, 0.44, 21);
  const wheels = [wheel(root, 14, '#3d8bff', [-0.6, 2.22, -0.95]), wheel(root, 10, TONES.gold, [-0.46, 1.84, -0.95]), wheel(root, 12, '#30c463', [0.64, 2.16, -0.95])];
  const spots: Vec[] = [[-0.47, 1.45, 0.25], [0.48, 1.45, 0.25], [0.42, 1.0, 0.75]];
  const team = spots.map((_, i) => robot(root, ['#3d8bff', TONES.gold, '#30c463'][i]));
  const links = spots.map(([x, y, z], i) => {
    const path: Vec[] = Array.from({ length: 13 }, (_, k) => {
      const u = k / 12;
      return [mix(x, i === 0 ? -0.3 : 0.3, u), mix(y + 0.25, 1.83, u), mix(z - 0.1, -0.4, u) - Math.sin(u * Math.PI) * 0.1];
    });
    const m = put(root, rods([{ path, r: () => 0.004, color: new THREE.Color('#ffffff') }], 6), glow('#5fb0ff', 1.6), [0, 0, 0]);
    const beads = [0, 1, 2].map(() => put(root, new THREE.SphereGeometry(0.014, 12, 10), glow('#d9f4ff', 3), [0, 0, 0]));
    m.castShadow = false;
    return { m, beads, path };
  });
  const cool = new THREE.PointLight('#3a72ff', 9, 5, 1.4);
  cool.position.set(0.9, 2.3, 0.3);
  root.add(cool);
  const side = new THREE.PointLight('#6a5cff', 6, 5, 1.4);
  side.position.set(-1.6, 1.4, -0.3);
  root.add(side);
  facing(root, 2.6);
  return {
    root, corner: 'open', view: [0.1, 1.55, 5.2, 0.02, 1.58, 0], key: 0.7, does: [[0, 'heart'], [1.4, 'offer'], [start - 0.1, 'show'], [start + 1.5, 'point'], [start + 3, 'heart']],
    move: (t) => {
      const on = pop(t, early + 0.45, 0.6);
      screen.scale.set(0.9, Math.max(0.0001, on * 0.9), 0.9);
      screen.visible = on > 0.02;
      show(t, start, 0.08);
      wheels.forEach((w, i) => {
        w.rotation.z = (i === 1 ? -1.4 : 1) * t * 1.1;
        sized(w, pop(t, 0.3 + i * 0.25, 0.5));
      });
      team.forEach(({ root: r, live }, i) => {
        const at = start - 0.1 + i * 0.4;
        const u = pop(t, at, 0.6);
        const [x, y, z] = spots[i];
        r.position.set(x + (1 - u) * (x < 0 ? -0.6 : 0.6), y + Math.sin(t * 2.2 + i * 2) * 0.025, z);
        r.rotation.y = x < 0 ? 0.3 : -0.3;
        sized(r, u * (i === 2 ? 0.85 : 0.94));
        live(t, i);
        const { m, beads, path } = links[i];
        m.visible = t > at + 0.5;
        beads.forEach((b, k) => {
          const v = ((t * 0.7 + k / 3) % 1) * 12;
          const [p, q] = [path[Math.floor(v)], path[Math.min(12, Math.floor(v) + 1)]];
          b.position.set(mix(p[0], q[0], v % 1), mix(p[1], q[1], v % 1), mix(p[2], q[2], v % 1));
          b.visible = m.visible;
        });
      });
      return { at: [-0.06, 0.5], turn: 0.1, looks: t > start && t < start + 1.3 };
    },
  };
}

function stairs(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const [low, top] = [when('basics', 3.6), when('institutionallevel', 4.8)];
  const n = 6;
  // Oak steps with a line of light under each edge, warmer the higher they go.
  const oak = timber('#a87443', true, 0.5);
  const lights = ['#6fa8ff', '#7cc0f5', '#8fd6cf', '#a5dd9a', '#d6dc7c', '#ffc861'];
  const steps = lights.map((color, i) => {
    const tall = 0.62 + i * 0.245;
    const g = group(root, [-0.57 + i * 0.236, 0, -0.75]);
    put(g, box(0.226, tall, 0.5, 0.02), oak, [0, tall / 2, 0]);
    put(g, box(0.232, 0.022, 0.52, 0.008), timber('#c08a55', false, 0.4), [0, tall, 0]);
    put(g, box(0.206, 0.016, 0.01, 0.004), glow(color, 3), [0, tall - 0.026, 0.256]).castShadow = false;
    return { g, tall };
  });
  const book = group(steps[0].g, [0, steps[0].tall + 0.01, 0.05]);
  for (const s of [-1, 1]) {
    put(book, box(0.16, 0.014, 0.21, 0.004), solid('#c23b30', 0.6), [s * 0.078, 0.03, 0], [0, 0, s * 0.22]);
    put(book, box(0.148, 0.026, 0.195, 0.006), solid('#fbf7ea', 0.9), [s * 0.076, 0.048, 0], [0, 0, s * 0.22]);
  }
  book.rotation.x = 0.35;
  const tower = group(steps[n - 1].g, [0, steps[n - 1].tall, 0]);
  const glass = solid('#2b62d9', 0.12, 0.4);
  [[0, 0.42, 0.17], [-0.085, 0.27, 0.1], [0.085, 0.32, 0.1]].forEach(([x, h, w]) => {
    put(tower, box(w, h, w, 0.008), glass, [x, h / 2, 0]);
    for (let y = 0.03; y < h - 0.02; y += 0.045) put(tower, new THREE.BoxGeometry(w * 0.8, 0.014, 0.004), glow('#ffe3a0', 1.6), [x, y, w / 2 + 0.002]).castShadow = false;
  });
  const tags = shot.labels.slice(0, 2).map((text, i) => {
    const tag = card(text, i ? 0.92 : 0.42, '#101a33', i ? 'rgba(255,205,96,0.96)' : 'rgba(255,255,255,0.95)', i ? 0.1 : 0.105);
    tag.position.set(i ? 0.22 : -0.45, i ? 2.52 : 1.14, i ? -0.4 : -0.3);
    root.add(tag);
    return tag;
  });
  const arrow = group(root, [0, 0, -0.35]);
  const climb: Vec[] = Array.from({ length: 16 }, (_, i) => [mix(-0.5, 0.4, i / 15), mix(1.34, 2.2, i / 15), 0]);
  const dots = climb.map((p) => put(arrow, new THREE.SphereGeometry(0.016, 14, 10), glow('#ffffff', 1.4), p));
  facing(root, 2.6);
  facing(root, 6, '#6f8dff', [-1.2, 2.5, -0.6]);
  return {
    root, corner: 'open', view: [0, 1.52, 5.1, 0.02, 1.6, 0], key: 0.95, does: [[0, 'wide'], [1.9, 'offer'], [low - 0.2, 'show'], [top, 'point'], [top + 1.6, 'cheer']],
    move: (t) => {
      steps.forEach(({ g }, i) => (g.scale.y = Math.max(0.0001, pop(t, 0.35 + i * 0.38, 0.55))));
      sized(book, pop(t, low - 0.15, 0.45) * 1.25);
      sized(tower, pop(t, top - 0.1, 0.6));
      tags.forEach((tag, i) => sized(tag, pop(t, (i ? top : low) + 0.1, 0.4)));
      dots.forEach((d, i) => sized(d, smooth(t, low + (i / 16) * (top - low + 0.3), low + 0.1 + (i / 16) * (top - low + 0.3)) * (1 + 0.3 * Math.sin(t * 5 - i * 0.7))));
      const go = smooth(t, low - 0.5, top + 0.4);
      return { at: [mix(-0.12, 0.16, go), 0.62], turn: 0.75 * Math.sin(Math.PI * go), walk: Math.sin(Math.PI * go) * 0.8, looks: t > top && t < top + 1.2 };
    },
  };
}

type Drawn = (g: CanvasRenderingContext2D, u: number) => void;
/** What a subject looks like on its card, by the word on it. */
const ICONS: [RegExp, string, Drawn][] = [
  [/option/i, '#7a3ff0', (g) => {
    for (const [s, color] of [[-1, '#33d17a'], [1, '#ff6a5e']] as const) {
      g.strokeStyle = color;
      g.fillStyle = color;
      g.lineWidth = 30;
      g.lineCap = 'round';
      const [x, up] = [250 + s * 85, s < 0 ? 1 : -1];
      g.beginPath();
      g.moveTo(x, 205 + up * 88);
      g.lineTo(x, 205 - up * 55);
      g.stroke();
      g.beginPath();
      g.moveTo(x, 205 - up * 118);
      g.lineTo(x - 56, 205 - up * 34);
      g.lineTo(x + 56, 205 - up * 34);
      g.fill();
    }
  }],
  [/test/i, '#e07a10', (g) => {
    g.strokeStyle = '#ffffff';
    g.lineWidth = 24;
    g.lineCap = 'round';
    g.beginPath();
    g.arc(250, 200, 108, -Math.PI * 0.62, Math.PI * 1.12);
    g.stroke();
    g.fillStyle = '#ffffff';
    g.beginPath();
    g.moveTo(160, 52);
    g.lineTo(232, 88);
    g.lineTo(168, 142);
    g.fill();
    g.beginPath();
    g.moveTo(250, 138);
    g.lineTo(250, 203);
    g.lineTo(298, 232);
    g.stroke();
  }],
  [/\bai\b|agent/i, '#0d8f8b', (g) => {
    g.fillStyle = '#ffffff';
    g.beginPath();
    g.roundRect(130, 110, 240, 185, 62);
    g.fill();
    g.fillRect(242, 58, 16, 60);
    g.beginPath();
    g.arc(250, 58, 21, 0, 7);
    g.fill();
    g.fillStyle = '#0b2436';
    g.beginPath();
    g.roundRect(160, 146, 180, 104, 44);
    g.fill();
    g.fillStyle = '#7ff0ff';
    for (const x of [212, 288]) {
      g.beginPath();
      g.arc(x, 198, 21, 0, 7);
      g.fill();
    }
  }],
  [/./, '#1557d6', (g) => {
    [[120, 230, 90], [185, 190, 105], [250, 205, 60], [315, 125, 120], [380, 90, 95]].forEach(([x, y, h], i) => {
      g.fillStyle = i === 2 ? '#ff6a5e' : '#3fe08a';
      g.fillRect(x - 21, y, 42, h);
      g.fillRect(x - 4, y - 28, 8, h + 56);
    });
  }],
];

function topics(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const cards = shot.labels.slice(0, 4).map((text, i, all) => {
    const [, color, draw] = ICONS.find(([word]) => word.test(text))!;
    const g = group(root, [(i % 2 ? 1 : -1) * 0.335, i < 2 && all.length > 2 ? 2.4 : 1.94, -0.25]);
    const face = board(1000, 660, (c) => {
      c.fillStyle = color;
      c.beginPath();
      c.roundRect(0, 0, 1000, 660, 80);
      c.fill();
      c.strokeStyle = 'rgba(255,255,255,0.85)';
      c.lineWidth = 16;
      c.beginPath();
      c.roundRect(14, 14, 972, 632, 68);
      c.stroke();
      c.save();
      c.translate(500 - 250 * 1.15, 24);
      c.scale(1.15, 1.15);
      draw(c, 0);
      c.restore();
      print(c, text, 500, 548, 122, '#ffffff', 900);
    }, true);
    sheet(g, 0.63, 0.416, face, [0, 0, 0.012]);
    put(g, box(0.59, 0.375, 0.02, 0.01), solid(color, 0.5), [0, 0, 0]);
    const tick = group(g, [0.27, 0.175, 0.05]);
    put(tick, new THREE.CylinderGeometry(0.056, 0.056, 0.02, 30), glow('#22b455', 0.5), [0, 0, 0], [Math.PI / 2, 0, 0]);
    put(tick, new THREE.CapsuleGeometry(0.0085, 0.024, 4, 10), glow('#ffffff', 0.9), [-0.016, -0.007, 0.016], [0, 0, 0.8]);
    put(tick, new THREE.CapsuleGeometry(0.0085, 0.052, 4, 10), glow('#ffffff', 0.9), [0.013, 0.006, 0.016], [0, 0, -0.62]);
    return { g, tick, at: when(text, when(text.split(' ')[0], when(`strategy ${text}`, 0.4 + i * 0.9))) };
  });
  const all = when('hum sab', 5.2);
  facing(root, 2.6);
  return {
    root, corner: 'open', view: [-0.05, 1.55, 5.05, 0, 1.63, 0], key: 1.05, does: [[0, 'count'], [1, 'show'], [cards[3]?.at ?? 3, 'point'], [all - 0.2, 'wide']],
    move: (t) => {
      cards.forEach(({ g, tick, at }, i) => {
        const u = pop(t, at - 0.12, 0.55);
        g.rotation.y = (1 - clamp(u)) * 2.6;
        g.rotation.z = Math.sin(t * 1.2 + i) * 0.012;
        sized(g, u * (1 + 0.05 * Math.sin(Math.PI * clamp((t - all - i * 0.12) / 0.4))));
        sized(tick, pop(t, all + i * 0.14, 0.35));
      });
      return { at: [-0.04, 0.55], turn: 0.12, looks: t > 0.2 && t < all };
    },
  };
}

const CODE = [
  ['#c792ea', 'def ', '#82aaff', 'run', '#d6deeb', '(day):'], ['#d6deeb', '  data = ', '#82aaff', 'load', '#d6deeb', '(day)'], ['#d6deeb', '  plan = ', '#82aaff', 'rules', '#d6deeb', '(data)'],
  ['#c792ea', '  for ', '#d6deeb', 'step ', '#c792ea', 'in ', '#d6deeb', 'plan:'], ['#82aaff', '    check', '#d6deeb', '(step)'], ['#82aaff', '    log', '#d6deeb', '(step)'], ['#c792ea', '  return ', '#82aaff', 'report', '#d6deeb', '()'],
];

function live(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const windowed = (w: number, h: number, at: Vec) => {
    const c = document.createElement('canvas');
    [c.width, c.height] = [Math.round(w * 1300), Math.round(h * 1300)];
    const map = new THREE.CanvasTexture(c);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 8;
    const g = group(root, at);
    put(g, box(w + 0.02, h + 0.02, 0.02, 0.01), solid('#2a3352', 0.3, 0.3), [0, 0, -0.012]);
    sheet(g, w, h, new THREE.MeshBasicMaterial({ map, toneMapped: false }), [0, 0, 0.001]);
    return { g, c: c.getContext('2d')!, map, w: c.width, h: c.height };
  };
  const code = windowed(0.6, 0.5, [-0.24, 2.0, -0.35]);
  const tape = windowed(0.6, 0.5, [0.44, 2.0, -0.35]);
  const letters = CODE.map((line) => line.reduce((n, s, i) => n + (i % 2 ? s.length : 0), 0));
  const every = letters.reduce((a, b) => a + b, 0);
  const bars = climbing(22, 44);
  const frame = (o: typeof code, name: string) => {
    o.c.fillStyle = '#0d1428';
    o.c.fillRect(0, 0, o.w, o.h);
    o.c.fillStyle = '#1c2643';
    o.c.fillRect(0, 0, o.w, 66);
    ['#ff5f57', '#febc2e', '#28c840'].forEach((color, i) => {
      o.c.fillStyle = color;
      o.c.beginPath();
      o.c.arc(38 + i * 38, 33, 12, 0, 7);
      o.c.fill();
    });
    o.c.textAlign = 'right';
    o.c.textBaseline = 'middle';
    o.c.font = `600 32px ${FONT}`;
    o.c.fillStyle = '#a9b6d3';
    o.c.fillText(name, o.w - 26, 34);
    o.c.textAlign = 'left';
  };
  const [real, theory] = [when('real', 2.2), when('theory', 5)];
  const book = group(root, [0.42, 1.3, 0.85]);
  const cover = board(560, 700, (g) => {
    g.fillStyle = '#7c4a2c';
    g.fillRect(0, 0, 560, 700);
    g.strokeStyle = '#e7c27a';
    g.lineWidth = 12;
    g.strokeRect(34, 34, 492, 632);
    (shot.labels[0] ?? 'Theory only').split(' ').slice(0, 2).forEach((word, i) => print(g, word, 280, 290 + i * 130, 124, '#fbe9c2', 430));
  });
  put(book, box(0.27, 0.34, 0.05, 0.006), solid('#f4ecd8', 0.9), [0.004, 0, -0.004]);
  sheet(book, 0.28, 0.35, cover, [0, 0, 0.027]);
  put(book, box(0.28, 0.35, 0.008, 0.004), solid('#6b3e24', 0.7), [0, 0, -0.033]);
  const cross = group(book, [0, 0, 0.06]);
  for (const s of [-1, 1]) put(cross, box(0.38, 0.034, 0.02, 0.01), glow('#ff3b30', 0.7), [0, 0, 0], [0, 0, s * 0.85]);
  facing(root, 2.4);
  return {
    root, corner: 'desk', view: [0.33, 1.46, 4.55, 0.1, 1.46, 0], key: 1, does: [[0, 'rest'], [real, 'heart'], [theory - 0.3, 'stop'], [theory + 1.4, 'offer']],
    move: (t) => {
      [code, tape].forEach(({ g }, i) => {
        const u = pop(t, 0.25 + i * 0.3, 0.5);
        sized(g, u);
        g.rotation.y = i ? -0.16 : 0.12;
        g.position.y = 2 + Math.sin(t * 1.3 + i * 2) * 0.01;
      });
      frame(code, 'agent.py');
      let left = Math.floor(clamp((t - 0.5) / 4.2) * every);
      code.c.font = '600 44px Menlo, monospace';
      CODE.forEach((line, y) => {
        let x = 34;
        for (let i = 0; i < line.length; i += 2) {
          const text = line[i + 1].slice(0, Math.max(0, left));
          left -= line[i + 1].length;
          code.c.fillStyle = line[i];
          code.c.fillText(text, x, 122 + y * 75);
          x += code.c.measureText(text).width;
          if (text.length && left <= 0 && Math.sin(t * 9) > -0.3) code.c.fillRect(x + 4, 100 + y * 75, 20, 44);
        }
      });
      frame(tape, 'Made-up prices');
      const shown = 6 + ((t * 2.6) % 100);
      bars.forEach(([open, top, low, close], i) => {
        if (i > shown) return;
        const part = i + 1 > shown ? shown % 1 : 1;
        const [w, y] = [tape.w / 23, (v: number) => tape.h - 40 - v * (tape.h - 150)];
        const now = open + (close - open) * part + (part < 1 ? Math.sin(t * 12) * 0.02 : 0);
        tape.c.fillStyle = now >= open ? '#2fd07c' : '#ff5f57';
        tape.c.fillRect(20 + i * w + w * 0.44, y(Math.max(top * part + open * (1 - part), now)), 5, Math.max(4, (top - low) * part * (tape.h - 150)));
        tape.c.fillRect(20 + i * w + w * 0.15, Math.min(y(open), y(now)), w * 0.7, Math.max(6, Math.abs(y(open) - y(now))));
      });
      code.map.needsUpdate = true;
      tape.map.needsUpdate = true;
      const u = pop(t, theory - 0.25, 0.5);
      sized(book, u);
      book.rotation.set(0, -0.28 + (1 - clamp(u)) * 2, 0.06);
      const hit = smooth(t, theory + 0.75, theory + 0.9);
      cross.visible = hit > 0;
      cross.scale.setScalar(Math.max(0.0001, 1 + (1 - hit) * 1.8));
      return { at: [0, 0], turn: 0, looks: false };
    },
  };
}

function schedule(_shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const [days, idea, does] = [when('alternate', 0.8), when('concepts', 3.4), when('execution', 4.6)];
  const wall = group(root, [0, 2.08, -0.35]);
  put(wall, box(1.16, 0.74, 0.05, 0.03), solid('#f6f8fd', 0.6), [0, 0, -0.03]);
  put(wall, box(1.16, 0.13, 0.07, 0.03), solid('#e8483c', 0.5), [0, 0.32, -0.02]);
  for (const x of [-0.36, 0.36]) put(wall, new THREE.TorusGeometry(0.035, 0.01, 10, 24).rotateY(Math.PI / 2), solid('#c9d0de', 0.2, 0.8), [x, 0.39, 0]);
  const [on, off] = [glow('#1fae55', 0.35), solid('#dfe5f1', 0.7)];
  const tiles = Array.from({ length: 21 }, (_, i) => {
    const g = group(wall, [-0.462 + (i % 7) * 0.154, 0.145 - Math.floor(i / 7) * 0.182, 0.008]);
    put(g, box(0.135, 0.16, 0.02, 0.018), off, [0, 0, 0]);
    if (i % 2) return { g, i, play: null };
    const play = group(g, [0, 0, 0.014]);
    put(play, box(0.137, 0.162, 0.02, 0.018), on, [0, 0, 0]);
    put(play, new THREE.CylinderGeometry(0.036, 0.036, 0.012, 3), glow('#ffffff', 0.8), [0.003, 0, 0.014], [Math.PI / 2, Math.PI / 2, 0]);
    return { g, i, play };
  });
  const spot = group(root, [0.44, 1.36, 0.75]);
  const bulb = group(spot);
  const lit = glow('#ffd34d', 1.5);
  put(bulb, new THREE.SphereGeometry(0.115, 32, 24), lit, [0, 0.05, 0]);
  put(bulb, new THREE.CylinderGeometry(0.052, 0.075, 0.09, 24), lit, [0, -0.06, 0]);
  for (let i = 0; i < 3; i += 1) put(bulb, new THREE.TorusGeometry(0.047, 0.011, 8, 26).rotateX(Math.PI / 2), solid('#9aa3b5', 0.3, 0.8), [0, -0.115 - i * 0.022, 0]);
  for (let i = 0; i < 7; i += 1) {
    const a = (i / 6) * Math.PI * 1.25 - Math.PI * 0.125;
    put(bulb, new THREE.CapsuleGeometry(0.008, 0.04, 4, 10), lit, [Math.cos(a) * 0.185, 0.05 + Math.sin(a) * 0.185, 0], [0, 0, a - Math.PI / 2]);
  }
  const button = group(spot);
  put(button, new THREE.CylinderGeometry(0.15, 0.15, 0.04, 44), glow('#1fae55', 0.4), [0, 0, 0], [Math.PI / 2, 0, 0]);
  put(button, new THREE.TorusGeometry(0.15, 0.012, 10, 48), glow('#ffffff', 0.7), [0, 0, 0.012]);
  put(button, new THREE.CylinderGeometry(0.078, 0.078, 0.022, 3), glow('#ffffff', 0.9), [0.008, 0, 0.03], [Math.PI / 2, Math.PI / 2, 0]);
  facing(root, 2.6);
  return {
    root, corner: 'open', view: [0.06, 1.54, 4.95, 0.02, 1.56, 0], key: 1.05, does: [[0, 'count'], [days, 'point'], [days + 1.6, 'offer'], [idea - 0.1, 'show'], [does + 0.7, 'heart']],
    move: (t) => {
      sized(wall, pop(t, 0.05, 0.55));
      tiles.forEach(({ g, i, play }) => {
        sized(g, pop(t, 0.2 + i * 0.018, 0.3));
        if (play) sized(play, pop(t, days + (i / 2) * 0.11, 0.35));
      });
      const turn = smooth(t, does - 0.25, does + 0.25);
      const u = pop(t, idea - 0.2, 0.5);
      spot.position.x = 0.44 + (1 - u) * 0.5;
      spot.position.y = 1.36 + Math.sin(t * 2) * 0.012;
      spot.rotation.y = -0.18 + (turn < 0.5 ? turn : turn - 1) * Math.PI;
      bulb.visible = t > idea - 0.2 && turn < 0.5;
      button.visible = turn >= 0.5;
      button.scale.setScalar(1 + 0.12 * Math.exp(-Math.max(0, t - does - 0.25) * 4) * Math.cos((t - does) * 14));
      return { at: [-0.14, 0.55], turn: 0.12, looks: (t > days && t < days + 1.2) || (t > idea && t < does + 0.4) };
    },
  };
}

function community(_shot: ReelShot, kit: Kit, when: When): Story {
  const root = new THREE.Group();
  root.add(hall());
  const start = when('solid', 0.9);
  const names = ['Asha', 'Vikram', 'Neel', 'Farah', 'Dev', 'Meera', 'Kabir', 'Tara', 'Ishan', 'Zoya', 'Rohan', 'Anika', 'Omar', 'Leela', 'Arjun', 'Diya', 'Sameer', 'Nisha'];
  // Two beside him first, then the row behind, then the whole hall.
  const spots: [number, number, number][] = [[-0.52, 0, 0.1], [0.52, 0, 0.1], ...[-0.86, -0.32, 0.32, 0.86].map((x): [number, number, number] => [x, 0.12, -0.7]), ...[-1.05, -0.54, 0, 0.54, 1.05].map((x): [number, number, number] => [x, 0.4, -1.55]), ...[-1.35, -0.9, -0.45, 0, 0.45, 0.9, 1.35].map((x): [number, number, number] => [x, 0.72, -2.33])];
  const cast = spots.map(([x, y, z], i) => {
    const person = new Actor(names[i], kit.palette, kit.paint);
    person.root.position.set(x, y, z);
    person.root.rotation.y = -x * 0.18;
    root.add(person.root);
    return person;
  });
  const lamp = glow('#ffd27a', 2.2);
  const links = spots.map(([x, y, z]) => {
    const path: Vec[] = Array.from({ length: 17 }, (_, k) => {
      const u = k / 16;
      return [mix(0, x, u), mix(1.98, y + 1.4, u) + Math.sin(u * Math.PI) * 0.1, mix(0.3, z, u)];
    });
    const line = put(root, rods([{ path, r: () => 0.003, color: new THREE.Color('#ffffff') }], 5), lamp, [0, 0, 0]);
    line.castShadow = false;
    return { line, bead: put(root, new THREE.SphereGeometry(0.03, 16, 12), lamp, path[16]) };
  });
  const comes = (i: number) => start + (i < 2 ? i * 0.12 : i < 6 ? 0.65 + (i - 2) * 0.07 : 1.15 + (i - 6) * 0.055);
  facing(root, 4);
  return {
    root, corner: '', soft: [-0.35, -1.25], view: [0, 1.72, 5.4, 0, 1.52, 0], key: 1, does: [[0, 'heart'], [start - 0.1, 'wide'], [start + 1.9, 'heart']],
    move: (t) => {
      cast.forEach((person, i) => {
        const u = pop(t, comes(i), 0.45);
        person.root.visible = u > 0.01;
        person.root.scale.setScalar(Math.max(0.0001, u * 0.76));
        if (person.root.visible) person.act(t, t, chatter(t, i));
      });
      links.forEach(({ line, bead }, i) => {
        const u = pop(t, comes(i) + 0.4, 0.35);
        line.visible = u > 0.3;
        sized(bead, u);
      });
      return { at: [0, 0.75], turn: 0 };
    },
  };
}

function subscribe(shot: ReelShot, _kit: Kit, when: When): Story {
  const root = new THREE.Group();
  const [press, bye] = [when('subscribe', 0.4), when('milte', 1.8)];
  const text = shot.labels[0] ?? 'Subscribe';
  const button = group(root, [0, 2.02, 0.25]);
  const face = (color: string, words: string, ink: string) => board(1500, 420, (g) => {
    g.fillStyle = color;
    g.beginPath();
    g.roundRect(0, 0, 1500, 420, 130);
    g.fill();
    print(g, words, 750, 218, 230, ink, 1300);
  }, true);
  const base = put(button, box(0.93, 0.25, 0.06, 0.07), solid('#a80d12', 0.5), [0, -0.012, -0.035]);
  const red = sheet(button, 0.93, 0.26, face('#ff1f25', text, '#ffffff'), [0, 0, 0.005]);
  const done = sheet(button, 0.93, 0.26, face('#e9ecf2', `${text}d ✓`, '#1a2136'), [0, 0, 0.006]);
  const bell = group(root, [0.36, 1.66, 0.5]);
  const gold = new THREE.MeshStandardMaterial({ color: '#ffbe26', roughness: 0.28, metalness: 0.15, emissive: '#c97a00', emissiveIntensity: 0.55 });
  const outline = [[0, 0.13], [0.03, 0.128], [0.066, 0.1], [0.078, 0.04], [0.086, -0.03], [0.12, -0.075], [0.122, -0.092], [0, -0.092]].map(([x, y]) => new THREE.Vector2(x, y));
  put(bell, new THREE.LatheGeometry(outline, 40), gold, [0, 0, 0]);
  put(bell, new THREE.SphereGeometry(0.03, 20, 14), gold, [0, -0.108, 0]);
  put(bell, new THREE.TorusGeometry(0.02, 0.008, 10, 24), gold, [0, 0.148, 0]);
  const waves = [0, 1].map((k) => [-1, 1].map((s) => put(root, new THREE.TorusGeometry(0.17 + k * 0.05, 0.008, 8, 24, 0.9), glow('#ffd257', 1.4), [0.36, 1.66, 0.5], [0, 0, s > 0 ? -0.45 : Math.PI - 0.45]))).flat();
  const hand = group(root, [0.2, 1.93, 0.42]);
  const arrow = new THREE.Shape([[0, 0], [0, -0.17], [0.04, -0.13], [0.068, -0.19], [0.096, -0.177], [0.068, -0.12], [0.12, -0.118]].map(([x, y]) => new THREE.Vector2(x, y)));
  put(hand, new THREE.ExtrudeGeometry(arrow, { depth: 0.014, bevelEnabled: true, bevelSize: 0.006, bevelThickness: 0.004, bevelSegments: 2 }), solid('#ffffff', 0.4), [0, 0, 0.012]);
  put(hand, new THREE.ExtrudeGeometry(arrow, { depth: 0.01, bevelEnabled: true, bevelSize: 0.015, bevelThickness: 0.004, bevelSegments: 2 }), solid('#131a2c', 0.5), [0, 0, 0]);
  facing(root, 2.6);
  facing(root, 7, '#ffb070', [0.9, 2.5, -0.6]);
  facing(root, 5, '#6f8dff', [-1.3, 2.4, -0.7]);
  const click = press + 0.55;
  return {
    root, corner: 'open', view: [-0.1, 1.54, 4.5, 0.02, 1.52, 0], key: 1.1, does: [[0, 'point'], [press + 1, 'heart'], [bye - 0.1, 'rest']],
    move: (t) => {
      const drop = pop(t, press - 0.35, 0.5);
      const down = Math.exp(-(((t - click) / 0.09) ** 2));
      button.position.y = 2.02 + (1 - drop) * 0.7;
      button.scale.setScalar(Math.max(0.0001, clamp(drop * 2) * (1 - down * 0.08)));
      red.visible = t < click;
      done.visible = t >= click;
      base.visible = t < click;
      const go = smooth(t, press, click - 0.05);
      hand.position.set(mix(0.62, 0.2, go), mix(1.62, 1.98, go), 0.42);
      hand.visible = t > press && t < click + 0.7;
      sized(bell, pop(t, click + 0.1, 0.45));
      const ring = Math.max(0, t - click - 0.3);
      bell.rotation.z = Math.sin(ring * 17) * 0.42 * Math.exp(-ring * 1.3) * Number(ring > 0);
      waves.forEach((w, i) => (w.visible = ring > 0.05 && ring < 1.7 && Math.sin(ring * 15 - Math.floor(i / 2) * 1.2) > 0));
      return { at: [-0.12, 0.6], turn: 0.08, wave: t > bye ? t - bye : undefined, looks: t < click + 0.4 };
    },
  };
}

const MAKE: Record<OwnScene, (shot: ReelShot, kit: Kit, when: When) => Story> = {
  nametag, campus: campusScene, office: officeScene, farm: farmScene, agents, stairs, topics, live, schedule, community, subscribe,
};
export const isOwn = (scene: string): scene is OwnScene => scene in MAKE;
export function storyFor(shot: ReelShot, kit: Kit, fps: number, lead: number): Story | null {
  return isOwn(shot.scene) ? MAKE[shot.scene](shot, kit, spoken(shot, fps, lead)) : null;
}
