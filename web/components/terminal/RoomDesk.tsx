/**
 * Who you are talking to on this page (ADR-251): somebody at their desk, what they have
 * to say about what is on screen, the figures they pinned up, and a box to ask them.
 *
 * They speak only from the page's own data (`lib/desk.useSay`). A question goes to the
 * assistant with those figures; if no model can be reached, the desk answers from its
 * own records. Fold it away and it stays folded.
 */

'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { ChevronDown, ChevronUp, MessageCircle, SendHorizontal } from 'lucide-react';

import type { AgentActivity, DeskState } from '@/lib/api';
import { ask, openChat, useChat, useSaid } from '@/lib/desk';
import { hostOf, marketHours } from '@/lib/rooms';
import { useNow } from '@/lib/useNow';
import { Portrait } from './OfficePerson';
import { RoomScene } from './RoomScene';
import { AloudButton, MicButton, ReadButton } from './Voice';
import './room.css';

const FOLDED = 'eulerlab.desk.folded';

const STATE: Record<AgentActivity['state'], DeskState> = {
  running: 'working',
  paused: 'paused',
  ok: 'done',
  skipped: 'idle',
  over_budget: 'idle',
  refused: 'problem',
  failed: 'problem',
  stopped: 'paused',
  idle: 'idle',
};

/** The words arrive the way speech does, unless motion is turned off. */
function useSpoken(text: string): { shown: string; talking: boolean } {
  const [count, setCount] = useState(text.length);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setCount(text.length);
      return undefined;
    }
    setCount(0);
    // About two seconds at most: a long answer is there to be read, not watched.
    const step = Math.max(3, Math.ceil(text.length / 90));
    const timer = window.setInterval(() => {
      setCount((n) => {
        if (n >= text.length) window.clearInterval(timer);
        return Math.min(text.length, n + step);
      });
    }, 22);
    return () => window.clearInterval(timer);
  }, [text]);
  return { shown: text.slice(0, count), talking: count < text.length };
}

export function RoomDesk({
  page,
  title,
  agent,
  dark,
  onLamp,
  children,
}: {
  page: string;
  title: string;
  /** This desk's agent, when the staff list has loaded. */
  agent?: AgentActivity;
  dark: boolean;
  onLamp: () => void;
  /** The page's agents, under the figures. */
  children?: ReactNode;
}) {
  const host = hostOf(page);
  const say = useSaid(page);
  const chat = useChat();
  const now = useNow();
  const [draft, setDraft] = useState('');
  const [tip, setTip] = useState(0);
  const [aside, setAside] = useState('');
  const [folded, setFolded] = useState(false);
  const [since, setSince] = useState(0);

  useEffect(() => {
    try {
      setFolded(window.localStorage.getItem(FOLDED) === '1');
    } catch {
      /* no storage: it opens unfolded */
    }
  }, []);
  // A new page is a new conversation at the desk; the chat panel keeps the whole of it.
  useEffect(() => {
    setTip(0);
    setAside('');
    setDraft('');
    setSince(chat.thread.length);
    // Only on arriving: later messages are the conversation itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page]);

  const fold = (next: boolean) => {
    setFolded(next);
    try {
      window.localStorage.setItem(FOLDED, next ? '1' : '0');
    } catch {
      /* lasts for this visit */
    }
  };

  const last = chat.thread.length > since ? chat.thread[chat.thread.length - 1] : undefined;
  const answer = !chat.busy && last?.role === 'assistant' && last.page === page ? last : undefined;
  const lines = useMemo(() => [say?.line ?? host.hello, ...(say?.tips ?? [])], [say, host.hello]);
  const words = aside || (chat.busy ? 'Let me look that up…' : answer ? answer.content : lines[tip % lines.length]);
  const long = words.length > 320;
  const { shown, talking } = useSpoken(words);

  const next = useCallback(() => {
    setAside('');
    setSince(chat.thread.length);
    setTip((n) => n + 1);
  }, [chat.thread.length]);
  const send = (text: string) => {
    setAside('');
    setDraft('');
    void ask(page, title, text);
  };
  const state: DeskState = agent ? STATE[agent.state] : 'idle';

  if (folded) {
    return (
      <section className="rd is-folded" aria-label={`${host.name}, ${host.role}`}>
        <Portrait name={host.agent} state={state} />
        <h1>{title}</h1>
        <p>{say?.line ?? host.hello}</p>
        <button type="button" className="rd-fold" onClick={() => fold(false)}>
          <ChevronDown size={15} /> Open the desk
        </button>
      </section>
    );
  }

  return (
    <section className="rd" data-tone={say?.tone} aria-label={`${host.name}, ${host.role}`}>
      <RoomScene
        agent={host.agent}
        state={state}
        prop={host.prop}
        spark={say?.spark}
        talking={talking}
        now={now}
        dark={dark}
        onPerson={next}
        onTime={() => setAside(`${marketHours(Date.now()).line}. The exchange opens at 09:15 and closes at 15:30, holidays aside.`)}
        onLamp={onLamp}
      />
      <div className="rd-talk">
        <header>
          <h1>{title}</h1>
          <span>
            {host.name}, {host.role}
          </span>
        </header>
        <div className="rd-says" data-failed={answer?.failed} data-long={long || undefined} aria-live="polite">
          {/* The whole answer, here: a long one scrolls (ADR-258). */}
          <p tabIndex={long ? 0 : undefined}>
            <span className="rd-shown">{shown}</span>
            <span className="rd-ghost" aria-hidden="true">
              {words.slice(shown.length)}
            </span>
          </p>
          {answer && !chat.busy && (
            <>
              <button type="button" className="rd-more" onClick={() => openChat(true)}>
                <MessageCircle size={13} /> Open the whole conversation
              </button>
              <ReadButton text={answer.content} />
            </>
          )}
        </div>
        <div className="rd-asks">
          {host.asks.map((q) => (
            <button key={q} type="button" disabled={chat.busy} onClick={() => send(q)}>
              {q}
            </button>
          ))}
        </div>
        <form
          className="rd-ask"
          onSubmit={(e) => {
            e.preventDefault();
            if (draft.trim()) send(draft);
          }}
        >
          <input
            aria-label={`Ask ${host.name}`}
            placeholder={`Ask ${host.name}, or speak`}
            maxLength={1000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <MicButton disabled={chat.busy} onWords={setDraft} onSaid={send} />
          <button type="submit" aria-label="Ask" disabled={chat.busy || !draft.trim()}>
            <SendHorizontal size={15} />
          </button>
          <AloudButton />
        </form>
      </div>
      <aside className="rd-wall">
        {/* The cards' place is kept while the page loads, so nothing below moves when they arrive. */}
        {!say && (
          <dl className="rd-wait" aria-hidden="true">
            {[0, 1, 2, 3].map((i) => (
              <div key={i}>
                <dt>&nbsp;</dt>
                <dd>&nbsp;</dd>
              </div>
            ))}
          </dl>
        )}
        {(say?.notes ?? []).length > 0 && (
          <dl>
            {say?.notes?.map((n, i) => (
              <div key={n.label} data-tone={n.tone} data-turn={i % 3} title={n.title}>
                <dt>{n.label}</dt>
                <dd>{n.value}</dd>
              </div>
            ))}
          </dl>
        )}
        <div className="rd-crew">{children}</div>
      </aside>
      <button type="button" className="rd-fold" aria-label="Fold the desk away" title="Fold the desk away" onClick={() => fold(true)}>
        <ChevronUp size={15} />
      </button>
    </section>
  );
}
