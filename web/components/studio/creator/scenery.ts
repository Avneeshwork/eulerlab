/** Places outside the studio (ADR-257): a campus at sunset, an office at night, a farm in the morning, a hall. */

import * as THREE from 'three';

import { dice } from '@/lib/dice';
import { mix } from '@/lib/film';

import { box as brick, mesh, solid } from '../props';
import { picture, put, timber } from './den';
import { rods } from './sculpt';
import type { Vec } from './sculpt';

const box = (w: number, h: number, d: number) => new THREE.BoxGeometry(w, h, d);
const shine = (color: string, strength = 1) => new THREE.MeshStandardMaterial({ color: '#000000', emissive: color, emissiveIntensity: strength });
/** Colour that no lamp changes: skies and far windows. */
const plain = (map: THREE.Texture) => new THREE.MeshBasicMaterial({ map, toneMapped: false, fog: false });

type Stop = [at: number, color: string];
/** The sky far behind everything; `sun` is where it stands on it, from 0 to 1. */
function sky(to: THREE.Object3D, stops: Stop[], sun?: { x: number; y: number; color: string; size: number }, clouds = 0): void {
  const map = picture(1024, 1024, (g) => {
    const fade = g.createLinearGradient(0, 0, 0, 1024);
    stops.forEach(([at, color]) => fade.addColorStop(at, color));
    g.fillStyle = fade;
    g.fillRect(0, 0, 1024, 1024);
    if (sun) {
      const [x, y] = [sun.x * 1024, sun.y * 1024];
      const halo = g.createRadialGradient(x, y, 0, x, y, sun.size * 7);
      halo.addColorStop(0, `${sun.color}ff`);
      halo.addColorStop(0.13, `${sun.color}f0`);
      halo.addColorStop(0.16, `${sun.color}88`);
      halo.addColorStop(1, `${sun.color}00`);
      g.fillStyle = halo;
      g.fillRect(0, 0, 1024, 1024);
    }
    const roll = dice(41);
    for (let i = 0; i < clouds; i += 1) {
      const [x, y, w] = [roll() * 1024, 330 + roll() * 260, 40 + roll() * 90];
      for (let k = 0; k < 14; k += 1) {
        const [cx, cy, r] = [x + (roll() - 0.5) * w * 1.7, y + (roll() - 0.5) * w * 0.22, w * (0.12 + roll() * 0.2)];
        const puff = g.createRadialGradient(cx, cy, 0, cx, cy, r);
        puff.addColorStop(0, 'rgba(255,244,232,0.34)');
        puff.addColorStop(1, 'rgba(255,244,232,0)');
        g.fillStyle = puff;
        g.fillRect(cx - r, cy - r, r * 2, r * 2);
      }
    }
  });
  const m = put(to, new THREE.PlaneGeometry(34, 34), plain(map), [0, 1.5, -26]);
  m.castShadow = false;
  m.receiveShadow = false;
}

/** Ground with a grain in it, from behind the camera to the far edge. */
function ground(to: THREE.Object3D, base: string, specks: string[], repeat: number): void {
  const map = picture(512, 512, (g) => {
    const roll = dice(77);
    g.fillStyle = base;
    g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 9000; i += 1) {
      g.fillStyle = specks[Math.floor(roll() * specks.length)];
      g.fillRect(roll() * 512, roll() * 512, 1 + roll() * 3, 2 + roll() * 5);
    }
  });
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(repeat, repeat);
  put(to, new THREE.PlaneGeometry(40, 40), new THREE.MeshStandardMaterial({ map, roughness: 1 }), [0, 0, -8], [-Math.PI / 2, 0, 0]);
}

/** Many of one shape in a few draws; `each` places one and gives its colour. */
function many(to: THREE.Object3D, geometry: THREE.BufferGeometry, count: number, each: (o: THREE.Object3D, i: number) => string, roughness = 0.85): THREE.InstancedMesh {
  const m = new THREE.InstancedMesh(geometry, new THREE.MeshStandardMaterial({ roughness }), count);
  const o = new THREE.Object3D();
  const color = new THREE.Color();
  for (let i = 0; i < count; i += 1) {
    o.position.set(0, 0, 0);
    o.rotation.set(0, 0, 0);
    o.scale.set(1, 1, 1);
    color.set(each(o, i));
    o.updateMatrix();
    m.setMatrixAt(i, o.matrix);
    m.setColorAt(i, color);
  }
  m.castShadow = true;
  m.receiveShadow = true;
  m.frustumCulled = false;
  to.add(m);
  return m;
}

/** The time of the picture, for everything the wind moves. */
export const WIND = { value: 0 };

/** Floating motes of light that drift through a scene, catching the sun. */
export function motes(to: THREE.Object3D, count: number, spread: [x: number, y: number, z: number], color = '#fff8e0', size = 0.025): void {
  const roll = dice(44);
  const geometry = new THREE.SphereGeometry(1, 6, 4);
  const material = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.2, transparent: true, opacity: 0.5 });
  const dots = new THREE.InstancedMesh(geometry, material, count);
  const place = new THREE.Object3D();
  for (let i = 0; i < count; i += 1) {
    place.position.set((roll() - 0.5) * spread[0], roll() * spread[1], (roll() - 0.5) * spread[2]);
    place.scale.setScalar(size * (0.4 + roll() * 0.6));
    place.updateMatrix();
    dots.setMatrixAt(i, place.matrix);
  }
  dots.castShadow = false;
  dots.receiveShadow = false;
  dots.onBeforeRender = () => {
    const t = WIND.value;
    for (let i = 0; i < count; i += 1) {
      dots.getMatrixAt(i, place.matrix);
      place.matrix.decompose(place.position, place.quaternion, place.scale);
      place.position.y = ((place.position.y + t * 0.08 * (0.5 + (i % 5) * 0.1)) % spread[1]);
      place.position.x += Math.sin(t * 0.4 + i * 1.7) * 0.001;
      place.updateMatrix();
      dots.setMatrixAt(i, place.matrix);
    }
    dots.instanceMatrix.needsUpdate = true;
  };
  to.add(dots);
}
/** Leaves and grass that both sides show, that light shines through a little, and that the wind bends by up to `far` metres. */
function living(m: THREE.InstancedMesh, far: number): THREE.InstancedMesh {
  const paint = m.material as THREE.MeshStandardMaterial;
  paint.side = THREE.DoubleSide;
  paint.onBeforeCompile = (shader) => {
    shader.uniforms.wind = WIND;
    shader.vertexShader = `uniform float wind;\n${shader.vertexShader}`.replace(
      '#include <project_vertex>',
      `#ifdef USE_INSTANCING
      vec3 stands = instanceMatrix[3].xyz;
      float gust = sin(wind * 1.6 + stands.x * 1.3 + stands.z * 0.8) * 0.6 + sin(wind * 3.7 + stands.x * 9.0 + stands.y * 7.0) * 0.4;
      transformed.x += gust * ${far.toFixed(4)} * clamp(length(position) * 40.0, 0.0, 1.0);
      #endif
      #include <project_vertex>`,
    );
  };
  return m;
}
/** One leaf, folded along its middle and bent at the tip, lying along z from its stalk. */
function leaf(wide: number, long: number, bend: number): THREE.BufferGeometry {
  const [n, at, faces] = [5, [] as number[], [] as number[]];
  for (let i = 0; i <= n; i += 1) {
    const u = i / n;
    const w = wide * Math.sin(Math.PI * Math.min(1, u * 0.93 + 0.07)) ** 0.8;
    const y = -bend * u * u * long;
    at.push(-w, y + w * 0.35, u * long, 0, y, u * long, w, y + w * 0.35, u * long);
    if (i < n) for (const k of [0, 1]) faces.push(i * 3 + k, i * 3 + k + 3, i * 3 + k + 1, i * 3 + k + 1, i * 3 + k + 3, i * 3 + k + 4);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(at, 3));
  g.setIndex(faces);
  g.computeVertexNormals();
  return g;
}
/** Grass on both sides of a path. */
function lawn(to: THREE.Object3D, path: number, greens: string[]): void {
  const roll = dice(303);
  living(many(to, leaf(0.006, 0.1, 0.35), 16000, (o) => {
    const z = 1.6 - roll() ** 1.4 * 9;
    const x = (roll() < 0.5 ? -1 : 1) * (path + roll() * (1.4 + (1.6 - z) * 0.18));
    o.position.set(x, 0, z);
    o.rotation.set(-1.25 + (roll() - 0.5) * 0.8, roll() * 6.3, 0, 'YXZ');
    o.scale.setScalar(0.5 + roll() * 0.65);
    return greens[Math.floor(roll() * greens.length)];
  }), 0.006).castShadow = false;
}
/** Stone, plaster or paint that weather has been at, so no wall is one flat colour. */
function worn(color: string, roughness = 0.88): THREE.MeshStandardMaterial {
  const map = picture(512, 512, (g) => {
    const roll = dice(color.length * 31 + 5);
    g.fillStyle = color;
    g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 90; i += 1) {
      const [x, y, r] = [roll() * 512, roll() * 512, 30 + roll() * 90];
      const blot = g.createRadialGradient(x, y, 0, x, y, r);
      const tone = roll() > 0.5 ? '255,246,226' : '60,40,30';
      blot.addColorStop(0, `rgba(${tone},0.07)`);
      blot.addColorStop(1, `rgba(${tone},0)`);
      g.fillStyle = blot;
      g.fillRect(x - r, y - r, r * 2, r * 2);
    }
    for (let i = 0; i < 6000; i += 1) {
      g.fillStyle = roll() > 0.5 ? 'rgba(255,250,235,0.08)' : 'rgba(50,34,24,0.09)';
      g.fillRect(roll() * 512, roll() * 512, 1 + roll() * 2, 1 + roll() * 2);
    }
  });
  return new THREE.MeshStandardMaterial({ map, roughness });
}

/** A tree: a forked trunk and a crown of small leaves, light on top and dark below. */
function tree(to: THREE.Object3D, [x, y, z]: Vec, high: number, seed: number, greens: string[]): void {
  const roll = dice(seed);
  const crown: Vec[] = Array.from({ length: 6 }, (_, i) => [x + (roll() - 0.5) * high * 0.42, y + high * (0.6 + i * 0.065), z + (roll() - 0.5) * high * 0.3]);
  const bark = new THREE.Color('#ffffff');
  put(to, rods(crown.map((c) => ({ path: [[x, y, z], [x + (c[0] - x) * 0.12, y + high * 0.34, z], c] as Vec[], r: (u: number) => high * mix(0.028, 0.006, u), color: bark })), 7), new THREE.MeshStandardMaterial({ color: '#5b4030', roughness: 0.95 }), [0, 0, 0]);
  living(many(to, leaf(high * 0.0125, high * 0.052, 0.5), 3600, (o, i) => {
    const c = crown[i % crown.length];
    const [a, b, r] = [roll() * Math.PI * 2, Math.acos(roll() * 2 - 1), high * 0.225 * Math.cbrt(0.25 + roll() * 0.75)];
    o.position.set(c[0] + Math.cos(a) * Math.sin(b) * r, c[1] + Math.cos(b) * r * 0.78, c[2] + Math.sin(a) * Math.sin(b) * r);
    // They point out from the middle and hang a little.
    o.rotation.set(0.5 + (roll() - 0.5) * 1.3, Math.PI / 2 - a + (roll() - 0.5) * 1.6, (roll() - 0.5) * 1.4, 'YXZ');
    o.scale.setScalar(0.75 + roll() * 0.55);
    return greens[Math.min(greens.length - 1, Math.floor((0.5 + Math.cos(b) * 0.35 + (roll() - 0.5) * 0.5) * greens.length))] ?? greens[0];
  }, 0.62), high * 0.006);
}

function hills(to: THREE.Object3D, rows: [z: number, high: number, color: string][]): void {
  rows.forEach(([z, high, color], k) => {
    const line = new THREE.Shape();
    line.moveTo(-14, -1);
    for (let i = 0; i <= 60; i += 1) {
      const x = -14 + (i / 60) * 28;
      line.lineTo(x, high * (0.62 + 0.24 * Math.sin(x * 0.42 + k * 2.1) + 0.14 * Math.sin(x * 1.05 + k)));
    }
    line.lineTo(14, -1);
    const m = put(to, new THREE.ShapeGeometry(line), new THREE.MeshBasicMaterial({ color, toneMapped: false }), [0, 0, z]);
    m.castShadow = false;
    m.receiveShadow = false;
  });
}

/** A college at sunset. No crest and no name: it is any campus. */
export function campus(): THREE.Group {
  const g = new THREE.Group();
  sky(g, [[0, '#2c3f86'], [0.3, '#7c62a8'], [0.45, '#ee8d72'], [0.53, '#ffc98a'], [1, '#ffd9a4']], { x: 0.55, y: 0.485, color: '#fff2c8', size: 20 }, 12);
  hills(g, [[-22, 2.6, '#c9786f'], [-20, 2.1, '#9a5f6d']]);
  ground(g, '#5c7a3a', ['#6b8c44', '#4e6b31', '#7d9a50', '#55733a'], 14);
  const stone = worn('#e2c8a4');
  const trim = worn('#b98f66');
  const lit = shine('#ffc978', 1.5);
  const dark = solid('#4a4652', 0.35, 0.2);
  const hall = new THREE.Group();
  hall.position.set(0, -0.55, -12.5);
  g.add(hall);
  put(hall, box(7.6, 2.5, 1.6), stone, [0, 1.25, 0]);
  put(hall, box(7.9, 0.14, 1.9), trim, [0, 2.55, 0]);
  put(hall, box(2.3, 3.1, 2), stone, [0, 1.55, 0.15]);
  put(hall, box(2.6, 0.16, 2.3), trim, [0, 3.15, 0.15]);
  put(hall, box(0.9, 0.95, 0.9), stone, [0, 3.7, 0.15]);
  put(hall, new THREE.CylinderGeometry(0.33, 0.33, 0.04, 40), solid('#fbf6ea', 0.5), [0, 3.75, 0.61], [Math.PI / 2, 0, 0]);
  put(hall, box(0.025, 0.24, 0.02), dark, [0, 3.85, 0.64]);
  put(hall, box(0.17, 0.025, 0.02), dark, [0.08, 3.75, 0.64]);
  put(hall, new THREE.ConeGeometry(0.75, 0.5, 4), trim, [0, 4.42, 0.15], [0, Math.PI / 4, 0]);
  for (let i = 0; i < 6; i += 1) put(hall, new THREE.CylinderGeometry(0.075, 0.085, 2.6, 20), solid('#f0dcbc', 0.75), [-0.95 + i * 0.38, 1.4, 1.32]);
  for (const s of [-1, 1]) for (let i = 0; i < 6; i += 1) for (const y of [0.75, 1.75]) {
    const x = s * (1.45 + i * 0.4);
    put(hall, box(0.24, 0.52, 0.04), (i + y * 4) % 3 < 2 ? lit : dark, [x, y, 0.81]).castShadow = false;
    put(hall, box(0.32, 0.05, 0.1), trim, [x, y - 0.3, 0.83]);
  }
  put(g, box(1.3, 0.02, 10), worn('#b99f80', 0.95), [0, 0.012, -3.6]);
  lawn(g, 0.66, ['#4f7434', '#64893f', '#7c9c4b', '#8f9f4c']);
  const greens = ['#3b5a2a', '#4f7434', '#6d8f3f', '#a59a45'];
  ([[-1.65, -4.4, 2.5], [1.75, -4.2, 2.7], [-1.35, -6.4, 2.6], [1.5, -6.6, 2.4], [-1.45, -2.2, 1.9], [1.62, -2.1, 1.8]] as const).forEach(([x, z, high], i) => tree(g, [x, 0, z], high, 20 + i, greens));
  for (const [x, z] of [[-0.85, -3.1], [0.9, -3.3]]) {
    put(g, new THREE.CylinderGeometry(0.018, 0.026, 1.7, 12), dark, [x, 0.85, z]);
    put(g, new THREE.SphereGeometry(0.075, 20, 14), shine('#ffd99a', 3), [x, 1.74, z]).castShadow = false;
  }
  motes(g, 24, [6, 4, 8], '#ffe8b0', 0.018);
  return g;
}

/** A high floor at night: tall windows with a lit city outside. */
export function office(): THREE.Group {
  const g = new THREE.Group();
  const city = picture(1400, 1400, (c) => {
    const roll = dice(63);
    const fade = c.createLinearGradient(0, 0, 0, 1400);
    fade.addColorStop(0, '#0a1230');
    fade.addColorStop(0.55, '#27336b');
    fade.addColorStop(0.72, '#7a4f86');
    fade.addColorStop(1, '#2a2350');
    c.fillStyle = fade;
    c.fillRect(0, 0, 1400, 1400);
    for (let row = 0; row < 3; row += 1) {
      let x = -30;
      while (x < 1400) {
        const w = 60 + roll() * 95;
        const h = (300 + roll() * 480) * (1.15 - row * 0.24);
        c.fillStyle = ['#2b2f63', '#1d2150', '#11143a'][row];
        c.fillRect(x, 1400 - h, w, h);
        for (let wy = 1400 - h + 16; wy < 1390; wy += 19) {
          for (let wx = x + 9; wx < x + w - 12; wx += 16) {
            if (roll() > 0.46) continue;
            c.fillStyle = roll() > 0.25 ? `rgba(255,${200 + roll() * 40},130,${0.35 + row * 0.24})` : 'rgba(150,200,255,0.6)';
            c.fillRect(wx, wy, 8, 10);
          }
        }
        x += w + roll() * 22;
      }
    }
  });
  put(g, new THREE.PlaneGeometry(9, 9), plain(city), [0, 2.9, -6]).castShadow = false;
  const frame = solid('#1b1e2a', 0.4, 0.5);
  for (const x of [-2.1, -1.05, 0, 1.05, 2.1]) put(g, box(0.06, 4.2, 0.1), frame, [x, 2.1, -2.4]);
  put(g, box(6, 0.09, 0.14), frame, [0, 0.42, -2.4]);
  put(g, box(6, 0.42, 0.1), solid('#262a38', 0.6), [0, 0.2, -2.42]);
  put(g, box(6, 0.12, 0.2), frame, [0, 3.7, -2.4]);
  put(g, new THREE.PlaneGeometry(8, 8), new THREE.MeshPhysicalMaterial({ color: '#2b2f40', roughness: 0.22, metalness: 0.25, clearcoat: 0.6 }), [0, 0, 0.6], [-Math.PI / 2, 0, 0]);
  const wood = timber('#7b5135', false, 0.42);
  put(g, brick(2.3, 0.05, 0.72, 0.02), wood, [0.15, 0.78, -1.05]);
  for (const x of [-0.9, 1.2]) put(g, box(0.05, 0.76, 0.6), frame, [x, 0.38, -1.05]);
  put(g, brick(0.46, 0.3, 0.018, 0.01), solid('#6d7486', 0.35, 0.6), [0.72, 0.97, -1.0], [-0.25, -0.2, 0]);
  put(g, new THREE.CylinderGeometry(0.035, 0.03, 0.09, 24), solid('#f1efe9', 0.4), [0.36, 0.85, -0.88]);
  put(g, new THREE.CylinderGeometry(0.07, 0.075, 0.016, 28), frame, [-0.72, 0.812, -1.1]);
  put(g, new THREE.CylinderGeometry(0.009, 0.009, 0.42, 10), frame, [-0.72, 1.02, -1.1]);
  put(g, new THREE.SphereGeometry(0.1, 28, 14, 0, Math.PI * 2, 0, Math.PI / 2), shine('#ffcf8f', 1.7), [-0.72, 1.18, -1.1]).castShadow = false;
  const lamp = new THREE.PointLight('#ffbe7a', 1.6, 2.6, 1.6);
  lamp.position.set(-0.7, 1.12, -0.9);
  const blue = new THREE.PointLight('#6f8dff', 5, 6, 1.6);
  blue.position.set(1.2, 2.6, -1.7);
  g.add(lamp, blue);
  return g;
}

/** Rows of a crop that come up one after the other, from the back to the front. */
export function field(): { root: THREE.Group; grow: (u: number) => void } {
  const root = new THREE.Group();
  const blade = leaf(0.026, 0.19, 0.55);
  const greens = ['#4c9a34', '#62b23f', '#7cc552', '#3f8a30'];
  const rows = Array.from({ length: 11 }, (_, k) => {
    const row = new THREE.Group();
    const z = -6.6 + k * 0.62;
    row.position.z = z;
    put(row, new THREE.CapsuleGeometry(0.13, 5.4, 4, 14), solid('#6a4426', 1), [0, -0.05, 0], [0, 0, Math.PI / 2]);
    const roll = dice(100 + k);
    const plants = living(many(new THREE.Group(), blade, 24 * 11, (o, i) => {
      const n = Math.floor(i / 11);
      const a = i * 2.4;
      const u = (i % 11) / 11;
      o.position.set((n - 11.5) * 0.23 + (Math.floor(n * 7.3) % 3) * 0.012, 0.09 + u * 0.13, 0);
      o.rotation.set(-0.25 - u * 0.85, a, 0, 'YXZ');
      o.scale.setScalar(1.15 - u * 0.45 + roll() * 0.2);
      return greens[Math.floor(roll() * 4)];
    }, 0.55), 0.007);
    row.add(plants);
    root.add(row);
    return plants;
  });
  return {
    root,
    grow: (u) => rows.forEach((row, k) => {
      const up = Math.min(1, Math.max(0, u * (rows.length + 3) - k) / 3);
      const v = Math.max(0.0001, 1 - (1 - up) ** 3);
      row.scale.set(1, v, Math.max(0.12, v));
    }),
  };
}

/** A farm on a clear morning: hills, a shed, a water tank and trees at the edge of the field. */
export function farm(): THREE.Group {
  const g = new THREE.Group();
  sky(g, [[0, '#3f94e0'], [0.36, '#8fcdf6'], [0.5, '#e6f5fb'], [1, '#f4f8e6']], { x: 0.36, y: 0.4, color: '#fff7d2', size: 22 }, 16);
  hills(g, [[-23, 3.4, '#a7cdb0'], [-21, 2.7, '#7fb37c'], [-19, 2.1, '#5c9a55']]);
  ground(g, '#7b5230', ['#8a5f3a', '#6b4628', '#94683f', '#5f3d22'], 16);
  const shed = new THREE.Group();
  shed.position.set(1.75, 0, -8.6);
  g.add(shed);
  put(shed, box(1.7, 1.25, 1.4), worn('#b04a38'), [0, 0.62, 0]);
  for (let i = 0; i < 8; i += 1) put(shed, box(0.02, 1.25, 0.02), solid('#a33523', 0.8), [-0.8 + i * 0.23, 0.62, 0.71]);
  for (const s of [-1, 1]) put(shed, box(1.12, 0.06, 1.7), solid('#8d9299', 0.5, 0.4), [s * 0.46, 1.5, 0], [0, 0, -s * 0.52]);
  put(shed, box(0.6, 0.85, 0.05), worn('#efe5d2'), [0, 0.43, 0.71]);
  put(g, new THREE.CylinderGeometry(0.34, 0.34, 0.75, 32), solid('#5d87ad', 0.4, 0.4), [-2.0, 1.7, -9]);
  put(g, new THREE.ConeGeometry(0.38, 0.22, 32), solid('#486f92', 0.4, 0.4), [-2.0, 2.18, -9]);
  for (const [x, z] of [[-0.24, 0.2], [0.24, 0.2], [-0.24, -0.2], [0.24, -0.2]]) put(g, box(0.05, 1.35, 0.05), solid('#6c737c', 0.5, 0.5), [-2.0 + x, 0.67, -9 + z]);
  const greens = ['#3b7a2c', '#4e9636', '#69b044', '#86c457'];
  ([[-1.1, -9.8, 2.2], [0.5, -10.4, 2.0], [2.95, -9.4, 2.6], [-2.9, -8.8, 2.6]] as const).forEach(([x, z, high], i) => tree(g, [x, 0, z], high, 50 + i, greens));
  motes(g, 20, [5, 3, 6], '#fffde0', 0.015);
  return g;
}

/** A warm hall with a low stage, wood behind and strings of lamps above. */
export function hall(): THREE.Group {
  const g = new THREE.Group();
  const wall = picture(1024, 1024, (c) => {
    const roll = dice(29);
    for (let i = 0; i < 26; i += 1) {
      const v = roll();
      c.fillStyle = `rgb(${Math.round(98 + v * 34)},${Math.round(62 + v * 22)},${Math.round(42 + v * 14)})`;
      c.fillRect((i / 26) * 1024, 0, 1024 / 26 + 1, 1024);
      c.fillStyle = 'rgba(20,8,4,0.5)';
      c.fillRect((i / 26) * 1024, 0, 3, 1024);
    }
  });
  put(g, new THREE.PlaneGeometry(10, 6), new THREE.MeshStandardMaterial({ map: wall, roughness: 0.7 }), [0, 3, -4.2]);
  put(g, new THREE.PlaneGeometry(12, 11), new THREE.MeshPhysicalMaterial({ color: '#59402f', roughness: 0.35, clearcoat: 0.4 }), [0, 0, 0], [-Math.PI / 2, 0, 0]);
  const bulb = shine('#ffce85', 4);
  const wire = solid('#1c1512', 0.8);
  for (let k = 0; k < 4; k += 1) {
    const z = -3.6 + k * 0.95;
    const path: Vec[] = Array.from({ length: 25 }, (_, i) => [-3 + i * 0.25, 3.05 - 0.34 * Math.sin(((i % 12.5) / 12.5) * Math.PI) - k * 0.03, z]);
    put(g, rods([{ path, r: () => 0.006, color: new THREE.Color('#ffffff') }], 4), wire, [0, 0, 0]);
    path.filter((_, i) => i % 2).forEach((p) => (put(g, new THREE.SphereGeometry(0.034, 14, 10), bulb, [p[0], p[1] - 0.045, p[2]]).castShadow = false));
  }
  for (const [x, z] of [[-1.3, -2.6], [1.3, -2.6], [0, -1]]) {
    const warm = new THREE.PointLight('#ffb166', 5, 6, 1.5);
    warm.position.set(x, 2.7, z);
    g.add(warm);
  }
  // Steps that lift the back rows, so every face is seen.
  [0.12, 0.4, 0.72].forEach((y, i) => g.add(mesh(brick(6, y, 0.8, 0.01), solid(['#6b4a35', '#614230', '#573a2a'][i], 0.6), 0, y / 2, -0.75 - i * 0.8)));
  return g;
}
