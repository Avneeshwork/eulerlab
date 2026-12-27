/** Pure helpers for the Content screen (ADR-248): what a draft is, how long, and what is next. */

export type DraftState = 'waiting' | 'approved' | 'dismissed' | 'posted';
export type Form = 'post' | 'thread' | 'article' | 'script' | 'long';

export const FORMS: Record<Form, string> = {
  post: 'LinkedIn post',
  thread: 'X thread',
  article: 'Article',
  script: 'Short video script',
  long: 'Long video script',
};

export const STATES: Record<DraftState, { word: string; tone: 'idea' | 'pass' | 'archived' | 'info' }> = {
  waiting: { word: 'Waiting for you', tone: 'idea' },
  approved: { word: 'Approved', tone: 'pass' },
  posted: { word: 'Posted', tone: 'info' },
  dismissed: { word: 'Rejected', tone: 'archived' },
};

/** A thread is written with a blank line between posts, as `content_rules.thread_posts` reads it. */
export function posts(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
}

/** "212 words", "7 posts, longest 248 of 280", "164 words, about 66 seconds aloud". */
export function size(text: string, form: Form): string {
  if (form === 'thread') {
    const all = posts(text);
    return `${all.length} posts, longest ${Math.max(0, ...all.map((p) => p.length))} of 280`;
  }
  const words = text.split(/\s+/).filter(Boolean).length;
  if (form === 'long') return `${words} words, about ${Math.max(1, Math.round(words / 150))} minutes aloud`;
  return form === 'script' ? `${words} words, about ${Math.round(words / 2.5)} seconds aloud` : `${words} words`;
}

/** The draft to open first: the newest that waits, else the newest. */
export function first<T extends { id: string; state: DraftState }>(drafts: T[]): string {
  return (drafts.find((d) => d.state === 'waiting') ?? drafts[0])?.id ?? '';
}

/** What you choose first. A video is a script, short or long, in one of the film's styles. */
export const KINDS_TO_MAKE = { article: 'Article', post: 'LinkedIn post', thread: 'X thread', video: 'Video' };
export type Make = keyof typeof KINDS_TO_MAKE;
export const LENGTHS = { script: 'Short, about a minute', long: 'Long, 6 to 9 minutes' };
export type Length = keyof typeof LENGTHS;
export const isScript = (form: Form): form is Length => form === 'script' || form === 'long';
