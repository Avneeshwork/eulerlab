/** The timing of a film (ADR-257): pure numbers and words, so preview and video cannot differ. */

export const SCENES = {
  presenter: 'Host, close up',
  chart: 'Candle chart',
  bars: 'Columns to compare',
  coins: 'Coins and costs',
  dice: 'Dice',
  scales: 'Balance',
  board: 'Board with lines',
  calendar: 'Calendar',
  search: 'Magnifier',
  warning: 'Warning sign',
  gears: 'Gears',
  crowd: 'People',
} as const;
export type PlainScene = keyof typeof SCENES;
/** Scenes only the creator can play: places and things made for him. */
export const OWN_SCENES = {
  nametag: 'Hello, with his name',
  campus: 'College campus',
  office: 'City office at night',
  farm: 'Farm in the morning',
  agents: 'AI robots at work',
  stairs: 'Steps from low to high',
  topics: 'Cards, one per subject',
  live: 'Building at his desk',
  schedule: 'Every second day',
  community: 'A hall full of people',
  subscribe: 'Subscribe button and bell',
} as const;
export type OwnScene = keyof typeof OWN_SCENES;
export type Scene = PlainScene | OwnScene;
export const ALL_SCENES: Record<Scene, string> = { ...SCENES, ...OWN_SCENES };
/** What the other styles draw in place of a scene of his. */
const STAND_IN: Record<OwnScene, PlainScene> = {
  nametag: 'presenter', campus: 'chart', office: 'board', farm: 'board', agents: 'gears', stairs: 'board', topics: 'board', live: 'search', schedule: 'calendar', community: 'crowd', subscribe: 'presenter',
};
export const plainScene = (scene: Scene): PlainScene => (scene in STAND_IN ? STAND_IN[scene as OwnScene] : (scene as PlainScene));
export const GESTURES = {
  talk: 'Talks',
  point: 'Points up',
  think: 'Thinks',
  cheer: 'Cheers',
  shrug: 'Shrugs',
  warn: 'Holds up a hand',
} as const;
export type Gesture = keyof typeof GESTURES;
export const SHAPES = {
  rise: 'Rises',
  fall: 'Falls',
  calm: 'Calm',
  wild: 'Wild',
  gap: 'Jumps a gap',
  spike: 'Spikes',
} as const;
export type Shape = keyof typeof SHAPES;

export type Direction = { scene: Scene; gesture: Gesture; shape: Shape; title: string; labels: string[] };
export type ReelShot = Direction & {
  say: string;
  frames: number;
  voiced: boolean;
  take: string;
  mouth: number[];
  /** The part of a long script this line is in; '' in the opening and the close. */
  chapter: string;
};
export const STYLES = { flat: 'Flat drawing', stick: 'Stickman trader', professor: 'Professor storybook', '3d': '3D', creator: '3D creator in the studio' };
export type Style = keyof typeof STYLES;
export type Reel = { fps: number; lead: number; title: string; wide: boolean; style: Style; /** The spoken words along the bottom. */ captions: boolean; /** Pictures drawn for each frame: 2 makes a film of 60 a second. */ pictures: number; shots: ReelShot[] };
export type PlainShot = ReelShot & { scene: PlainScene };
export type PlainReel = Reel & { shots: PlainShot[] };
/** The same film without the creator's own scenes, for the styles that cannot draw them. */
export function plainReel(reel: Reel): PlainReel {
  return { ...reel, shots: reel.shots.map((s) => (s.scene in STAND_IN ? { ...s, scene: plainScene(s.scene) } : s) as PlainShot) };
}

/** Where each chapter starts, in seconds. YouTube wants the first at 0:00, so the opening is one too. */
export function chapters(reel: Reel): { name: string; at: number }[] {
  const out: { name: string; at: number }[] = [];
  let frames = 0;
  let last = '';
  for (const shot of reel.shots) {
    if (shot.chapter && shot.chapter !== last) out.push({ name: shot.chapter, at: frames / reel.fps });
    last = shot.chapter || last;
    frames += shot.frames;
  }
  return out.length && out[0].at > 0 ? [{ name: 'Introduction', at: 0 }, ...out] : out;
}

/** The chapters to paste under a video: one shorter than ten seconds would make YouTube drop them all. */
export function pasted(reel: Reel): { name: string; at: number }[] {
  const end = total(reel) / reel.fps;
  const kept: { name: string; at: number }[] = [];
  for (const c of chapters(reel)) if (!kept.length || c.at - kept[kept.length - 1].at >= 10) kept.push(c);
  return kept.filter((c, i) => i === 0 || end - c.at >= 10);
}

export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
/** 0 to 1 as `t` goes from `a` to `b`, easing at both ends. */
export function smooth(t: number, a = 0, b = 1): number {
  const x = clamp((t - a) / (b - a));
  return x * x * (3 - 2 * x);
}
/** 0 to 1 with a small overshoot: how things pop in. */
export function pop(t: number, at = 0, long = 0.5): number {
  const x = clamp((t - at) / long) - 1;
  return 1 + 2.2 * x * x * x + 1.2 * x * x;
}

/** 0 to 1 like something with weight: a slow start, a quick middle, and a small settling at the end. */
export function settle(t: number, at = 0, long = 0.5): number {
  const x = Math.max(0, (t - at) / long);
  return 1 - Math.exp(-6.5 * x) * (Math.cos(4.6 * x) + (6.5 / 4.6) * Math.sin(4.6 * x));
}

export const total = (reel: Reel) => reel.shots.reduce((n, s) => n + s.frames, 0);

/** Which shot a frame is in, and how far into it. */
export function shotAt(reel: Reel, frame: number): { index: number; into: number } {
  let left = Math.max(0, frame);
  for (let i = 0; i < reel.shots.length; i += 1) {
    if (left < reel.shots[i].frames) return { index: i, into: left };
    left -= reel.shots[i].frames;
  }
  const last = reel.shots.length - 1;
  return { index: last, into: reel.shots[last].frames - 1 };
}

export type Caption = { words: string[]; from: number; to: number };

/** A line cut into captions of up to `room` letters; `from` and `to` are parts of the line, 0 to 1. */
export function captions(say: string, room = 29): Caption[] {
  const groups: string[][] = [];
  let line: string[] = [];
  for (const word of say.split(/\s+/).filter(Boolean)) {
    if (line.length && [...line, word].join(' ').length > room) {
      groups.push(line);
      line = [];
    }
    line.push(word);
    if (/[.!?]$/.test(word)) {
      groups.push(line);
      line = [];
    }
  }
  if (line.length) groups.push(line);
  const weight = (words: string[]) => words.reduce((n, w) => n + w.length + 2, 0);
  const all = groups.reduce((n, g) => n + weight(g), 0) || 1;
  let at = 0;
  return groups.map((words) => {
    const from = at / all;
    at += weight(words);
    return { words, from, to: at / all };
  });
}

/** The caption at `part` of the line, and which of its words is being said. */
export function captionAt(all: Caption[], part: number): { caption: Caption; word: number } | null {
  const caption = all.find((c) => part < c.to) ?? all[all.length - 1];
  if (!caption) return null;
  const inside = clamp((part - caption.from) / (caption.to - caption.from), 0, 0.999);
  const lengths = caption.words.map((w) => w.length + 2);
  let left = inside * lengths.reduce((a, b) => a + b, 0);
  const word = lengths.findIndex((n) => (left -= n) < 0);
  return { caption, word: Math.max(0, word) };
}

/** Made-up candles in the shape asked for: open, high, low, close, all within 0 to 1. */
export function candles(shape: Shape, n: number, roll: () => number): [number, number, number, number][] {
  const drift = { rise: 0.055, fall: -0.055, calm: 0, wild: 0, gap: 0.015, spike: 0 }[shape];
  const noise = { rise: 0.05, fall: 0.05, calm: 0.018, wild: 0.24, gap: 0.035, spike: 0.03 }[shape];
  const middle = Math.floor(n * 0.6);
  const raw: [number, number, number, number][] = [];
  let price = 1;
  for (let i = 0; i < n; i += 1) {
    if (shape === 'gap' && i === middle) price += 0.35;
    const open = price;
    let close = open + drift + (roll() - 0.5) * 2 * noise;
    if (shape === 'spike' && i === middle) close = open + 0.5;
    if (shape === 'spike' && i === middle + 1) close = open - 0.42;
    const wick = noise * 0.7 + 0.012;
    raw.push([open, Math.max(open, close) + roll() * wick, Math.min(open, close) - roll() * wick, close]);
    price = close;
  }
  const high = Math.max(...raw.map((c) => c[1]));
  const low = Math.min(...raw.map((c) => c[2]));
  // A calm market must look calm, so it is not stretched to fill the chart.
  const span = Math.max(high - low, 0.45);
  const base = (high + low) / 2 - span / 2;
  return raw.map((c) => c.map((v) => (v - base) / span) as [number, number, number, number]);
}
