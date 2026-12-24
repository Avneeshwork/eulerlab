/**
 * The 3D office on the screen (ADR-246): the camera, the light, who is where, and the
 * loop that draws it. React owns the words (labels, buttons, panels) and calls this;
 * this calls back when somebody is clicked. It is loaded only when the office is opened.
 */

import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

import type { Handoff, OfficeView } from '@/lib/api';
import { DESK, FLOOR, PROPS, WALL, YOURS, blocks, deskAt, night, ROOMS, spots } from '@/lib/floorPlan';
import type { Point } from '@/lib/floorPlan';
import { clock, plural, rupees } from '@/lib/office';
import { Walk } from '@/lib/walk';
import { MONITOR, build } from './building';
import type { Building } from './building';
import { paints, palette } from './paint';
import type { Paints } from './paint';
import { Person } from './person';
import type { Pose } from './person';

const FOV = 32;
const EYES = 1.55;
/** Metres a second: an agent with a folder, the same in a replay, and you. */
const PACE = { live: 3, replay: 6.5, you: 3.2 };
/** Folders one agent carries in a row. Older ones are in the list below the office. */
const MAX_STOPS = 3;
const AT_SAFE: Point = [PROPS.safe.x + PROPS.safe.w / 2, PROPS.safe.y + PROPS.safe.d + 0.6];
const MIDDLE = new THREE.Vector3(FLOOR.x / 2, 0.3, FLOOR.y / 2);

export type Mode = 'orbit' | 'walk';
type Shot = { at: THREE.Vector3; to: THREE.Vector3 };
type Calls = { onPick: (id: string) => void; onHover: (id: string) => void; onMode: (mode: Mode) => void };

/** Moves along a list of floor points; says when it has arrived. */
class Trail {
  private readonly points: Point[];
  private leg = 1;
  constructor(points: Point[]) {
    this.points = points;
  }

  /** The new place and the way it faces, `metres` further on, or null at the end. */
  step(from: Point, metres: number): { at: Point; turn: number } | null {
    let [x, y] = from;
    let left = metres;
    while (this.leg < this.points.length) {
      const [tx, ty] = this.points[this.leg];
      const far = Math.hypot(tx - x, ty - y);
      const turn = Math.atan2(tx - x, ty - y);
      if (far > left) return { at: [x + ((tx - x) / far) * left, y + ((ty - y) / far) * left], turn };
      left -= far;
      [x, y] = [tx, ty];
      this.leg += 1;
      if (this.leg === this.points.length) return { at: [x, y], turn };
    }
    return null;
  }
}

/** Somebody with a desk: sitting at it, or out on an errand. */
type Actor = {
  person: Person;
  desk: Point;
  pose: Pose;
  at: Point;
  turn: number;
  stops: string[];
  trail: Trail | null;
  wait: number;
  out: boolean;
};

export class Stage {
  private readonly host: HTMLElement;
  private readonly calls: Calls;
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 160);
  private readonly controls: OrbitControls;
  private readonly sun = new THREE.DirectionalLight('#fff4e2', 2.4);
  private readonly sky = new THREE.HemisphereLight('#ffffff', '#b9a78f', 1.1);
  private readonly watch: ResizeObserver;
  private readonly seen: IntersectionObserver;
  private readonly off: (() => void)[] = [];
  private readonly labels = new Map<string, HTMLElement>();
  private readonly sizes = new Map<string, [number, number]>();

  private world: { key: string; building: Building; paint: Paints; walk: Walk; papers: Map<string, THREE.Mesh>; screens: Map<string, THREE.Mesh> } | null = null;
  private readonly actors = new Map<string, Actor>();
  private readonly hits: THREE.Mesh[] = [];
  private flights: { mesh: THREE.Mesh; from: THREE.Vector3; to: THREE.Vector3; t: number }[] = [];
  private rings: { hover: THREE.Mesh; open: THREE.Mesh } | null = null;

  private mode: Mode = 'orbit';
  private fly: { from: Shot; to: Shot; t: number; long: number } | null = null;
  private before: Shot | null = null;
  private open = '';
  private hover = '';
  private inset = 0;
  private shift = 0;
  private replay = false;
  private readonly me = { at: [2.7, 5.05] as Point, yaw: Math.PI * 0.42, pitch: -0.06, trail: null as Trail | null, face: null as number | null };
  private readonly keys = new Set<string>();
  private down: { x: number; y: number; moved: boolean; id: number } | null = null;

  private frame = 0;
  private last = 0;
  private cost = 8;
  private busyUntil = 0;
  private sharp = true;
  private count = 0;
  private onScreen = true;
  private far = false;
  private readonly still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  constructor(host: HTMLElement, calls: Calls) {
    this.host = host;
    this.calls = calls;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    const canvas = this.renderer.domElement;
    canvas.setAttribute('aria-hidden', 'true');
    host.prepend(canvas);

    const room = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = room.fromScene(new RoomEnvironment(), 0.04).texture;
    room.dispose();
    this.sun.position.set(23, 25, 24);
    this.sun.target.position.copy(MIDDLE);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(4096, 4096);
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.03;
    this.sun.shadow.radius = 3;
    Object.assign(this.sun.shadow.camera, { left: -15, right: 15, top: 12, bottom: -12, near: 6, far: 54 });
    this.scene.add(this.sun, this.sun.target, this.sky);

    this.controls = new OrbitControls(this.camera, canvas);
    Object.assign(this.controls, { enableDamping: true, dampingFactor: 0.09, minDistance: 2.2, maxDistance: 75, maxPolarAngle: 1.48, enableZoom: false, rotateSpeed: 0.75, screenSpacePanning: false });
    this.controls.addEventListener('change', () => this.wake());
    // A page swipe up or down still scrolls on a phone; a swipe sideways turns the office.
    canvas.style.touchAction = 'pan-y';

    this.listen(canvas);
    this.watch = new ResizeObserver(() => this.resize());
    this.watch.observe(host);
    this.seen = new IntersectionObserver(([e]) => {
      this.onScreen = e.isIntersecting;
      this.wake();
    });
    this.seen.observe(host);
    this.resize();
    const home = this.home();
    this.look(home);
    if (!this.still) {
      const far = { at: home.at.clone().sub(home.to).applyAxisAngle(new THREE.Vector3(0, 1, 0), 0.55).multiplyScalar(1.45).add(home.to), to: home.to };
      this.look(far);
      this.go(home, 1.6);
    }
    this.frame = requestAnimationFrame(this.draw);
  }

  /* ---------------- what React calls ---------------- */

  /** Draw this moment. The building is made again only when its rooms, the theme or the daylight change. */
  update(view: OfficeView): void {
    const time = clock(view.at);
    const rooms = view.rooms.map((r) => ({ id: r.id, title: r.title, desks: r.desks.map((d) => d.name), open: r.open.length }));
    const colours = palette(this.host);
    const key = JSON.stringify([rooms, night(time), colours.dark]);
    if (this.world?.key !== key) this.construct(key, rooms, night(time));
    const world = this.world;
    if (!world) return;
    this.replay = view.replay;
    const [h, m] = time.split(':').map(Number);
    world.building.hands.hour.rotation.z = -((h % 12) + m / 60) * (Math.PI / 6);
    world.building.hands.minute.rotation.z = -m * (Math.PI / 30);
    world.building.board.draw(
      view.working ? `${view.working} at work` : 'Nobody at work',
      `${plural(view.runs, 'run')} · ${plural(view.requests, 'request')} · ${rupees(view.inr)}`,
    );
    for (const desk of view.rooms.flatMap((r) => r.desks)) this.seat(desk.name, desk.state, desk.tasks);
    this.seat('ceo', 'you', view.you.decisions + view.you.stuck + view.you.yours.length);
    this.measure();
    this.wake(400);
  }

  /** Real hand-offs: whoever sent a folder gets up and carries it there. */
  carry(folders: Handoff[]): void {
    if (this.still || !this.world) return;
    for (const { from, to } of folders) {
      const actor = this.actors.get(from);
      const target = this.doorstep(to);
      if (!target || from === to) continue;
      if (actor && from !== 'ceo') {
        if (actor.stops.length < MAX_STOPS && !actor.stops.includes(to)) actor.stops.push(to);
      } else if (from === 'ceo' || from === 'gate') {
        const start = from === 'gate' ? AT_SAFE : YOURS;
        const mesh = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.04, 0.28), this.world.paint.brand);
        this.scene.add(mesh);
        this.flights.push({ mesh, from: new THREE.Vector3(start[0], 1, start[1]), to: new THREE.Vector3(target[0], 1, target[1] - 0.6), t: 0 });
      }
    }
    this.wake(600);
  }

  /** Everyone back to their desk at once: another day, or a jump back in time. */
  settle(): void {
    for (const a of this.actors.values()) this.sit(a);
    for (const f of this.flights) this.scene.remove(f.mesh);
    this.flights = [];
  }

  /** Go to somebody, or back to where you were looking from when their panel closes. */
  focus(id: string, inset: number): void {
    this.inset = inset;
    if (id === this.open) return this.wake(600);
    this.open = id;
    if (this.mode === 'walk') {
      if (id) this.approach(id);
      return this.wake(600);
    }
    if (id) {
      this.before ??= { at: this.camera.position.clone(), to: this.controls.target.clone() };
      this.go(this.shot(id));
    } else if (this.before) {
      this.go(this.before);
      this.before = null;
    }
    return this.wake(600);
  }

  overview(): void {
    this.leave();
    this.before = null;
    this.go(this.home());
  }

  above(): void {
    this.leave();
    this.before = null;
    const up = this.fit(new THREE.Vector3(0, 1, 0.02));
    this.go(up);
  }

  turn(by: number): void {
    const { at, to } = this.now();
    if (this.mode === 'walk') this.me.yaw += by;
    else this.go({ at: at.sub(to).applyAxisAngle(new THREE.Vector3(0, 1, 0), by).add(to), to }, 0.5);
    this.wake(200);
  }

  zoom(by: number): void {
    const { at, to } = this.now();
    const arm = at.sub(to);
    arm.setLength(THREE.MathUtils.clamp(arm.length() * by, this.controls.minDistance, this.controls.maxDistance));
    this.go({ at: arm.add(to), to }, 0.35);
  }

  /** Stand on the floor and look around with your own eyes. */
  enter(): void {
    if (this.mode === 'walk') return;
    this.mode = 'walk';
    this.controls.enabled = false;
    this.fly = null;
    this.before = null;
    this.me.trail = null;
    this.me.face = null;
    if (this.open && this.open !== 'ceo') this.me.at = this.doorstep(this.open) ?? this.me.at;
    const you = this.actors.get('ceo');
    if (you) you.person.root.visible = false;
    this.calls.onMode('walk');
    this.wake(400);
  }

  leave(): void {
    if (this.mode !== 'walk') return;
    this.mode = 'orbit';
    this.controls.enabled = true;
    this.keys.clear();
    const forward = new THREE.Vector3(Math.sin(this.me.yaw), 0, Math.cos(this.me.yaw));
    this.controls.target.copy(this.camera.position).addScaledVector(forward, 4).setY(0.8);
    const you = this.actors.get('ceo');
    if (you) you.person.root.visible = true;
    this.calls.onMode('orbit');
    this.go(this.home());
  }

  /** A key held or let go. True when the office used it. */
  key(name: string, held: boolean): boolean {
    const known = MOVES[name.toLowerCase()];
    if (this.mode !== 'walk' || !known) return false;
    if (held) {
      this.keys.add(known);
      this.me.trail = null;
      this.me.face = null;
    } else this.keys.delete(known);
    this.wake();
    return true;
  }

  /** Lets every held key go, when the office loses the keyboard. */
  release(): void {
    this.keys.clear();
  }

  /** The element that names a desk; it is kept over that desk's owner. */
  label(id: string, el: HTMLElement | null): void {
    if (el) this.labels.set(id, el);
    else {
      this.labels.delete(id);
      this.sizes.delete(id);
    }
  }

  measure(): void {
    for (const el of this.labels.values()) el.removeAttribute('data-small');
    for (const [id, el] of this.labels) this.sizes.set(id, [el.offsetWidth, el.offsetHeight]);
    this.place(true);
  }

  point(id: string): void {
    this.hover = id;
    this.wake(200);
  }

  dispose(): void {
    cancelAnimationFrame(this.frame);
    this.watch.disconnect();
    this.seen.disconnect();
    this.off.forEach((stop) => stop());
    this.controls.dispose();
    this.demolish();
    this.scene.environment?.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    this.renderer.domElement.remove();
  }

  /* ---------------- building and seating ---------------- */

  private construct(key: string, rooms: { id: string; title: string; desks: string[]; open: number }[], dark: boolean): void {
    this.demolish();
    const p = palette(this.host);
    const paint = paints(p, dark);
    const building = build(p, paint, rooms);
    this.scene.add(building.group);
    this.sun.intensity = (dark ? 1.65 : 2.05) * (p.dark ? 0.85 : 1);
    this.sun.color.set(dark ? '#ffe2ba' : '#fff6e8');
    this.sky.intensity = (dark ? 0.7 : 0.8) * (p.dark ? 0.75 : 1);
    this.scene.environmentIntensity = p.dark ? 0.3 : 0.38;

    const papers = new Map<string, THREE.Mesh>();
    const screens = new Map<string, THREE.Mesh>();
    for (const [name, desk] of building.desks) {
      const person = new Person(name, p, paint);
      const { seat } = spots(desk);
      const actor: Actor = { person, desk, pose: 'idle', at: seat, turn: 0, stops: [], trail: null, wait: 0, out: false };
      this.actors.set(name, actor);
      this.scene.add(person.root);
      this.sit(actor);
      const [x, y] = desk;
      const pile = new THREE.Mesh(new THREE.BoxGeometry(0.24, 1, 0.32).translate(0, 0.5, 0), paint.paper);
      pile.position.set(x + 1.3, DESK.h, y + 0.36);
      pile.rotation.y = 0.12;
      pile.castShadow = pile.receiveShadow = true;
      papers.set(name, pile);
      const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.38), paint.screens.idle);
      screen.position.set(x + MONITOR.x + Math.sin(MONITOR.turn) * 0.019, DESK.h + 0.36, y + MONITOR.y + Math.cos(MONITOR.turn) * 0.019);
      screen.rotation.y = MONITOR.turn;
      screens.set(name, screen);
      this.scene.add(pile, screen);
      this.hit(name, x + 0.75, 0.75, y + 0.05, 1.7, 1.5, 1.7);
    }
    const { safe } = PROPS;
    this.hit('gate', safe.x + safe.w / 2, 0.9, safe.y + safe.d / 2, safe.w, 1.8, safe.d + 0.3);

    const ring = () => {
      const m = new THREE.Mesh(new THREE.RingGeometry(1.12, 1.17, 72).rotateX(-Math.PI / 2), paint.ring.clone());
      this.scene.add(m);
      return m;
    };
    this.rings = { hover: ring(), open: ring() };
    const walk = new Walk(blocks(this.corners(rooms)), FLOOR);
    this.world = { key, building, paint, walk, papers, screens };
    if (this.mode === 'walk') (this.actors.get('ceo') as Actor).person.root.visible = false;
  }

  private corners(rooms: { id: string; desks: string[]; open: number }[]): Point[] {
    return [
      YOURS,
      ...rooms.flatMap(({ id, desks, open }) => {
        const n = desks.length + open;
        return ROOMS[id] ? Array.from({ length: n }, (_, i) => deskAt(ROOMS[id], i, n)) : [];
      }),
    ];
  }

  private hit(id: string, x: number, up: number, y: number, w: number, h: number, d: number): void {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d));
    m.name = id;
    m.position.set(x, up, y);
    m.updateMatrixWorld();
    this.hits.push(m);
  }

  private demolish(): void {
    if (!this.world) return;
    this.settle();
    const { building, papers, screens, paint } = this.world;
    const gone = [building.group, ...papers.values(), ...screens.values(), ...[...this.actors.values()].map((a) => a.person.root), ...(this.rings ? [this.rings.hover, this.rings.open] : [])];
    for (const top of gone) {
      this.scene.remove(top);
      top.traverse((o) => {
        if (!(o instanceof THREE.Mesh)) return;
        (o.geometry as THREE.BufferGeometry).dispose();
        if (o.material instanceof THREE.MeshBasicMaterial) {
          o.material.map?.dispose();
          o.material.dispose();
        }
      });
    }
    for (const m of [...Object.values(paint), ...Object.values(paint.rugs), ...Object.values(paint.screens), ...paint.books]) {
      if (!(m instanceof THREE.Material)) continue;
      if (m instanceof THREE.MeshStandardMaterial || m instanceof THREE.MeshBasicMaterial) m.map?.dispose();
      m.dispose();
    }
    this.hits.length = 0;
    this.actors.clear();
    this.world = null;
  }

  private seat(name: string, state: Pose & keyof Paints['screens'], tasks: number): void {
    const actor = this.actors.get(name);
    if (!actor || !this.world) return;
    actor.pose = state;
    if (!actor.out) actor.person.set(state);
    const screen = this.world.screens.get(name);
    if (screen) screen.material = this.world.paint.screens[state];
    const pile = this.world.papers.get(name);
    if (pile) {
      pile.visible = tasks > 0;
      pile.scale.y = 0.02 + Math.min(tasks, 14) * 0.012;
    }
  }

  private sit(a: Actor): void {
    Object.assign(a, { at: spots(a.desk).seat, turn: 0, stops: [], trail: null, wait: 0, out: false });
    a.person.folder.visible = false;
    a.person.set(a.pose);
    a.person.root.position.set(a.at[0], 0, a.at[1]);
    a.person.root.rotation.y = 0;
  }

  private doorstep(id: string): Point | null {
    if (id === 'gate') return AT_SAFE;
    const desk = this.world?.building.desks.get(id);
    return desk ? spots(desk).visitor : null;
  }

  /* ---------------- moving people ---------------- */

  /** One frame of an errand: out with the folder, a moment at the other desk, back home. */
  private errand(a: Actor, dt: number): void {
    const walk = this.world?.walk;
    if (!walk || (!a.out && a.stops.length === 0)) return;
    const { up, seat } = spots(a.desk);
    if (a.wait > 0) {
      a.wait -= dt;
      a.turn = Math.PI;
      if (a.wait <= 0) a.trail = null;
    } else if (a.trail) {
      const next = a.trail.step(a.at, dt * (this.replay ? PACE.replay : PACE.live));
      if (next) {
        a.at = next.at;
        a.turn = next.turn;
      } else if (a.stops.length > 0) {
        // Arrived: hand it over.
        a.stops.shift();
        a.person.folder.visible = false;
        a.person.set('walk');
        a.wait = this.replay ? 0.35 : 0.9;
      } else {
        this.sit(a);
        return;
      }
    }
    if (!a.trail && a.wait <= 0) {
      const from = a.out ? a.at : up;
      const to = a.stops.length > 0 ? this.doorstep(a.stops[0]) : up;
      const way = to ? walk.route(from, to) : [];
      if (way.length === 0) {
        this.sit(a);
        return;
      }
      if (!a.out) way.unshift(seat, up);
      else if (a.stops.length === 0) way.push(seat);
      a.trail = new Trail(a.out ? [a.at, ...way] : way);
      a.out = true;
      a.person.folder.visible = a.stops.length > 0;
      a.person.set(a.stops.length > 0 ? 'carry' : 'walk');
    }
    a.person.root.position.set(a.at[0], 0, a.at[1]);
    a.person.root.rotation.y = nearer(a.person.root.rotation.y, a.turn, Math.min(1, dt * 11));
    this.busyUntil = performance.now() + 100;
  }

  /** You, on foot. */
  private stroll(dt: number): void {
    const { me } = this;
    const walk = this.world?.walk;
    if (!walk) return;
    const [ahead, side, spin] = [
      Number(this.keys.has('ahead')) - Number(this.keys.has('back')),
      Number(this.keys.has('left')) - Number(this.keys.has('right')),
      Number(this.keys.has('turnLeft')) - Number(this.keys.has('turnRight')),
    ];
    me.yaw += spin * dt * 1.9;
    if (ahead || side) {
      const go = (dt * PACE.you) / Math.hypot(ahead, side);
      const dx = (Math.sin(me.yaw) * ahead + Math.cos(me.yaw) * side) * go;
      const dy = (Math.cos(me.yaw) * ahead - Math.sin(me.yaw) * side) * go;
      // Slide along a wall instead of sticking to it.
      if (walk.free(me.at[0] + dx, me.at[1])) me.at = [me.at[0] + dx, me.at[1]];
      if (walk.free(me.at[0], me.at[1] + dy)) me.at = [me.at[0], me.at[1] + dy];
    } else if (me.trail) {
      const next = me.trail.step(me.at, dt * PACE.you);
      if (next) {
        me.at = next.at;
        me.yaw = nearer(me.yaw, next.turn, Math.min(1, dt * 5));
      } else me.trail = null;
    } else if (me.face !== null) {
      me.yaw = nearer(me.yaw, me.face, Math.min(1, dt * 6));
      me.pitch += (-0.16 - me.pitch) * Math.min(1, dt * 5);
      if (Math.abs(nearer(0, me.face - me.yaw, 1)) < 0.004) me.face = null;
    }
    const moving = this.keys.size > 0 || me.trail !== null || me.face !== null;
    if (moving) this.wake();
    this.camera.position.set(me.at[0], EYES, me.at[1]);
    this.camera.rotation.set(me.pitch, me.yaw + Math.PI, 0, 'YXZ');
  }

  private approach(id: string): void {
    const to = this.doorstep(id);
    if (!to || !this.world) return;
    const way = this.world.walk.route(this.me.at, to);
    this.me.face = Math.PI;
    if (this.still) this.me.at = to;
    else if (way.length > 0) this.me.trail = new Trail([this.me.at, ...way]);
  }

  /* ---------------- the camera ---------------- */

  private now(): Shot {
    return { at: this.camera.position.clone(), to: this.controls.target.clone() };
  }

  private look({ at, to }: Shot): void {
    this.camera.position.copy(at);
    this.controls.target.copy(to);
    this.camera.lookAt(to);
  }

  /** Far enough back along this direction for the whole building to fit. */
  private fit(direction: THREE.Vector3): Shot {
    const probe = this.camera.clone();
    probe.clearViewOffset();
    probe.fov = FOV;
    probe.updateProjectionMatrix();
    const away = direction.clone().normalize();
    const corners = [0, FLOOR.x].flatMap((x) => [0, WALL].flatMap((up) => [0, FLOOR.y].map((y) => new THREE.Vector3(x, x > 0 && y > 0 ? Math.min(up, 1) : up, y))));
    const box = (far: number, to: THREE.Vector3) => {
      probe.position.copy(to).addScaledVector(away, far);
      probe.lookAt(to);
      probe.updateMatrixWorld();
      const seen = corners.map((c) => c.clone().project(probe));
      const [xs, ys] = [seen.map((c) => c.x), seen.map((c) => c.y)];
      return { x: [Math.min(...xs), Math.max(...xs)], y: [Math.min(...ys), Math.max(...ys)] };
    };
    // Room for the buttons along the top edge.
    const top = (2 * 58) / Math.max(this.host.clientHeight, 300);
    const to = MIDDLE.clone();
    let far = 40;
    for (let i = 0; i < 7; i += 1) {
      const b = box(far, to);
      far *= Math.max((b.x[1] - b.x[0]) / 1.9, (b.y[1] - b.y[0]) / (1.86 - top));
      // Slide the aim so the building sits in the middle of the picture.
      const c = box(far, to);
      const reach = Math.tan((FOV * Math.PI) / 360) * far;
      const right = new THREE.Vector3().setFromMatrixColumn(probe.matrixWorld, 0);
      const up = new THREE.Vector3().setFromMatrixColumn(probe.matrixWorld, 1);
      const flat = up.setY(0);
      const lean = flat.length() || 1;
      to.addScaledVector(right, ((c.x[0] + c.x[1]) / 2) * reach * probe.aspect * 0.9);
      to.addScaledVector(flat.normalize(), (((c.y[0] + c.y[1] + top) / 2) * reach * 0.9) / Math.max(lean, 0.4));
    }
    return { at: to.clone().addScaledVector(away, far), to };
  }

  private home(): Shot {
    return this.fit(new THREE.Vector3(0.62, 0.98, 1.05));
  }

  private shot(id: string): Shot {
    if (id === 'gate') {
      const to = new THREE.Vector3(AT_SAFE[0], 0.9, PROPS.safe.y + 0.9);
      return { to, at: to.clone().add(new THREE.Vector3(1.9, 1.5, 4.6)) };
    }
    const desk = this.world?.building.desks.get(id) ?? YOURS;
    const to = new THREE.Vector3(desk[0] + 0.72, 0.98, desk[1] + 0.05);
    return { to, at: to.clone().add(new THREE.Vector3(1.75, 1.35, 3.7)) };
  }

  private go(to: Shot, long = 0.95): void {
    if (this.still) {
      this.look(to);
      this.fly = null;
    } else this.fly = { from: this.now(), to: { at: to.at.clone(), to: to.to.clone() }, t: 0, long };
    this.wake(long * 1000 + 300);
  }

  private aim(dt: number): void {
    if (this.fly) {
      const f = this.fly;
      f.t = Math.min(1, f.t + dt / f.long);
      const s = f.t < 0.5 ? 4 * f.t ** 3 : 1 - (-2 * f.t + 2) ** 3 / 2;
      this.camera.position.lerpVectors(f.from.at, f.to.at, s);
      this.controls.target.lerpVectors(f.from.to, f.to.to, s);
      this.camera.lookAt(this.controls.target);
      if (f.t >= 1) this.fly = null;
      this.wake();
      return;
    }
    const t = this.controls.target;
    t.set(THREE.MathUtils.clamp(t.x, 0, FLOOR.x), THREE.MathUtils.clamp(t.y, 0, WALL), THREE.MathUtils.clamp(t.z, 0, FLOOR.y));
    this.controls.update();
  }

  /** Keep what you look at in the middle of what the open panel leaves free. */
  private frameUp(dt: number): void {
    const want = this.open ? this.inset / 2 : 0;
    const wide = this.mode === 'walk' ? 58 : FOV;
    const ease = this.still ? 1 : Math.min(1, dt * 6);
    const same = Math.abs(this.shift - want) < 0.5 && Math.abs(this.camera.fov - wide) < 0.05;
    if (same && this.shift === want && this.camera.fov === wide) return;
    this.shift = same ? want : this.shift + (want - this.shift) * ease;
    this.camera.fov = same ? wide : this.camera.fov + (wide - this.camera.fov) * ease;
    const [w, h] = [this.host.clientWidth, this.host.clientHeight];
    this.camera.setViewOffset(w, h, this.shift, 0, w, h);
    this.wake();
  }

  private resize(): void {
    const [w, h] = [this.host.clientWidth, this.host.clientHeight];
    if (!w || !h) return;
    // Until you have moved it, the whole office keeps fitting the page.
    const untouched = this.mode === 'orbit' && !this.open && !this.fly && this.camera.position.distanceTo(this.home().at) < 0.5;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.sharp = true;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.setViewOffset(w, h, this.shift, 0, w, h);
    if (untouched) this.look(this.home());
    this.wake(300);
  }

  /* ---------------- the mouse ---------------- */

  private listen(canvas: HTMLCanvasElement): void {
    const on = <K extends keyof HTMLElementEventMap>(el: HTMLElement, name: K, what: (e: HTMLElementEventMap[K]) => void, options?: AddEventListenerOptions) => {
      el.addEventListener(name, what, options);
      this.off.push(() => el.removeEventListener(name, what, options));
    };
    let inUse = false;
    // Scrolling the page past the office must not zoom it: the wheel zooms once you have
    // clicked in it, and a pinch always does.
    on(this.host, 'wheel', (e) => (this.controls.enableZoom = inUse || e.ctrlKey || e.metaKey), { capture: true, passive: true });
    on(canvas, 'pointerdown', (e) => {
      inUse = true;
      this.controls.enableZoom = true;
      this.fly = null;
      this.down = { x: e.clientX, y: e.clientY, moved: false, id: e.pointerId };
      if (this.mode === 'walk') canvas.setPointerCapture(e.pointerId);
      this.wake();
    }, { capture: true });
    on(this.host, 'pointerleave', () => {
      inUse = false;
      this.hovered('');
    });
    on(canvas, 'pointermove', (e) => {
      const d = this.down;
      if (d && d.id === e.pointerId) {
        const [dx, dy] = [e.clientX - d.x, e.clientY - d.y];
        if (!d.moved && Math.hypot(dx, dy) < 5) return;
        d.moved = true;
        if (this.mode === 'walk') {
          this.me.face = null;
          this.me.yaw += dx * 0.0042;
          this.me.pitch = THREE.MathUtils.clamp(this.me.pitch + dy * 0.0032, -1.1, 0.8);
          [d.x, d.y] = [e.clientX, e.clientY];
          this.wake();
        }
      } else if (e.pointerType === 'mouse') this.hovered(this.under(e));
    });
    on(canvas, 'pointercancel', () => (this.down = null));
    on(canvas, 'pointerup', (e) => {
      const click = this.down && !this.down.moved;
      this.down = null;
      if (!click || e.button !== 0) return;
      const id = this.under(e);
      if (id) this.calls.onPick(id);
      else if (this.mode === 'walk') this.walkTo(e);
    });
    on(canvas, 'dblclick', (e) => {
      const spot = this.mode === 'orbit' && !this.under(e) ? this.ground(e) : null;
      if (!spot) return;
      const { at, to } = this.now();
      const arm = at.sub(to);
      arm.setLength(Math.min(arm.length(), 11));
      this.go({ to: spot, at: arm.add(spot) });
    });
  }

  private ray(e: MouseEvent): THREE.Raycaster {
    const box = this.renderer.domElement.getBoundingClientRect();
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - box.left) / box.width) * 2 - 1, 1 - ((e.clientY - box.top) / box.height) * 2), this.camera);
    return ray;
  }

  private under(e: MouseEvent): string {
    return this.ray(e).intersectObjects(this.hits, false)[0]?.object.name ?? '';
  }

  private ground(e: MouseEvent): THREE.Vector3 | null {
    const spot = this.ray(e).ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
    return spot && spot.x > 0 && spot.z > 0 && spot.x < FLOOR.x && spot.z < FLOOR.y ? spot : null;
  }

  private walkTo(e: MouseEvent): void {
    const spot = this.ground(e);
    const way = spot && this.world ? this.world.walk.route(this.me.at, [spot.x, spot.z]) : [];
    this.me.face = null;
    if (way.length > 0) this.me.trail = new Trail([this.me.at, ...way]);
    this.wake(200);
  }

  private hovered(id: string): void {
    if (id === this.hover) return;
    this.point(id);
    this.renderer.domElement.style.cursor = id ? 'pointer' : '';
    this.calls.onHover(id);
  }

  /* ---------------- drawing ---------------- */

  /** Draw at full speed for a while. Otherwise a gentle 30 frames a second is enough. */
  private wake(ms = 250): void {
    this.busyUntil = Math.max(this.busyUntil, performance.now() + ms);
  }

  private readonly draw = (now: number) => {
    this.frame = requestAnimationFrame(this.draw);
    if (!this.onScreen || !this.world || document.hidden) return;
    const busy = now < this.busyUntil;
    // A slow machine gets a softer picture while things move, and fewer idle frames.
    const slow = this.cost > 30;
    if (!busy && now - this.last < (this.still ? 400 : Math.max(32, slow ? this.cost * 4 : 0))) return;
    const dt = Math.min(0.2, (now - this.last) / 1000);
    const sharp = !(busy && slow);
    if (sharp !== this.sharp) {
      this.sharp = sharp;
      this.renderer.setPixelRatio(sharp ? Math.min(window.devicePixelRatio, 2) : 1);
    }
    if (busy) this.cost += (Math.min(400, now - this.last) - this.cost) * 0.12;
    this.last = now;
    this.count += 1;
    this.distance();

    if (this.mode === 'walk') this.stroll(dt);
    else this.aim(dt);
    this.frameUp(dt);
    this.people(now / 1000, dt);
    this.walls(dt);
    this.world.building.roof.visible = this.mode === 'walk';
    this.marks(dt);
    this.camera.updateMatrixWorld();
    this.place(!busy || this.count % 6 === 0);
    if (this.count % 2 === 0 || !busy) this.renderer.shadowMap.needsUpdate = true;
    this.renderer.render(this.scene, this.camera);
  };

  /** From far away a label is one short line, or the names would hide the office. */
  private distance(): void {
    const far = this.mode === 'orbit' && this.camera.position.distanceTo(this.controls.target) > 17;
    if (far === this.far) return;
    this.far = far;
    this.host.toggleAttribute('data-far', far);
    this.measure();
  }

  private people(time: number, dt: number): void {
    const world = this.world;
    if (!world) return;
    const ease = this.still ? 1 : Math.min(1, dt * 8);
    for (const a of this.actors.values()) {
      this.errand(a, dt);
      a.person.move(time, ease, !this.still);
    }
    const lines = world.paint.screens.working.map;
    if (lines && !this.still) lines.offset.y = -((time * 0.14) % 1);
    this.flights = this.flights.filter((f) => {
      f.t += dt / 1.6;
      const s = Math.min(1, f.t);
      f.mesh.position.lerpVectors(f.from, f.to, s);
      f.mesh.position.y += Math.sin(s * Math.PI) * 1.6;
      f.mesh.rotation.y = s * 5;
      this.wake();
      if (s < 1) return true;
      this.scene.remove(f.mesh);
      f.mesh.geometry.dispose();
      return false;
    });
  }

  /** The walls between you and the office sink out of the way. */
  private walls(dt: number): void {
    for (const { group, inside } of this.world?.building.walls ?? []) {
      const want = this.mode === 'walk' || inside(this.camera.position) ? 1 : 0.035;
      if (group.scale.y === want) continue;
      const next = group.scale.y + (want - group.scale.y) * (this.still ? 1 : Math.min(1, dt * 9));
      group.scale.y = Math.abs(next - want) < 0.004 ? want : next;
      this.wake();
    }
  }

  private marks(dt: number): void {
    if (!this.rings || !this.world) return;
    const { hover, open } = this.rings;
    const pairs: [THREE.Mesh, string, number][] = [[hover, this.hover === this.open ? '' : this.hover, 0.4], [open, this.mode === 'walk' ? '' : this.open, 0.85]];
    for (const [ring, id, full] of pairs) {
      const at = id === 'gate' ? AT_SAFE : this.world.building.desks.get(id);
      const material = ring.material as THREE.MeshBasicMaterial;
      if (at) {
        if (id === 'gate') ring.position.set(at[0], 0.04, PROPS.safe.y + 0.6);
        else ring.position.set(at[0] + 0.75, 0.04, at[1] + 0.05);
        ring.scale.setScalar(id === 'gate' ? 1.25 : 1.05);
      }
      const want = at ? full : 0;
      if (Math.abs(material.opacity - want) < 0.01) material.opacity = want;
      else {
        material.opacity += (want - material.opacity) * Math.min(1, dt * 12);
        this.wake();
      }
    }
    if (this.hover === 'gate' || this.open === 'gate') {
      this.world.building.wheel.rotation.z -= dt * 0.8;
      this.wake();
    }
  }

  /** Put every label over its owner's head; where two would overlap the farther one shrinks to its sign. */
  private place(tidy: boolean): void {
    const world = this.world;
    if (!world) return;
    const [w, h] = [this.host.clientWidth, this.host.clientHeight];
    const spot = new THREE.Vector3();
    const drawn: { id: string; el: HTMLElement; x: number; y: number; far: number }[] = [];
    for (const [id, el] of this.labels) {
      const owner = id.replace(/^(open|said):/, '');
      const actor = this.actors.get(owner);
      const seat = /^open:/.test(id) ? owner.split(',').map(Number) : null;
      if (actor) spot.set(actor.person.root.position.x, actor.out ? 2 : 1.72, actor.person.root.position.z);
      else if (seat) spot.set(seat[0] + 0.75, 1.3, seat[1]);
      else spot.set(AT_SAFE[0], 2, PROPS.safe.y + 0.5);
      const far = spot.distanceTo(this.camera.position);
      spot.project(this.camera);
      const hide = spot.z > 1 || Math.abs(spot.x) > 1.15 || Math.abs(spot.y) > 1.15 || (this.mode === 'walk' && (far < 0.9 || far > 13 || owner === 'ceo'));
      el.style.visibility = hide ? 'hidden' : 'visible';
      if (hide) continue;
      const [x, y] = [((spot.x + 1) / 2) * w, ((1 - spot.y) / 2) * h];
      el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
      drawn.push({ id, el, x, y, far });
    }
    if (!tidy) return;
    const first = (id: string) => (id.startsWith('said:') ? 3 : id === this.open || id === this.hover ? 2 : id.startsWith('open:') ? 0 : 1);
    drawn.sort((a, b) => first(b.id) - first(a.id) || a.far - b.far);
    const taken: [number, number, number, number][] = [];
    drawn.forEach(({ id, el, x, y, far }, i) => {
      const [lw, lh] = this.sizes.get(id) ?? [0, 0];
      const box: [number, number, number, number] = [x - lw / 2 + 2, y - lh + 2, x + lw / 2 - 2, y - 2];
      const small = first(id) < 2 && (w < 700 || taken.some((t) => box[0] < t[2] && t[0] < box[2] && box[1] < t[3] && t[1] < box[3]) || (this.mode === 'walk' && far > 9));
      if (small) taken.push([x - 11, y - 22, x + 11, y]);
      else taken.push(box);
      if (el.hasAttribute('data-small') !== small) el.toggleAttribute('data-small', small);
      el.style.zIndex = String(drawn.length - i);
    });
  }
}

const MOVES: Record<string, string> = {
  w: 'ahead',
  arrowup: 'ahead',
  s: 'back',
  arrowdown: 'back',
  a: 'left',
  d: 'right',
  arrowleft: 'turnLeft',
  arrowright: 'turnRight',
  q: 'turnLeft',
  e: 'turnRight',
};

/** Part of the way from one angle to another, the short way round. */
function nearer(from: number, to: number, t: number): number {
  const gap = Math.atan2(Math.sin(to - from), Math.cos(to - from));
  return from + gap * t;
}
