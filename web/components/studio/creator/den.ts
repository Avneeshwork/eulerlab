/** The creator's studio (ADR-257): foam on the wall, a warm light behind the desk, shelves, and what he works with. */

import * as THREE from 'three';

import { dice } from '@/lib/dice';

import { AT_DESK } from './poses';
import type { Corner } from './poses';
import { rods } from './sculpt';
import type { Vec } from './sculpt';

const std = (color: string, roughness = 0.8, metalness = 0) => new THREE.MeshStandardMaterial({ color, roughness, metalness });
const BLACK = std('#17181b', 0.55);
const STEEL = std('#6f7379', 0.35, 0.7);

export function put(to: THREE.Object3D, geometry: THREE.BufferGeometry, material: THREE.Material, at: Vec, turn: Vec = [0, 0, 0]): THREE.Mesh {
  const m = new THREE.Mesh(geometry, material);
  m.position.set(...at);
  m.rotation.set(...turn);
  m.castShadow = true;
  m.receiveShadow = true;
  to.add(m);
  return m;
}
const box = (w: number, h: number, d: number) => new THREE.BoxGeometry(w, h, d);

export function picture(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  draw(c.getContext('2d')!);
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  return map;
}

/** Made-up prices, as candles; no name and no numbers on them. */
export function candles(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, count: number, seed: number, wick = 2): void {
  const roll = dice(seed);
  let at = 0.62;
  const step = w / count;
  for (let i = 0; i < count; i += 1) {
    const to = Math.min(0.95, Math.max(0.05, at - 0.012 + (roll() - 0.5) * 0.17));
    g.fillStyle = to < at ? '#1fa971' : '#e0504a';
    const [top, tall] = [y + h * Math.min(at, to), Math.max(3, h * Math.abs(at - to))];
    g.fillRect(x + i * step + step * 0.2, top, step * 0.6, tall);
    g.fillRect(x + i * step + step * 0.5 - wick / 2, top - h * 0.03 - roll() * h * 0.04, wick, tall + h * 0.06 + roll() * h * 0.05);
    at = to;
  }
}
const screen = (seed: number) => new THREE.MeshStandardMaterial({
  color: '#000000', roughness: 0.25, emissive: '#ffffff', emissiveIntensity: 0.8,
  emissiveMap: picture(640, 360, (g) => {
    g.fillStyle = '#0c1220';
    g.fillRect(0, 0, 640, 360);
    g.strokeStyle = 'rgba(120,140,180,0.16)';
    for (let i = 1; i < 8; i += 1) {
      g.strokeRect(0, i * 45, 640, 0);
      g.strokeRect(i * 80, 0, 0, 360);
    }
    candles(g, 14, 30, 610, 290, 40, seed);
  }),
});

/** Grooved foam squares, every other one turned on its side. */
function foam(to: THREE.Object3D, x: number, y: number, columns: number, rows: number, z: number): void {
  const size = 0.52;
  const ridge = new THREE.Shape();
  const n = 9;
  ridge.moveTo(-size / 2, 0);
  for (let i = 0; i < n; i += 1) {
    const a = -size / 2 + (i / n) * size;
    ridge.lineTo(a + 0.004, 0.045);
    ridge.lineTo(a + size / n - 0.022, 0.045);
    ridge.lineTo(a + size / n - 0.012, 0.012);
  }
  ridge.lineTo(size / 2, 0);
  const geometry = new THREE.ExtrudeGeometry(ridge, { depth: size, bevelEnabled: false }).translate(0, 0, -size / 2).rotateX(Math.PI / 2);
  const m = new THREE.InstancedMesh(geometry, std('#26282d', 0.98), columns * rows);
  const place = new THREE.Object3D();
  for (let i = 0; i < columns * rows; i += 1) {
    const [c, r] = [i % columns, Math.floor(i / columns)];
    place.position.set(x + c * (size + 0.008), y + r * (size + 0.008), z);
    place.rotation.set(0, 0, (c + r) % 2 ? Math.PI / 2 : 0);
    place.updateMatrix();
    m.setMatrixAt(i, place.matrix);
  }
  m.castShadow = true;
  m.receiveShadow = true;
  to.add(m);
}

function speaker(to: THREE.Object3D, at: Vec, turn: number): void {
  const g = new THREE.Group();
  g.position.set(...at);
  g.rotation.y = turn;
  to.add(g);
  put(g, box(0.19, 0.32, 0.2), BLACK, [0, 0.16, 0]);
  for (const [y, r] of [[0.115, 0.07], [0.25, 0.035]]) {
    put(g, new THREE.TorusGeometry(r, 0.007, 10, 36), std('#3a3c41', 0.4), [0, y, 0.101]);
    put(g, new THREE.SphereGeometry(r, 28, 12, 0, Math.PI * 2, 0, 0.9), std('#0d0e10', 0.6), [0, y, 0.1 - r * 0.75], [Math.PI / 2, 0, 0]);
  }
}

function keyboard(to: THREE.Object3D, at: Vec): void {
  put(to, box(0.4, 0.014, 0.13), BLACK, at);
  const keys = new THREE.InstancedMesh(box(0.021, 0.008, 0.021), std('#2b2d32', 0.6), 80);
  const m = new THREE.Matrix4();
  for (let i = 0; i < 80; i += 1) keys.setMatrixAt(i, m.makeTranslation(at[0] - 0.18 + (i % 16) * 0.024, at[1] + 0.011, at[2] - 0.048 + Math.floor(i / 16) * 0.024));
  to.add(keys);
  const mouse = put(to, new THREE.SphereGeometry(0.05, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), BLACK, [at[0] - 0.33, at[1] - 0.007, at[2]]);
  mouse.scale.set(0.6, 0.65, 1);
}

function monitor(to: THREE.Object3D, at: Vec, turn: number, seed: number, wide = 0.62): void {
  const g = new THREE.Group();
  g.position.set(...at);
  g.rotation.y = turn;
  to.add(g);
  const tall = wide * 0.58;
  put(g, box(wide, tall, 0.022), BLACK, [0, 0.15 + tall / 2, 0]);
  put(g, new THREE.PlaneGeometry(wide - 0.02, tall - 0.02), screen(seed), [0, 0.15 + tall / 2, 0.0115]);
  put(g, box(0.05, 0.22, 0.02), BLACK, [0, 0.11, -0.022]);
  put(g, box(0.2, 0.012, 0.15), BLACK, [0, 0.006, -0.01]);
}

function plant(to: THREE.Object3D, at: Vec): void {
  const roll = dice(8);
  put(to, new THREE.CylinderGeometry(0.075, 0.058, 0.12, 28), std('#d9d6cf', 0.7), [at[0], at[1] + 0.06, at[2]]);
  const green = [std('#4d6b34', 0.7), std('#38552a', 0.7), std('#6a8343', 0.7)];
  const leaf = new THREE.SphereGeometry(1, 10, 6);
  for (let i = 0; i < 22; i += 1) {
    const a = roll() * Math.PI * 2;
    const [long, out] = [0.12 + roll() * 0.4, 0.075 + roll() * 0.05];
    const path: Vec[] = Array.from({ length: 9 }, (_, k) => {
      const u = k / 8;
      return [at[0] + Math.cos(a) * out * Math.min(1, u * 3), at[1] + 0.12 + 0.05 * Math.sin(Math.min(1, u * 3) * Math.PI) - long * Math.max(0, u - 0.18), at[2] + Math.abs(Math.sin(a)) * out * Math.min(1, u * 3) + 0.02];
    });
    put(to, rods([{ path, r: () => 0.0022, color: new THREE.Color('#ffffff') }], 5), green[1], [0, 0, 0]);
    path.slice(1).forEach((p, k) => {
      const m = put(to, leaf, green[(i + k) % 3], [p[0] + (roll() - 0.5) * 0.03, p[1], p[2] + (roll() - 0.5) * 0.03], [roll(), roll() * 6, roll() - 0.5]);
      m.scale.set(0.021, 0.004, 0.015);
    });
  }
}

function whiteboard(): THREE.Group {
  const g = new THREE.Group();
  const face = picture(900, 1100, (c) => {
    c.fillStyle = '#f4f5f6';
    c.fillRect(0, 0, 900, 1100);
    c.strokeStyle = '#23262c';
    c.fillStyle = '#23262c';
    c.lineWidth = 6;
    c.lineCap = 'round';
    c.font = '700 74px "Comic Sans MS", "Chalkboard SE", sans-serif';
    c.textAlign = 'center';
    c.fillText('Trading plan', 450, 130);
    c.beginPath();
    c.moveTo(220, 156);
    c.lineTo(680, 150);
    c.moveTo(100, 220);
    c.lineTo(100, 700);
    c.lineTo(830, 700);
    c.stroke();
    candles(c, 125, 240, 680, 400, 24, 31, 5);
    c.strokeStyle = '#d8443c';
    c.setLineDash([22, 16]);
    c.beginPath();
    c.moveTo(110, 262);
    c.lineTo(820, 262);
    c.stroke();
    c.setLineDash([]);
    c.beginPath();
    c.moveTo(130, 668);
    c.lineTo(810, 430);
    c.stroke();
    c.strokeStyle = '#23262c';
    c.font = '600 44px "Comic Sans MS", "Chalkboard SE", sans-serif';
    ['Rule', 'Test', 'Risk'].forEach((word, i) => {
      const x = 170 + i * 280;
      c.strokeRect(x - 95, 830, 190, 120);
      c.fillText(word, x, 905);
      if (!i) return;
      c.beginPath();
      c.moveTo(x - 178, 890);
      c.lineTo(x - 104, 890);
      c.lineTo(x - 122, 876);
      c.moveTo(x - 104, 890);
      c.lineTo(x - 122, 904);
      c.stroke();
    });
  });
  put(g, box(0.92, 1.12, 0.025), std('#b9bdc3', 0.4, 0.5), [0, 1.28, 0]);
  put(g, new THREE.PlaneGeometry(0.88, 1.08), new THREE.MeshPhysicalMaterial({ map: face, roughness: 0.3, clearcoat: 0.4 }), [0, 1.28, 0.0135]);
  put(g, box(0.5, 0.02, 0.06), STEEL, [0, 0.71, 0.03]);
  [['#d8443c', -0.12], ['#2a63c9', 0.02], ['#22252b', 0.14]].forEach(([color, x]) => put(g, new THREE.CapsuleGeometry(0.008, 0.09, 4, 10), std(color as string, 0.5), [x as number, 0.728, 0.035], [0, 0, Math.PI / 2]));
  for (const s of [-1, 1]) {
    put(g, box(0.035, 1.75, 0.025), STEEL, [s * 0.4, 0.95, -0.03]);
    put(g, box(0.04, 0.035, 0.6), STEEL, [s * 0.4, 0.085, 0]);
    for (const z of [-0.27, 0.27]) put(g, new THREE.CylinderGeometry(0.035, 0.035, 0.03, 20), BLACK, [s * 0.4, 0.035, z], [0, 0, Math.PI / 2]);
  }
  put(g, box(0.8, 0.03, 0.025), STEEL, [0, 0.3, -0.03]);
  return g;
}

/** A grey desk; its near edge is at z 0 and it runs away from him. */
function table(): THREE.Group {
  const g = new THREE.Group();
  put(g, box(1.5, 0.035, 0.72), std('#8b8e94', 0.6), [0, 0.745, -0.36]);
  for (const s of [-1, 1]) {
    for (const z of [-0.05, -0.67]) put(g, box(0.055, 0.73, 0.055), BLACK, [s * 0.66, 0.365, z]);
    put(g, box(0.055, 0.04, 0.66), BLACK, [s * 0.66, 0.02, -0.36]);
  }
  return g;
}

function chair(): THREE.Group {
  const g = new THREE.Group();
  const net = std('#2a2c30', 0.9);
  put(g, box(0.5, 0.075, 0.48), std('#1f2125', 0.95), [0, 0.45, 0.03]);
  const back = put(g, new THREE.CylinderGeometry(0.62, 0.62, 0.56, 24, 1, true, Math.PI - 0.4, 0.8), net, [0, 0.86, 0.36], [-0.1, 0, 0]);
  (back.material as THREE.MeshStandardMaterial).side = THREE.DoubleSide;
  put(g, new THREE.CapsuleGeometry(0.055, 0.17, 6, 18), std('#1f2125', 0.9), [0, 1.24, -0.27], [0, 0, Math.PI / 2]);
  put(g, box(0.06, 0.62, 0.03), BLACK, [0, 0.78, -0.29], [-0.1, 0, 0]);
  for (const s of [-1, 1]) {
    put(g, box(0.04, 0.2, 0.04), BLACK, [s * 0.29, 0.56, -0.02]);
    put(g, box(0.07, 0.025, 0.26), std('#2a2c30', 0.7), [s * 0.29, 0.67, 0.03]);
  }
  put(g, new THREE.CylinderGeometry(0.03, 0.03, 0.34, 20), STEEL, [0, 0.27, 0]);
  for (let i = 0; i < 5; i += 1) {
    const a = (i / 5) * Math.PI * 2 + 0.3;
    put(g, box(0.3, 0.03, 0.045), STEEL, [Math.cos(a) * 0.15, 0.095, -Math.sin(a) * 0.15], [0, a, 0]);
    put(g, new THREE.SphereGeometry(0.033, 16, 12), BLACK, [Math.cos(a) * 0.3, 0.033, -Math.sin(a) * 0.3]);
  }
  return g;
}

function lamp(to: THREE.Object3D, at: Vec): void {
  const [x, y, z] = at;
  put(to, new THREE.CylinderGeometry(0.075, 0.08, 0.018, 28), BLACK, [x, y + 0.009, z]);
  put(to, rods([{ path: [[x, y, z], [x + 0.1, y + 0.24, z], [x - 0.08, y + 0.44, z]], r: () => 0.009, color: new THREE.Color('#ffffff') }], 8), BLACK, [0, 0, 0]);
  put(to, new THREE.ConeGeometry(0.085, 0.13, 28, 1, true), new THREE.MeshStandardMaterial({ color: '#17181b', side: THREE.DoubleSide }), [x - 0.12, y + 0.42, z], [0, 0, -0.75]);
  put(to, new THREE.SphereGeometry(0.036, 16, 12), new THREE.MeshStandardMaterial({ color: '#fff', emissive: '#ffd9a0', emissiveIntensity: 4 }), [x - 0.14, y + 0.4, z]).castShadow = false;
}


/** Wood with a grain along its length; `up` stands the grain on end, for posts and boards. */
export function timber(color: string, up = false, roughness = 0.55): THREE.MeshStandardMaterial {
  const wood = std('#ffffff', roughness);
  wood.map = picture(1024, 256, (g) => {
    const roll = dice(19);
    g.fillStyle = color;
    g.fillRect(0, 0, 1024, 256);
    for (let i = 0; i < 260; i += 1) {
      const y = roll() * 256;
      g.strokeStyle = roll() > 0.5 ? 'rgba(52,28,14,0.28)' : 'rgba(170,110,70,0.2)';
      g.lineWidth = 0.6 + roll() * 2;
      g.beginPath();
      g.moveTo(0, y);
      g.bezierCurveTo(300, y + (roll() - 0.5) * 16, 700, y + (roll() - 0.5) * 16, 1024, y + (roll() - 0.5) * 8);
      g.stroke();
    }
  });
  if (up) wood.map.rotation = Math.PI / 2;
  return wood;
}

export class Den {
  readonly root = new THREE.Group();
  private readonly corners: Record<Corner, THREE.Group>;

  constructor() {
    const { root } = this;
    const wall = std('#3a3b41', 0.95);
    const carpet = std('#ffffff', 1);
    carpet.map = picture(512, 512, (g) => {
      const roll = dice(3);
      g.fillStyle = '#47484d';
      g.fillRect(0, 0, 512, 512);
      for (let i = 0; i < 26000; i += 1) {
        const v = Math.floor(52 + roll() * 46);
        g.fillStyle = `rgb(${v},${v},${v + 4})`;
        g.fillRect(roll() * 512, roll() * 512, 2, 2);
      }
    });
    carpet.map.wrapS = THREE.RepeatWrapping;
    carpet.map.wrapT = THREE.RepeatWrapping;
    carpet.map.repeat.set(9, 7);
    put(root, new THREE.PlaneGeometry(9, 7), carpet, [0, 0, 1.6], [-Math.PI / 2, 0, 0]);
    put(root, new THREE.PlaneGeometry(9, 7), wall, [0, 3.5, -1.75]);
    put(root, new THREE.PlaneGeometry(7, 7), wall, [2.35, 3.5, 1.6], [0, -Math.PI / 2, 0]);
    put(root, new THREE.PlaneGeometry(7, 7), wall, [-3.4, 3.5, 1.6], [0, Math.PI / 2, 0]);
    put(root, box(9, 0.11, 0.02), std('#a9a7a4', 0.7), [0, 0.055, -1.735]);
    put(root, box(0.02, 0.11, 7), std('#a9a7a4', 0.7), [2.335, 0.055, 1.6]);
    foam(root, -3.1, 1.18, 11, 9, -1.745);

    // The long wooden desk on the back wall, and the light behind it.
    const wood = timber('#7a4c30');
    put(root, box(5.7, 0.05, 0.62), wood, [-0.52, 0.82, -1.4]);
    for (const x of [-3, -0.9, 1.2, 2.2]) {
      for (const z of [-1.15, -1.66]) put(root, box(0.055, 0.8, 0.055), BLACK, [x, 0.4, z]);
      put(root, box(0.055, 0.04, 0.55), BLACK, [x, 0.02, -1.4]);
    }
    const glow = new THREE.MeshBasicMaterial({
      transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
      map: picture(8, 256, (g) => {
        const fade = g.createLinearGradient(0, 256, 0, 0);
        fade.addColorStop(0, 'rgba(255,150,70,0.62)');
        fade.addColorStop(0.18, 'rgba(255,130,55,0.32)');
        fade.addColorStop(0.55, 'rgba(255,110,45,0.09)');
        fade.addColorStop(1, 'rgba(255,100,40,0)');
        g.fillStyle = fade;
        g.fillRect(0, 0, 8, 256);
      }),
    });
    const haze = put(root, new THREE.PlaneGeometry(6, 1.05), glow, [-0.5, 1.375, -1.685]);
    haze.castShadow = false;
    haze.receiveShadow = false;
    put(root, box(5.6, 0.012, 0.012), new THREE.MeshStandardMaterial({ color: '#000', emissive: '#ffb070', emissiveIntensity: 3 }), [-0.5, 0.862, -1.7]).castShadow = false;
    for (const x of [-1.9, 0.1, 1.7]) {
      const warm = new THREE.PointLight('#ff9d55', 0.8, 1.5, 1.6);
      warm.position.set(x, 0.98, -1.58);
      root.add(warm);
    }
    speaker(root, [0.86, 0.845, -1.42], -0.15);
    speaker(root, [-2.2, 0.845, -1.42], 0.25);
    keyboard(root, [-0.62, 0.853, -1.27]);

    // Shelves on the right wall, lit from under.
    [1.52, 2.0].forEach((y, i) => {
      put(root, box(0.3, 0.035, 1.5), wood, [2.19, y, -0.95]);
      put(root, box(0.012, 0.01, 1.4), new THREE.MeshStandardMaterial({ color: '#000', emissive: '#ffb878', emissiveIntensity: 4 }), [2.08, y - 0.024, -0.95]).castShadow = false;
      const warm = new THREE.PointLight('#ffa35e', 0.7, 1.6, 1.6);
      warm.position.set(2.02, y - 0.12, -0.95 + i * 0.2);
      root.add(warm);
    });
    plant(root, [2.17, 2.02, -1.3]);
    put(root, box(0.075, 0.09, 0.14), BLACK, [2.17, 1.583, -1.05]);
    put(root, new THREE.CylinderGeometry(0.036, 0.04, 0.07, 28), std('#202226', 0.3), [2.1, 1.58, -1.05], [0, 0, Math.PI / 2]);
    const roll = dice(14);
    for (let i = 0; i < 9; i += 1) put(root, box(0.17, 0.2 + roll() * 0.06, 0.028), std(['#7b3b34', '#c9a15a', '#35506b', '#4a5b46', '#b9b3a6'][i % 5], 0.85), [2.2, 2.13 + (i % 2) * 0.01, -0.85 + i * 0.032]);

    const stood = (g: THREE.Group, at: Vec, turn: number) => {
      g.position.set(...at);
      g.rotation.y = turn;
      return g;
    };
    const [board, lean, desk] = [new THREE.Group(), new THREE.Group(), new THREE.Group()];
    board.add(stood(whiteboard(), [0.86, 0, 0.1], -0.72));
    const behind = stood(table(), [0.78, 0, -0.16], 0);
    lean.add(behind);
    monitor(behind, [0.3, 0.763, -0.34], -0.35, 61);
    put(behind, box(0.2, 0.012, 0.28), BLACK, [-0.35, 0.77, -0.25], [0, 0.4, 0]);
    const own = stood(new THREE.Group(), [0, 0, 0], AT_DESK);
    desk.add(own);
    own.add(stood(chair(), [0, 0, -0.03], 0.1));
    const work = stood(table(), [0.62, 0, 1.0], 0);
    own.add(work);
    monitor(work, [0.38, 0.763, -0.36], -1.15, 17, 0.6);
    keyboard(work, [-0.34, 0.77, -0.52]);
    lamp(desk, [1.05, 0.845, -1.3]);
    monitor(desk, [0.35, 0.845, -1.46], -0.1, 44, 0.6);
    this.corners = { open: new THREE.Group(), board, lean, desk };
    Object.values(this.corners).forEach((g) => root.add(g));
  }

  show(corner: Corner): void {
    Object.entries(this.corners).forEach(([name, g]) => (g.visible = name === corner));
  }
}

/** The lights of the studio: a soft key from the front, the cool window side, a warm edge, and a face fill. */
export function lights(): THREE.Group {
  const g = new THREE.Group();
  const key = new THREE.DirectionalLight('#fff0df', 2.6);
  key.position.set(-2.2, 4.3, 6.6);
  key.target.position.set(0.1, 0.9, 0.6);
  key.castShadow = true;
  key.shadow.mapSize.set(4096, 4096);
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.006;
  key.shadow.radius = 5;
  Object.assign(key.shadow.camera, { left: -2.8, right: 2.8, top: 3, bottom: -2, near: 0.5, far: 13 });
  const cool = new THREE.DirectionalLight('#7fa8ff', 1.1);
  cool.position.set(-3, 2.2, -1.2);
  const warm = new THREE.DirectionalLight('#ffb98a', 0.85);
  warm.position.set(2.6, 1.6, -1.4);
  const faceFill = new THREE.PointLight('#ffe8d4', 0.4, 4, 2);
  faceFill.position.set(0, 1.6, 4.5);
  const hairRim = new THREE.DirectionalLight('#ffd6a0', 0.3);
  hairRim.position.set(0, 3.5, -2);
  g.add(key, key.target, cool, warm, faceFill, hairRim);
  return g;
}
