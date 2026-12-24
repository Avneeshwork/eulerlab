/**
 * Pure helpers for the office screen (ADR-243): what each state looks like, which
 * folders are new since the last frame, and stepping through a replayed day. Kept
 * apart from the component so `npm test` can pin them.
 */

export type State = 'working' | 'paused' | 'waiting' | 'problem' | 'late' | 'done' | 'idle' | 'off';
export type Tone = 'brand' | 'up' | 'down' | 'caveat' | 'none';

/** The word on the lamp and its colour. Colour is never the only sign: the word is always there. */
export const STATES: Record<State, { word: string; tone: Tone }> = {
  working: { word: 'Working', tone: 'brand' },
  paused: { word: 'Paused', tone: 'caveat' },
  waiting: { word: 'Needs you', tone: 'caveat' },
  problem: { word: 'Problem', tone: 'down' },
  late: { word: 'Late', tone: 'caveat' },
  done: { word: 'Done', tone: 'up' },
  idle: { word: 'Not started', tone: 'none' },
  off: { word: 'Off', tone: 'none' },
};

export function clock(at: string): string {
  const t = new Date(at).getTime();
  if (!at || Number.isNaN(t)) return '';
  return new Date(t + 330 * 60_000).toISOString().slice(11, 16);
}

type Folder = { id: string; from: string; to: string };

/**
 * The folders to walk across the room: those the last frame did not have. The first
 * frame walks none, or opening the page would replay the whole day at once.
 */
export function newFolders<T extends Folder>(seen: Set<string> | null, now: T[]): T[] {
  if (seen === null) return [];
  return now.filter((f) => !seen.has(f.id));
}

/** "Checked", "asks you to decide": who a place is, for a list line. */
export function place(name: string, titles: Map<string, string>): string {
  if (name === 'ceo') return 'You';
  if (name === 'gate') return 'The gate';
  if (name === 'doctor') return 'The doctor';
  if (name === 'work') return 'The task runner';
  return titles.get(name) ?? name.replace(/_/g, ' ');
}

/** The start and end of an IST day, `YYYY-MM-DD`, in epoch ms. */
export function dayBounds(day: string): [number, number] {
  const start = new Date(`${day}T00:00:00+05:30`).getTime();
  return [start, start + 86_400_000 - 1000];
}

/** The next moment something happened after `at`, or '' at the end of the day. */
export function nextMark(marks: string[], at: string): string {
  const now = new Date(at).getTime();
  return marks.find((m) => new Date(m).getTime() > now) ?? '';
}

export function rupees(n: number): string {
  if (n > 0 && n < 1) return 'under ₹1';
  return `₹${Math.round(n).toLocaleString('en-IN')}`;
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

export type Line = {
  id: string;
  at: string;
  mine: boolean;
  text: string;
  how: string;
  /** Left for the desk's work, not asked: it is read by a run, not answered. */
  instruction: boolean;
  readAt: string;
};

/** Questions, answers and instructions as one conversation, in the order they were said. */
export function conversation(
  talk: { id: string; at: string; by: string; text: string; how: string }[],
  notes: { id: string; at: string; text: string; read_at: string }[],
): Line[] {
  const lines: Line[] = [
    ...talk.map((t) => ({ id: t.id, at: t.at, mine: t.by === 'ceo', text: t.text, how: t.how, instruction: false, readAt: '' })),
    ...notes.map((n) => ({ id: n.id, at: n.at, mine: true, text: n.text, how: '', instruction: true, readAt: n.read_at })),
  ];
  return lines.sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime());
}
