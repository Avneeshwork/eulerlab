/** What the Trade page remembers in this browser: the arrangement of charts,
 *  arrangements saved by name, and the watchlist. */

import type { SerializedDockview } from 'dockview-react';
import { COINS, INDICES } from './symbols.ts';

export type Preset = 'one' | 'two' | 'three' | 'four';
/** Where each chart goes: beside or below an earlier one, by its position. */
export const PRESETS: Record<Preset, { label: string; at: ({ of: number; direction: 'right' | 'below' } | null)[] }> = {
  one: { label: 'One chart', at: [null] },
  two: { label: 'Two side by side', at: [null, { of: 0, direction: 'right' }] },
  three: { label: 'One large, two small', at: [null, { of: 0, direction: 'right' }, { of: 1, direction: 'below' }] },
  four: {
    label: 'Four',
    at: [null, { of: 0, direction: 'right' }, { of: 0, direction: 'below' }, { of: 1, direction: 'below' }],
  },
};

export const FIRST_WATCHLIST = [...INDICES, 'NSE:RELIANCE', 'NSE:HDFCBANK', 'NSE:ICICIBANK', 'NSE:INFY', 'NSE:TCS', ...COINS.slice(0, 3)];

/** Panels linked by colour change symbol together. */
export const LINKS = ['', 'blue', 'amber', 'green'] as const;

const KEYS = { now: 'eulerlab.trade.now', saved: 'eulerlab.trade.saved', watch: 'eulerlab.trade.watch' };

function read(key: string): unknown {
  try {
    return JSON.parse(window.localStorage.getItem(key) ?? 'null');
  } catch {
    return null;
  }
}
function write(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* not remembered */
  }
}

const isLayout = (value: unknown): value is SerializedDockview =>
  typeof value === 'object' && value !== null && 'grid' in value && 'panels' in value;

export const readNow = () => {
  const saved = read(KEYS.now);
  return isLayout(saved) ? saved : null;
};
export const writeNow = (layout: SerializedDockview) => write(KEYS.now, layout);

export const readSaved = (): Record<string, SerializedDockview> => {
  const saved = read(KEYS.saved);
  if (typeof saved !== 'object' || saved === null) return {};
  return Object.fromEntries(Object.entries(saved).filter(([, layout]) => isLayout(layout)));
};
export const writeSaved = (layouts: Record<string, SerializedDockview>) => write(KEYS.saved, layouts);

export const readWatch = (): string[] => {
  const saved = read(KEYS.watch);
  return Array.isArray(saved) ? saved.filter((key): key is string => typeof key === 'string') : FIRST_WATCHLIST;
};
export const writeWatch = (keys: string[]) => write(KEYS.watch, keys);
