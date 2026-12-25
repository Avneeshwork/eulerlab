/**
 * The painted places a drawn film can play in (ADR-257). Each is painted once into a picture
 * of its own and then only moved about, so a detailed place costs no more than a plain one.
 * What lives there, lamps, sparks and dust, is drawn fresh for the moment it is asked for.
 * The middle of the stage is 0, 0, y goes down, and things stand on the ground at 300.
 */

import { dice } from '@/lib/dice';

export type Place = 'street' | 'office' | 'field' | 'court' | 'vault' | 'night';
type G = CanvasRenderingContext2D;
/** Half the width, and the top and bottom, of what must be covered. */
type Room = { x: number; top: number; low: number };

const INK = '#24131a';
/** Where the floor meets the wall: above the ground line, so things stand on the floor. */
const FLOOR = 205;

function box(g: G, fill: string | CanvasGradient, x: number, y: number, w: number, h: number, ink = 6, round = 0): void {
  g.beginPath();
  g.roundRect(x, y, w, h, round);
  g.fillStyle = fill;
  g.fill();
  if (!ink) return;
  g.strokeStyle = INK;
  g.lineWidth = ink;
  g.stroke();
}
function form(g: G, fill: string | CanvasGradient, ink: number, draw: () => void): void {
  g.beginPath();
  draw();
  g.fillStyle = fill;
  g.fill();
  if (!ink) return;
  g.strokeStyle = INK;
  g.lineWidth = ink;
  g.stroke();
}
function fall(g: G, y0: number, y1: number, ...stops: string[]): CanvasGradient {
  const paint = g.createLinearGradient(0, y0, 0, y1);
  stops.forEach((stop, i) => paint.addColorStop(i / (stops.length - 1), stop));
  return paint;
}
function glow(g: G, x: number, y: number, r: number, color: string, strength = 1): void {
  const paint = g.createRadialGradient(x, y, 0, x, y, r);
  paint.addColorStop(0, `rgba(${color},${strength})`);
  paint.addColorStop(1, `rgba(${color},0)`);
  g.fillStyle = paint;
  g.fillRect(x - r, y - r, r * 2, r * 2);
}
function sign(g: G, text: string, x: number, y: number, w: number, h: number, fill: string, ink = '#fff6e0'): void {
  box(g, fill, x, y, w, h, 7, 8);
  g.fillStyle = ink;
  g.font = `900 ${h * 0.6}px "Arial Black", Inter, sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(text, x + w / 2, y + h / 2 + 3, w - 24);
}
/** A blue window with bars, the light falling on its shutters. */
function windowed(g: G, x: number, y: number, w: number, h: number): void {
  box(g, '#8a4a25', x - 14, y - 14, w + 28, h + 28);
  box(g, fall(g, y, y + h, '#9cc3e6', '#274f9b'), x, y, w, h, 5);
  for (let i = 1; i < 6; i += 1) box(g, '#1d3a78', x + (i * w) / 6 - 4, y, 8, h, 0);
  box(g, '#1d3a78', x, y + h / 2 - 5, w, 10, 0);
  box(g, '#c57a3f', x - 26, y + h + 12, w + 52, 20, 5);
}
function floor(g: G, room: Room, ...stops: string[]): void {
  box(g, fall(g, FLOOR, room.low, ...stops), -room.x, FLOOR, room.x * 2, room.low - FLOOR, 0);
}

function street(g: G, room: Room): void {
  box(g, fall(g, room.top, -350, '#4f9ede', '#cfe8f2'), -room.x, room.top, room.x * 2, 700, 0);
  const some = dice(7);
  for (let x = -room.x; x < room.x + 200; x += 130) {
    g.fillStyle = some() > 0.5 ? '#4c8a55' : '#3c7549';
    g.beginPath();
    g.arc(x, -470 + some() * 60, 110 + some() * 40, 0, Math.PI * 2);
    g.fill();
  }
  // The long wall, its flat roof and the ledge under it.
  box(g, fall(g, -470, FLOOR, '#f3d9a4', '#e2a860', '#b8713a'), -room.x - 20, -470, room.x * 2 + 40, FLOOR + 470);
  box(g, '#f8ecd2', -room.x - 20, -500, room.x * 2 + 40, 46);
  box(g, '#a34a2a', -room.x - 20, -454, room.x * 2 + 40, 16, 5);
  box(g, '#8d4a2b', -room.x - 20, 130, room.x * 2 + 40, FLOOR - 130, 5);
  for (let left = -1800; left < room.x; left += 1000) {
    windowed(g, left + 1420 - 1000, -330, 190, 260);
    // A shop with its shutter up.
    const x = left + 860;
    box(g, '#5b3222', x, -190, 330, FLOOR + 190);
    box(g, fall(g, -190, 60, '#2c1814', '#6d4027'), x + 16, -174, 298, 250, 4);
    for (let row = 0; row < 2; row += 1) {
      box(g, '#c58a4f', x + 16, -80 + row * 90, 298, 12, 3);
      for (let i = 0; i < 6; i += 1) box(g, ['#d9482f', '#f5b52e', '#2f9a63', '#f3ead7'][Math.floor(some() * 4)], x + 32 + i * 46, -122 + row * 90, 32, 42, 3, 6);
    }
    box(g, '#2f7f7a', x - 12, 70, 354, FLOOR - 70, 6, 6);
    for (let i = 0; i < 8; i += 1) {
      form(g, i % 2 ? '#fff3dc' : '#d9482f', 5, () => {
        g.moveTo(x - 24 + i * 47, -250);
        g.lineTo(x + 23 + i * 47, -250);
        g.lineTo(x + 26 + i * 48.5, -186);
        g.arc(x + 2 + i * 48, -186, 24, 0, Math.PI);
        g.closePath();
      });
    }
    const tea = left === -800;
    sign(g, tea ? 'CHAI' : 'KIRANA', x + 10, -350, 310, 84, tea ? '#1f7a55' : '#c33d28');
    // A white pillar between house and shop.
    box(g, fall(g, -440, FLOOR, '#fffaf0', '#d8c6a6'), left + 720, -438, 74, FLOOR + 438);
    box(g, 'rgba(120,70,40,0.22)', left + 772, -438, 22, FLOOR + 438, 0);
    box(g, '#efe0c0', left + 700, 150, 114, FLOOR - 140, 6, 4);
  }
  floor(g, room, '#d9a766', '#e8c58d', '#c08a4d');
  for (let i = 0; i < 46; i += 1) {
    g.fillStyle = i % 3 ? 'rgba(120,70,30,0.3)' : 'rgba(255,240,205,0.5)';
    g.beginPath();
    g.ellipse((some() - 0.5) * 2 * room.x, FLOOR + 24 + some() * (room.low - FLOOR), 8 + some() * 26, 3 + some() * 5, 0, 0, Math.PI * 2);
    g.fill();
  }
  box(g, 'rgba(70,30,10,0.32)', -room.x, FLOOR, room.x * 2, 20, 0);
}

function office(g: G, room: Room): void {
  box(g, fall(g, room.top, -30, '#cfd6cc', '#f1ead6'), -room.x, room.top, room.x * 2, -room.top, 0);
  box(g, fall(g, -30, FLOOR, '#4f8f80', '#2f665c'), -room.x - 20, -30, room.x * 2 + 40, FLOOR + 40);
  box(g, '#8a4a25', -room.x - 20, -40, room.x * 2 + 40, 16, 5);
  const some = dice(19);
  for (let left = -1500; left < room.x; left += 1000) {
    windowed(g, left + 1080, -430, 230, 280);
    g.fillStyle = 'rgba(255,250,220,0.28)';
    g.beginPath();
    g.moveTo(left + 1080, -150);
    g.lineTo(left + 1310, -150);
    g.lineTo(left + 1560, room.low);
    g.lineTo(left + 1180, room.low);
    g.fill();
    // Shelves of files tied with red tape.
    for (const y of [-430, -260]) {
      box(g, '#8a5630', left + 1420, y + 110, 420, 18, 5);
      let x = left + 1432;
      while (x < left + 1800) {
        const [wide, tall] = [30 + some() * 26, 70 + some() * 34];
        box(g, ['#efe2c4', '#d9c08c', '#c9a26a', '#b9d0c4'][Math.floor(some() * 4)], x, y + 110 - tall, wide, tall, 4, 3);
        box(g, '#c33d28', x + 3, y + 110 - tall * 0.5, wide - 6, 7, 0);
        x += wide + 3;
      }
    }
    // A steel cupboard.
    box(g, fall(g, -120, FLOOR, '#9fb0b5', '#6c7d84'), left + 1880, -170, 190, FLOOR + 176, 7, 6);
    box(g, 'rgba(0,0,0,0)', left + 1974, -170, 1, FLOOR + 176, 5);
    box(g, INK, left + 1956, 0, 8, 40, 0, 4);
    box(g, INK, left + 1986, 0, 8, 40, 0, 4);
  }
  form(g, '#fffaf0', 8, () => g.arc(-30, -480, 58, 0, Math.PI * 2));
  form(g, 'rgba(0,0,0,0)', 7, () => {
    g.moveTo(-30, -520);
    g.lineTo(-30, -480);
    g.lineTo(-4, -466);
  });
  floor(g, room, '#cdbb93', '#efe3c4', '#d8c59a');
  g.strokeStyle = 'rgba(120,90,50,0.4)';
  g.lineWidth = 4;
  for (let i = -16; i <= 16; i += 1) {
    g.beginPath();
    g.moveTo(i * 95, FLOOR);
    g.lineTo(i * 330, room.low);
    g.stroke();
  }
  for (let i = 1, y = FLOOR; y < room.low; i += 1) {
    y += 16 + i * i * 7;
    g.beginPath();
    g.moveTo(-room.x, y);
    g.lineTo(room.x, y);
    g.stroke();
  }
  box(g, 'rgba(50,30,10,0.3)', -room.x, FLOOR, room.x * 2, 18, 0);
}

function field(g: G, room: Room): void {
  box(g, fall(g, room.top, 120, '#3f8fdc', '#8cc5ee', '#fbe9c0'), -room.x, room.top, room.x * 2, 200 - room.top, 0);
  const some = dice(31);
  glow(g, room.x * 0.42, -430, 330, '255,240,180', 0.9);
  form(g, '#fff2b8', 0, () => g.arc(room.x * 0.42, -430, 62, 0, Math.PI * 2));
  for (const [x, y, size] of [[-420, -560, 1], [120, -700, 0.8], [-900, -430, 1.2], [760, -600, 1.1], [-160, -360, 0.6]]) {
    g.fillStyle = 'rgba(255,255,255,0.88)';
    for (const [dx, dy, r] of [[-70, 10, 42], [-20, -14, 58], [45, -4, 48], [90, 14, 32]]) {
      g.beginPath();
      g.arc(x + dx * size, y + dy * size, r * size, 0, Math.PI * 2);
      g.fill();
    }
  }
  form(g, '#7fb08a', 0, () => {
    g.moveTo(-room.x, 60);
    for (let x = -room.x; x <= room.x; x += 60) g.lineTo(x, 20 + Math.sin(x / 210) * 46);
    g.lineTo(room.x, FLOOR);
    g.lineTo(-room.x, FLOOR);
  });
  for (let x = -room.x; x < room.x + 100; x += 105) {
    const r = 58 + some() * 42;
    box(g, '#6b4226', x - 8, 110, 16, 90, 4);
    form(g, some() > 0.5 ? '#3f8a4a' : '#55a052', 5, () => g.arc(x, 90 - r * 0.4, r, 0, Math.PI * 2));
  }
  for (const [x, wall] of [[-760, '#f3d9a4'], [-330, '#fffaf0'], [420, '#f0b58a'], [900, '#fffaf0']] as const) {
    box(g, wall, x, 78, 150, FLOOR - 70, 5);
    form(g, '#b8482e', 5, () => {
      g.moveTo(x - 24, 84);
      g.lineTo(x + 75, 12);
      g.lineTo(x + 174, 84);
      g.closePath();
    });
    box(g, '#2f5f9e', x + 54, 130, 42, FLOOR - 126, 4);
  }
  floor(g, room, '#8bbf4d', '#5c9a3a', '#3f7a2e');
  // Rows of young crop, closer together the further off they are.
  for (let i = 0, y = FLOOR + 12; y < room.low; i += 1) {
    const size = 0.35 + (y - FLOOR) / 420;
    g.strokeStyle = i % 2 ? '#2f6b28' : '#a8d65c';
    g.lineWidth = 5 * size;
    for (let x = -room.x + (i % 2) * 30; x < room.x; x += 62 * size) {
      g.beginPath();
      g.moveTo(x - 11 * size, y - 15 * size);
      g.lineTo(x, y);
      g.lineTo(x + 11 * size, y - 15 * size);
      g.stroke();
    }
    y += 34 * size;
  }
  form(g, fall(g, FLOOR, room.low, '#e2bd7f', '#c9965a'), 0, () => g.ellipse(0, 330, room.x * 1.02, 66, 0, 0, Math.PI * 2));
}

const GILT = ['#7a4a10', '#f6cf63', '#a86c18'];
const gilt = (g: G, x: number, w: number) => {
  const paint = g.createLinearGradient(x, 0, x + w, 0);
  GILT.forEach((stop, i) => paint.addColorStop(i / 2, stop));
  return paint;
};
/** A hall: a scalloped golden arch on pillars, its light behind whoever stands in it. */
function hall(g: G, room: Room, [dark, wall, inner]: string[], light: string): void {
  box(g, fall(g, room.top, FLOOR, dark, wall), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  g.strokeStyle = 'rgba(240,194,90,0.13)';
  g.lineWidth = 3;
  for (let x = -room.x; x < room.x; x += 90) {
    for (let y = room.top; y < FLOOR; y += 90) {
      g.beginPath();
      g.moveTo(x + 45, y + 12);
      g.quadraticCurveTo(x + 72, y + 45, x + 45, y + 78);
      g.quadraticCurveTo(x + 18, y + 45, x + 45, y + 12);
      g.stroke();
    }
  }
  const half = room.x > 900 ? 760 : 440;
  const spring = -330;
  const arch = (grow: number) => {
    g.moveTo(-half - grow, FLOOR);
    g.lineTo(-half - grow, spring);
    const scallops = 9;
    for (let i = 0; i < scallops; i += 1) {
      const [a, b] = [Math.PI - (i * Math.PI) / scallops, Math.PI - ((i + 1) * Math.PI) / scallops];
      const mid = (a + b) / 2;
      const high = 330;
      g.quadraticCurveTo(Math.cos(mid) * (half + grow) * 1.1, spring - Math.sin(mid) * (high + grow) * 1.13, Math.cos(b) * (half + grow), spring - Math.sin(b) * (high + grow));
    }
    g.lineTo(half + grow, FLOOR);
    g.closePath();
  };
  form(g, '#e9b341', 7, () => arch(26));
  form(g, '#7a1f2b', 5, () => arch(10));
  form(g, fall(g, spring - 330, FLOOR, dark, inner), 6, () => arch(0));
  glow(g, 0, -160, 520, light, 0.6);
  for (const r of [330, 235]) {
    g.fillStyle = `rgba(${light},0.13)`;
    g.beginPath();
    g.arc(0, -160, r, 0, Math.PI * 2);
    g.fill();
  }
  // Curtains, tied back.
  for (const s of [-1, 1]) {
    form(g, '#8e1f33', 6, () => {
      g.moveTo(s * half, spring - 60);
      g.quadraticCurveTo(s * (half - 190), spring - 10, s * (half - 60), -70);
      g.quadraticCurveTo(s * (half - 96), 60, s * (half - 80), FLOOR);
      g.lineTo(s * half, FLOOR);
      g.closePath();
    });
    for (const deep of [34, 62]) {
      g.strokeStyle = 'rgba(40,4,14,0.5)';
      g.lineWidth = 5;
      g.beginPath();
      g.moveTo(s * half, spring - 30);
      g.quadraticCurveTo(s * (half - deep * 2), spring + 40, s * (half - deep * 0.7), -70);
      g.lineTo(s * (half - deep), FLOOR);
      g.stroke();
    }
    box(g, '#eeb53a', s * (half - 34) - 40, -84, 80, 24, 5, 10);
    const x = s * (half + 62) - 44;
    box(g, gilt(g, x, 88), x, -560, 88, FLOOR + 560, 7);
    for (const y of [-600, -330, 150]) box(g, gilt(g, x - 18, 124), x - 18, y, 124, y === 150 ? FLOOR - 130 : 40, 7, 8);
    for (let y = -270; y < 130; y += 34) {
      g.strokeStyle = 'rgba(70,34,4,0.55)';
      g.lineWidth = 5;
      g.beginPath();
      g.moveTo(x + 6, y + 26);
      g.lineTo(x + 82, y);
      g.stroke();
    }
  }
}
function carpet(g: G, room: Room, near: string, far: string): void {
  floor(g, room, far, near, '#0d0306');
  box(g, '#e9b341', -room.x, FLOOR - 4, room.x * 2, 9, 0);
  for (const [r, color] of [[1, 'rgba(240,194,90,0.75)'], [0.93, near], [0.84, 'rgba(240,194,90,0.4)'], [0.79, far]] as const) {
    g.fillStyle = color;
    g.beginPath();
    g.ellipse(0, 330, room.x * 0.8 * r, 96 * r, 0, 0, Math.PI * 2);
    g.fill();
  }
}

const court = (g: G, room: Room) => {
  hall(g, room, ['#1c060d', '#4a1220', '#6b3a1c'], '255,206,120');
  carpet(g, room, '#5a1322', '#7c1f2c');
};
const vault = (g: G, room: Room) => {
  hall(g, room, ['#120a04', '#38220c', '#744a16'], '255,214,120');
  const some = dice(5);
  // Heaps of gold along the wall.
  for (const middle of [-0.62, -0.18, 0.3, 0.7]) {
    const [x, r] = [middle * room.x, 120 + some() * 60];
    for (let i = 0; i < 90; i += 1) {
      const [u, v] = [some() * 2 - 1, some()];
      const y = FLOOR + 14 - v * (1 - Math.abs(u)) * r * 0.8;
      form(g, v > 0.6 ? '#ffe08a' : '#dd9f2c', 2.5, () => g.ellipse(x + u * r, y, 13, 7, some() - 0.5, 0, Math.PI * 2));
    }
  }
  carpet(g, room, '#3a2c10', '#574316');
};
function night(g: G, room: Room): void {
  box(g, fall(g, room.top, FLOOR, '#0b0620', '#2a1150', '#8a2f4a', '#e07b3c'), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  const some = dice(11);
  for (let i = 0; i < 120; i += 1) {
    g.fillStyle = `rgba(255,240,210,${0.25 + some() * 0.6})`;
    g.beginPath();
    g.arc((some() - 0.5) * 2 * room.x, room.top + some() * 760, 1.5 + some() * 3, 0, Math.PI * 2);
    g.fill();
  }
  const moon = room.x * 0.4;
  glow(g, moon, -470, 330, '255,220,180', 0.55);
  form(g, '#ffeccb', 0, () => g.arc(moon, -470, 84, 0, Math.PI * 2));
  g.fillStyle = 'rgba(214,170,130,0.5)';
  for (const [x, y, r] of [[-26, -12, 17], [22, 26, 12], [16, -36, 9]]) {
    g.beginPath();
    g.arc(moon + x, -470 + y, r, 0, Math.PI * 2);
    g.fill();
  }
  // Two rows of palaces, the far one paler.
  for (const [color, up, step, lamp] of [['#4b1c4d', 60, 210, 0], ['#210a26', 0, 290, 1]] as const) {
    for (let x = -room.x - 60; x < room.x + 100; x += step) {
      const [wide, tall] = [step * 0.62, 150 + some() * 150 + up];
      g.fillStyle = color;
      g.fillRect(x, FLOOR - tall, wide, tall);
      g.fillRect(x - 40, FLOOR - tall * 0.55, step, tall);
      g.beginPath();
      g.moveTo(x - 8, FLOOR - tall);
      g.bezierCurveTo(x - 34, FLOOR - tall - 76, x + wide * 0.36, FLOOR - tall - 84, x + wide / 2, FLOOR - tall - 148);
      g.bezierCurveTo(x + wide * 0.64, FLOOR - tall - 84, x + wide + 34, FLOOR - tall - 76, x + wide + 8, FLOOR - tall);
      g.fill();
      if (lamp) for (let i = 0; i < 3; i += 1) box(g, '#ffc55a', x + 26 + i * 48, FLOOR - tall + 40, 20, 36, 0, 10);
    }
  }
  floor(g, room, '#5a1c24', '#33101c', '#12040b');
  box(g, '#e9b341', -room.x, FLOOR - 4, room.x * 2, 8, 0);
  g.strokeStyle = 'rgba(240,170,90,0.2)';
  g.lineWidth = 4;
  for (let i = -14; i <= 14; i += 1) {
    g.beginPath();
    g.moveTo(i * 110, FLOOR);
    g.lineTo(i * 330, room.low);
    g.stroke();
  }
}

const PAINT: Record<Place, (g: G, room: Room) => void> = { street, office, field, court, vault, night };
const SUNNY: Place[] = ['street', 'office', 'field'];

export class Backdrop {
  private readonly done = new Map<Place, HTMLCanvasElement>();
  private readonly room: Room;
  private readonly fine: number;

  /** `middle` is how far down the picture the middle of the stage is; `size` as the film's. */
  constructor(private readonly w: number, private readonly h: number, private readonly middle: number, size: number) {
    // More than fits, so the camera can move.
    this.room = { x: w * 0.72, top: -middle - h * 0.12, low: h - middle + h * 0.12 };
    this.fine = Math.min(1, size);
  }

  private painted(place: Place): HTMLCanvasElement {
    const ready = this.done.get(place);
    if (ready) return ready;
    const { room, fine } = this;
    const sheet = () => {
      const canvas = document.createElement('canvas');
      canvas.width = Math.ceil(room.x * 2 * fine);
      canvas.height = Math.ceil((room.low - room.top) * fine);
      return [canvas, canvas.getContext('2d')!] as const;
    };
    const [sharp, g] = sheet();
    g.scale(fine, fine);
    g.translate(room.x, -room.top);
    g.lineJoin = 'round';
    PAINT[place](g, room);
    // A little out of focus, so the eye stays with whoever is in front.
    const [soft, out] = sheet();
    out.filter = `blur(${3.2 * fine}px)`;
    out.drawImage(sharp, 0, 0);
    sharp.width = 1;
    this.done.set(place, soft);
    return soft;
  }

  /** The place, with the middle of the stage at 0, 0. */
  draw(g: G, place: Place, time: number): void {
    const { room } = this;
    g.drawImage(this.painted(place), -room.x, room.top, room.x * 2, room.low - room.top);
    if (SUNNY.includes(place)) return;
    // Lamps along the front of the floor, each flame with a flicker of its own.
    const half = room.x > 900 ? 860 : 470;
    for (const x of [-half, -half * 0.82, half * 0.82, half]) {
      const lick = Math.sin(time * 11 + x) * 0.5 + Math.sin(time * 17.3 + x * 2) * 0.5;
      const y = 372;
      glow(g, x, y - 34, 150 + lick * 14, '255,170,70', 0.55);
      form(g, '#ffb03a', 0, () => {
        g.moveTo(x - 13, y - 14);
        g.quadraticCurveTo(x - 17, y - 36, x + lick * 5, y - 66 - lick * 7);
        g.quadraticCurveTo(x + 17, y - 36, x + 13, y - 14);
      });
      form(g, '#fff3c0', 0, () => g.ellipse(x, y - 24, 6, 14 + lick * 2, 0, 0, Math.PI * 2));
      form(g, '#a5522a', 5, () => {
        g.moveTo(x - 40, y - 16);
        g.quadraticCurveTo(x, y + 34, x + 40, y - 16);
        g.closePath();
      });
    }
  }

  /** What hangs in the air before everything: dust or sparks, and darker corners. */
  light(g: G, place: Place, time: number): void {
    const { w, h } = this;
    const sunny = SUNNY.includes(place);
    const some = dice(3);
    for (let i = 0; i < (sunny ? 14 : 34); i += 1) {
      const [x, y, pace, r] = [some() * w, some() * h, 20 + some() * 50, 1.5 + some() * (sunny ? 3 : 4)];
      const up = (((y - time * pace) % h) + h) % h;
      const near = 0.35 + 0.35 * Math.sin(time * (1 + pace / 30) + i);
      g.fillStyle = sunny ? `rgba(255,250,225,${near * 0.6})` : `rgba(255,${170 + (i % 4) * 18},80,${near})`;
      g.beginPath();
      g.arc(x + Math.sin(time * 0.7 + i) * 24, up, r, 0, Math.PI * 2);
      g.fill();
    }
    const edge = g.createRadialGradient(w / 2, this.middle, Math.min(w, h) * 0.42, w / 2, this.middle, Math.hypot(w, h) * 0.56);
    edge.addColorStop(0, 'rgba(0,0,0,0)');
    edge.addColorStop(1, sunny ? 'rgba(50,18,10,0.5)' : 'rgba(6,0,6,0.78)');
    g.fillStyle = edge;
    g.fillRect(0, 0, w, h);
  }

  dispose(): void {
    for (const canvas of this.done.values()) canvas.width = 1;
    this.done.clear();
  }
}
