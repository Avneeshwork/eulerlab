/**
 * The looks a drawn film can wear (ADR-257): the same acts, with other paint, another cast,
 * another place and another way with the camera. `C` holds the paint in use; `wear` changes
 * it, and a film does that at the start of every picture, so two films never mix.
 */

import type { PlainScene, Style } from '@/lib/film';

import type { Look } from './over';
import type { Place } from './places';

export type Cast = 'dot' | 'stick' | 'professor';
type Paint = {
  cast: Cast;
  /** `ink` goes round things and `line` is for lines with nothing inside, which must show on the backdrop. */
  ink: string; line: string; paper: string; blue: string; gold: string; green: string; red: string; white: string;
  soft: string; mute: string; pit: string; wash: string;
  /** Words written straight on the backdrop, and what goes round them. */
  text: string; halo: string;
  /** What a chart is drawn on, and the shadow things throw; empty for none. */
  panel: string; shade: string;
  skin: string; hair: string; cloth: string; shirt: string; trousers: string; shoe: string;
};

const FLAT: Paint = {
  cast: 'dot', ink: '#1d2747', line: '#1d2747', paper: '#f4f7fe', blue: '#3b82f6', gold: '#ffbf3f', green: '#2fbf83', red: '#f2605c', white: '#ffffff',
  soft: '#d5dff3', mute: '#6d7a9c', pit: '#e2e8f7', wash: 'rgba(59,130,246,0.13)', text: '#1d2747', halo: '', panel: '', shade: '', skin: '#3b82f6', hair: '', cloth: '#ffffff', shirt: '', trousers: '', shoe: '',
};
const STICK: Paint = {
  cast: 'stick', ink: '#16203a', line: '#16203a', paper: '#f4f9ff', blue: '#2a6fdb', gold: '#f7b733', green: '#22a06b', red: '#e2483d', white: '#ffffff',
  soft: '#d6e2f0', mute: '#5d6c88', pit: '#26324f', wash: 'rgba(42,111,219,0.16)', text: '#16203a', halo: 'rgba(250,253,255,0.88)', panel: '#fbfdff', shade: 'rgba(12,22,50,0.32)',
  skin: '#f8f6f2', hair: '#1a1c2c', cloth: '#e2483d', shirt: '#e6f0ff', trousers: '#33406b', shoe: '#7a4a2a',
};
const PROFESSOR: Paint = {
  cast: 'professor', ink: '#15172b', line: '#f3cd8b', paper: '#f5ecd6', blue: '#3a78d6', gold: '#f0b240', green: '#2fa37c', red: '#cf4a3e', white: '#fffaf0',
  soft: '#ddd0b2', mute: '#6b6150', pit: '#070a18', wash: 'rgba(58,120,214,0.18)', text: '#fff0cf', halo: 'rgba(10,14,34,0.75)', panel: '#f9f1dd', shade: 'rgba(0,0,0,0.45)',
  skin: '#c08a5c', hair: '#c4c2ca', cloth: '#3b5170', shirt: '#fbfaf6', trousers: '#57463e', shoe: '#6b3a22',
};

export type Skin = {
  paint: Paint;
  look: Look;
  /** Where each scene plays, by turns when there is more than one. None means plain paper with a tint, and a dot that leads from shot to shot. */
  places: Record<PlainScene, Place[]> | null;
};
export const SKINS: Record<Exclude<Style, '3d' | 'creator'>, Skin> = {
  flat: { paint: FLAT, look: { ink: FLAT.ink, shadow: '', edge: '', tile: FLAT.blue, tileInk: FLAT.white, small: FLAT.mute }, places: null },
  stick: {
    paint: STICK,
    look: { rim: 15, ink: '#ffffff', shadow: 'rgba(8,16,40,0.55)', edge: 'rgba(14,22,48,0.95)', tile: STICK.gold, tileInk: STICK.ink, small: '#eef5ff' },
    places: {
      presenter: ['desk', 'city'], crowd: ['city'], coins: ['desk'], warning: ['city'], dice: ['class'], chart: ['desk'],
      bars: ['city', 'class'], gears: ['desk'], board: ['class'], calendar: ['desk'], search: ['desk'], scales: ['class'],
    },
  },
  professor: {
    paint: PROFESSOR,
    look: { rim: 13, ink: '#fff3d6', shadow: 'rgba(0,0,0,0.8)', edge: 'rgba(10,12,30,0.92)', tile: PROFESSOR.gold, tileInk: PROFESSOR.ink, small: '#f0dcb0' },
    places: {
      presenter: ['hall', 'library'], crowd: ['hall'], coins: ['tower'], warning: ['tower'], dice: ['library'], chart: ['tower'],
      bars: ['library', 'hall'], gears: ['library'], board: ['hall'], calendar: ['library'], search: ['library'], scales: ['hall'],
    },
  },
};

export const C: Paint = { ...FLAT };
export const wear = (skin: Skin): Paint => Object.assign(C, skin.paint);
