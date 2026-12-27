/**
 * How a line is said (ADR-257): which sound falls on which frame, and from that the lips,
 * the word being spoken, the feeling on the face and what the hands do. The sounds are read
 * off the spelling and fitted to the loudness of the voice, so vowels land on the loud
 * frames and M, B and P on the dips. Nothing listens to the recording itself.
 */

import { clamp, mix, smooth } from './film.ts';
import type { Gesture, ReelShot } from './film.ts';

/** `open` 0 to 1; `wide` from -1, a round O, to 1, a wide E; `teeth` 0 to 1; `shut` is lips pressed on M, B, P. */
export type Lips = { open: number; wide: number; teeth: number; shut: number };
/** `raise`, `worry` and `smile` run from -1 to 1; `eyes` is how open they are; `skew` lifts one brow. */
export type Face = { raise: number; worry: number; eyes: number; smile: number; skew: number };
export type Feeling = 'calm' | 'happy' | 'worried' | 'surprised' | 'thinking';
export type Pose = 'rest' | 'offer' | 'show' | 'point' | 'count' | 'wide' | 'heart' | 'stop' | 'chin' | 'shrug' | 'cheer';

export const FACES: Record<Feeling, Face> = {
  calm: { raise: 0.05, worry: 0, eyes: 1, smile: 0.5, skew: 0 },
  happy: { raise: 0.4, worry: 0, eyes: 0.94, smile: 1, skew: 0 },
  worried: { raise: 0.25, worry: 1, eyes: 1.06, smile: -0.7, skew: 0 },
  surprised: { raise: 1, worry: 0.15, eyes: 1.25, smile: 0.2, skew: 0 },
  thinking: { raise: 0.15, worry: -0.25, eyes: 0.84, smile: 0.05, skew: 0.7 },
};

/** open, wide, teeth, shut, how loud it is, how many frames it usually lasts */
type Sound = [open: number, wide: number, teeth: number, shut: number, loud: number, long: number];
const A: Sound = [0.9, 0.25, 0.1, 0, 0.95, 4];
const I: Sound = [0.45, 0.85, 0.35, 0, 0.8, 3];
const O: Sound = [0.8, -0.6, 0, 0, 0.95, 4];
const U: Sound = [0.34, -1, 0, 0, 0.7, 3.3];
const M: Sound = [0, 0, 0, 1, 0.3, 2.2];
const F: Sound = [0.12, 0.1, 1, 0, 0.25, 2.2];
const L: Sound = [0.28, 0.25, 0.35, 0, 0.4, 1.8];
const S: Sound = [0.14, 0.4, 0.9, 0, 0.3, 2.4];
const H: Sound = [0.18, -0.55, 0.7, 0, 0.3, 2.4];
const R: Sound = [0.3, -0.45, 0.1, 0, 0.55, 2];
const K: Sound = [0.3, 0.1, 0.1, 0, 0.35, 1.8];
const SOUNDS: Record<string, Sound> = {
  a: A, ai: A, ay: A, ei: A, igh: A, e: [0.55, 0.5, 0.2, 0, 0.85, 3], ea: I, ee: I, ie: I, i: I, y: I, o: O, au: O, aw: O, oi: O, oy: O,
  u: [0.6, -0.1, 0.1, 0, 0.8, 3], oo: U, ou: U, ow: U, w: U, wh: U, m: M, b: M, p: M, f: F, v: F, ph: F, l: L, d: L, t: L, n: L, th: L, s: S, z: S, x: S, c: K,
  sh: H, ch: H, tch: H, j: H, r: R, k: K, g: K, q: K, h: K,
};
const DIGITS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'];

/** The sounds of a word, near enough for lips. */
export function sounds(word: string): Sound[] {
  const plain = word
    .toLowerCase()
    .replace(/%/g, ' percent')
    .replace(/\d/g, (d) => ` ${DIGITS[Number(d)]} `)
    .replace(/[^a-z ]/g, '');
  return plain.split(' ').flatMap((w) => {
    const said = w.length > 3 ? w.replace(/([^aeiouy])e(s?)$/, '$1$2') : w;
    return (said.replace(/([^aeo])\1/g, '$1').match(/tch|igh|[scptw]h|oo|o[uiwy]|e[eai]|ie|a[iyuw]|[a-z]/g) ?? []).map((s) => SOUNDS[s]);
  });
}

type Part = { word: number; sound: Sound | null; stop: boolean };

/** How many frames each part lasts, fitted to the loudness; null when they cannot fit. */
function fit(parts: Part[], loud: number[]): number[] | null {
  const n = loud.length;
  const usual = parts.reduce((sum, p) => sum + (p.sound?.[5] ?? 0), 0) || 1;
  const pace = clamp(loud.filter((x) => x > 0.08).length / usual, 0.5, 2.2);
  let best = new Float64Array(n + 1).fill(Infinity);
  best[0] = 0;
  const took: Uint16Array[] = [];
  for (const { sound, stop } of parts) {
    const next = new Float64Array(n + 1).fill(Infinity);
    const from = new Uint16Array(n + 1);
    const most = sound ? 14 : 75;
    for (let start = 0; start <= n; start += 1) {
      if (best[start] === Infinity) continue;
      let off = 0;
      for (let long = sound ? 1 : 0; long <= most && start + long <= n; long += 1) {
        if (long) off += (loud[start + long - 1] - (sound?.[4] ?? 0)) ** 2 * (sound ? 1 : 2);
        const odd = sound ? 0.3 * Math.log(long / (sound[5] * pace)) ** 2 : stop ? (long < 4 ? 0.4 : 0) : long ? 0.25 : 0;
        const cost = best[start] + off + odd;
        if (cost < next[start + long]) {
          next[start + long] = cost;
          from[start + long] = long;
        }
      }
    }
    took.push(from);
    best = next;
  }
  if (best[n] === Infinity) return null;
  const longs: number[] = [];
  let at = n;
  for (let i = parts.length - 1; i >= 0; i -= 1) {
    longs[i] = took[i][at];
    at -= longs[i];
  }
  return longs;
}

const MOODS: [Feeling, RegExp][] = [
  ['surprised', /\?|\b(perfect|brilliant|sudden|jump|spike|surpris|huge|shock|amazing)/i],
  ['worried', /\b(los[est]|risk|trap|fall|fell|crash|cost|tax|fees?\b|brokerage|never|forget|wrong|mistake|fail|drop|miss|danger|careful|warning|bad\b|worse)/i],
  ['thinking', /\b(think|maybe|weigh|question|wonder|why|how|compar|check|count|test|look|whether)/i],
  ['happy', /\b(good|great|gain|profit|win|works?\b|simple|clear|right|safe|welcome|better|shine)/i],
];
const FIRST: Record<Gesture, [Pose, Feeling]> = {
  talk: ['offer', 'calm'], point: ['point', 'happy'], think: ['chin', 'thinking'], cheer: ['cheer', 'happy'], shrug: ['shrug', 'surprised'], warn: ['stop', 'worried'],
};
const MEANT: [Pose, RegExp][] = [
  ['shrug', /\?|\b(maybe|luck|chance|who knows)/i],
  ['stop', /\b(not|never|no|stop|don't|cannot|trap|careful)\b/i],
  ['count', /\b(first|second|third|one|two|three|count|each|every|rules?|small|few)\b|\d/i],
  ['wide', /\b(all|whole|everything|many|enough|big|huge|market|always)\b/i],
  ['chin', /\b(think|why|wonder|question|weigh)\b/i],
  ['point', /\b(up|rise|look|see|remember|so)\b/i],
  ['heart', /\b(we|our|i|my|me)\b/i],
];
const PLAIN: Pose[] = ['offer', 'show', 'count', 'wide', 'heart'];

/** One moment of somebody talking. */
export type Moment = { lips: Lips; face: Face; beat: number; hands: { from: Pose; to: Pose; since: number } };

export type Voice = {
  lips: (frame: number) => Lips;
  /** How much of the line has been said, in the measure `captionAt` uses. */
  part: (frame: number) => number;
  face: (frame: number) => Face;
  /** 0 to 1: a hand's knock, a nod, on each stressed word. */
  beat: (frame: number) => number;
  hands: (frame: number) => Moment['hands'];
  at: (frame: number) => Moment;
};

const CLOSED: Lips = { open: 0, wide: 0, teeth: 0, shut: 0 };
const made = new WeakMap<ReelShot, Voice>();

/** Everything a face and two hands need for one shot. Frames count from the start of the shot. */
export function voiceOf(shot: ReelShot, fps: number, lead: number): Voice {
  const known = made.get(shot);
  if (known) return known;
  const words = shot.say.split(/\s+/).filter(Boolean);
  const parts: Part[] = [{ word: 0, sound: null, stop: false }];
  words.forEach((text, word) => {
    for (const sound of sounds(text)) parts.push({ word, sound, stop: false });
    parts.push({ word, sound: null, stop: /[.,:;!?]$/.test(text) });
  });
  const skip = Math.round(lead * fps);
  let loud = shot.mouth;
  let longs = loud.length ? fit(parts, loud) : null;
  if (!longs) {
    // Nobody has said it yet, or it was said too fast to fit: the usual lengths, stretched over the time there is.
    const room = loud.length || Math.max(1, shot.frames - skip - Math.round(0.5 * fps));
    const usual = parts.map((p) => p.sound?.[5] ?? (p.stop ? 7 : 0));
    const all = usual.reduce((a, b) => a + b, 0) || 1;
    let sum = 0;
    let given = 0;
    longs = usual.map((u) => {
      sum += u;
      const long = Math.round((sum / all) * room) - given;
      given += long;
      return long;
    });
    if (!loud.length) loud = parts.flatMap((p, i) => Array<number>(longs![i]).fill(p.sound?.[4] ?? 0));
  }

  const n = loud.length;
  const raw: Lips[] = [];
  const said: number[] = [];
  const starts: number[] = words.map(() => -1);
  const stressed: number[] = [];
  const size = words.map((w) => w.length + 2);
  const whole = size.reduce((a, b) => a + b, 0) || 1;
  const before = size.map((_, i) => size.slice(0, i).reduce((a, b) => a + b, 0));
  const lengths = words.map((_, w) => parts.reduce((sum, p, i) => sum + (p.sound && p.word === w ? longs![i] : 0), 0));
  let frame = 0;
  parts.forEach(({ word, sound }, i) => {
    if (sound && starts[word] < 0) starts[word] = frame;
    for (let k = 0; k < longs![i]; k += 1, frame += 1) {
      const level = 0.4 + 0.6 * Math.min(1, (loud[frame] ?? 0) * 1.15);
      raw.push(sound ? { open: sound[0] * level, wide: sound[1], teeth: sound[2], shut: sound[3] } : CLOSED);
      const inside = sound ? (frame - starts[word]) / Math.max(lengths[word], 1) : i ? 0.99 : 0;
      said.push(words.length ? (before[word] + clamp(inside, 0, 0.99) * size[word]) / whole : 0);
    }
  });
  words.forEach((text, w) => {
    if (text.length < 5 && !/\d/.test(text)) return;
    let peak = starts[w];
    for (let f = starts[w]; f < starts[w] + lengths[w]; f += 1) if (loud[f] > loud[peak]) peak = f;
    if (peak >= 0 && peak - (stressed[stressed.length - 1] ?? -99) > 0.4 * fps) stressed.push(peak);
  });

  // What the face feels changes with the sentence; what the hands do, with every few words.
  const feelings: { at: number; feeling: Feeling }[] = [];
  const poses: { at: number; pose: Pose }[] = [];
  let sentence: number[] = [];
  let few: number[] = [];
  words.forEach((text, w) => {
    sentence.push(w);
    few.push(w);
    const last = w === words.length - 1;
    const at = (list: number[]) => Math.max(starts[list[0]], 0);
    const text_ = (list: number[]) => list.map((i) => words[i]).join(' ');
    if (/[.!?:]$/.test(text) || last) {
      const mood = MOODS.find(([, re]) => re.test(text_(sentence)))?.[0];
      feelings.push({ at: at(sentence), feeling: mood ?? (feelings.length ? 'calm' : FIRST[shot.gesture][1]) });
      sentence = [];
    }
    if (few.length >= 6 || /[.,!?:;]$/.test(text) || last) {
      const previous = poses[poses.length - 1];
      if (!previous || at(few) - previous.at > 1.1 * fps) {
        const meant = MEANT.find(([pose, re]) => pose !== previous?.pose && re.test(text_(few)))?.[0];
        const plain = PLAIN.filter((p) => p !== previous?.pose);
        poses.push({ at: at(few), pose: !previous ? FIRST[shot.gesture][0] : (meant ?? plain[(shot.say.length + poses.length * 3) % plain.length]) });
      }
      few = [];
    }
  });
  poses.push({ at: n + Math.round(0.1 * fps), pose: 'rest' });

  const near = (f: number) => raw[clamp(f, -1, n)] ?? CLOSED;
  /** Lips get ready a frame before the sound, and slide from one shape into the next. */
  const shape = (into: number): Lips => {
    const f = into - skip + 1;
    if (f < 0 || f > n) return CLOSED;
    const [a, b, c] = [near(f - 1), near(f), near(f + 1)];
    const blend = (k: keyof Lips) => a[k] * 0.25 + b[k] * 0.5 + c[k] * 0.25;
    const shut = Math.max(blend('shut'), b.shut);
    return { open: blend('open') * (1 - shut), wide: blend('wide'), teeth: blend('teeth') * (1 - shut), shut };
  };
  const voice: Voice = {
    lips: (into) => {
      const [now, u] = [shape(Math.floor(into)), into % 1];
      if (!u) return now;
      const next = shape(Math.floor(into) + 1);
      return { open: mix(now.open, next.open, u), wide: mix(now.wide, next.wide, u), teeth: mix(now.teeth, next.teeth, u), shut: mix(now.shut, next.shut, u) };
    },
    part: (into) => (into < skip ? 0 : (said[Math.min(Math.floor(into) - skip, n - 1)] ?? 0)),
    face: (into) => {
      const f = into - skip;
      const i = Math.max(0, feelings.filter((m) => f >= m.at - 4).length - 1);
      const to = FACES[feelings[i]?.feeling ?? 'calm'];
      const from = FACES[feelings[i - 1]?.feeling ?? 'calm'];
      const u = smooth(f, (feelings[i]?.at ?? 0) - 4, (feelings[i]?.at ?? 0) + 5);
      const lift = voice.beat(into) * 0.35;
      return { raise: mix(from.raise, to.raise, u) + lift, worry: mix(from.worry, to.worry, u), eyes: mix(from.eyes, to.eyes, u) + lift * 0.15, smile: mix(from.smile, to.smile, u), skew: mix(from.skew, to.skew, u) };
    },
    beat: (into) =>
      stressed.reduce((most, at) => {
        const t = (into - skip - at) / fps;
        return Math.max(most, t < 0 ? smooth(t, -0.16, 0) : Math.exp(-t * 7));
      }, 0),
    hands: (into) => {
      // A hand sets off just before the words it goes with.
      const f = into - skip + 0.22 * fps;
      const i = poses.filter((p) => f >= p.at).length - 1;
      return i < 0 ? { from: 'rest', to: 'rest', since: 9 } : { from: poses[i - 1]?.pose ?? 'rest', to: poses[i].pose, since: (f - poses[i].at) / fps };
    },
    at: (into) => ({ lips: voice.lips(into), face: voice.face(into), beat: voice.beat(into), hands: voice.hands(into) }),
  };
  made.set(shot, voice);
  return voice;
}

/** Somebody in the background, chatting to nobody in particular; `who` keeps any two of them apart. */
export function chatter(time: number, who: number): Moment {
  const pick = (n: number): Pose => (['offer', 'show', 'rest', 'wide', 'heart', 'chin', 'shrug'] as const)[(n * 3 + who * 2) % 7];
  const t = time + who * 0.9 + 10;
  const turn = Math.floor(t / 1.9);
  const talks = Math.max(0, Math.sin(t * 1.3 + who * 1.7));
  return {
    lips: { open: Math.max(0, Math.sin(t * 9 + who * 2)) * 0.7 * talks, wide: Math.sin(t * 5 + who) * 0.6, teeth: 0, shut: 0 },
    face: FACES[(['happy', 'calm', 'surprised', 'happy', 'thinking'] as const)[(turn + who) % 5]],
    beat: Math.max(0, Math.sin(t * 4.5)) ** 4 * talks,
    hands: { from: pick(turn - 1), to: pick(turn), since: t - turn * 1.9 },
  };
}

/** Eyes shut for a moment, at uneven times, now and then twice. */
export function blink(time: number): number {
  const k = Math.floor(time / 2.9);
  const wild = Math.abs(Math.sin(k * 91.7) * 4375.85) % 1;
  const t = time - k * 2.9 - 0.3 - wild * 1.9;
  const close = (at: number) => 1 - Math.min(1, Math.abs(t - at) / 0.075);
  return 1 - Math.max(0, close(0), wild > 0.7 ? close(0.24) : 0);
}
