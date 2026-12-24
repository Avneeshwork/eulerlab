/**
 * The office floor in space (ADR-245): where each room, desk and wall stands, and how a
 * point on the floor lands on the screen. Pure numbers, so the plan can be tested: no
 * desk outside its room, no two rooms on the same boards.
 *
 * `x` runs down to the right, `y` down to the left, `z` up. One unit is about a metre.
 */

export const UNIT = 46;
export const FLOOR = { x: 24, y: 15 };
export const WALL = 2.5;

export type Point = [number, number];

/** A point in the office, on the screen. The far corner of the floor is (0, 0). */
export function iso(x: number, y: number, z = 0): Point {
  return [(x - y) * UNIT * 0.866, (x + y) * UNIT * 0.5 - z * UNIT];
}

export function path(...points: Point[]): string {
  return `${points.map(([a, b], i) => `${i ? 'L' : 'M'}${a.toFixed(1)} ${b.toFixed(1)}`).join('')}Z`;
}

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

export const DESK = { w: 1.5, d: 0.75, h: 0.75 };

/** Where the `i`-th of `n` desks of a room stands: its far corner, spread evenly. */
export function deskAt(room: Area, i: number, n: number): Point {
  const pitch = room.w / n;
  return [room.x + pitch * (i + 0.5) - DESK.w / 2, room.y + 1.75];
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
