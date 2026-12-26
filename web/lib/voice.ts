/**
 * Speaking to the desks, and hearing them (ADR-258).
 *
 * Answers are read only by a voice installed on this computer: the workbench has the Mac
 * read them (ADR-286), or the browser does with a voice it holds here. What an answer says is not sent anywhere to be spoken. Speech is turned
 * into words on this computer where the browser can do that (`processLocally`, Chrome 139
 * and later, after one download). Where it cannot, the browser may send the sound to its
 * maker, so the page asks first (`MicButton`).
 *
 * A browser hears one language at a time, so Hindi spoken to an English ear came out as
 * wrong English words. `ear.ts` hears any language and is used first (ADR-285); with the
 * browser's ear, the button beside the microphone says which one is spoken. An answer in
 * Hindi script is read by a Hindi voice (ADR-270).
 */

import { useSyncExternalStore } from 'react';

import { readPref, writePref } from './prefs.ts';

const ALOUD = 'voice.aloud';
const TONGUE = 'voice.tongue';
/** The language they speak to the microphone. */
export type Tongue = 'en' | 'hi';
/** Indian English first: company names and "lakh" are heard better. The Hindi ear knows the
 *  English words people use in Hindi too. */
const LANGS: Record<Tongue, string[]> = { en: ['en-IN', 'en-US'], hi: ['hi-IN'] };
/** Hindi script. Hindi in English letters is read by the Indian English voice. */
const HINDI = /[\u0900-\u097f]/;
export const isHindi = (text: string): boolean => HINDI.test(text);

/* ---------------- answers, read aloud ---------------- */

/** An answer as somebody would say it: no markup, links or tables, and signs as words. */
export function sayable(text: string): string {
  const hindi = isHindi(text);
  const words = hindi ? { rupees: 'रुपये', crore: 'करोड़', lakh: 'लाख', minus: 'माइनस ' } : { rupees: 'rupees', crore: 'crore', lakh: 'lakh', minus: 'minus ' };
  return text
    // Some models write 25 280.4 with a thin space, and a minus as a hyphen that never breaks.
    .replace(/(\d)[\u00a0\u2009\u202f]+(?=[\d,.%])/g, '$1')
    .replace(/[\u2010\u2011]/g, '-')
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/^\s*\|?[\s:|-]{3,}\|?\s*$/gm, '')
    .replace(/\|/g, ', ')
    .replace(/^\s*(?:[#>]+|[-*•]|\d+\.)\s+/gm, '')
    .replace(/[*_`]+/g, '')
    .replace(/₹\s?([\d,.]*\d)(\s?(?:crore|lakh|cr)\b|\s?(?:करोड़|लाख))?/gi, (_, sum: string, unit = '') => `${sum}${unit.replace(/cr(?:ore)?$/i, words.crore).replace(/lakh$/i, words.lakh)} ${words.rupees}`)
    .replace(/[−-](?=\d)/g, (sign, at: number, all: string) => (/[\w.]/.test(all[at - 1] ?? ' ') ? sign : words.minus))
    .replace(/([^.!?:,;।\s])[ \t]*\n+/g, hindi ? '$1। ' : '$1. ')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Sentences in pieces a browser reads to the end: Chrome drops a long one part way. */
export function pieces(text: string, most = 220): string[] {
  const out: string[] = [];
  for (const sentence of text.match(/[^.!?।]+(?:[.!?।]+(?=\s|$)|[.!?।](?=\S)[^.!?।]*)*[.!?।]*/g) ?? []) {
    let rest = sentence.trim();
    while (rest.length > most) {
      const cut = Math.max(rest.lastIndexOf(', ', most) + 1, 0) || Math.max(rest.lastIndexOf(' ', most), 0) || most;
      out.push(rest.slice(0, cut).trim());
      rest = rest.slice(cut).trim();
    }
    if (rest) out.push(rest);
  }
  return out;
}

type Voice = { name?: string; lang: string; localService: boolean };
/** The fuller voices a Mac can download say so in their name. */
const RICH = /premium|enhanced|natural|siri/i;

/** A voice on this computer for this text: a Hindi one for Hindi script, else English, Indian
 *  before the others. Never one that is a web service. */
export function pickVoice<V extends Voice>(voices: V[], text = ''): V | undefined {
  const spoken = isHindi(text) ? /^hi/i : /^en/i;
  const here = voices.filter((v) => v.localService && spoken.test(v.lang));
  const rank = (v: V) => ['en-in', 'en-gb', 'en-us'].indexOf(v.lang.toLowerCase().replace('_', '-'));
  const rich = (v: V) => (RICH.test(v.name ?? '') ? 0 : 1);
  return [...here].sort((a, b) => ((rank(a) + 9) % 9) - ((rank(b) + 9) % 9) || rich(a) - rich(b))[0];
}

const heard = new Set<() => void>();
/** The text being read now. Its parts are held here because Chrome forgets loose ones, and
 *  with them the end of the reading. */
let reading = { text: '', parts: [] as SpeechSynthesisUtterance[] };
function now(next: typeof reading): void {
  reading = next;
  heard.forEach((fn) => fn());
}
const listen = (fn: () => void) => {
  heard.add(fn);
  window.addEventListener('storage', fn);
  return () => {
    heard.delete(fn);
    window.removeEventListener('storage', fn);
  };
};
/** The text being read aloud, or nothing. */
export const useReading = (): string => useSyncExternalStore(listen, () => reading.text, () => '');
/** Whether every answer is read aloud. Speaking a question turns it on; turned off, it stays off. */
export const useAloud = (): boolean => useSyncExternalStore(listen, () => readPref(ALOUD) === 'on', () => false);

export function hush(): void {
  if (typeof window === 'undefined') return;
  now({ text: '', parts: [] });
  const player = playing;
  playing = undefined;
  player?.pause();
  window.speechSynthesis?.cancel();
}
/** The piece being heard, when the workbench made the sound. */
let playing: HTMLAudioElement | undefined;

export function setAloud(on: boolean): void {
  writePref(ALOUD, on ? 'on' : 'off');
  if (!on) hush();
}

/** Whether the next answer will be read aloud, so it can be worded as speech. */
export const isAloud = (): boolean => readPref(ALOUD) === 'on';

/** A question was spoken, so its answer is too, unless they switched that off. */
export function spoke(): void {
  if (!readPref(ALOUD)) setAloud(true);
}

/** The sound of one piece, made by this Mac's own voice (`/api/assistant/say`), or nothing. */
async function soundOf(text: string): Promise<Blob | undefined> {
  try {
    const got = await fetch('/api/assistant/say', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) });
    return got.status === 200 ? await got.blob() : undefined;
  } catch {
    return undefined;
  }
}

/** Play a sound to its end. False when it could not be played. */
function play(sound: Blob): Promise<boolean> {
  const url = URL.createObjectURL(sound);
  const player = new Audio(url);
  playing = player;
  return new Promise<boolean>((done) => {
    player.onended = () => done(true);
    player.onerror = () => done(false);
    // Ours, or the one just before the end. Any other pause (a headset taken off) goes on.
    player.onpause = () => (playing !== player || player.ended ? done(true) : void player.play().catch(() => done(false)));
    player.play().catch(() => done(false));
  }).finally(() => URL.revokeObjectURL(url));
}

/** The browser's voices. Chrome can list only its web ones at first, and ours a moment later. */
async function voiceFor(synth: SpeechSynthesis, text: string): Promise<SpeechSynthesisVoice | undefined> {
  for (let tries = 0; tries < 10; tries += 1) {
    const voice = pickVoice(synth.getVoices(), text);
    if (voice) return voice;
    await new Promise((next) => setTimeout(next, 100));
  }
  return undefined;
}

/** Read a text now, to its end. The workbench makes the sound, one piece ahead of what is
 *  heard; where it cannot, the browser reads the rest. False when there is no voice. */
export async function readAloud(text: string): Promise<boolean> {
  hush();
  if (typeof window === 'undefined') return false;
  const mine = { text, parts: [] as SpeechSynthesisUtterance[] };
  now(mine);
  const over = () => reading === mine && now({ text: '', parts: [] });
  const parts = pieces(sayable(text));
  let at = 0;
  let next = parts.length ? soundOf(parts[0]) : undefined;
  for (; at < parts.length; at += 1) {
    const sound = await next;
    if (reading !== mine) return true;
    if (!sound) break;
    next = at + 1 < parts.length ? soundOf(parts[at + 1]) : undefined;
    const played = await play(sound);
    if (reading !== mine) return true;
    if (!played) break;
  }
  const rest = parts.slice(at);
  if (!rest.length) {
    over();
    return true;
  }
  const synth = window.speechSynthesis;
  const voice = synth && (await voiceFor(synth, text));
  if (reading !== mine) return true;
  if (!synth || !voice) {
    over();
    return false;
  }
  mine.parts = rest.map((part) => {
    const words = new SpeechSynthesisUtterance(part);
    words.voice = voice;
    words.lang = voice.lang;
    return words;
  });
  mine.parts[rest.length - 1].onend = over;
  mine.parts[rest.length - 1].onerror = over;
  mine.parts.forEach((words) => synth.speak(words));
  return true;
}

/** Called with every new answer. */
export function answered(text: string): void {
  if (readPref(ALOUD) === 'on') void readAloud(text);
}

/* ---------------- questions, spoken ---------------- */

type Result = { 0: { transcript: string } };
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  processLocally?: boolean;
  onresult: (event: { results: ArrayLike<Result> }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type Options = { langs: string[]; processLocally: boolean };
export type Recognizer = {
  new (): Recognition;
  available?: (options: Options) => Promise<string>;
  install?: (options: Options) => Promise<boolean>;
};

/** No `quality` is asked for: Chrome 159 answers "unavailable" to 'dictation', and the sound
 *  would then go out for want of a better pack nobody needs. */
const here = (lang: string): Options => ({ langs: [lang], processLocally: true });

export function recognizer(): Recognizer | undefined {
  if (typeof window === 'undefined') return undefined;
  const w = window as unknown as { SpeechRecognition?: Recognizer; webkitSpeechRecognition?: Recognizer };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

/** The language the microphone listens for, on every desk. */
export const useTongue = (): Tongue => useSyncExternalStore(listen, tongue, () => 'en');
export const tongue = (): Tongue => (readPref(TONGUE) === 'hi' ? 'hi' : 'en');
export function setTongue(next: Tongue): void {
  writePref(TONGUE, next);
  heard.forEach((fn) => fn());
}

/** Where speech would be turned into words: on this computer, there after a download, by
 *  a service the browser picks, or nowhere. */
export type Place = { where: 'here' | 'download' | 'away' | 'none'; lang: string };

export async function placeOf(kind: Recognizer | undefined, spoken: Tongue = 'en'): Promise<Place> {
  if (!kind) return { where: 'none', lang: '' };
  let download = '';
  for (const lang of kind.available ? LANGS[spoken] : []) {
    const state = await kind.available?.(here(lang)).catch(() => 'unavailable');
    if (state === 'available') return { where: 'here', lang };
    if (state === 'downloadable' || state === 'downloading') download ||= lang;
  }
  return download && kind.install ? { where: 'download', lang: download } : { where: 'away', lang: LANGS[spoken][0] };
}

export const install = (kind: Recognizer, lang: string): Promise<boolean> => kind.install?.(here(lang)).catch(() => false) ?? Promise.resolve(false);

export const WHY: Record<string, string> = {
  'not-allowed': 'The browser may not use the microphone. Allow it from the icon beside the address, then try again.',
  'service-not-allowed': 'This browser would not turn speech into words here.',
  'audio-capture': 'No microphone was found.',
  'no-speech': 'Nothing was heard. Press the microphone and speak.',
  network: 'The browser could not reach the service that turns speech into words.',
};

/** A pause this long ends the question, in milliseconds. Left to itself the browser ended at
 *  the first breath, and "I want to get a stock that" was asked without its end. */
export const PAUSE = 1800;

/** Listen once. `onWords` gets everything heard so far; `onEnd` the whole of it, or why not. */
export function hear(kind: Recognizer, place: Place, onWords: (words: string) => void, onEnd: (words: string, problem: string) => void): { stop: () => void; cancel: () => void } {
  const ear = new kind();
  let words = '';
  let problem = '';
  let over = false;
  let quiet: ReturnType<typeof setTimeout> | undefined;
  ear.continuous = true;
  ear.lang = place.lang;
  ear.interimResults = true;
  if (place.where === 'here') ear.processLocally = true;
  ear.onresult = ({ results }) => {
    words = Array.from(results, (r) => r[0].transcript.trim()).join(' ').trim();
    onWords(words);
    clearTimeout(quiet);
    quiet = setTimeout(() => ear.stop(), PAUSE);
  };
  ear.onerror = ({ error }) => {
    if (error !== 'aborted') problem = WHY[error] ?? `The browser stopped listening (${error}).`;
  };
  ear.onend = () => {
    clearTimeout(quiet);
    if (over) return;
    over = true;
    onEnd(words, words ? '' : problem);
  };
  ear.start();
  return {
    stop: () => ear.stop(),
    cancel: () => {
      over = true;
      clearTimeout(quiet);
      ear.abort();
    },
  };
}
