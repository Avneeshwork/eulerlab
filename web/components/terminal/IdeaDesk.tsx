'use client';

/**
 * Help beside the Ideas table (ADR-261): ask about a stock, or tick a few and compare them.
 * It is the page's one conversation (`lib/desk`), so an answer here is also in the chat panel.
 */

import { useState } from 'react';
import { MessageCircle, SendHorizontal, X } from 'lucide-react';

import { ask, openChat, useChat } from '@/lib/desk';
import { comparison } from '@/lib/ideas';
import { hostOf } from '@/lib/rooms';

const PAGE = 'screener';

export function askIdeas(question: string): void {
  void ask(PAGE, 'Stock picks', question);
}

export function IdeaDesk({ picked, onDrop, first }: { picked: string[]; onDrop: (symbol: string) => void; first?: string }) {
  const chat = useChat();
  const host = hostOf(PAGE);
  const [draft, setDraft] = useState('');
  const said = chat.thread.filter((e) => e.page === PAGE).slice(-2);
  const asks = [
    ...(first ? [`Why is ${first} on the list?`] : []),
    'Which stocks are on both lists?',
    'Which of these have results due soon?',
    'Which of these look expensive?',
  ];
  return (
    <aside className="tpanel idea-desk" aria-label="Help choosing">
      <h3>Ask {host.name}</h3>
      <p className="ui-sub">Tick stocks in the table to compare them.</p>
      {picked.length > 0 && (
        <div className="idea-picked">
          {picked.map((s) => (
            <button key={s} type="button" className="ui-chip" title={`Take ${s} out`} onClick={() => onDrop(s)}>
              {s} <X size={11} aria-hidden="true" />
            </button>
          ))}
          <button type="button" className="tbtn go sm" disabled={picked.length < 2 || chat.busy} onClick={() => askIdeas(comparison(picked))}>
            Compare
          </button>
        </div>
      )}
      {said.length > 0 && (
        <div className="idea-said" aria-live="polite">
          {said.map((e, i) => (
            <p key={`${i}${e.role}`} data-role={e.role} data-failed={e.failed || undefined}>
              {e.content}
            </p>
          ))}
          {chat.busy && <p className="ui-sub">Looking that up…</p>}
          <button type="button" className="idea-more" onClick={() => openChat(true)}>
            <MessageCircle size={13} aria-hidden="true" /> Whole conversation
          </button>
        </div>
      )}
      <div className="idea-asks">
        {asks.map((q) => (
          <button key={q} type="button" disabled={chat.busy} onClick={() => askIdeas(q)}>
            {q}
          </button>
        ))}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!draft.trim()) return;
          askIdeas(draft);
          setDraft('');
        }}
      >
        <input aria-label={`Ask ${host.name} about these stocks`} placeholder="Ask about these stocks" maxLength={1000} value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button type="submit" className="tbtn go sm" aria-label="Ask" disabled={chat.busy || !draft.trim()}>
          <SendHorizontal size={14} />
        </button>
      </form>
    </aside>
  );
}
