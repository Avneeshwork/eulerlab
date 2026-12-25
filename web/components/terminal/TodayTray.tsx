/**
 * What is on your own desk today (ADR-251): the decisions that wait, how the paper books
 * stand, and tomorrow's first ideas. Three things to pick up, each opening its page.
 */

'use client';

import { useEffect, useState } from 'react';
import { ArrowRight, Inbox, Lightbulb, NotebookTabs } from 'lucide-react';

import { agentsApi, api, stockResearch } from '@/lib/api';
import type { AgentItem, Deployment, StockResearch } from '@/lib/api';
import { bookTotals } from '@/lib/books';
import { inr, signed } from './ui';

export function TodayTray() {
  const [items, setItems] = useState<AgentItem[] | null>(null);
  const [books, setBooks] = useState<Deployment[] | null>(null);
  const [ideas, setIdeas] = useState<StockResearch | null>(null);
  useEffect(() => {
    agentsApi.inbox().then((r) => setItems(r.items)).catch(() => setItems([]));
    api.deployments().then((r) => setBooks(r.deployments)).catch(() => setBooks([]));
    stockResearch().then((r) => r.ok && setIdeas(r)).catch(() => undefined);
  }, []);
  const go = (hash: string) => () => {
    window.location.hash = hash;
  };
  const total = books && bookTotals(books);
  const picks = ideas ? (ideas.books?.swing?.ideas ?? []).slice(0, 3).map((i) => i.symbol) : [];
  return (
    <div className="today-tray">
      <button type="button" onClick={go('agents/results')} data-tone={items?.length ? 'warn' : undefined}>
        <Inbox size={20} aria-hidden="true" />
        <span>
          <b>{items === null ? 'Your inbox' : items.length ? `${items.length} to decide` : 'Nothing to decide'}</b>
          <em>{items === null ? 'Looking…' : items[0]?.title ?? 'The agents carry on by themselves.'}</em>
        </span>
        <ArrowRight size={15} aria-hidden="true" />
      </button>
      <button type="button" onClick={go('live')} data-tone={total && total.made < 0 ? 'down' : 'up'}>
        <NotebookTabs size={20} aria-hidden="true" />
        <span>
          <b>{total ? `${total.trading} paper books, ${signed(total.back)}` : 'Paper books'}</b>
          <em>
            {total
              ? `${total.made < 0 ? '−' : '+'}${inr(Math.abs(total.made))} on ${inr(total.put)}${total.stuck ? `. ${total.stuck} need a look` : ''}`
              : 'Adding up…'}
          </em>
        </span>
        <ArrowRight size={15} aria-hidden="true" />
      </button>
      <button type="button" onClick={go('screener')}>
        <Lightbulb size={20} aria-hidden="true" />
        <span>
          <b>{picks.length ? picks.join(', ') : 'Stock picks'}</b>
          <em>{ideas ? `Top swing ideas after ${ideas.as_of}. None has passed the gate.` : 'No list has been made yet.'}</em>
        </span>
        <ArrowRight size={15} aria-hidden="true" />
      </button>
    </div>
  );
}
