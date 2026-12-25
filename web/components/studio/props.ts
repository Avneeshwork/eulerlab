/** The film's 3D objects, one per scene (ADR-255). Each moves from the shot's own clock alone. */

import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

import { candles, clamp, mix, pop, smooth } from '@/lib/film';
import type { ReelShot, Scene } from '@/lib/film';

import { canvasTexture, dice as seeded } from '../terminal/office3d/paint';
import type { Paints, Palette } from '../terminal/office3d/paint';
import { Actor } from './actor';

export const FONT = '-apple-system, "SF Pro Display", Inter, "Segoe UI", sans-serif';
export const TONES = { brand: '#3d8bff', up: '#30c463', down: '#ff5a4f', gold: '#ffb52e', ink: '#f4f6fb', soft: '#a9b6d3', night: '#16213d' };
const SERIES = [TONES.brand, TONES.gold, TONES.up, TONES.down];

export type Prop = { root: THREE.Object3D; move: (t: number, long: number) => void };
type Kit = { palette: Palette; paint: Paints };

const solid = (color: string, roughness = 0.38, metalness = 0.05) => new THREE.MeshStandardMaterial({ color, roughness, metalness });
function mesh(geometry: THREE.BufferGeometry, material: THREE.Material | THREE.Material[], x = 0, y = 0, z = 0): THREE.Mesh {
  const m = new THREE.Mesh(geometry, material);
  m.position.set(x, y, z);
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}
const box = (w: number, h: number, d: number, r = 0.03) => new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2.01, h / 2.01, d / 2.01));
/** Something never quite at nought: a scale of 0 has no inverse and three.js warns about it. */
const sized = (o: THREE.Object3D, s: number) => o.scale.setScalar(Math.max(s, 0.0001));

/** Words broken into lines that fit `width` pixels. */
export function wrap(g: CanvasRenderingContext2D, text: string, width: number): string[] {
  const lines: string[] = [];
  let line = '';
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (line && g.measureText(next).width > width) {
      lines.push(line);
      line = word;
    } else line = next;
  }
  return line ? [...lines, line] : lines;
}

/** A flat card with words on it, `width` metres wide. */
function card(text: string, width: number, color = TONES.ink, back = 'rgba(14,22,44,0.86)', size = 0.115): THREE.Mesh {
  const px = 520;
  const letter = size * px;
  const w = Math.round(width * px);
  const probe = document.createElement('canvas').getContext('2d')!;
  probe.font = `700 ${letter}px ${FONT}`;
  // A long word shrinks the letters sooner than it runs off the card.
  const widest = Math.max(...text.split(/\s+/).map((word) => probe.measureText(word).width), 1);
  const fit = letter * Math.min(1, (w - letter * 0.9) / widest);
  probe.font = `700 ${fit}px ${FONT}`;
  const lines = wrap(probe, text, w - letter * 0.9);
  const h = Math.round(lines.length * fit * 1.16 + letter * 0.6);
  const map = canvasTexture(w, h, (g) => {
    g.fillStyle = back;
    g.beginPath();
    g.roundRect(0, 0, w, h, letter * 0.42);
    g.fill();
    g.font = `700 ${fit}px ${FONT}`;
    g.fillStyle = color;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    lines.forEach((line, i) => g.fillText(line, w / 2, h / 2 + (i - (lines.length - 1) / 2) * fit * 1.16));
  });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(width, h / px), new THREE.MeshBasicMaterial({ map, transparent: true, toneMapped: false, depthWrite: false }));
  m.renderOrder = 5;
  m.userData.high = h / px;
  return m;
}

function chart(shot: ReelShot): Prop {
  const root = new THREE.Group();
  const n = 15;
  const high = 1.45;
  const rows = candles(shot.shape, n, seeded(1 + shot.say.length * 17));
  root.add(mesh(box(2.2, 0.07, 0.62), solid('#24365f', 0.3, 0.3), 0, -0.86, 0));
  for (let i = 0; i < 4; i += 1) root.add(mesh(box(2.1, 0.008, 0.008, 0.002), solid('#33487a'), 0, -0.7 + i * 0.45, -0.24));
  const green = solid(TONES.up, 0.3);
  const red = solid(TONES.down, 0.3);
  const bars = rows.map(([open, top, bottom, close], i) => {
    const g = new THREE.Group();
    const y = (v: number) => -0.8 + v * high;
    const middle = (y(open) + y(close)) / 2;
    const paint = close >= open ? green : red;
    g.position.set((i - (n - 1) / 2) * 0.14, middle, 0);
    g.add(mesh(box(0.1, Math.max(Math.abs(close - open) * high, 0.025), 0.16, 0.018), paint));
    g.add(mesh(new THREE.CylinderGeometry(0.009, 0.009, (top - bottom) * high, 8), paint, 0, (y(top) + y(bottom)) / 2 - middle, 0));
    root.add(g);
    return g;
  });
  const note = card('Made-up prices', 0.72, TONES.soft, 'rgba(14,22,44,0.6)', 0.07);
  note.position.set(0.7, -0.98, 0.36);
  // Never hidden by the floor: nobody may take these for real prices.
  (note.material as THREE.MeshBasicMaterial).depthTest = false;
  root.add(note);
  return {
    root,
    move: (t, long) => {
      const pace = Math.min(0.16, (long * 0.6) / n);
      bars.forEach((b, i) => sized(b, pop(t, 0.35 + i * pace, 0.35)));
      root.rotation.y = -0.22 + Math.sin(t * 0.5) * 0.16;
    },
  };
}

function bars(shot: ReelShot): Prop {
  const root = new THREE.Group();
  const names = shot.labels;
  const pitch = 2.1 / names.length;
  root.add(mesh(box(2.2, 0.07, 0.7), solid('#24365f', 0.3, 0.3), 0, -0.8, 0));
  const columns = names.map((name, i) => {
    const tall = (names.length === 2 ? [1.35, 0.55] : [1.35, 0.95, 0.62, 0.38])[i];
    const column = new THREE.Group();
    column.position.set((i - (names.length - 1) / 2) * pitch, -0.76, 0);
    column.add(mesh(box(Math.min(pitch * 0.62, 0.5), tall, 0.42, 0.05), solid(SERIES[i]), 0, tall / 2, 0));
    const tag = card(name, pitch * 0.94, TONES.ink, 'rgba(14,22,44,0.86)', 0.1);
    root.add(column, tag);
    return { column, tag, tall };
  });
  return {
    root,
    move: (t) => {
      columns.forEach(({ column, tag, tall }, i) => {
        const up = pop(t, 0.35 + i * 0.35, 0.7);
        column.scale.set(1, Math.max(up, 0.0001), 1);
        tag.position.set(column.position.x, -0.76 + tall * up + tag.userData.high / 2 + 0.05, 0.24);
        sized(tag, pop(t, 0.7 + i * 0.35, 0.4));
      });
      root.rotation.y = Math.sin(t * 0.6) * 0.1;
    },
  };
}

function coins(shot: ReelShot): Prop {
  const root = new THREE.Group();
  const gold = solid('#f6b73c', 0.24, 0.75);
  const rim = solid('#c98516', 0.3, 0.75);
  const face = new THREE.CylinderGeometry(0.34, 0.34, 0.075, 40);
  const edge = new THREE.TorusGeometry(0.27, 0.014, 8, 36).rotateX(Math.PI / 2);
  const stack = Array.from({ length: 14 }, (_, i) => {
    const coin = new THREE.Group();
    coin.add(mesh(face, gold), mesh(edge, rim, 0, 0.038, 0));
    coin.rotation.y = i * 0.7;
    root.add(coin);
    return coin;
  });
  const names = shot.labels;
  const groups = Math.max(names.length, 3);
  const tags = names.map((name, i) => {
    const tag = card(name, 0.92, TONES.ink, 'rgba(190,50,42,0.92)', 0.1);
    root.add(tag);
    return { tag, y: 0.62 - i * 0.36 };
  });
  return {
    root,
    move: (t, long) => {
      const pace = Math.min(1.1, (long - 1.4) / groups);
      stack.forEach((coin, i) => {
        const land = smooth(t, i * 0.03, 0.32 + i * 0.03);
        const from = stack.length - 1 - i;
        const at = 1 + Math.floor(from / 3) * pace + (from % 3) * 0.1;
        const gone = Math.floor(from / 3) < groups ? clamp((t - at) / 0.75) : 0;
        coin.position.set(mix(-0.5, 0.75, gone), -0.8 + i * 0.082 + (1 - land) * 1.4 + Math.sin(gone * Math.PI) * 0.35 - gone * gone * 0.5, gone * 0.3);
        coin.rotation.z = -gone * 5;
        sized(coin, land * (1 - smooth(gone, 0.6, 1)));
      });
      tags.forEach(({ tag, y }, i) => {
        sized(tag, pop(t, 1 + i * pace, 0.4));
        tag.position.set(0.55, y, 0.3);
      });
    },
  };
}

function pips(n: number): THREE.CanvasTexture {
  const spots: Record<number, number[][]> = {
    1: [[0, 0]], 2: [[-1, -1], [1, 1]], 3: [[-1, -1], [0, 0], [1, 1]],
    4: [[-1, -1], [1, -1], [-1, 1], [1, 1]], 5: [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]],
    6: [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]],
  };
  return canvasTexture(256, 256, (g) => {
    g.fillStyle = '#ffffff';
    g.fillRect(0, 0, 256, 256);
    g.fillStyle = n === 1 ? TONES.down : '#1a2440';
    for (const [x, y] of spots[n]) {
      g.beginPath();
      g.arc(128 + x * 62, 128 + y * 62, n === 1 ? 34 : 24, 0, Math.PI * 2);
      g.fill();
    }
  });
}

function rolling(): Prop {
  const root = new THREE.Group();
  root.add(mesh(new THREE.CylinderGeometry(1.02, 1.08, 0.08, 56), solid('#1f5c46', 0.8), 0, -0.72, 0));
  const faces = [1, 6, 2, 5, 3, 4].map((n) => new THREE.MeshStandardMaterial({ map: pips(n), roughness: 0.25 }));
  const pair = [-0.42, 0.44].map((x, i) => {
    const die = mesh(box(0.56, 0.56, 0.56, 0.09), faces);
    root.add(die);
    return { die, x, i };
  });
  return {
    root,
    move: (t) => {
      pair.forEach(({ die, x, i }) => {
        const every = 3.1;
        const late = Math.max(0, t - i * 0.14);
        const round = Math.floor(late / every);
        const u = clamp((late % every) / 1.5);
        const left = (1 - u) ** 2;
        const hop = Math.abs(Math.cos(u * Math.PI * 2.5)) * left;
        const quarter = Math.PI / 2;
        die.position.set(x, -0.4 + hop * 1.35, i * 0.24);
        die.rotation.set((round * 3 + i) * quarter + left * 13, 0.35 - i * 0.8 + left * 4, (round + i * 2) * quarter + left * 9);
      });
      root.rotation.x = 0.28;
    },
  };
}

function scales(shot: ReelShot): Prop {
  const root = new THREE.Group();
  const metal = solid('#d9b25a', 0.25, 0.8);
  root.add(mesh(new THREE.CylinderGeometry(0.32, 0.38, 0.08, 40), metal, 0, -0.84, 0));
  root.add(mesh(new THREE.CylinderGeometry(0.035, 0.05, 1.5, 20), metal, 0, -0.08, 0));
  root.add(mesh(new THREE.SphereGeometry(0.075, 24, 16), metal, 0, 0.7, 0));
  const beam = mesh(box(1.5, 0.05, 0.06, 0.02), metal, 0, 0.64, 0);
  root.add(beam);
  const pans = [-1, 1].map((s, i) => {
    const pan = new THREE.Group();
    pan.add(mesh(new THREE.CylinderGeometry(0.34, 0.24, 0.07, 40), metal, 0, -0.72, 0));
    for (const x of [-0.28, 0.28]) {
      const line = mesh(new THREE.CylinderGeometry(0.007, 0.007, 0.78, 6), metal, x / 2, -0.35, 0);
      line.rotation.z = Math.atan2(x, 0.72);
      pan.add(line);
    }
    const load = mesh(box(0.3, 0.3, 0.3, 0.05), solid(SERIES[i]), 0, -0.53, 0);
    pan.add(load);
    root.add(pan);
    const tag = card(shot.labels[i], 0.98, TONES.ink, 'rgba(14,22,44,0.86)', 0.095);
    root.add(tag);
    return { pan, load, tag, s, i };
  });
  return {
    root,
    move: (t) => {
      const drop = Math.max(0, t - 0.9);
      const tilt = t < 0.9 ? 0 : 0.17 * (1 - Math.exp(-drop * 1.5) * Math.cos(drop * 4.2));
      beam.rotation.z = tilt;
      pans.forEach(({ pan, load, tag, s, i }) => {
        pan.position.set(s * 0.73 * Math.cos(tilt), 0.64 + s * 0.73 * Math.sin(tilt), 0);
        sized(load, pop(t, i === 0 ? 0.55 : 1.1, 0.4) * (i === 0 ? 1.12 : 0.85));
        tag.position.set(s * 0.55, pan.position.y - 0.9, 0.36);
        sized(tag, pop(t, 0.7 + i * 0.5, 0.4));
      });
    },
  };
}

function board(shot: ReelShot): Prop {
  const root = new THREE.Group();
  root.add(mesh(box(2.16, 1.62, 0.09, 0.07), solid('#8a6238', 0.6), 0, 0, -0.06));
  root.add(mesh(box(2.02, 1.48, 0.06, 0.05), solid('#17294a', 0.85), 0, 0, 0));
  const pitch = 1.36 / shot.labels.length;
  const rows = shot.labels.map((text, i) => {
    const y = 0.68 - pitch * (i + 0.5);
    const line = card(text, 1.5, TONES.ink, 'rgba(0,0,0,0)', 0.125);
    line.position.set(0.2, y, 0.05);
    const tick = new THREE.Group();
    const a = mesh(new THREE.CapsuleGeometry(0.024, 0.09, 6, 12), solid(TONES.up), -0.05, -0.02, 0);
    a.rotation.z = 0.8;
    const b = mesh(new THREE.CapsuleGeometry(0.024, 0.2, 6, 12), solid(TONES.up), 0.045, 0.025, 0);
    b.rotation.z = -0.62;
    tick.add(a, b);
    tick.position.set(-0.78, y, 0.08);
    root.add(line, tick);
    return { line, tick };
  });
  return {
    root,
    move: (t, long) => {
      const pace = Math.min(1.2, (long - 1.2) / rows.length);
      rows.forEach(({ line, tick }, i) => {
        const at = 0.4 + i * pace;
        (line.material as THREE.MeshBasicMaterial).opacity = smooth(t, at, at + 0.35);
        sized(tick, pop(t, at + 0.25, 0.4));
      });
      root.rotation.y = Math.sin(t * 0.55) * 0.12;
    },
  };
}

function calendar(): Prop {
  const root = new THREE.Group();
  root.add(mesh(box(1.42, 1.5, 0.16, 0.06), solid('#2b3f6d', 0.5), 0, -0.03, -0.1));
  root.add(mesh(box(1.42, 0.34, 0.2, 0.06), solid(TONES.down, 0.45), 0, 0.62, -0.06));
  for (const x of [-0.4, 0.4]) root.add(mesh(new THREE.TorusGeometry(0.085, 0.022, 10, 24).rotateY(Math.PI / 2), solid('#dfe6f5', 0.2, 0.8), x, 0.78, -0.02));
  const pages = Array.from({ length: 8 }, (_, i) => {
    const map = canvasTexture(512, 440, (g) => {
      g.fillStyle = '#fbfcff';
      g.fillRect(0, 0, 512, 440);
      g.fillStyle = '#1a2440';
      g.font = `800 270px ${FONT}`;
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText(String(i + 1), 256, 235);
    });
    const hinge = new THREE.Group();
    hinge.position.set(0, 0.45, 0.03 - i * 0.004);
    const sheet = mesh(new THREE.PlaneGeometry(1.3, 1.12), new THREE.MeshStandardMaterial({ map, roughness: 0.9, side: THREE.DoubleSide }), 0, -0.56, 0);
    hinge.add(sheet);
    root.add(hinge);
    return hinge;
  });
  return {
    root,
    move: (t, long) => {
      const pace = Math.max(0.5, (long - 1.2) / 6);
      pages.forEach((page, i) => {
        const turned = i === pages.length - 1 ? 0 : smooth(t, 0.7 + i * pace, 1.15 + i * pace);
        page.rotation.x = -turned * 2.9;
        page.visible = turned < 0.99;
        // A turned page shrinks away before it reaches the title above.
        sized(page, 1 - smooth(turned, 0.3, 0.9));
      });
      root.rotation.y = -0.2 + Math.sin(t * 0.6) * 0.14;
    },
  };
}

function search(): Prop {
  const root = new THREE.Group();
  const roll = seeded(23);
  const sheets = [-0.52, 0.5, 0].map((x, i) => {
    const map = canvasTexture(420, 560, (g) => {
      g.fillStyle = '#fbfcff';
      g.fillRect(0, 0, 420, 560);
      g.fillStyle = '#2b3f6d';
      g.fillRect(40, 44, 230, 26);
      g.fillStyle = '#b8c3dc';
      for (let y = 110; y < 330; y += 34) g.fillRect(40, y, 200 + roll() * 140, 13);
      for (let k = 0; k < 6; k += 1) {
        const h = 30 + roll() * 110;
        g.fillStyle = k % 2 ? TONES.brand : TONES.up;
        g.fillRect(48 + k * 55, 510 - h, 36, h);
      }
    });
    const sheet = mesh(box(0.98, 1.3, 0.02, 0.01), [solid('#fbfcff'), solid('#fbfcff'), solid('#fbfcff'), solid('#fbfcff'), new THREE.MeshStandardMaterial({ map, roughness: 0.9 }), solid('#fbfcff')], x, i === 2 ? -0.02 : 0.04, i * 0.09 - 0.1);
    sheet.rotation.z = [0.14, -0.12, 0.02][i];
    root.add(sheet);
    return sheet;
  });
  const glass = new THREE.Group();
  glass.add(mesh(new THREE.TorusGeometry(0.31, 0.04, 16, 48), solid('#e3e9f6', 0.18, 0.85)));
  const lens = new THREE.Mesh(new THREE.CircleGeometry(0.3, 48), new THREE.MeshStandardMaterial({ color: '#8fc0ff', transparent: true, opacity: 0.32, roughness: 0.05 }));
  glass.add(lens);
  const handle = mesh(new THREE.CapsuleGeometry(0.05, 0.42, 8, 18), solid('#2d1c12', 0.4), 0.42, -0.42, 0);
  handle.rotation.z = Math.PI / 4;
  glass.add(handle);
  root.add(glass);
  return {
    root,
    move: (t) => {
      sheets.forEach((s, i) => sized(s, pop(t, i * 0.14, 0.45)));
      sized(glass, pop(t, 0.55, 0.45));
      glass.position.set(Math.sin(t * 1.05) * 0.5, 0.12 + Math.sin(t * 2.1) * 0.24, 0.42);
      glass.rotation.set(-0.1, Math.sin(t * 1.05) * 0.25, 0);
    },
  };
}

function warning(): Prop {
  const root = new THREE.Group();
  const triangle = (r: number) => {
    const shape = new THREE.Shape();
    const round = 0.17;
    const corners = [0, 1, 2].map((i) => new THREE.Vector2(Math.sin((i * 2 * Math.PI) / 3) * r, Math.cos((i * 2 * Math.PI) / 3) * r));
    corners.forEach((corner, i) => {
      const before = corner.clone().lerp(corners[(i + 2) % 3], round);
      const after = corner.clone().lerp(corners[(i + 1) % 3], round);
      if (i === 0) shape.moveTo(before.x, before.y);
      else shape.lineTo(before.x, before.y);
      shape.quadraticCurveTo(corner.x, corner.y, after.x, after.y);
    });
    shape.closePath();
    return shape;
  };
  const plate = (r: number, d: number, color: string, z: number) =>
    mesh(new THREE.ExtrudeGeometry(triangle(r), { depth: d, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 4, curveSegments: 10 }), solid(color, 0.35), 0, -0.18, z);
  root.add(plate(1.02, 0.16, '#1b2541', -0.12), plate(0.86, 0.1, TONES.gold, 0.02));
  root.add(mesh(new THREE.CapsuleGeometry(0.075, 0.38, 8, 20), solid('#1b2541'), 0, 0.03, 0.2));
  root.add(mesh(new THREE.SphereGeometry(0.09, 24, 16), solid('#1b2541'), 0, -0.4, 0.2));
  return {
    root,
    move: (t) => {
      root.rotation.y = Math.sin(t * 1.1) * 0.32;
      root.rotation.z = Math.sin(t * 16) * 0.07 * Math.exp(-Math.max(0, t - 0.4) * 2.2);
      root.scale.setScalar(0.92 + Math.sin(t * 2.6) * 0.02);
    },
  };
}

function gears(): Prop {
  const root = new THREE.Group();
  const gear = (teeth: number, color: string) => {
    const r = teeth * 0.034;
    const shape = new THREE.Shape();
    for (let i = 0; i < teeth; i += 1) {
      for (const [k, far] of [[0, r - 0.035], [0.24, r - 0.035], [0.34, r + 0.045], [0.66, r + 0.045], [0.76, r - 0.035]]) {
        const a = ((i + k) / teeth) * Math.PI * 2;
        if (i === 0 && k === 0) shape.moveTo(Math.cos(a) * far, Math.sin(a) * far);
        else shape.lineTo(Math.cos(a) * far, Math.sin(a) * far);
      }
    }
    shape.closePath();
    shape.holes.push(new THREE.Path().absarc(0, 0, r * 0.32, 0, Math.PI * 2, true));
    return mesh(new THREE.ExtrudeGeometry(shape, { depth: 0.18, bevelEnabled: true, bevelSize: 0.012, bevelThickness: 0.012, bevelSegments: 2 }), solid(color, 0.3, 0.45));
  };
  const all = [
    { m: gear(18, TONES.brand), n: 18, x: -0.36, y: -0.12, dir: 1, shift: 0 },
    { m: gear(12, TONES.gold), n: 12, x: 0.55, y: 0.33, dir: -1, shift: 0.31 },
    { m: gear(9, TONES.up), n: 9, x: 0.42, y: -0.66, dir: -1, shift: 0.1 },
  ];
  all.forEach(({ m, x, y }) => {
    m.position.set(x, y, 0);
    root.add(m);
  });
  return {
    root,
    move: (t) => {
      all.forEach(({ m, n, dir, shift }, i) => {
        m.rotation.z = shift + (dir * t * 12) / n;
        sized(m, pop(t, i * 0.18, 0.5));
      });
      root.rotation.y = -0.3 + Math.sin(t * 0.5) * 0.12;
    },
  };
}

function crowd(shot: ReelShot, kit: Kit): Prop {
  const root = new THREE.Group();
  root.add(mesh(box(2.25, 0.1, 0.8, 0.05), solid('#24365f', 0.3, 0.3), 0, -0.88, 0));
  const cast = ['Asha', 'Vikram', 'Neel', 'Farah', 'Dev'].map((name, i) => {
    const person = new Actor(name, kit.palette, kit.paint);
    person.root.position.set((i - 2) * 0.43, -0.83, i % 2 ? -0.16 : 0.14);
    person.root.scale.setScalar(0.72);
    person.root.rotation.y = (2 - i) * 0.12;
    root.add(person.root);
    return person;
  });
  const tags = shot.labels.slice(0, 2).map((text, i, some) => {
    const tag = card(text, 0.95, TONES.ink, i ? 'rgba(200,58,50,0.92)' : 'rgba(30,140,72,0.92)', 0.1);
    tag.position.set(some.length === 1 ? 0 : i ? 0.56 : -0.56, 0.66, 0.2);
    root.add(tag);
    return tag;
  });
  return {
    root,
    move: (t) => {
      cast.forEach((person, i) => {
        const turn = Math.floor((t + i * 0.9) / 1.7);
        const into = (t + i * 0.9) % 1.7;
        const pick = (n: number) => (['talk', 'cheer', 'shrug', 'talk', 'think'] as const)[(n * 2 + i) % 5];
        person.act(t, into, pick(turn + 4), pick(turn), Math.max(0, Math.sin(t * 9 + i * 2)) * 0.6);
      });
      tags.forEach((tag, i) => sized(tag, pop(t, 0.5 + i * 0.3, 0.4)));
    },
  };
}

const MAKE: Record<Scene, ((shot: ReelShot, kit: Kit) => Prop) | null> = {
  presenter: null, chart, bars, coins, dice: rolling, scales, board, calendar, search, warning, gears, crowd,
};

export function propFor(shot: ReelShot, kit: Kit): Prop | null {
  return MAKE[shot.scene]?.(shot, kit) ?? null;
}
