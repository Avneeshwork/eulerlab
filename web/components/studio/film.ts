/**
 * The film itself (ADR-255): one picture for any frame number. The preview on the Content
 * screen and the saved video both come from `draw`, so what you approve is what you get.
 * 3D: the host, the objects and the stage. 2D on top: banner, title, captions, closing line.
 */

import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

import { captionAt, captions, chapters, clamp, mix, mouthAt, pop, shotAt, smooth, total } from '@/lib/film';
import type { Caption, Reel } from '@/lib/film';

import { canvasTexture, dice, paints } from '../terminal/office3d/paint';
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
const FOOT = 'Not investment advice. Not registered with SEBI.';

/** The film keeps its own colours, whatever theme the page is in. */
function colours(): Palette {
  const c = (hex: string) => new THREE.Color(hex);
  const blend = (a: THREE.Color, b: THREE.ColorRepresentation, t: number) =>
    a.clone().convertLinearToSRGB().lerp(new THREE.Color(b).convertLinearToSRGB(), t).convertSRGBToLinear();
  return { dark: true, surface: c('#16213d'), brand: c('#3d8bff'), up: c('#30c463'), down: c('#ff5a4f'), caveat: c('#ffb52e'), ink: c('#f4f6fb'), mix: blend };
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
    this.gl = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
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
    this.scene.environmentIntensity = 0.42;
    this.frames = total(reel);

    this.paint = paints(this.palette, true);
    this.shared = new Set(Object.values(this.paint));
    this.stage();
    const roll = dice(97);
    this.specks = Array.from({ length: 46 }, () => [(roll() - 0.5) * this.at.spread, roll() * 5.4 - 0.3, -1.8 - roll() * 3, 0.5 + roll(), roll() * 7]);
    this.dust = new THREE.InstancedMesh(new THREE.BoxGeometry(0.05, 0.17, 0.05), new THREE.MeshStandardMaterial({ roughness: 0.5, transparent: true, opacity: 0.26 }), this.specks.length);
    this.specks.forEach((_, i) => this.dust.setColorAt(i, new THREE.Color(i % 3 ? TONES.up : TONES.down)));
    this.scene.add(this.dust);

    this.host = new Actor('Euler', this.palette, this.paint);
    this.scene.add(this.host.root);
    this.lines = reel.shots.map((shot) => captions(shot.say, this.at.room));
  }

  private stage(): void {
    this.scene.background = canvasTexture(16, 512, (g) => {
      const sky = g.createLinearGradient(0, 0, 0, 512);
      sky.addColorStop(0, '#0b1226');
      sky.addColorStop(0.5, '#1c2f5e');
      sky.addColorStop(0.78, '#152244');
      sky.addColorStop(1, '#0a1022');
      g.fillStyle = sky;
      g.fillRect(0, 0, 16, 512);
    });
    const disc = (r: number, h: number, y: number, color: string, glow = 0) => {
      const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 96), new THREE.MeshStandardMaterial({ color, roughness: 0.42, metalness: 0.25, emissive: color, emissiveIntensity: glow }));
      m.position.set(0, y, 0);
      m.scale.set(this.at.floor, 1, 1);
      m.receiveShadow = true;
      this.scene.add(m);
    };
    disc(1.62, 0.12, -0.06, '#22366a');
    disc(1.69, 0.045, -0.085, TONES.brand, 1.3);
    disc(3.4, 0.05, -0.16, '#101a35');
    const key = new THREE.DirectionalLight('#fff1de', 2.7);
    key.position.set(2.6, 6, 5);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.02;
    key.shadow.radius = 5;
    Object.assign(key.shadow.camera, { left: -3, right: 3, top: 4, bottom: -2, near: 1, far: 16 });
    const rim = new THREE.DirectionalLight('#6fa4ff', 2.6);
    rim.position.set(-3.5, 4, -4);
    const fill = new THREE.HemisphereLight('#bfd2ff', '#26305a', 0.75);
    this.scene.add(key, rim, fill);
  }

  /** Where the camera stands and looks for a shot: close on the host alone, wider with an object. */
  private view(index: number): number[] {
    const [x, ...rest] = this.alone(index) ? this.at.close : this.at.far;
    return [index % 2 ? x : -x, ...rest];
  }

  private alone(index: number): boolean {
    return this.reel.shots[index].scene === 'presenter';
  }

  private object(index: number): Prop | null {
    if (this.prop.index !== index) {
      if (this.prop.made) {
        this.scene.remove(this.prop.made.root);
        this.drop(this.prop.made.root);
      }
      const made = propFor(this.reel.shots[index], { palette: this.palette, paint: this.paint });
      if (made) this.scene.add(made.root);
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
      const show = pop(t, 0, 0.5) * (index === reel.shots.length - 1 ? 1 : 1 - smooth(t, long - 0.18, long));
      prop.root.scale.setScalar(Math.max(show, 0.0001) * own * size);
      prop.root.position.set(px, py + Math.sin(time * 1.3) * 0.02, pz);
    }

    const cut = smooth(t, 0, 0.6);
    const middle = mix(Number(this.alone(Math.max(index - 1, 0))), Number(this.alone(index)), cut);
    this.host.root.position.set(mix(this.at.host[0], 0, middle), 0, mix(this.at.host[1], 0.3, middle));
    this.host.root.rotation.y = mix(0.32, 0, middle);
    this.host.act(time, t, before.gesture, shot.gesture, mouthAt(shot, into, reel.fps, reel.lead));

    const [from, to] = [this.view(Math.max(index - 1, 0)), this.view(index)];
    const [x, y, z, lx, ly, lz] = to.map((v, i) => mix(from[i], v, cut));
    const push = smooth(t, 0, long) * 0.28;
    this.camera.position.set(x + Math.sin(time * 0.33) * 0.16, y, z - push);
    this.camera.lookAt(lx, ly, lz);

    const place = new THREE.Object3D();
    this.specks.forEach(([sx, sy, sz, size, phase], i) => {
      place.position.set(sx, sy + Math.sin(time * 0.5 + phase) * 0.14, sz);
      place.rotation.set(0, time * 0.3 + phase, 0);
      place.scale.setScalar(size);
      place.updateMatrix();
      this.dust.setMatrixAt(i, place.matrix);
    });
    this.dust.instanceMatrix.needsUpdate = true;

    this.gl.render(this.scene, this.camera);
    this.over(frame, index, t, long);
  }

  /** Everything flat, drawn over the 3D picture at the film's full size. */
  private over(frame: number, index: number, t: number, long: number): void {
    const { g, reel } = this;
    const { w: WIDE, h: HIGH, banner, title: place, shade: dim, foot } = this.at;
    const shot = reel.shots[index];
    const scale = this.canvas.width / WIDE;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(this.gl.domElement, 0, 0);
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
    g.fillStyle = 'rgba(255,255,255,0.18)';
    g.fillRect(0, banner, WIDE, 8);
    g.fillStyle = TONES.brand;
    g.fillRect(0, banner, WIDE * ((frame + 1) / this.frames), 8);

    const opens = reel.wide && shot.chapter && shot.chapter !== reel.shots[index - 1]?.chapter;
    // A chapter's first shot carries its name, whatever the shot is called.
    const title = (opens && shot.chapter) || shot.title || (index === 0 ? reel.title : '');
    if (title) {
      const shown = smooth(t, 0.1, 0.45) * (1 - smooth(t, long - 0.15, long));
      g.globalAlpha = shown;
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
      lines.forEach((line, i) => g.fillText(line, WIDE / 2, top + i * size * 1.14 + (1 - shown) * 26));
      g.shadowBlur = 0;
      g.globalAlpha = 1;
    }

    // Captions run with the voice, not with the silence around it.
    const said = clamp((t - reel.lead) / Math.max(long - reel.lead - 0.4, 0.1), 0, 0.9999);
    const now = captionAt(this.lines[index], said);
    if (now) this.caption(now.caption.words, now.word);

    g.font = `500 28px ${FONT}`;
    g.fillStyle = 'rgba(220,228,246,0.82)';
    g.fillText(FOOT, WIDE / 2, foot);
    const part = this.starts.findIndex((c) => c.name === shot.chapter);
    if (part >= 0) {
      g.textAlign = 'left';
      // The disclaimer in the middle must stay readable, so a long name is cut short.
      let name = `${part}  ${shot.chapter}`;
      while (g.measureText(name).width > 540) name = `${name.replace(/…$/, '').slice(0, -1).trimEnd()}…`;
      g.fillText(name, 48, foot);
      g.textAlign = 'center';
    }
  }

  private caption(words: string[], spoken: number): void {
    const { g } = this;
    const [middle, size, room] = this.at.caption;
    g.font = `800 ${size}px ${FONT}`;
    const space = g.measureText(' ').width;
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
        g.strokeText(word, x, y);
        g.fillStyle = i === spoken ? TONES.gold : TONES.ink;
        g.fillText(word, x, y);
        x += w + space;
      }
    });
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
    (this.scene.background as THREE.Texture).dispose();
    this.env.dispose();
    this.gl.dispose();
    this.gl.forceContextLoss();
  }
}
