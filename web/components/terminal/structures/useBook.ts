'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { onOrders } from '@/lib/liveStream';
import { say } from '@/lib/paper';
import { usePoll } from '@/lib/usePoll';
import type { BookMoney, StructureBook } from '@/lib/structures';

const RATES = { busyMs: 1_500, idleMs: 8_000 };
export const wordsOf = (problem: unknown) => (problem instanceof Error ? problem.message : 'The workbench server did not answer');

export type Act = (what: string, body?: object) => Promise<boolean>;

/** One book of structures, read again often while something is open: its profit moves. */
export function useBook(money: BookMoney): { book: StructureBook | null; problem: string; act: Act } {
  const [held, setHeld] = useState<StructureBook | null>(null);
  const [problem, setProblem] = useState('');
  const asked = useRef(0);
  const shown = useRef(0);
  const heard = useRef<Set<string> | null>(null);

  // Replies can overtake each other: an older one never replaces a newer.
  const take = useCallback(async (ask: Promise<StructureBook>) => {
    asked.current += 1;
    const mine = asked.current;
    const book = await ask;
    if (mine < shown.current) return;
    shown.current = mine;
    const known = heard.current;
    // What happened before this page opened is in the list, not in a pop-up.
    if (known) book.notes.filter(({ id }) => !known.has(id)).forEach(({ text, tone }) => say(text, tone));
    heard.current = new Set(book.notes.map(({ id }) => id));
    setHeld(book);
    setProblem('');
  }, []);
  const read = useCallback(() => {
    take(api.structureBook(money)).catch((failed) => setProblem(wordsOf(failed)));
  }, [money, take]);

  useEffect(() => {
    heard.current = null;
    shown.current = asked.current + 1; // replies about the other book are dropped
    asked.current += 1;
    return onOrders(read);
  }, [read]);
  const book = held?.money === money ? held : null;
  usePoll(read, RATES, Boolean(book?.open.length));

  const act: Act = async (what, body = {}) => {
    try {
      await take(api.structureAct(money, what, body));
      return true;
    } catch (failed) {
      say(wordsOf(failed), 'bad');
      read();
      return false;
    }
  };
  return { book, problem, act };
}
