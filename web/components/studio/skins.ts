/**
 * The looks a drawn film can wear (ADR-257): the same acts, with other paint, another cast,
 * another place and another way with the camera. `C` holds the paint in use; `wear` changes
 * it, and a film does that at the start of every picture, so two films never mix.
 */

import type { Scene, Style } from '@/lib/film';

import type { Look } from './over';
import type { Place } from './places';

export type Cast = 'dot' | 'stick' | 'royal';
type Paint = {
  cast: Cast;
  /** `ink` goes round things and `line` is for lines with nothing inside, which must show on the backdrop. */
  ink: string; line: string; paper: string; blue: string; gold: string; green: string; red: string; white: string;
  soft: string; mute: string; pit: string; wash: string;
  /** Words written straight on the backdrop, and what goes round them. */
  text: string; halo: string;
  /** What a chart is drawn on, and the shadow things throw; empty for none. */
  panel: string; shade: string;
  skin: string; hair: string; cloth: string;
};

const FLAT: Paint = {
  cast: 'dot', ink: '#1d2747', line: '#1d2747', paper: '#f4f7fe', blue: '#3b82f6', gold: '#ffbf3f', green: '#2fbf83', red: '#f2605c', white: '#ffffff',
  soft: '#d5dff3', mute: '#6d7a9c', pit: '#e2e8f7', wash: 'rgba(59,130,246,0.13)', text: '#1d2747', halo: '', panel: '', shade: '', skin: '#3b82f6', hair: '', cloth: '#ffffff',
};
const STICK: Paint = {
  cast: 'stick', ink: '#24131a', line: '#24131a', paper: '#fbf3e2', blue: '#2f6fb5', gold: '#f5b52e', green: '#2f9a63', red: '#d9482f', white: '#fffaf0',
  soft: '#e6d8bf', mute: '#7a6350', pit: '#5b3520', wash: 'rgba(47,111,181,0.16)', text: '#24131a', halo: 'rgba(255,248,232,0.85)', panel: '#fff8e8', shade: 'rgba(40,18,10,0.35)',
  skin: '#f7f4ef', hair: '#1f1418', cloth: '#1f7a74',
};
const ROYAL: Paint = {
  cast: 'royal', ink: '#2a0f12', line: '#f0c25a', paper: '#f3e0b5', blue: '#6b4fc4', gold: '#f2b632', green: '#1f9d74', red: '#b8273a', white: '#fbeecb',
  soft: '#dcc48f', mute: '#7d5a2e', pit: '#120308', wash: 'rgba(107,79,196,0.2)', text: '#ffe9b8', halo: 'rgba(30,8,10,0.75)', panel: '#f6e3b8', shade: 'rgba(0,0,0,0.5)',
  skin: '#a8683d', hair: '#170d0e', cloth: '#5a2a8c',
};

export type Skin = {
  paint: Paint;
  look: Look;
  /** Where each scene plays. None means plain paper with a tint, and a dot that leads from shot to shot. */
  places: Record<Scene, Place> | null;
};
export const SKINS: Record<Exclude<Style, '3d'>, Skin> = {
  flat: { paint: FLAT, look: { ink: FLAT.ink, shadow: '', edge: '', tile: FLAT.blue, tileInk: FLAT.white, small: FLAT.mute }, places: null },
  stick: {
    paint: STICK,
    look: { rim: 15, ink: '#ffffff', shadow: 'rgba(30,10,0,0.6)', edge: 'rgba(22,10,12,0.95)', tile: STICK.gold, tileInk: STICK.ink, small: '#fff3d6' },
    places: { presenter: 'street', crowd: 'street', coins: 'street', warning: 'street', dice: 'street', chart: 'field', bars: 'field', gears: 'field', board: 'office', calendar: 'office', search: 'office', scales: 'office' },
  },
  royal: {
    paint: ROYAL,
    look: { rim: 13, ink: '#ffeec4', shadow: 'rgba(0,0,0,0.8)', edge: 'rgba(24,5,10,0.92)', tile: ROYAL.gold, tileInk: ROYAL.ink, small: '#f0d79a' },
    places: { presenter: 'court', board: 'court', scales: 'court', crowd: 'court', coins: 'vault', bars: 'vault', gears: 'vault', dice: 'vault', chart: 'night', warning: 'night', calendar: 'night', search: 'night' },
  },
};

export const C: Paint = { ...FLAT };
export const wear = (skin: Skin): Paint => Object.assign(C, skin.paint);
