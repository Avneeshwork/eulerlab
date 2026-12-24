/**
 * The office floor plan (ADR-246): where each room, desk, wall, door and piece of
 * furniture stands. The 3D scene draws from it and `walk.ts` finds paths through it, so
 * nobody walks through a wall you can see. Pure numbers, so the plan can be tested.
 *
 * `x` runs along the back wall, `y` from the back wall to the front. One unit is about a metre.
 */

export const FLOOR = { x: 24, y: 15 };
/** How high the outer walls are, and the low walls and glass between rooms. */
export const WALL = 3;
export const LOW = 0.95;

export type Point = [number, number];
export type Area = { x: number; y: number; w: number; d: number };

/** The rooms of `config/org.yaml`, plus the four that no agent sits in. */
export const ROOMS: Record<string, Area> = {
  you: { x: 0, y: 0, w: 5.2, d: 4.6 },
  front: { x: 5.2, y: 0, w: 11.6, d: 4.6 },
  meeting: { x: 16.8, y: 0, w: 7.2, d: 4.6 },
  research: { x: 0, y: 5.5, w: 13.6, d: 4.2 },
  checking: { x: 13.6, y: 5.5, w: 3.6, d: 4.2 },
  gate: { x: 17.2, y: 5.5, w: 3.2, d: 4.2 },
  risk: { x: 20.4, y: 5.5, w: 3.6, d: 4.2 },
  operations: { x: 0, y: 10.6, w: 9.6, d: 4.4 },
  cafe: { x: 9.6, y: 10.6, w: 7, d: 4.4 },
  portfolio: { x: 16.6, y: 10.6, w: 7.4, d: 4.4 },
};

/** The middle of each door in a room's low back wall. The rooms on the back wall are open in front. */
export const DOORS: Record<string, number> = {
  research: 6.8,
  checking: 14.15,
  gate: 19.85,
  risk: 20.95,
  operations: 4.8,
  cafe: 13.25,
  portfolio: 20.3,
};
export const DOOR = 0.96;

export const DESK = { w: 1.5, d: 0.75, h: 0.75 };

/** Standing furniture. A walker goes round every one of these. */
export const PROPS = {
  safe: { x: 17.5, y: 6, w: 1.8, d: 1.15 },
  table: { x: 18.5, y: 1.95, w: 3.5, d: 1.1 },
  chairsBack: { x: 18.75, y: 1.2, w: 3, d: 0.6 },
  chairsFront: { x: 18.75, y: 3.2, w: 3, d: 0.6 },
  counter: { x: 10.2, y: 10.95, w: 2.5, d: 0.7 },
  sofa: { x: 13.9, y: 11.4, w: 2.3, d: 1 },
  low: { x: 14.35, y: 13, w: 1.4, d: 0.7 },
  books: { x: 0.08, y: 1.3, w: 0.36, d: 2 },
  shelf: { x: 0.08, y: 8.1, w: 0.36, d: 1.5 },
  rack: { x: 0.1, y: 10.72, w: 0.7, d: 0.75 },
} satisfies Record<string, Area>;

/** Plants: the corner of the pot, and how tall. */
export const PLANTS: [number, number, number][] = [
  [0.3, 0.3, 1.2],
  [23.3, 0.35, 1.25],
  [16, 11, 1],
  [9.85, 12.3, 0.95],
  [23.3, 14.2, 0.95],
  [23.3, 8.9, 1],
  [12.9, 9, 0.9],
];

/** Where the `i`-th of `n` desks of a room stands: its far corner, spread evenly. */
export function deskAt(room: Area, i: number, n: number): Point {
  const pitch = room.w / n;
  return [room.x + pitch * (i + 0.5) - DESK.w / 2, room.y + 1.75];
}
/** Your own desk's corner. */
export const YOURS: Point = [2, 1.75];

/** Around a desk: where its owner sits, stands up, and where a visitor stops. */
export function spots([x, y]: Point): { seat: Point; up: Point; visitor: Point } {
  return { seat: [x + 0.77, y - 0.3], up: [x + 1.62, y - 0.45], visitor: [x + 0.75, y + DESK.d + 0.5] };
}

/** Everything on the floor that cannot be walked through, for desks at these corners. */
export function blocks(desks: Point[]): Area[] {
  const walls: Area[] = [];
  for (const [id, { x, y, w, d }] of Object.entries(ROOMS)) {
    if (x > 0) walls.push({ x: x - 0.03, y, w: 0.06, d });
    if (y === 0) continue;
    const door = DOORS[id];
    walls.push({ x, y: y - 0.05, w: door - DOOR / 2 - x, d: 0.1 });
    walls.push({ x: door + DOOR / 2, y: y - 0.05, w: x + w - door - DOOR / 2, d: 0.1 });
  }
  return [
    ...walls,
    ...Object.values(PROPS),
    ...PLANTS.map(([x, y]) => ({ x, y, w: 0.5, d: 0.5 })),
    ...desks.map(([x, y]) => ({ x, y, w: DESK.w, d: DESK.d })),
    ...desks.map(([x, y]) => ({ x: x + 0.45, y: y - 0.72, w: 0.64, d: 0.72 })),
  ];
}

/** A few looks, so a desk's owner is the same person every time you see them. */
export function look(name: string): { hair: number; skin: number; shirt: number } {
  let sum = 7;
  for (const c of name) sum = (sum * 33 + c.charCodeAt(0)) % 9973;
  return { hair: sum % 6, skin: Math.floor(sum / 6) % 4, shirt: Math.floor(sum / 24) % 5 };
}

/** Whether it is dark outside the office windows at this moment, in IST. */
export function night(clock: string): boolean {
  const hour = Number(clock.slice(0, 2));
  return hour < 6 || hour >= 19;
}
