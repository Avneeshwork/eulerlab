/**
 * The film itself (ADR-257): one picture for any frame number. The preview on the Content
 * screen and the saved video both come from `draw`, so what you approve is what you get.
 * 3D: the host, the objects and the stage. 2D behind: the sky. 2D on top: banner, title, captions.
 */

import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

import { captionAt, captions, chapters, clamp, mix, mouthAt, pop, shotAt, smooth, total } from '@/lib/film';
import type { Caption, Reel, Scene } from '@/lib/film';

import { dice, paints } from '../terminal/office3d/paint';
import type { Paints, Palette } from '../terminal/office3d/paint';
import { Actor } from './actor';
import { FONT, TONES, propFor, wrap } from './props';
import type { Prop } from './props';

/**
 * Where everything goes. A Short stacks title, object, host and caption; a long video puts
 * the host on the left and the object beside them. Flat things in pixels, 3D in metres;
 * a view is where the camera stands, then where it looks.
 */
type Layout = {
  w: number; h: number; banner: number; title: [y: number, size: number, width: number, lines: number];
  shade: number; caption: [y: number, size: number, width: number]; room: number; foot: number;
  host: [x: number, z: number]; prop: [x: number, y: number, z: number, size: number];
  close: number[]; far: number[]; floor: number; spread: number;
};
const SHORT: Layout = {
  w: 1080, h: 1920, banner: 104, title: [218, 82, 940, 3], shade: 1180, caption: [1620, 62, 1000], room: 29, foot: 1862,
  host: [-0.5, 0.5], prop: [0.06, 2.46, -0.35, 0.92],
  close: [0.42, 1.7, 5.3, 0, 1.3, 0], far: [0.5, 2.15, 8.9, 0.02, 1.9, 0], floor: 1, spread: 6.5,
};
const LONG: Layout = {
  w: 1920, h: 1080, banner: 60, title: [142, 66, 1700, 1], shade: 760, caption: [940, 54, 1640], room: 54, foot: 1040,
  host: [-1.35, 0.3], prop: [0.85, 1.02, 0, 1],
  close: [0.35, 1.35, 4.9, 0, 0.98, 0], far: [0.4, 1.45, 6.7, 0, 0.92, 0], floor: 1.75, spread: 12,
};
export const layoutOf = (reel: Reel): Layout => (reel.wide ? LONG : SHORT);
const BANNER = 'ONLY FOR EDUCATIONAL PURPOSE';
/** A shot's colours: the sky from top to bottom, the light behind the object, the floor and its ring. */
type Theme = Record<'top' | 'mid' | 'low' | 'glow' | 'floor' | 'ring', string>;
const VIOLET: Theme = { top: '#24126b', mid: '#6a35e0', low: '#1a0f4d', glow: '#c58bff', floor: '#4a2bb0', ring: '#ffc94d' };
const BLUE: Theme = { top: '#0a2470', mid: '#1f6df2', low: '#0a1c55', glow: '#7fd0ff', floor: '#1d4fc0', ring: '#5ef2c2' };
const TEAL: Theme = { top: '#04364a', mid: '#0c93a0', low: '#052a3a', glow: '#8dffe0', floor: '#0b6f80', ring: '#ffd166' };
const CORAL: Theme = { top: '#4a1050', mid: '#dd3f72', low: '#300a3c', glow: '#ffb27a', floor: '#8f2268', ring: '#ffd23f' };
const THEMES: Record<Scene, Theme> = {
  presenter: VIOLET, chart: BLUE, bars: VIOLET, coins: TEAL, dice: BLUE, scales: CORAL, board: TEAL, calendar: VIOLET, search: BLUE, warning: CORAL, gears: TEAL, crowd: VIOLET,
};
const between = (a: string, b: string, t: number) => new THREE.Color(a).lerp(new THREE.Color(b), t);

/** The film keeps its own colours, whatever theme the page is in. */
function colours(): Palette {
  const c = (hex: string) => new THREE.Color(hex);
  const blend = (a: THREE.Color, b: THREE.ColorRepresentation, t: number) =>
    a.clone().convertLinearToSRGB().lerp(new THREE.Color(b).convertLinearToSRGB(), t).convertSRGBToLinear();
  return { dark: true, surface: c('#16213d'), brand: c('#3d8bff'), up: c('#3dff9a'), down: c('#ff5a4f'), caveat: c('#ffb52e'), ink: c('#f4f6fb'), mix: blend };
}

function free(material: THREE.Material): void {
  (material as THREE.MeshStandardMaterial).map?.dispose();
  material.dispose();
}

export class Film {
  private readonly gl: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera(28, 1, 0.1, 60);
  private readonly host: Actor;
  private readonly paint: Paints;
  private readonly palette = colours();
  private readonly shared: Set<unknown>;
  private readonly at: Layout;
  /** Only the object on screen is held: a long film has a hundred. */
  private prop: { index: number; made: Prop | null } = { index: -1, made: null };
  private readonly starts: { name: string; at: number }[];
  private readonly lines: Caption[][];
  /** Holds the object, so it can fly in and float while it does its own moves. */
  private readonly holder = new THREE.Group();
  private readonly glowing: THREE.MeshStandardMaterial[] = [];
  private readonly rim = new THREE.DirectionalLight('#ffffff', 3.2);
  private readonly dust: THREE.InstancedMesh;
  private readonly specks: number[][];
  private readonly g: CanvasRenderingContext2D;
  private readonly env: THREE.Texture;
  readonly frames: number;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly reel: Reel,
    size = 1,
  ) {
    this.at = layoutOf(reel);
    canvas.width = Math.round(this.at.w * size);
    canvas.height = Math.round(this.at.h * size);
    this.camera.aspect = this.at.w / this.at.h;
    this.camera.updateProjectionMatrix();
    this.starts = reel.wide ? chapters(reel) : [];
    this.g = canvas.getContext('2d', { alpha: false })!;
    this.gl = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.gl.setPixelRatio(1);
    this.gl.setSize(canvas.width, canvas.height, false);
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = THREE.PCFSoftShadowMap;
    this.gl.toneMapping = THREE.NeutralToneMapping;
    this.gl.toneMappingExposure = 1;
    const maker = new THREE.PMREMGenerator(this.gl);
    this.env = maker.fromScene(new RoomEnvironment(), 0.04).texture;
    maker.dispose();
    this.scene.environment = this.env;
    this.scene.environmentIntensity = 0.5;
    this.gl.setClearColor(0x000000, 0);
    this.scene.add(this.holder);
    this.frames = total(reel);

    this.paint = paints(this.palette, true);
    this.shared = new Set(Object.values(this.paint));
    this.stage();
    const roll = dice(97);
    this.specks = Array.from({ length: 46 }, () => [(roll() - 0.5) * this.at.spread, roll() * 5.4 - 0.3, -1.8 - roll() * 3, 0.5 + roll(), roll() * 7]);
    this.dust = new THREE.InstancedMesh(new THREE.BoxGeometry(0.05, 0.17, 0.05), new THREE.MeshStandardMaterial({ roughness: 0.5, transparent: true, opacity: 0.4 }), this.specks.length);
    this.specks.forEach((_, i) => this.dust.setColorAt(i, new THREE.Color(i % 3 ? TONES.up : TONES.down)));
    this.scene.add(this.dust);

    this.host = new Actor('Euler', this.palette, this.paint);
    this.scene.add(this.host.root);
    this.lines = reel.shots.map((shot) => captions(shot.say, this.at.room));
  }

  private stage(): void {
    const disc = (r: number, h: number, y: number, glow = 0) => {
      const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 96), new THREE.MeshStandardMaterial({ roughness: 0.34, metalness: 0.2, emissiveIntensity: glow }));
      m.position.set(0, y, 0);
      m.scale.set(this.at.floor, 1, 1);
      m.receiveShadow = true;
      this.glowing.push(m.material as THREE.MeshStandardMaterial);
      this.scene.add(m);
    };
    disc(1.62, 0.12, -0.06);
    disc(1.69, 0.045, -0.085, 1.1);
    disc(3.4, 0.05, -0.16);
    const key = new THREE.DirectionalLight('#fff1de', 3);
    key.position.set(2.6, 6, 5);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.02;
    key.shadow.radius = 5;
    Object.assign(key.shadow.camera, { left: -3, right: 3, top: 4, bottom: -2, near: 1, far: 16 });
    this.rim.position.set(-3.5, 4, -4);
    const fill = new THREE.HemisphereLight('#bfd2ff', '#4a3a80', 0.9);
    this.scene.add(key, this.rim, fill);
  }

  /** Where the camera stands and looks for a shot: close on the host alone, wider with an object. */
  private view(index: number): number[] {
    const [x, y, z, ...look] = this.alone(index) ? this.at.close : this.at.far;
    // Three places to stand, so no two cuts in a row look alike.
    const [side, up, back] = [[-1.5, 0.12, 0], [1.7, -0.1, 0.15], [-0.4, 0.3, -0.12]][index % 3];
    return [x * side, y + up, z + back, ...look];
  }

  private alone(index: number): boolean {
    return this.reel.shots[index].scene === 'presenter';
  }

  private object(index: number): Prop | null {
    if (this.prop.index !== index) {
      if (this.prop.made) {
        this.holder.remove(this.prop.made.root);
        this.drop(this.prop.made.root);
      }
      const made = propFor(this.reel.shots[index], { palette: this.palette, paint: this.paint });
      if (made) this.holder.add(made.root);
      this.prop = { index, made };
    }
    return this.prop.made;
  }

  draw(frame: number): void {
    const { reel } = this;
    const { index, into } = shotAt(reel, frame);
    const shot = reel.shots[index];
    const before = reel.shots[index - 1] ?? shot;
    const time = frame / reel.fps;
    const t = into / reel.fps;
    const long = shot.frames / reel.fps;

    const prop = this.object(index);
    if (prop) {
      const [px, py, pz, size] = this.at.prop;
      prop.root.scale.setScalar(1);
      prop.move(t, long);
      const own = prop.root.scale.x;
      const leave = index === reel.shots.length - 1 ? 0 : smooth(t, long - 0.25, long);
      const arrive = 1 - smooth(t, 0, 0.75);
      prop.root.scale.setScalar(Math.max(own * size, 0.0001));
      this.holder.scale.setScalar(Math.max(pop(t, 0, 0.6) * (1 - leave), 0.0001));
      this.holder.position.set(px, py + Math.sin(time * 1.5) * 0.035 + arrive * arrive * 0.4 + leave * 0.5, pz);
      this.holder.rotation.set(Math.sin(time * 0.9) * 0.03, -arrive * 2.4 + leave * 1.2, Math.sin(time * 1.1) * 0.02);
    }

    const cut = smooth(t, 0, 0.7);
    const stood = Number(this.alone(Math.max(index - 1, 0)));
    const stands = Number(this.alone(index));
    // The host walks to a new place, so the walk takes longer than the camera's cut.
    const middle = mix(stood, stands, smooth(t, 0, 0.95));
    const walk = stood === stands ? 0 : Math.sin(Math.PI * clamp(t / 0.95));
    this.host.root.position.set(mix(this.at.host[0], 0, middle), 0, mix(this.at.host[1], 0.3, middle));
    this.host.root.rotation.y = mix(0.32, 0, middle) + walk * (stands ? 0.7 : -0.7);
    this.host.act(time, t, before.gesture, shot.gesture, mouthAt(shot, into, reel.fps, reel.lead), { walk, object: !stands });

    const [from, to] = [this.view(Math.max(index - 1, 0)), this.view(index)];
    const [x, y, z, lx, ly, lz] = to.map((v, i) => mix(from[i], v, cut));
    // In on one shot, out on the next, always drifting round a little.
    const along = t / Math.max(long, 1) - 0.5;
    const push = (index % 2 ? -1 : 1) * along * 0.42;
    this.camera.position.set(x + along * (index % 2 ? -0.7 : 0.7) + Math.sin(time * 0.5) * 0.05, y + Math.sin(time * 0.37) * 0.04, z - push);
    this.camera.lookAt(lx, ly, lz);
    this.camera.rotateZ(Math.sin(time * 0.31) * 0.008 + Math.sin(Math.PI * cut) * (index % 2 ? 0.035 : -0.035));

    const [was, is] = [THEMES[before.scene], THEMES[shot.scene]];
    const [floor, ring, low] = (['floor', 'ring', 'low'] as const).map((part) => between(was[part], is[part], cut));
    [floor, ring, low].forEach((color, i) => {
      this.glowing[i].color.copy(color);
      this.glowing[i].emissive.copy(color);
    });
    this.rim.color.copy(between(was.glow, is.glow, cut));

    const place = new THREE.Object3D();
    this.specks.forEach(([sx, sy, sz, size, phase], i) => {
      place.position.set(sx + Math.sin(time * 0.4 + phase) * 0.1, ((sy + 0.3 + time * 0.16 * size) % 5.4) - 0.3, sz);
      place.rotation.set(0, time * 0.6 + phase, Math.sin(time * 0.5 + phase) * 0.2);
      place.scale.setScalar(size);
      place.updateMatrix();
      this.dust.setMatrixAt(i, place.matrix);
    });
    this.dust.instanceMatrix.needsUpdate = true;

    this.gl.render(this.scene, this.camera);
    const { g } = this;
    const scale = this.canvas.width / this.at.w;
    g.setTransform(scale, 0, 0, scale, 0, 0);
    this.sky(was, is, cut, time, !stands);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(this.gl.domElement, 0, 0);
    this.over(frame, index, t, long);
  }

  /** Behind the 3D picture: a sky that takes the shot's colours, turning rays and drifting lights. */
  private sky(was: Theme, is: Theme, cut: number, time: number, object: boolean): void {
    const { g } = this;
    const { w, h, prop } = this.at;
    const color = (part: keyof Theme, alpha = 1) => {
      const [r, green, b] = between(was[part], is[part], cut).convertLinearToSRGB().toArray().map((v) => Math.round(v * 255));
      return `rgba(${r},${green},${b},${alpha})`;
    };
    const sky = g.createLinearGradient(0, 0, 0, h);
    sky.addColorStop(0, color('top'));
    sky.addColorStop(0.5, color('mid'));
    sky.addColorStop(1, color('low'));
    g.fillStyle = sky;
    g.fillRect(0, 0, w, h);
    const x = w / 2 + (object && w > h ? prop[0] * w * 0.2 : 0);
    const y = h * (w > h ? 0.45 : 0.36);
    const far = Math.hypot(w, h);
    for (let i = 0; i < 12; i += 1) {
      const a = (i / 12) * Math.PI * 2 + time * 0.06;
      g.beginPath();
      g.moveTo(x, y);
      g.lineTo(x + Math.cos(a) * far, y + Math.sin(a) * far);
      g.lineTo(x + Math.cos(a + 0.26) * far, y + Math.sin(a + 0.26) * far);
      g.closePath();
      g.fillStyle = color('glow', 0.055);
      g.fill();
    }
    const glow = g.createRadialGradient(x, y, 0, x, y, Math.max(w, h) * 0.42);
    glow.addColorStop(0, color('glow', 0.5));
    glow.addColorStop(0.45, color('glow', 0.16));
    glow.addColorStop(1, color('glow', 0));
    g.fillStyle = glow;
    g.fillRect(0, 0, w, h);
    for (let i = 0; i < 9; i += 1) {
      const r = 26 + ((i * 37) % 70);
      g.beginPath();
      g.arc(((i * 0.618 + 0.1) % 1) * w + Math.sin(time * 0.3 + i) * 40, h - ((((i * 0.37) % 1) * h + time * (14 + i * 3)) % (h + 200)) + 100, r, 0, Math.PI * 2);
      g.fillStyle = color(i % 2 ? 'glow' : 'ring', 0.1);
      g.fill();
    }
  }

  /** Everything flat, drawn over the 3D picture at the film's full size. */
  private over(frame: number, index: number, t: number, long: number): void {
    const { g, reel } = this;
    const { w: WIDE, h: HIGH, banner, title: place, shade: dim, foot } = this.at;
    const shot = reel.shots[index];
    const scale = this.canvas.width / WIDE;
    g.setTransform(scale, 0, 0, scale, 0, 0);
    g.textAlign = 'center';
    g.textBaseline = 'middle';

    const shade = g.createLinearGradient(0, dim, 0, HIGH);
    shade.addColorStop(0, 'rgba(6,10,24,0)');
    shade.addColorStop(0.55, 'rgba(6,10,24,0.42)');
    shade.addColorStop(1, 'rgba(6,10,24,0.78)');
    g.fillStyle = shade;
    g.fillRect(0, dim, WIDE, HIGH - dim);

    g.fillStyle = TONES.gold;
    g.fillRect(0, 0, WIDE, banner);
    g.fillStyle = '#14182a';
    g.font = `800 ${banner * 0.385 + (reel.wide ? 7 : 0)}px ${FONT}`;
    g.fillText(BANNER, WIDE / 2, banner / 2 + 2);
    g.fillStyle = 'rgba(8,6,30,0.45)';
    g.fillRect(0, banner, WIDE, 8);
    g.fillStyle = THEMES[shot.scene].ring;
    g.fillRect(0, banner, WIDE * ((frame + 1) / this.frames), 8);

    const opens = reel.wide && shot.chapter && shot.chapter !== reel.shots[index - 1]?.chapter;
    // A chapter's first shot carries its name, whatever the shot is called.
    const title = (opens && shot.chapter) || shot.title || (index === 0 ? reel.title : '');
    if (title) {
      const gone = 1 - smooth(t, long - 0.2, long);
      const [top, largest, room, most] = place;
      let size = largest;
      let lines: string[] = [];
      for (; size > 36; size -= 6) {
        g.font = `800 ${size}px ${FONT}`;
        lines = wrap(g, title, room);
        if (lines.length <= most && lines.every((line) => g.measureText(line).width <= room)) break;
      }
      g.fillStyle = TONES.ink;
      g.shadowColor = 'rgba(0,0,0,0.55)';
      g.shadowBlur = 22;
      g.textAlign = 'left';
      let nth = 0;
      lines.forEach((line, i) => {
        let x = (WIDE - g.measureText(line).width) / 2;
        for (const word of line.split(' ')) {
          // Each word springs up on its own, one just after the other.
          const wide = g.measureText(word).width;
          const up = pop(t, 0.12 + nth * 0.07, 0.4);
          g.save();
          g.globalAlpha = clamp(up) * gone;
          g.translate(x + wide / 2, top + i * size * 1.14 + (1 - up) * 46);
          g.scale(0.7 + 0.3 * up, 0.7 + 0.3 * up);
          g.fillText(word, -wide / 2, 0);
          g.restore();
          x += g.measureText(`${word} `).width;
          nth += 1;
        }
      });
      g.textAlign = 'center';
      g.shadowBlur = 0;
      g.globalAlpha = 1;
    }

    // Captions run with the voice, not with the silence around it.
    const said = clamp((t - reel.lead) / Math.max(long - reel.lead - 0.4, 0.1), 0, 0.9999);
    const now = captionAt(this.lines[index], said);
    if (now) this.caption(now.caption.words, now.word, (said - now.caption.from) * long);

    g.font = `500 28px ${FONT}`;
    g.fillStyle = 'rgba(220,228,246,0.82)';
    const part = this.starts.findIndex((c) => c.name === shot.chapter);
    if (part >= 0) {
      g.textAlign = 'left';
      g.fillText(`${part}  ${shot.chapter}`, 48, foot);
      g.textAlign = 'center';
    }
  }

  private caption(words: string[], spoken: number, age: number): void {
    const { g } = this;
    const [middle, size, room] = this.at.caption;
    g.font = `800 ${size}px ${FONT}`;
    const space = g.measureText(' ').width;
    // A new caption springs up; the word being said sits on a gold tile.
    const spring = 0.86 + 0.14 * pop(age, 0, 0.28);
    g.save();
    g.translate(this.at.w / 2, middle);
    g.scale(spring, spring);
    g.translate(-this.at.w / 2, -middle);
    const rows: { word: string; i: number; w: number }[][] = [[]];
    let wide = 0;
    words.forEach((word, i) => {
      const w = g.measureText(word).width;
      if (wide && wide + space + w > room) {
        rows.push([]);
        wide = 0;
      }
      rows[rows.length - 1].push({ word, i, w });
      wide += (wide ? space : 0) + w;
    });
    g.textAlign = 'left';
    g.lineJoin = 'round';
    g.lineWidth = 14;
    g.strokeStyle = 'rgba(5,9,22,0.92)';
    rows.forEach((row, r) => {
      const width = row.reduce((n, { w }) => n + w, 0) + space * (row.length - 1);
      let x = (this.at.w - width) / 2;
      const y = middle + (r - (rows.length - 1) / 2) * size * 1.3;
      for (const { word, i, w } of row) {
        if (i === spoken) {
          g.fillStyle = TONES.gold;
          g.beginPath();
          g.roundRect(x - size * 0.16, y - size * 0.62, w + size * 0.32, size * 1.2, size * 0.24);
          g.fill();
        } else g.strokeText(word, x, y);
        g.fillStyle = i === spoken ? '#1a1240' : TONES.ink;
        g.fillText(word, x, y);
        x += w + space;
      }
    });
    g.restore();
    g.textAlign = 'center';
  }

  /** Give back what an object holds on the graphics chip, but not what the people share. */
  private drop(root: THREE.Object3D): void {
    root.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      m.geometry.dispose();
      (Array.isArray(m.material) ? m.material : [m.material]).forEach((x) => !this.shared.has(x) && free(x));
    });
  }

  dispose(): void {
    this.drop(this.scene);
    Object.values(this.paint).forEach((p) => p instanceof THREE.Material && free(p));
    Object.values(this.paint.screens).forEach(free);
    this.env.dispose();
    this.gl.dispose();
    this.gl.forceContextLoss();
  }
}
