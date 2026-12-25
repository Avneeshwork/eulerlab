/**
 * Colours, materials and drawn textures of the 3D office (ADR-246). Every colour is
 * mixed from the four in tokens.css and neutrals, so the office follows the theme.
 */

import * as THREE from 'three';

import type { DeskState } from '@/lib/api';

export type Palette = ReturnType<typeof palette>;

/** The page's colours at this moment, read from the element the office sits in. */
export function palette(host: HTMLElement) {
  const css = getComputedStyle(host);
  const token = (name: string) => new THREE.Color(css.getPropertyValue(name).trim() || '#888888');
  const surface = token('--surface-solid');
  const dark = surface.getHSL({ h: 0, s: 0, l: 0 }).l < 0.4;
  // Mixed the way CSS `color-mix(in srgb)` does it, so a tint here matches the same tint on the page.
  const mix = (a: THREE.Color, b: THREE.ColorRepresentation, t: number) =>
    a.clone().convertLinearToSRGB().lerp(new THREE.Color(b).convertLinearToSRGB(), t).convertSRGBToLinear();
  const [brand, up, down, caveat] = ['--brand', '--up', '--down', '--caveat'].map(token);
  return { dark, surface, brand, up, down, caveat, ink: token('--ink'), mix };
}

export function canvasTexture(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext('2d');
  if (g) draw(g);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

/** The same numbers every time, so the floorboards do not change between visits. */
export function dice(seed: number): () => number {
  let n = seed;
  return () => {
    n = (n * 16807) % 2147483647;
    return n / 2147483647;
  };
}

function boards(base: THREE.Color, dark: boolean): THREE.CanvasTexture {
  const texture = canvasTexture(1024, 1024, (g) => {
    const roll = dice(7);
    for (let row = 0; row < 8; row += 1) {
      let x = -roll() * 300;
      while (x < 1024) {
        const w = 260 + roll() * 260;
        g.fillStyle = `#${base.clone().offsetHSL(0, 0, (roll() - 0.5) * (dark ? 0.035 : 0.05)).getHexString()}`;
        g.fillRect(x, row * 128, w, 128);
        g.fillStyle = dark ? 'rgba(0,0,0,0.35)' : 'rgba(70,40,10,0.16)';
        g.fillRect(x, row * 128, 2, 128);
        g.globalAlpha = 0.05;
        for (let k = 0; k < 7; k += 1) g.fillRect(x, row * 128 + roll() * 128, w, 1 + roll() * 2);
        g.globalAlpha = 1;
        x += w;
      }
      g.fillStyle = dark ? 'rgba(0,0,0,0.35)' : 'rgba(70,40,10,0.16)';
      g.fillRect(0, row * 128, 1024, 2);
    }
  });
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

/** The town outside: sky, and buildings whose windows are lit at night. */
function town(p: Palette, night: boolean): THREE.CanvasTexture {
  return canvasTexture(512, 288, (g) => {
    const sky = g.createLinearGradient(0, 0, 0, 288);
    sky.addColorStop(0, `#${p.mix(p.brand, night ? '#0a0e1a' : '#ffffff', night ? 0.95 : 0.45).getHexString()}`);
    sky.addColorStop(1, `#${p.mix(p.brand, night ? '#232a3f' : '#ffffff', night ? 0.93 : 0.88).getHexString()}`);
    g.fillStyle = sky;
    g.fillRect(0, 0, 512, 288);
    const roll = dice(31);
    for (let x = 0; x < 512; ) {
      const w = 34 + roll() * 46;
      const h = 50 + roll() * 130;
      g.fillStyle = `#${p.mix(p.brand, night ? '#0d1220' : '#dbe6f3', night ? 0.97 : 0.82).getHexString()}`;
      g.fillRect(x, 288 - h, w, h);
      for (let wx = x + 6; wx < x + w - 6; wx += 9) {
        for (let wy = 288 - h + 8; wy < 284; wy += 12) {
          if (roll() > (night ? 0.22 : 0.6)) continue;
          g.fillStyle = night ? `#${p.mix(p.caveat, '#ffe9c4', 0.7).getHexString()}` : 'rgba(255,255,255,0.75)';
          g.fillRect(wx, wy, 4, 6);
        }
      }
      x += w + 3;
    }
  });
}

/** What a desk's monitor shows: lines of work while a run is open, otherwise one sign for the state. */
function screen(p: Palette, state: DeskState | 'you'): THREE.CanvasTexture {
  const tone = { working: p.brand, paused: p.caveat, waiting: p.caveat, late: p.caveat, problem: p.down, done: p.up, idle: p.surface, off: p.surface, you: p.brand }[state];
  const texture = canvasTexture(256, 160, (g) => {
    const ink = `#${tone.getHexString()}`;
    g.fillStyle = state === 'working' ? '#0c1526' : '#12151d';
    g.fillRect(0, 0, 256, 160);
    if (state === 'working') {
      const roll = dice(11);
      for (let y = 6; y < 160; y += 14) {
        let x = 12 + Math.floor(roll() * 3) * 14;
        for (let k = 0; k < 1 + roll() * 3; k += 1) {
          const w = 18 + roll() * 60;
          g.fillStyle = roll() > 0.6 ? '#ffffff' : `#${p.mix(tone, '#ffffff', 0.35).getHexString()}`;
          g.fillRect(x, y, w, 6);
          x += w + 8;
        }
      }
      return;
    }
    if (state === 'idle' || state === 'off') return;
    g.strokeStyle = ink;
    g.fillStyle = ink;
    g.lineWidth = 13;
    g.lineCap = 'round';
    g.lineJoin = 'round';
    g.translate(128, 80);
    const line = (...points: number[][]) => {
      g.beginPath();
      points.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
      g.stroke();
    };
    if (state === 'done') line([-30, 2], [-8, 24], [32, -22]);
    if (state === 'problem') [1, -1].forEach((s) => line([-24, -24 * s], [24, 24 * s]));
    if (state === 'paused') [-14, 14].forEach((x) => line([x, -26], [x, 26]));
    if (state === 'waiting') [[[0, -34], [0, 8]], [[0, 33], [0, 33.5]]].forEach((l) => line(...l));
    if (state === 'late') {
      g.beginPath();
      g.arc(0, 0, 38, 0, Math.PI * 2);
      g.stroke();
      line([0, -18], [0, 2], [15, 12]);
    }
    if (state === 'you') [-34, 0, 34].forEach((x, i) => line([x, 28], [x, [4, -14, -30][i]]));
  });
  texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

/** A soft round shadow or pool of light. */
function glow(inner: string): THREE.CanvasTexture {
  return canvasTexture(128, 128, (g) => {
    const round = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    round.addColorStop(0, inner);
    round.addColorStop(1, inner.replace(/[\d.]+\)$/, '0)'));
    g.fillStyle = round;
    g.fillRect(0, 0, 128, 128);
  });
}

export type Paints = ReturnType<typeof paints>;

export function paints(p: Palette, night: boolean) {
  const { mix, dark } = p;
  const solid = (color: THREE.Color, roughness = 0.75, metalness = 0) => new THREE.MeshStandardMaterial({ color, roughness, metalness });
  /** A wall gives back a little light, so its shaded side is not a dead grey. */
  const lifted = (color: THREE.Color) => new THREE.MeshStandardMaterial({ color, roughness: 0.95, emissive: color, emissiveIntensity: 0.24 });
  const neutral = (light: string, night_: string) => new THREE.Color(dark ? night_ : light);
  const rug = (c: THREE.Color, t: number) => solid(mix(c, dark ? '#23252d' : '#f7f5f2', t), 1);
  const wood = mix(p.caveat, dark ? '#6e4a2b' : '#e6c79f', 0.86);
  const floor = boards(mix(p.caveat, dark ? '#3a3230' : '#ead9c3', 0.94), dark);
  floor.repeat.set(3.4, 2.2);
  const lit = (map: THREE.Texture, strength = 1) => new THREE.MeshBasicMaterial({ map, toneMapped: false, color: new THREE.Color(strength, strength, strength) });
  const screens = Object.fromEntries(
    (['working', 'paused', 'waiting', 'problem', 'late', 'done', 'idle', 'off', 'you'] as const).map((s) => [s, lit(screen(p, s))]),
  ) as Record<DeskState | 'you', THREE.MeshBasicMaterial>;
  return {
    floor: new THREE.MeshStandardMaterial({ map: floor, roughness: 0.62 }),
    slab: solid(neutral('#c9c7c4', '#33353f')),
    wall: lifted(neutral('#f3f1ee', '#3a3d49')),
    ceiling: new THREE.MeshBasicMaterial({ color: neutral('#ece9e4', '#2c2f3a') }),
    low: lifted(neutral('#fbfaf8', '#4a4e5c')),
    trim: solid(neutral('#ffffff', '#5a5f6f'), 0.6),
    window: lit(town(p, night), night || !dark ? 1 : 0.7),
    glass: new THREE.MeshStandardMaterial({ color: mix(p.brand, '#ffffff', 0.55), roughness: 0.08, metalness: 0.1, transparent: true, opacity: 0.22, depthWrite: false }),
    wood: solid(wood, 0.5),
    woodDark: solid(mix(p.caveat, dark ? '#3d2a1c' : '#8a5f3c', 0.9), 0.55),
    leg: solid(neutral('#5d626d', '#8b90a0'), 0.4, 0.5),
    metal: solid(new THREE.Color('#2b2e36'), 0.38, 0.4),
    key: solid(neutral('#dfe2e8', '#8a90a0'), 0.6),
    chair: solid(mix(p.brand, dark ? '#4a5060' : '#59606e', 0.88), 0.8),
    paper: solid(new THREE.Color('#ffffff'), 0.9),
    pot: solid(mix(p.down, dark ? '#a08a7c' : '#d9c4b3', 0.78), 0.8),
    soil: solid(new THREE.Color('#3b2c22'), 1),
    leaf: new THREE.MeshStandardMaterial({ color: mix(p.up, '#2d5a38', 0.45), roughness: 0.7, side: THREE.DoubleSide }),
    sofa: solid(mix(p.up, dark ? '#4a5a52' : '#8fa79a', 0.7), 0.95),
    counter: solid(neutral('#f7f4ef', '#8d8a86'), 0.35),
    vault: solid(new THREE.Color('#8e96a5'), 0.32, 0.75),
    vaultDoor: solid(new THREE.Color('#b9c0cc'), 0.25, 0.8),
    lamp: new THREE.MeshBasicMaterial({ color: mix(p.caveat, '#fff3dc', 0.92), toneMapped: false }),
    brand: solid(p.brand, 0.6),
    up: new THREE.MeshBasicMaterial({ color: p.up }),
    books: [mix(p.brand, '#4c5566', 0.55), mix(p.caveat, '#8a7455', 0.55), mix(p.up, '#51655a', 0.6), mix(p.down, '#83605c', 0.65), neutral('#d8d4cc', '#a5a29b')].map((c) => solid(c, 0.85)),
    rugs: { brand: rug(p.brand, 0.8), caveat: rug(p.caveat, 0.84), up: rug(p.up, 0.82), down: rug(p.down, 0.85), none: rug(p.ink, 0.93) },
    pool: new THREE.MeshBasicMaterial({ map: glow('rgba(255,228,180,0.5)'), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: night ? 0.16 : 0.05 }),
    shade: new THREE.MeshBasicMaterial({ map: glow('rgba(10,14,26,0.42)'), transparent: true, depthWrite: false }),
    ring: new THREE.MeshBasicMaterial({ color: p.brand, transparent: true, depthWrite: false, opacity: 0 }),
    people: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.82 }),
    screens,
  };
}
