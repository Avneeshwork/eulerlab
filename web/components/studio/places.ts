/**
 * The painted places a drawn film can play in (ADR-257). Each is painted once into a picture
 * of its own and then only moved about, so a detailed place costs no more than a plain one.
 * What lives there, prices on the screens and dust in the light, is drawn fresh for the moment it is asked for.
 * The middle of the stage is 0, 0, y goes down, and things stand on the ground at 300.
 */

import { dice } from '@/lib/dice';

export type Place = 'desk' | 'class' | 'city' | 'library' | 'hall' | 'tower';
type G = CanvasRenderingContext2D;
/** Half the width, and the top and bottom, of what must be covered. */
type Room = { x: number; top: number; low: number };

const INK = '#16203a';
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
function floor(g: G, room: Room, ...stops: string[]): void {
  box(g, fall(g, FLOOR, room.low, ...stops), -room.x, FLOOR, room.x * 2, room.low - FLOOR, 0);
}

/** Where screens hang, for their prices to move on: the same places are painted dark first. */
type Screen = [x: number, y: number, w: number, h: number];
const sized = (room: Room) => room.x > 900;
/** The trader's wall of screens, and the ones on the desks. */
const deskScreens = (room: Room): Screen[] => {
  const some: Screen[] = [[-400, -330, 250, 170], [-120, -330, 250, 170], [160, -330, 250, 170]];
  if (sized(room)) some.push([-980, -330, 250, 170], [-690, -330, 250, 170], [450, -330, 250, 170], [740, -330, 250, 170]);
  for (let x = -room.x + 40; x < room.x; x += 270) some.push([x, -20, 118, 82], [x + 124, -20, 118, 82]);
  return some;
};
const towerScreens = (room: Room): Screen[] => (sized(room) ? [[-1010, 10, 190, 120], [-800, 10, 190, 120], [620, 10, 190, 120], [830, 10, 190, 120]] : [[-560, 20, 170, 110], [-380, 20, 170, 110], [330, 20, 170, 110], [510, 20, 170, 110]]);

/** Prices on a screen, as a line or as candles, moving on as time passes. Made up, and no name on them. */
function prices(g: G, [x, y, w, h]: Screen, nth: number, time: number, up: string, down: string): void {
  const step = 13;
  const count = Math.floor((w - 20) / step);
  const gone = time * 1.6 + nth * 31;
  const at = (i: number) => {
    const v = Math.floor(gone) + i;
    return 0.5 + 0.2 * Math.sin(v * 0.42 + nth) + 0.13 * Math.sin(v * 1.13 + nth * 2) + 0.08 * Math.sin(v * 2.7);
  };
  g.save();
  g.beginPath();
  g.rect(x + 6, y + 6, w - 12, h - 12);
  g.clip();
  g.translate(-(gone % 1) * step, 0);
  if (nth % 2) {
    g.strokeStyle = nth % 4 === 1 ? up : '#5db4ff';
    g.lineWidth = 4;
    g.lineJoin = 'round';
    g.beginPath();
    for (let i = 0; i <= count + 1; i += 1) g.lineTo(x + 10 + i * step, y + h * (1 - at(i)));
    g.stroke();
  } else {
    for (let i = 0; i <= count + 1; i += 1) {
      const [a, b] = [at(i), at(i + 1)];
      g.fillStyle = b >= a ? up : down;
      const top = y + h * (1 - Math.max(a, b));
      const tall = Math.max(5, h * Math.abs(a - b));
      g.fillRect(x + 10 + i * step, top, 8, tall);
      g.fillRect(x + 13 + i * step, top - 7, 2, tall + 14);
    }
  }
  g.restore();
}
/** A lit band where ups and downs run past. */
function ticker(g: G, room: Room, y: number, tall: number, time: number): void {
  const step = 150;
  const slide = (time * 90) % step;
  const first = Math.floor((time * 90) / step);
  for (let i = -1; i < (room.x * 2) / step + 1; i += 1) {
    const x = -room.x + i * step - slide;
    const up = Math.sin((first + i) * 2.3) > -0.2;
    g.fillStyle = up ? '#3ee08f' : '#ff6a5c';
    const [m, r] = [y + tall / 2, tall * 0.24];
    g.beginPath();
    g.moveTo(x - r, m + (up ? r : -r) * 0.8);
    g.lineTo(x + r, m + (up ? r : -r) * 0.8);
    g.lineTo(x, m - (up ? r : -r));
    g.closePath();
    g.fill();
    g.fillRect(x + r * 1.8, m - 4, 34 + ((first + i) & 3) * 14, 8);
  }
}
/** Tall buildings with lit windows, from `x0` to `x1`, standing on `foot`. */
function towers(g: G, [x0, x1]: [number, number], foot: number, seed: number, colors: string[], panes: string, [low, high]: [number, number], ink: number, lit: number): void {
  const some = dice(seed);
  for (let x = x0; x < x1; ) {
    const [wide, tall] = [80 + some() * 80, low + some() * (high - low)];
    box(g, colors[Math.floor(some() * colors.length)], x, foot - tall, wide, tall, ink);
    if (some() > 0.6) box(g, colors[0], x + wide / 2 - 4, foot - tall - 60, 8, 60, 0);
    g.fillStyle = panes;
    for (let wx = x + 13; wx < x + wide - 18; wx += 22) {
      for (let wy = foot - tall + 18; wy < foot - 24; wy += 30) if (some() < lit) g.fillRect(wx, wy, 12, 17);
    }
    x += wide + some() * 14;
  }
}
/** Books side by side on a shelf, some leaning. */
function books(g: G, x0: number, x1: number, foot: number, tall: number, some: () => number, colors: string[], ink: number): void {
  for (let x = x0; x < x1 - 14; ) {
    const [wide, high] = [13 + some() * 17, tall * (0.66 + some() * 0.3)];
    if (some() < 0.07) {
      x += wide * 1.6;
      continue;
    }
    if (x + wide > x1) break;
    box(g, colors[Math.floor(some() * colors.length)], x, foot - high, wide, high, ink, 2);
    box(g, 'rgba(255,225,160,0.6)', x + 3, foot - high * 0.8, wide - 6, 3, 0);
    x += wide + 1;
  }
}
/** Chalk on a board: axes with a curve, a bell, candles and a sum. */
function chalk(g: G, x: number, y: number, w: number, h: number, color: string): void {
  g.save();
  g.strokeStyle = color;
  g.fillStyle = color;
  g.lineWidth = 4;
  g.lineCap = 'round';
  const line = (draw: () => void) => {
    g.beginPath();
    draw();
    g.stroke();
  };
  line(() => {
    g.moveTo(x + w * 0.06, y + h * 0.16);
    g.lineTo(x + w * 0.06, y + h * 0.84);
    g.lineTo(x + w * 0.4, y + h * 0.84);
  });
  line(() => [0.74, 0.62, 0.68, 0.45, 0.52, 0.34, 0.24].forEach((v, i) => g.lineTo(x + w * (0.09 + i * 0.048), y + h * v)));
  line(() => {
    for (let i = 0; i <= 40; i += 1) g.lineTo(x + w * (0.6 + i * 0.0085), y + h * (0.8 - 0.5 * Math.exp(-(((i - 20) / 8) ** 2))));
  });
  line(() => {
    g.moveTo(x + w * 0.58, y + h * 0.81);
    g.lineTo(x + w * 0.96, y + h * 0.81);
  });
  g.font = `italic 600 ${h * 0.12}px Georgia, serif`;
  g.textAlign = 'left';
  g.textBaseline = 'middle';
  g.fillText('E = Σ p · x', x + w * 0.6, y + h * 0.16);
  [0.5, 0.36, 0.44, 0.28].forEach((v, i) => {
    g.strokeRect(x + w * (0.44 + i * 0.03), y + h * v, w * 0.016, h * 0.2);
  });
  g.restore();
}

function desk(g: G, room: Room): void {
  box(g, fall(g, room.top, FLOOR, '#b9d3ea', '#e6f0f7', '#cfdfea'), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  // A long window over the city, above the screens.
  box(g, fall(g, room.top, -420, '#5aa7e8', '#cfeaf8'), -room.x, room.top, room.x * 2, -440 - room.top, 7);
  towers(g, [-room.x, room.x], -440, 23, ['#7fa6c8', '#93b8d6', '#6d95ba'], 'rgba(255,255,255,0.5)', [70, 260], 0, 0.8);
  for (let x = -room.x; x < room.x; x += 260) box(g, '#f7fbff', x, room.top, 14, -440 - room.top, 4);
  box(g, '#101a33', -room.x - 20, -436, room.x * 2 + 40, 66, 7);
  const screens = deskScreens(room);
  for (const [x, y, w, h] of screens.filter(([, , w]) => w > 150)) box(g, '#0e1830', x, y, w, h, 9, 10);
  // Desks along the wall, with chairs drawn up to them.
  box(g, '#8fb0c9', -room.x - 20, 60, room.x * 2 + 40, FLOOR - 60, 6);
  for (const [x, y, w, h] of screens.filter(([, , w]) => w < 150)) {
    box(g, '#33415f', x + w / 2 - 7, y + h, 14, 22, 4);
    box(g, '#0e1830', x, y, w, h, 7, 7);
  }
  box(g, '#f3f7fb', -room.x - 20, 82, room.x * 2 + 40, 22, 6);
  for (let x = -room.x + 100; x < room.x; x += 270) {
    box(g, '#2a6fdb', x, 70, 96, 92, 6, 18);
    box(g, '#33415f', x + 42, 162, 12, 44, 4);
    box(g, '#ffffff', x + 122, 66, 20, 18, 4, 3);
  }
  floor(g, room, '#7d93ad', '#93a9c1', '#6a8099');
  tiles(g, room, 'rgba(22,32,58,0.16)');
}

function tiles(g: G, room: Room, color: string): void {
  g.strokeStyle = color;
  g.lineWidth = 4;
  g.beginPath();
  for (let i = -16; i <= 16; i += 1) {
    g.moveTo(i * 95, FLOOR);
    g.lineTo(i * 330, room.low);
  }
  for (let i = 1, y = FLOOR; y < room.low; i += 1) {
    y += 16 + i * i * 7;
    g.moveTo(-room.x, y);
    g.lineTo(room.x, y);
  }
  g.stroke();
}

function classroom(g: G, room: Room): void {
  box(g, fall(g, room.top, 40, '#f6e3b4', '#fdf3d8'), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  box(g, '#e9a94a', -room.x - 20, 60, room.x * 2 + 40, FLOOR - 60, 6);
  for (let x = -room.x; x < room.x; x += 74) box(g, 'rgba(120,60,10,0.2)', x, 64, 4, FLOOR - 64, 0);
  const half = sized(room) ? 640 : 440;
  box(g, '#a5673a', -half - 20, -430, half * 2 + 40, 420, 8, 8);
  box(g, fall(g, -410, -30, '#2f7a5c', '#24624a'), -half, -410, half * 2, 380, 5);
  chalk(g, -half, -410, half * 2, 380, 'rgba(255,255,255,0.42)');
  box(g, '#c98a55', -half - 20, -14, half * 2 + 40, 18, 6);
  for (const [x, c] of [[-120, '#ffffff'], [-80, '#f7b733'], [190, '#ff8f7f']] as const) box(g, c, x, -24, 30, 9, 3, 4);
  form(g, '#ffffff', 8, () => g.arc(0, -520, 52, 0, Math.PI * 2));
  form(g, 'rgba(0,0,0,0)', 6, () => {
    g.moveTo(0, -554);
    g.lineTo(0, -520);
    g.lineTo(24, -508);
  });
  const some = dice(41);
  for (const s of [-1, 1]) {
    const x = s * (half + 190) - 110;
    box(g, '#d98f45', x, -330, 220, 250, 7, 6);
    for (let i = 0; i < 5; i += 1) box(g, ['#ffffff', '#ffe08a', '#bfe3ff', '#ffc9bf'][i % 4], x + 20 + (i % 3) * 64, -306 + Math.floor(i / 3) * 110, 48, 70 + some() * 14, 4);
    books(g, x - 20, x + 230, 60, 96, some, ['#e2483d', '#2a6fdb', '#22a06b', '#f7b733', '#7b56c9'], 4);
  }
  floor(g, room, '#d99c58', '#edbd80', '#c68646');
  tiles(g, room, 'rgba(110,60,20,0.22)');
}

function city(g: G, room: Room): void {
  box(g, fall(g, room.top, 60, '#3d97e6', '#a8dbf7', '#fdf0cf'), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  for (const [x, y, size] of [[-380, -600, 1], [330, -690, 0.8], [-980, -520, 1.2], [860, -600, 1]]) {
    g.fillStyle = 'rgba(255,255,255,0.88)';
    for (const [dx, dy, r] of [[-70, 10, 42], [-20, -14, 58], [45, -4, 48], [90, 14, 32]]) {
      g.beginPath();
      g.arc(x + dx * size, y + dy * size, r * size, 0, Math.PI * 2);
      g.fill();
    }
  }
  towers(g, [-room.x, room.x], FLOOR, 8, ['#9cc6e4', '#b0d3ea', '#8ab8da'], 'rgba(255,255,255,0.55)', [380, 640], 0, 0.9);
  towers(g, [-room.x, -330], FLOOR, 14, ['#3f7fb5', '#4b91c4', '#5a7fa8'], '#d8f0ff', [260, 520], 6, 0.85);
  towers(g, [350, room.x], FLOOR, 29, ['#4b91c4', '#3f7fb5', '#5a7fa8'], '#d8f0ff', [260, 520], 6, 0.85);
  // The exchange: steps, pillars and a lit band over the door.
  box(g, '#f4e6c8', -330, -210, 660, FLOOR + 210, 8);
  form(g, '#fff4da', 8, () => {
    g.moveTo(-370, -210);
    g.lineTo(0, -350);
    g.lineTo(370, -210);
    g.closePath();
  });
  g.fillStyle = '#22a06b';
  [34, 58, 84].forEach((tall, i) => box(g, ['#22a06b', '#f7b733', '#2a6fdb'][i], -48 + i * 34, -226 - tall * 0.72, 24, tall * 0.72, 4));
  box(g, '#101a33', -330, -206, 660, 60, 7);
  box(g, '#6d4a34', -62, -40, 124, FLOOR + 40, 7, 6);
  for (const x of [-290, -180, 130, 240]) {
    box(g, fall(g, -140, FLOOR, '#ffffff', '#dccba6'), x, -132, 50, FLOOR + 120, 6);
    box(g, '#fff4da', x - 10, -146, 70, 22, 5);
  }
  for (const [i, y] of [0, 1, 2].entries()) box(g, '#e6d5b0', -350 - i * 26, FLOOR - 42 + y * 18, 700 + i * 52, 20, 5);
  for (const s of [-1, 1]) {
    const x = s * 440;
    box(g, '#7a4a2a', x - 9, 60, 18, FLOOR - 50, 5);
    for (const [dx, dy, r] of [[-34, 40, 48], [32, 36, 50], [0, -12, 58]]) form(g, dx ? '#2f9a5f' : '#3fb072', 5, () => g.arc(x + dx, dy, r, 0, Math.PI * 2));
  }
  floor(g, room, '#d9dee6', '#c6cdd8', '#8d97a8');
  box(g, '#6b7688', -room.x, 420, room.x * 2, room.low - 420, 5);
  for (let x = -room.x; x < room.x; x += 230) box(g, '#ffffff', x, 560, 130, 18, 0, 4);
}

const WOOD = ['#2b1a14', '#4a2c1e', '#3a2118'];
const SPINES = ['#7a2f33', '#2f4f6b', '#3f6b55', '#a87a35', '#5a3f6b', '#8a5a3a'];

/** A brass lamp on a long cord, and the cone of light under it. */
function pendant(g: G, room: Room, x: number, y: number): void {
  g.strokeStyle = '#c99a4a';
  g.lineWidth = 5;
  g.beginPath();
  g.moveTo(x, room.top);
  g.lineTo(x, y);
  g.stroke();
  const cone = g.createLinearGradient(0, y, 0, y + 720);
  cone.addColorStop(0, 'rgba(255,214,140,0.34)');
  cone.addColorStop(1, 'rgba(255,214,140,0)');
  g.fillStyle = cone;
  g.beginPath();
  g.moveTo(x - 46, y + 40);
  g.lineTo(x + 46, y + 40);
  g.lineTo(x + 260, y + 720);
  g.lineTo(x - 260, y + 720);
  g.fill();
  form(g, '#d9a549', 6, () => {
    g.moveTo(x - 12, y);
    g.lineTo(x + 12, y);
    g.quadraticCurveTo(x + 58, y + 14, x + 60, y + 46);
    g.lineTo(x - 60, y + 46);
    g.quadraticCurveTo(x - 58, y + 14, x - 12, y);
  });
  form(g, '#fff1c4', 0, () => g.ellipse(x, y + 46, 40, 11, 0, 0, Math.PI * 2));
}

function boards(g: G, room: Room, ...stops: string[]): void {
  floor(g, room, ...stops);
  tiles(g, room, 'rgba(10,6,10,0.25)');
}

function library(g: G, room: Room): void {
  box(g, fall(g, room.top, FLOOR, ...WOOD), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  const some = dice(17);
  for (let x = -room.x - 40; x < room.x; x += 300) {
    for (let y = -900; y < FLOOR - 40; y += 128) {
      box(g, '#1c100d', x + 22, y, 262, 110, 0);
      books(g, x + 28, x + 280, y + 110, 104, some, SPINES, 0);
      box(g, '#6b4129', x + 14, y + 110, 278, 18, 3);
    }
    box(g, '#7a4b30', x, room.top, 24, FLOOR - room.top, 4);
  }
  // A tall window with the last of the sun behind it.
  const [w, top] = [210, -330];
  const arch = (grow: number) => {
    g.moveTo(-w - grow, FLOOR - 70 + grow);
    g.lineTo(-w - grow, top);
    g.arc(0, top, w + grow, Math.PI, 0);
    g.lineTo(w + grow, FLOOR - 70 + grow);
    g.closePath();
  };
  form(g, '#8a5836', 7, () => arch(26));
  form(g, fall(g, top - w, FLOOR, '#28407c', '#c96a5c', '#ffc673'), 6, () => arch(0));
  g.save();
  g.beginPath();
  arch(0);
  g.clip();
  glow(g, 40, 20, 330, '255,226,150', 0.9);
  towers(g, [-w, w], FLOOR - 60, 5, ['#4a3560', '#59406b'], 'rgba(255,216,130,0.75)', [70, 230], 0, 0.45);
  g.restore();
  for (const x of [-70, 70]) box(g, '#8a5836', x - 6, top - w + 14, 12, FLOOR - 84 - top + w, 0);
  for (const y of [-330, -150, 20]) box(g, '#8a5836', -w, y, w * 2, 11, 0);
  glow(g, 0, -120, 560, '255,190,110', 0.35);
  for (const s of [-1, 1]) pendant(g, room, s * (sized(room) ? 620 : 360), -520);
  boards(g, room, '#5a3524', '#7a4a30', '#1d0f10');
  for (const [r, color] of [[1, '#c99a4a'], [0.95, '#6b2a30'], [0.8, '#c99a4a'], [0.77, '#2f3f5e']] as const) {
    form(g, color, 0, () => g.ellipse(0, 334, (sized(room) ? 860 : 500) * r, 88 * r, 0, 0, Math.PI * 2));
  }
}

function hall(g: G, room: Room): void {
  box(g, fall(g, room.top, FLOOR, '#15213c', '#2b4062', '#34496a'), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  for (let x = -room.x; x < room.x; x += 150) {
    box(g, 'rgba(255,230,180,0.05)', x + 12, room.top + 20, 126, 20 - room.top - 60, 0, 6);
    box(g, 'rgba(0,0,0,0.25)', x, room.top, 5, FLOOR - room.top, 0);
  }
  box(g, fall(g, 40, FLOOR, '#7a4b30', '#54311f'), -room.x - 20, 40, room.x * 2 + 40, FLOOR - 40, 6);
  for (let x = -room.x; x < room.x; x += 150) box(g, 'rgba(0,0,0,0.18)', x + 14, 62, 122, 120, 0, 4);
  const half = sized(room) ? 720 : 450;
  box(g, '#9a6239', -half - 24, -450, half * 2 + 48, 446, 8, 8);
  box(g, fall(g, -426, -28, '#1f3b36', '#2a4f47'), -half, -426, half * 2, 398, 5);
  glow(g, 0, -230, half, '190,230,205', 0.22);
  chalk(g, -half, -426, half * 2, 398, 'rgba(240,248,238,0.4)');
  box(g, '#c08a52', -half - 24, -8, half * 2 + 48, 16, 5);
  for (const s of [-1, 1]) pendant(g, room, s * (sized(room) ? 560 : 330), -640);
  boards(g, room, '#5b3826', '#875638', '#1a1014');
  form(g, fall(g, 230, 430, 'rgba(255,214,140,0.34)', 'rgba(255,214,140,0.05)'), 0, () => g.ellipse(0, 330, half * 1.05, 92, 0, 0, Math.PI * 2));
}

function tower(g: G, room: Room): void {
  box(g, fall(g, room.top, FLOOR, '#070d24', '#142452', '#3b3f7c', '#c0697a'), -room.x, room.top, room.x * 2, FLOOR - room.top, 0);
  const some = dice(11);
  for (let i = 0; i < 90; i += 1) {
    g.fillStyle = `rgba(255,248,225,${0.2 + some() * 0.6})`;
    g.fillRect((some() - 0.5) * 2 * room.x, room.top + some() * 640, 3, 3);
  }
  const moon = room.x * 0.42;
  glow(g, moon, -520, 260, '200,220,255', 0.45);
  form(g, '#f3f1e2', 0, () => g.arc(moon, -520, 58, 0, Math.PI * 2));
  towers(g, [-room.x, room.x], FLOOR, 3, ['#27336a', '#2f3b75'], 'rgba(255,220,150,0.5)', [260, 560], 0, 0.4);
  towers(g, [-room.x, room.x], FLOOR, 21, ['#111a3f', '#17224d', '#0d1533'], '#ffd27a', [130, 400], 0, 0.5);
  // The frames of a window as high as the room.
  for (let x = -room.x; x < room.x; x += 360) box(g, '#0a1024', x - 9, room.top, 18, FLOOR - room.top, 0);
  box(g, '#0a1024', -room.x, -400, room.x * 2, 14, 0);
  boards(g, room, '#1c2748', '#2a3761', '#070a18');
  for (const s of [-1, 1]) {
    const own = towerScreens(room).filter(([x, , w]) => (x + w / 2) * s > 0);
    const [from, to] = [Math.min(...own.map(([x]) => x)) - 30, Math.max(...own.map(([x, , w]) => x + w)) + 30];
    for (const [x, y, w, h] of own) {
      box(g, '#2a2030', x + w / 2 - 8, y + h, 16, 24, 0);
      box(g, '#0a1228', x, y, w, h, 7, 8);
      glow(g, x + w / 2, y + h / 2, w * 1.1, '90,170,255', 0.2);
    }
    box(g, '#7a4b30', from, 150, to - from, 20, 6, 4);
    box(g, '#4a2c1e', from + 14, 168, to - from - 28, FLOOR - 140, 6);
    box(g, '#2fa37c', (from + to) / 2 - 24, 118, 48, 20, 5, 10);
  }
  g.fillStyle = 'rgba(255,205,130,0.1)';
  for (let i = -6; i <= 6; i += 1) {
    g.beginPath();
    g.moveTo(i * 150 - 20, FLOOR);
    g.lineTo(i * 150 + 20, FLOOR);
    g.lineTo(i * 260 + 60, room.low);
    g.lineTo(i * 260 - 60, room.low);
    g.fill();
  }
}

const PAINT: Record<Place, (g: G, room: Room) => void> = { desk, class: classroom, city, library, hall, tower };
const BRIGHT: Place[] = ['desk', 'class', 'city'];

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
    if (place === 'city') {
      g.save();
      g.beginPath();
      g.rect(-324, -202, 648, 52);
      g.clip();
      ticker(g, room, -204, 56, time);
      g.restore();
    }
    if (place === 'desk') ticker(g, room, -434, 62, time);
    if (place === 'desk') deskScreens(room).forEach((s, i) => prices(g, s, i, time, '#3ee08f', '#ff6a5c'));
    if (place === 'tower') towerScreens(room).forEach((s, i) => prices(g, s, i, time, '#4fd6a0', '#f0806a'));
  }

  /** What hangs in the air before everything: dust in the light, and darker corners. */
  light(g: G, place: Place, time: number): void {
    const { w, h } = this;
    const bright = BRIGHT.includes(place);
    const some = dice(3);
    for (let i = 0; i < (bright ? 12 : 26); i += 1) {
      const [x, y, pace, r] = [some() * w, some() * h, 20 + some() * 50, 1.5 + some() * (bright ? 3 : 4)];
      const up = (((y - time * pace) % h) + h) % h;
      const near = 0.35 + 0.35 * Math.sin(time * (1 + pace / 30) + i);
      g.fillStyle = bright ? `rgba(255,250,225,${near * 0.6})` : `rgba(255,${214 + (i % 4) * 8},160,${near * 0.7})`;
      g.beginPath();
      g.arc(x + Math.sin(time * 0.7 + i) * 24, up, r, 0, Math.PI * 2);
      g.fill();
    }
    const edge = g.createRadialGradient(w / 2, this.middle, Math.min(w, h) * 0.42, w / 2, this.middle, Math.hypot(w, h) * 0.56);
    edge.addColorStop(0, 'rgba(0,0,0,0)');
    edge.addColorStop(1, bright ? 'rgba(10,20,50,0.4)' : 'rgba(2,4,16,0.72)');
    g.fillStyle = edge;
    g.fillRect(0, 0, w, h);
  }

  dispose(): void {
    for (const canvas of this.done.values()) canvas.width = 1;
    this.done.clear();
  }
}
