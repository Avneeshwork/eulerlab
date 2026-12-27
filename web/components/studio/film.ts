/**
 * The 3D film (ADR-257): one picture for any frame number. The preview on the Content
 * screen and the saved video both come from `draw`, so what you approve is what you get.
 * 3D: the host, the objects and the stage. 2D behind: the sky. 2D on top: banner, title, captions.
 * In the `creator` style the host is the creator and the stage is his studio.
 */

import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

import { dice } from '@/lib/dice';
import { clamp, mix, plainReel, plainScene, pop, shotAt, smooth, total } from '@/lib/film';
import type { PlainScene, Reel } from '@/lib/film';
import { voiceOf } from '@/lib/speech';
import type { Moment } from '@/lib/speech';

import { paints } from '../terminal/office3d/paint';
import type { Paints, Palette } from '../terminal/office3d/paint';
import { Actor } from './actor';
import { Creator } from './creator/creator';
import { Den, lights } from './creator/den';
import type { Corner } from './creator/poses';
import { WIND } from './creator/scenery';
import { isOwn, storyFor } from './creator/story';
import type { Story } from './creator/story';
import { Words, sheetOf } from './over';
import type { Picture, Sheet } from './over';
import { TONES, propFor } from './props';
import type { Prop } from './props';

/** Where the 3D things go, in metres; a view is where the camera stands, then where it looks. */
type Layout = Sheet & {
  shade: number; host: [x: number, z: number]; prop: [x: number, y: number, z: number, size: number];
  close: number[]; far: number[]; floor: number; spread: number;
};
/** A Short stacks the object over the host; a long video puts them side by side. */
const layoutOf = (reel: Reel): Layout => ({
  ...sheetOf(reel),
  ...(reel.wide
    ? { shade: 760, host: [-1.35, 0.3], prop: [0.85, 1.02, 0, 1], close: [0.35, 1.35, 4.9, 0, 0.98, 0], far: [0.4, 1.45, 6.7, 0, 0.92, 0], floor: 1.75, spread: 12 }
    : { shade: 1180, host: [-0.5, 0.5], prop: [0.06, 2.46, -0.35, 0.92], close: [0.42, 1.7, 5.3, 0, 1.3, 0], far: [0.5, 2.15, 8.9, 0.02, 1.9, 0], floor: 1, spread: 6.5 }),
});
const LOOK = { ink: TONES.ink, shadow: 'rgba(0,0,0,0.55)', edge: 'rgba(5,9,22,0.92)', tile: TONES.gold, tileInk: '#1a1240', small: 'rgba(220,228,246,0.82)' };

/** A shot's colours: the sky from top to bottom, the light behind the object, the floor and its ring. */
type Theme = Record<'top' | 'mid' | 'low' | 'glow' | 'floor' | 'ring', string>;
const VIOLET: Theme = { top: '#24126b', mid: '#6a35e0', low: '#1a0f4d', glow: '#c58bff', floor: '#4a2bb0', ring: '#ffc94d' };
const BLUE: Theme = { top: '#0a2470', mid: '#1f6df2', low: '#0a1c55', glow: '#7fd0ff', floor: '#1d4fc0', ring: '#5ef2c2' };
const TEAL: Theme = { top: '#04364a', mid: '#0c93a0', low: '#052a3a', glow: '#8dffe0', floor: '#0b6f80', ring: '#ffd166' };
const CORAL: Theme = { top: '#4a1050', mid: '#dd3f72', low: '#300a3c', glow: '#ffb27a', floor: '#8f2268', ring: '#ffd23f' };
const THEMES: Record<PlainScene, Theme> = {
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

/** The 3D picture is drawn this many times larger each way and shrunk, so hairs and edges come out smooth. */
const FINER = 2;
/** The studio's main light, as `den.ts` sets it. */
const KEY = 2.6;

/** In the studio the back wall is a little out of focus. */
const STUDIO: [number, number] = [-1.05, -1.6];
/** How far out of focus the two layers behind him are, in points of a picture 1080 wide. */
const BLUR = [2.2, 5.5];
/** How long one place takes to slide away and the next to come in, in seconds. */
const TURN = 0.42;
/** Film grain: a fresh noise tile drawn once and stamped over the picture each frame. */
const GRAIN_SIZE = 256;
const GRAIN_STRENGTH = 0.045;

const CORNERS: Corner[] = ['open', 'desk', 'board', 'lean'];

export class Film implements Picture {
  private readonly gl: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera(28, 1, 0.1, 60);
  private readonly host: Actor | Creator;
  private readonly den: Den | null = null;
  private readonly paint: Paints;
  private readonly palette = colours();
  private readonly shared: Set<unknown>;
  private readonly at: Layout;
  /** Only the object on screen is held: a long film has a hundred. */
  private prop: { index: number; made: Prop | null } = { index: -1, made: null };
  private story: { index: number; made: Story | null } = { index: -1, made: null };
  private readonly lamps = lights();
  private readonly reel: Reel;
  private readonly words: Words;
  /** Holds the object, so it can fly in and float while it does its own moves. */
  private readonly holder = new THREE.Group();
  private readonly glowing: THREE.MeshStandardMaterial[] = [];
  private readonly rim = new THREE.DirectionalLight('#ffffff', 3.2);
  private readonly dust: THREE.InstancedMesh;
  private readonly specks: number[][];
  private readonly g: CanvasRenderingContext2D;
  private readonly env: THREE.Texture;
  /** The last picture of the shot before this one, to slide away from. */
  private readonly left: { index: number; canvas: HTMLCanvasElement } = { index: -1, canvas: document.createElement('canvas') };
  private readonly grain: ImageData;
  readonly frames: number;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    asked: Reel,
    size = 1,
  ) {
    const reel = asked.style === 'creator' ? asked : plainReel(asked);
    this.reel = reel;
    this.at = layoutOf(reel);
    // The creator stands nearer than the 3D people, who are as tall as the objects.
    if (reel.style === 'creator') this.at.host = reel.wide ? [-1.15, 1.7] : [-0.24, 2.05];
    canvas.width = Math.round(this.at.w * size);
    canvas.height = Math.round(this.at.h * size);
    this.camera.aspect = this.at.w / this.at.h;
    this.camera.updateProjectionMatrix();
    this.g = canvas.getContext('2d', { alpha: false })!;
    this.words = new Words(this.g, reel, this.at, LOOK);
    this.gl = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.gl.setPixelRatio(1);
    this.gl.setSize(canvas.width * FINER, canvas.height * FINER, false);
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = THREE.PCFSoftShadowMap;
    this.gl.shadowMap.autoUpdate = false;
    this.gl.toneMapping = THREE.ACESFilmicToneMapping;
    this.gl.toneMappingExposure = 1.05;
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
    if (reel.style === 'creator') {
      this.den = new Den();
      this.scene.add(this.den.root, this.lamps);
      this.scene.environmentIntensity = 0.42;
    } else this.stage();
    const roll = dice(97);
    this.specks = Array.from({ length: 46 }, () => [(roll() - 0.5) * this.at.spread, roll() * 5.4 - 0.3, -1.8 - roll() * 3, 0.5 + roll(), roll() * 7]);
    this.dust = new THREE.InstancedMesh(new THREE.BoxGeometry(0.05, 0.17, 0.05), new THREE.MeshStandardMaterial({ roughness: 0.5, transparent: true, opacity: 0.4 }), this.specks.length);
    this.specks.forEach((_, i) => this.dust.setColorAt(i, new THREE.Color(i % 3 ? TONES.up : TONES.down)));
    if (!this.den) this.scene.add(this.dust);

    this.host = this.den ? new Creator() : new Actor('Euler', this.palette, this.paint);
    this.scene.add(this.host.root);

    const grainCanvas = document.createElement('canvas');
    grainCanvas.width = GRAIN_SIZE;
    grainCanvas.height = GRAIN_SIZE;
    const gg = grainCanvas.getContext('2d')!;
    this.grain = gg.createImageData(GRAIN_SIZE, GRAIN_SIZE);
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
    const key = new THREE.DirectionalLight('#fff1de', 2.8);
    key.position.set(2.6, 6, 5);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.02;
    key.shadow.radius = 5;
    Object.assign(key.shadow.camera, { left: -3, right: 3, top: 4, bottom: -2, near: 1, far: 16 });
    this.rim.position.set(-3.5, 4, -4);
    const fill = new THREE.DirectionalLight('#7fa8ff', 0.6);
    fill.position.set(-2.4, 2.5, 3.5);
    const hemi = new THREE.HemisphereLight('#bfd2ff', '#4a3a80', 0.7);
    const bounce = new THREE.PointLight('#ffcba4', 0.5, 6, 2);
    bounce.position.set(0, -0.08, 0.5);
    this.scene.add(key, this.rim, fill, hemi, bounce);
  }

  /** Where the camera stands and looks for a shot: close on the host alone, wider with an object. */
  private view(index: number): number[] {
    const [x, y, z, ...look] = this.alone(index) ? this.at.close : this.at.far;
    if (this.corner(index) === 'desk') return [x + 0.15, y - 0.32, z - 0.5, look[0] + 0.26, look[1] - 0.24, look[2]];
    // Three places to stand, so no two cuts in a row look alike.
    const [side, up, back] = [[-1.5, 0.12, 0], [1.7, -0.1, 0.15], [-0.4, 0.3, -0.12]][index % 3];
    return [x * side, y + up, z + back, ...look];
  }

  /** Where the creator talks: standing, at his desk, by the whiteboard, leaning, and round again; with an object he stands. */
  private corner(index: number): Corner {
    if (!this.den || !this.alone(index) || index === this.reel.shots.length - 1) return 'open';
    return CORNERS[this.reel.shots.slice(0, index).filter((s) => s.scene === 'presenter').length % CORNERS.length];
  }

  private alone(index: number): boolean {
    return this.reel.shots[index].scene === 'presenter';
  }

  /** The creator's own scene for a shot; only the one on screen is held. */
  private own(index: number): Story | null {
    if (this.den && this.story.index !== index) {
      if (this.story.made) {
        this.scene.remove(this.story.made.root);
        this.drop(this.story.made.root);
      }
      const made = storyFor(this.reel.shots[index], { palette: this.palette, paint: this.paint }, this.reel.fps, this.reel.lead);
      if (made) this.scene.add(made.root);
      this.story = { index, made };
    }
    return this.story.made;
  }

  /** One picture of a scene of his own: he moves as the scene says, and the camera drifts in. */
  private tell({ corner, view, key, does, move }: Story, index: number, t: number, long: number, time: number, said: Moment): void {
    const { at, turn, walk = 0, wave, thumb, looks } = move(t, long);
    this.den!.root.visible = corner !== '';
    if (corner) this.den!.show(corner);
    (this.lamps.children[0] as THREE.DirectionalLight).intensity = KEY * key;
    const now = does.filter(([from]) => t >= from).length - 1;
    const hands = now < 0 ? said.hands : { from: does[now - 1]?.[1] ?? 'rest', to: does[now][1], since: t - does[now][0] };
    this.host.root.position.set(at[0], 0, at[1]);
    this.host.root.rotation.y = turn;
    (this.host as Creator).act(time, t, { ...said, hands }, { walk, object: looks, corner: corner === 'desk' ? 'desk' : 'open', wave, thumb, glasses: corner === 'desk' });
    const along = t / Math.max(long, 1) - 0.5;
    const side = index % 2 ? -1 : 1;
    const [x, y, z, ...look] = view;
    const breath = Math.sin(time * 1.9) * 0.004 + Math.sin(time * 0.7) * 0.008;
    const handheld = Math.sin(time * 3.1 + 1.7) * 0.002 + Math.sin(time * 5.3 + 0.3) * 0.001;
    this.camera.position.set(x + along * side * 0.34 + Math.sin(time * 0.5) * 0.03 + handheld, y + Math.sin(time * 0.37) * 0.03 + breath, z + 0.3 * Math.exp(-t * 3) - along * 0.26);
    this.camera.lookAt(look[0], look[1], look[2]);
    this.camera.rotateZ(Math.sin(time * 0.31) * 0.006 + Math.sin(time * 2.3) * 0.0012);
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

  /** The picture at a frame; half frames are drawn too, for a film of 60 pictures a second. */
  draw(frame: number): void {
    const { reel, g, canvas } = this;
    const { index, into } = shotAt(reel, frame);
    const t = into / reel.fps;
    const turns = this.den && index > 0 && t < TURN && this.cuts(index);
    if (turns && this.left.index !== index) {
      this.picture(Math.floor(frame - into) - 1);
      Object.assign(this.left.canvas, { width: canvas.width, height: canvas.height });
      this.left.canvas.getContext('2d')!.drawImage(canvas, 0, 0);
      this.left.index = index;
    }
    this.picture(frame);
    if (turns) {
      // One quick turn of the head: the old place leaves to the left as the new one comes in.
      const u = smooth(t, 0, TURN);
      const w = canvas.width;
      const fresh = document.createElement('canvas');
      Object.assign(fresh, { width: w, height: canvas.height });
      fresh.getContext('2d')!.drawImage(canvas, 0, 0);
      g.setTransform(1, 0, 0, 1, 0, 0);
      // Smeared along the way it moves, as a shutter would.
      const smear = 4 * u * (1 - u) * w * 0.05;
      const many = smear > 1 ? 9 : 1;
      for (let i = 0; i < many; i += 1) {
        const off = many > 1 ? (i / (many - 1) - 0.5) * smear : 0;
        g.globalAlpha = 1 / (i + 1);
        g.drawImage(this.left.canvas, -u * w + off, 0);
        g.drawImage(fresh, (1 - u) * w + off, 0);
      }
      g.globalAlpha = 1;
    }
    const scale = canvas.width / this.at.w;
    g.setTransform(scale, 0, 0, scale, 0, 0);
    this.words.draw(index, into, reel.shots[index].frames / reel.fps, (frame + 1) / this.frames, THEMES[plainScene(reel.shots[index].scene)].ring);
  }

  /** Whether a shot opens in another place than the one before it ended in. */
  private cuts(index: number): boolean {
    const [before, now] = [this.reel.shots[index - 1], this.reel.shots[index]];
    return isOwn(before.scene) || isOwn(now.scene) || this.corner(index) !== this.corner(index - 1);
  }

  /** Everything but the words. */
  private picture(frame: number): void {
    const { reel } = this;
    const { index, into } = shotAt(reel, frame);
    const shot = reel.shots[index];
    const before = reel.shots[index - 1] ?? shot;
    const time = frame / reel.fps;
    const t = into / reel.fps;
    const long = shot.frames / reel.fps;

    WIND.value = time;
    const story = this.own(index);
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

    // To and from the desk is a straight cut; nobody walks there on camera.
    const corner = this.corner(index);
    const jump = corner !== this.corner(Math.max(index - 1, 0)) || isOwn(before.scene);
    const cut = jump ? 1 : smooth(t, 0, 0.7);
    const stood = Number(this.alone(Math.max(index - 1, 0)));
    const stands = Number(this.alone(index));
    // The host walks to a new place, so the walk takes longer than the camera's cut.
    const middle = jump ? stands : mix(stood, stands, smooth(t, 0, 0.95));
    const walk = jump || stood === stands ? 0 : Math.sin(Math.PI * clamp(t / 0.95));
    const said = voiceOf(shot, reel.fps, reel.lead).at(into);
    if (story) this.tell(story, index, t, long, time, said);
    else {
    this.host.root.position.set(mix(this.at.host[0], 0, middle), 0, mix(this.at.host[1], corner === 'desk' ? 0 : this.den && this.reel.wide ? 0.85 : 0.3, middle));
    this.host.root.rotation.y = mix(0.32, 0, middle) + walk * (stands ? 0.7 : -0.7);
    if (this.host instanceof Creator) {
      this.den!.root.visible = true;
      this.den!.show(corner);
      (this.lamps.children[0] as THREE.DirectionalLight).intensity = KEY;
      const last = index === reel.shots.length - 1;
      this.host.act(time, t, said, { walk, object: !stands, corner, wave: index === 0 ? t : undefined, thumb: last ? smooth(long - t, 2, 1.5) : 0, glasses: shot.scene === 'search' });
    } else this.host.act(time, t, said, { walk, object: !stands });

    const [from, to] = [this.view(Math.max(index - 1, 0)), this.view(index)];
    const [x, y, z, lx, ly, lz] = to.map((v, i) => mix(from[i], v, cut));
    // In on one shot, out on the next, always drifting round a little.
    const along = t / Math.max(long, 1) - 0.5;
    const push = (index % 2 ? -1 : 1) * along * 0.42;
    const breathNd = Math.sin(time * 1.9) * 0.005 + Math.sin(time * 0.7) * 0.01;
    const handheldNd = Math.sin(time * 3.1 + 1.7) * 0.003 + Math.sin(time * 5.3 + 0.3) * 0.0015;
    this.camera.position.set(x + along * (index % 2 ? -0.7 : 0.7) + Math.sin(time * 0.5) * 0.05 + handheldNd, y + Math.sin(time * 0.37) * 0.04 + breathNd, z - push);
    this.camera.lookAt(lx, ly, lz);
    this.camera.rotateZ(Math.sin(time * 0.31) * 0.008 + Math.sin(Math.PI * cut) * (index % 2 ? 0.035 : -0.035) + Math.sin(time * 2.3) * 0.0015);
    }

    const [was, is] = [THEMES[plainScene(before.scene)], THEMES[plainScene(shot.scene)]];
    const [floor, ring, low] = (['floor', 'ring', 'low'] as const).map((part) => between(was[part], is[part], cut));
    // The studio keeps its own lights.
    if (!this.den) {
      [floor, ring, low].forEach((color, i) => {
        this.glowing[i].color.copy(color);
        this.glowing[i].emissive.copy(color);
      });
      this.rim.color.copy(between(was.glow, is.glow, cut));
    }

    const place = new THREE.Object3D();
    this.specks.forEach(([sx, sy, sz, size, phase], i) => {
      place.position.set(sx + Math.sin(time * 0.4 + phase) * 0.1, ((sy + 0.3 + time * 0.16 * size) % 5.4) - 0.3, sz);
      place.rotation.set(0, time * 0.6 + phase, Math.sin(time * 0.5 + phase) * 0.2);
      place.scale.setScalar(size);
      place.updateMatrix();
      this.dust.setMatrixAt(i, place.matrix);
    });
    this.dust.instanceMatrix.needsUpdate = true;

    const { g } = this;
    const scale = this.canvas.width / this.at.w;
    g.setTransform(scale, 0, 0, scale, 0, 0);
    if (!this.den) this.sky(was, is, cut, time, !stands);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.imageSmoothingQuality = 'high';
    this.gl.shadowMap.needsUpdate = true;
    if (this.den) this.lens(story ? (story.soft ?? STUDIO) : STUDIO);
    else this.shoot(0.1, 60, 0);
    const { w, h, shade: dim } = this.at;
    g.setTransform(scale, 0, 0, scale, 0, 0);
    const shade = g.createLinearGradient(0, dim, 0, h);
    shade.addColorStop(0, 'rgba(6,10,24,0)');
    // Dark enough to read captions on; with none, only a soft edge.
    const dark = reel.captions ? 1 : 0.35;
    shade.addColorStop(0.55, `rgba(6,10,24,${0.42 * dark})`);
    shade.addColorStop(1, `rgba(6,10,24,${0.78 * dark})`);
    g.fillStyle = shade;
    g.fillRect(0, dim, w, h - dim);
    if (!this.den) return;
    // A lens lets a little less light into its corners.
    const corners = g.createRadialGradient(w / 2, h * 0.45, Math.min(w, h) * 0.42, w / 2, h * 0.45, Math.hypot(w, h) * 0.58);
    corners.addColorStop(0, 'rgba(4,6,16,0)');
    corners.addColorStop(0.65, 'rgba(4,6,16,0.12)');
    corners.addColorStop(1, 'rgba(4,6,16,0.42)');
    g.fillStyle = corners;
    g.fillRect(0, 0, w, h);
    this.filmGrain(frame);
  }

  private filmGrain(frame: number): void {
    const { g, canvas, grain } = this;
    const data = grain.data;
    const seed = frame * 1327 + 97;
    let s = seed | 0;
    for (let i = 0; i < data.length; i += 4) {
      s = (s * 1103515245 + 12345) & 0x7fffffff;
      const v = ((s >> 16) & 0xff);
      data[i] = v;
      data[i + 1] = v;
      data[i + 2] = v;
      data[i + 3] = Math.round(GRAIN_STRENGTH * 255);
    }
    const tile = document.createElement('canvas');
    tile.width = GRAIN_SIZE;
    tile.height = GRAIN_SIZE;
    tile.getContext('2d')!.putImageData(grain, 0, 0);
    g.save();
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = 'overlay';
    const pattern = g.createPattern(tile, 'repeat');
    if (pattern) {
      g.fillStyle = pattern;
      g.fillRect(0, 0, canvas.width, canvas.height);
    }
    g.globalCompositeOperation = 'source-over';
    g.restore();
  }

  /** The place in three layers, from the back: far out of focus, a little out of focus, sharp. */
  private lens([near, far]: [number, number]): void {
    const from = this.camera.position.z;
    const [one, two] = [from - near, from - far];
    this.g.fillStyle = '#000';
    this.g.fillRect(0, 0, this.canvas.width, this.canvas.height);
    // Each layer starts a little before the last one ends, so no gap shows between them.
    this.shoot(two - 0.2, 60, BLUR[1]);
    this.shoot(one - 0.15, two, BLUR[0]);
    this.shoot(0.1, one, 0);
  }

  /** What stands between two distances from the camera, laid over the picture so far. */
  private shoot(from: number, to: number, blur: number): void {
    const { g, canvas, camera } = this;
    camera.near = from;
    camera.far = to;
    camera.updateProjectionMatrix();
    this.gl.render(this.scene, camera);
    const soft = (blur * canvas.width) / (this.at.w > this.at.h ? 1920 : 1080);
    g.filter = soft > 0.05 ? `blur(${soft}px)` : 'none';
    // A blurred edge fades out, so it is kept outside the picture.
    const over = soft * 3;
    g.drawImage(this.gl.domElement, -over, -over, canvas.width + over * 2, canvas.height + over * 2);
    g.filter = 'none';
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
