'use client';

/**
 * The Content screen (ADR-248): ask for a draft, see the week, and read, edit, approve and
 * copy what the content agent wrote. It has no way to post: you paste the text yourself.
 */

import { Check, Copy, PenLine } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { FilmDesk } from '@/components/terminal/FilmDesk';
import { Skeleton } from '@/components/terminal/Skeleton';
import { ago } from '@/lib/aiFlow';
import { agentsApi } from '@/lib/api';
import type { ContentDraft, ContentResponse } from '@/lib/api';
import { FORMS, STATES, first, size } from '@/lib/content';
import type { Form } from '@/lib/content';
import { AGENTS_TAB } from '@/lib/poll';
import { usePoll } from '@/lib/usePoll';

import './content.css';

const KINDS: Record<string, string> = {
  explainer: 'Explains a market idea',
  lesson: 'A mistake and what it taught',
  research: 'Something we looked up',
  build: 'How we built it',
};

function Ask({ running, onStarted }: { running: boolean; onStarted: () => void }) {
  const [topic, setTopic] = useState('');
  const [form, setForm] = useState<Form>('post');
  const [error, setError] = useState('');
  const start = () =>
    agentsApi
      .run('content', { form, ...(topic.trim() ? { topic: topic.trim() } : {}) })
      .then((r) => {
        setError(r.ok ? '' : r.error ?? 'It could not start');
        onStarted();
      })
      .catch((e: unknown) => setError(String(e)));
  return (
    <form
      className="ct-ask"
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <input
        aria-label="Topic"
        placeholder="A topic, for example implied volatility. Empty lets it choose."
        maxLength={200}
        value={topic}
        onChange={(e) => setTopic(e.target.value)}
      />
      <select aria-label="Format" value={form} onChange={(e) => setForm(e.target.value as Form)}>
        {Object.entries(FORMS).map(([id, label]) => (
          <option key={id} value={id}>
            {label}
          </option>
        ))}
      </select>
      <button type="submit" className="tbtn go" disabled={running}>
        {running ? 'Writing…' : 'Write a draft'}
      </button>
      {error && <p className="tnote bad">{error}</p>}
    </form>
  );
}

function Editor({ draft, onChange }: { draft: ContentDraft; onChange: () => void }) {
  const [text, setText] = useState(draft.text);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const changed = text.trim() !== draft.text.trim();
  const state = STATES[draft.state];

  const act = async (work: () => Promise<{ ok: boolean; error?: string }>, done: string) => {
    try {
      const r = await work();
      setError(r.ok ? '' : r.error ?? 'It was not saved');
      setNote(r.ok ? done : '');
    } catch (e: unknown) {
      setError(String(e));
      return false;
    }
    onChange();
    return true;
  };
  const save = () => act(() => agentsApi.saveDraft(draft.id, { text }), 'Saved');
  const decide = async (decision: 'approved' | 'dismissed') => {
    if (decision === 'approved' && changed) {
      const kept = await agentsApi.saveDraft(draft.id, { text }).catch((e: unknown) => ({ ok: false, error: String(e) }));
      if (!kept.ok) {
        setError(kept.error ?? 'Your edit was not saved, so nothing was approved');
        return;
      }
    }
    await act(
      () => agentsApi.decide(draft.id, decision),
      decision === 'approved' ? 'Approved. Copy it and post it yourself.' : 'Rejected. This story will not be used again.',
    );
  };
  const copy = () =>
    navigator.clipboard
      .writeText(text)
      .then(() => setNote('Copied'))
      .catch(() => setError('The browser did not allow copying. Select the text and copy it.'));

  return (
    <article className="ct-draft">
      <header>
        <span className="ct-chip" data-tone={state.tone}>
          {state.word}
        </span>
        <h3>{draft.title.replace(/^[^:]+: /, '')}</h3>
        <p className="tfine">
          {FORMS[draft.form]} · {draft.by === 'template' ? 'from the fixed template, no model' : `written by ${draft.by}`}
          {draft.edited && ' · edited by you'} · from {draft.source}
        </p>
      </header>
      <textarea aria-label="Draft" value={text} maxLength={12000} onChange={(e) => setText(e.target.value)} />
      <div className="ct-under">
        <span className="tfine">{size(text, draft.form)}</span>
        {changed ? (
          <button type="button" className="tbtn sm" onClick={() => void save()}>
            Save my edit
          </button>
        ) : (
          draft.problems.length === 0 && (
            <span className="ct-clean">
              <Check size={14} /> No rule broken
            </span>
          )
        )}
      </div>
      {!changed && draft.problems.length > 0 && (
        <ul className="ct-problems">
          {draft.problems.map((p) => (
            <li key={p}>This {p}</li>
          ))}
        </ul>
      )}
      <div className="ct-acts">
        {draft.state === 'waiting' && (
          <>
            <button type="button" className="tbtn go" onClick={() => void decide('approved')}>
              {changed ? 'Save and approve' : draft.problems.length > 0 ? 'Approve anyway' : 'Approve'}
            </button>
            <button type="button" className="tbtn" onClick={() => void decide('dismissed')}>
              Reject
            </button>
          </>
        )}
        <button type="button" className="tbtn" onClick={() => void copy()}>
          <Copy size={14} /> Copy
        </button>
        {draft.state === 'approved' && (
          <button
            type="button"
            className="tbtn"
            onClick={() => void act(() => agentsApi.saveDraft(draft.id, { posted: true }), 'Marked as posted')}
          >
            I posted it
          </button>
        )}
        {error ? <span className="ct-bad">{error}</span> : note && <span className="tfine">{note}</span>}
      </div>
      {(draft.form === 'script' || draft.form === 'long') && draft.state !== 'dismissed' && <FilmDesk draft={draft} unsaved={changed} />}
      {draft.facts && (
        <details>
          <summary>What it was written from</summary>
          <p className="ct-facts">{draft.facts}</p>
        </details>
      )}
    </article>
  );
}

export function ContentDesk() {
  const [data, setData] = useState<ContentResponse | null>(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState('');

  const read = useCallback(() => {
    agentsApi
      .content()
      .then((r) => {
        setData(r);
        setError('');
      })
      .catch((e: unknown) => setError(String(e)));
  }, []);
  usePoll(read, AGENTS_TAB, data?.running ?? false);
  useEffect(read, [read]);

  if (error && !data) return <p className="tnote bad">The drafts could not be read: {error}</p>;
  if (!data) return <Skeleton label="Reading the drafts" />;
  const shown = data.drafts.find((d) => d.id === (open || first(data.drafts)));
  const today = new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10);
  return (
    <div className="ct">
      <header className="ct-head">
        <h2>Marketing and content</h2>
        <p>
          Drafts come from this project&apos;s own research and mistakes. The agent cannot post: you edit, approve, and
          paste it where you like.
        </p>
      </header>
      <Ask running={data.running} onStarted={read} />
      {data.last && !data.running && ['failed', 'refused'].includes(data.last.status) && (
        <p className="tnote bad">Last run: {data.last.summary}</p>
      )}
      <ol className="ct-week" aria-label="This week">
        {data.week.map((slot) => (
          <li key={slot.day} data-today={slot.day === today} data-past={slot.day < today}>
            <b>{slot.weekday.slice(0, 3)}</b>
            <span>{FORMS[slot.form]}</span>
            <p>{slot.title || KINDS[slot.kind]}</p>
          </li>
        ))}
      </ol>
      {data.drafts.length === 0 ? (
        <p className="ct-none">
          <PenLine size={18} /> No drafts yet. Press “Write a draft”, or wait for the one it writes after the close each
          weekday.
        </p>
      ) : (
        <div className="ct-body">
          <ul className="ct-list" aria-label="Drafts">
            {data.drafts.map((d) => (
              <li key={d.id}>
                <button type="button" aria-current={d.id === shown?.id} onClick={() => setOpen(d.id)}>
                  <b>{d.title.replace(/^[^:]+: /, '')}</b>
                  <span>
                    <i data-tone={STATES[d.state].tone} /> {STATES[d.state].word} · {FORMS[d.form]} ·{' '}
                    {ago(d.at, Date.now())}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {shown && <Editor key={shown.id} draft={shown} onChange={read} />}
        </div>
      )}
    </div>
  );
}
