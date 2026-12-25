/**
 * What the page on screen has to say, and the one conversation with whoever sits there
 * (ADR-251). A page calls `useSay` when its data is in; the desk at the top of the page
 * says the line, and a question carries `facts`, so the answer starts from the figures
 * you are looking at.
 */

import { useEffect, useSyncExternalStore } from 'react';

import { agentsApi, assistantChat } from './api';
import type { AssistantTurn, AssistantUse } from './api';
import { fromThePage } from './pageAnswer';
import { hostOf } from './rooms';
import { answered, hush } from './voice';

export type Note = { label: string; value: string; tone?: 'up' | 'down' | 'warn'; title?: string };

export type Say = {
  /** One or two sentences, from this page's own data. */
  line: string;
  /** Up to four figures pinned on the wall. */
  notes?: Note[];
  /** A line for the screen on the desk. */
  spark?: number[];
  /** What the assistant is told is on screen. */
  facts?: string;
  tone?: 'up' | 'down' | 'warn';
  /** More true things from the same data. Click the person, or what is on the desk, for the next. */
  tips?: string[];
};

type Store<T> = { get: () => T; set: (next: T) => void; subscribe: (fn: () => void) => () => void };

function store<T>(first: T): Store<T> {
  let value = first;
  const heard = new Set<() => void>();
  return {
    get: () => value,
    set: (next) => {
      value = next;
      heard.forEach((fn) => fn());
    },
    subscribe: (fn) => {
      heard.add(fn);
      return () => heard.delete(fn);
    },
  };
}

const said = store<Record<string, Say | undefined>>({});
const NOTHING = {};

export const useSaid = (page: string): Say | undefined =>
  useSyncExternalStore(said.subscribe, said.get, () => NOTHING as Record<string, Say | undefined>)[page];

/** Called by a page once it knows something. Kept after leaving, so coming back has it at once. */
export function useSay(page: string, say: Say | null): void {
  const text = say ? JSON.stringify(say) : '';
  useEffect(() => {
    if (text && JSON.stringify(said.get()[page]) !== text) said.set({ ...said.get(), [page]: JSON.parse(text) as Say });
  }, [page, text]);
}

/** The figures on screen as plain text, for a question. */
export function factsOf(say: Say | undefined): string {
  if (!say) return '';
  const notes = (say.notes ?? []).map((n) => `${n.label}: ${n.value}`).join('; ');
  return [say.line, notes, say.facts].filter(Boolean).join('\n').slice(0, 2000);
}

/** The page in front of you and what it is called, for the conversation. */
const here = store<{ page: string; title: string }>({ page: 'dashboard', title: 'Today' });
const START = here.get();
export const useHere = (): { page: string; title: string } => useSyncExternalStore(here.subscribe, here.get, () => START);
export function setHere(page: string, title: string): void {
  const now = here.get();
  if (now.page !== page || now.title !== title) here.set({ page, title });
}

/* ---------------- the conversation ---------------- */

export type Entry = AssistantTurn & {
  /** The page it was asked on, so each answer shows who gave it. */
  page: string;
  used?: AssistantUse[];
  failed?: boolean;
  /** Set when no model could answer and the desk's own records did. */
  records?: boolean;
};

export type Chat = { thread: Entry[]; busy: boolean; open: boolean };

const KEPT = 'eulerlab.assistant.thread';
const chat = store<Chat>({ thread: [], busy: false, open: false });
const QUIET: Chat = { thread: [], busy: false, open: false };

export const useChat = (): Chat => useSyncExternalStore(chat.subscribe, chat.get, () => QUIET);

export const openChat = (open: boolean): void => chat.set({ ...chat.get(), open });

function put(thread: Entry[], busy: boolean): void {
  chat.set({ ...chat.get(), thread, busy });
  try {
    window.sessionStorage.setItem(KEPT, JSON.stringify(thread.slice(-40)));
  } catch {
    /* private window: the chat works, it is just not kept */
  }
}

export function restoreChat(): void {
  try {
    const raw = window.sessionStorage.getItem(KEPT);
    if (raw && chat.get().thread.length === 0) chat.set({ ...chat.get(), thread: JSON.parse(raw) as Entry[] });
  } catch {
    /* nothing kept */
  }
}

export const clearChat = (): void => put([], false);

/**
 * Ask whoever is on this page. The assistant answers, with the page's figures; when no
 * model can be reached, the page's own sentences answer, then the desk's records, so
 * somebody always does.
 */
export async function ask(page: string, title: string, question: string, pick = { provider: '', model: '' }): Promise<void> {
  const text = question.trim();
  if (!text || chat.get().busy) return;
  const next: Entry[] = [...chat.get().thread, { role: 'user', content: text, page }];
  hush();
  put(next, true);
  const reply = (entry: Omit<Entry, 'role'>) => {
    put([...next, { role: 'assistant', ...entry }], false);
    answered(entry.content);
  };
  const turns = next.filter((e) => !e.failed).slice(-12).map(({ role, content }) => ({ role, content }));
  let why = '';
  try {
    const got = await assistantChat(turns, pick.provider, pick.model, title, factsOf(said.get()[page]));
    if (got.ok) {
      reply({ content: got.text, used: got.used, page });
      return;
    }
    why = got.error;
  } catch (error) {
    why = error instanceof Error ? error.message : String(error);
  }
  const seen = fromThePage(text, said.get()[page]);
  if (seen) {
    const content = `${seen}\n\n(${why} So this is what the page itself says.)`;
    reply({ content, page, records: true });
    return;
  }
  try {
    const own = await agentsApi.talk(hostOf(page).agent, text);
    if (own.ok && own.answer) {
      const content = `${own.answer.text}\n\n(${why} So this is from my own records.)`;
      reply({ content, page, records: true });
      return;
    }
  } catch {
    /* the first reason is the one worth showing */
  }
  reply({ content: why, page, failed: true });
}
