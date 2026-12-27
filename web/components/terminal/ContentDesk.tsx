'use client';

/**
 * The Content screen (ADR-248): ask for a draft, see the week, and read, edit, approve and
 * copy what the content agent wrote. It has no way to post: you paste the text yourself.
 */

import { Check, Clapperboard, Copy, PenLine } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';

import { Choice, FilmDesk } from '@/components/terminal/FilmDesk';
import { Skeleton } from '@/components/terminal/Skeleton';
import { ago } from '@/lib/aiFlow';
import { agentsApi } from '@/lib/api';
import type { ContentDraft, ContentResponse } from '@/lib/api';
import { blocks, html } from '@/lib/article';
import type { Inline } from '@/lib/article';
import { FORMS, KINDS_TO_MAKE, LENGTHS, STATES, first, isScript, size } from '@/lib/content';
import type { Length, Make } from '@/lib/content';
import { STYLES } from '@/lib/film';
import type { Style } from '@/lib/film';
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
  const [make, setMake] = useState<Make>('article');
  const [length, setLength] = useState<Length>('script');
  const [style, setStyle] = useState<Style>('flat');
  const [error, setError] = useState('');
  const start = () =>
    agentsApi
      .run('content', {
        ...(make === 'video' ? { form: length, style } : { form: make }),
        ...(topic.trim() ? { topic: topic.trim() } : {}),
      })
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
      <Choice<Make> label="What to make" value={make} among={KINDS_TO_MAKE} onPick={setMake} />
      {make === 'video' && (
        <div className="ct-video">
          <span className="tfine">Length</span>
          <Choice<Length> label="Length of the video" value={length} among={LENGTHS} onPick={setLength} />
          <span className="tfine">Style</span>
          <Choice<Style> label="Style of the video" value={style} among={STYLES} onPick={setStyle} />
        </div>
      )}
      <textarea
        aria-label="Topic"
        rows={2}
        placeholder="What should it be about? Say it in your own words. Empty lets the agent choose."
        maxLength={600}
        value={topic}
        onChange={(e) => setTopic(e.target.value)}
      />
      <button type="submit" className="tbtn go" disabled={running}>
        {running ? 'Writing…' : make === 'video' ? 'Write the script' : 'Write a draft'}
      </button>
      {make === 'article' && <p className="tfine">An article takes about 10 minutes: it finds sources, plans, writes and edits.</p>}
      {error && <p className="tnote bad">{error}</p>}
    </form>
  );
}

const Words = ({ parts }: { parts: Inline[] }) =>
  parts.map((p, i) =>
    p.kind === 'link' ? (
      <a key={i} href={p.url} target="_blank" rel="noreferrer">
        {p.text}
      </a>
    ) : p.kind === 'bold' ? (
      <b key={i}>{p.text}</b>
    ) : p.kind === 'italic' ? (
      <em key={i}>{p.text}</em>
    ) : p.kind === 'mark' ? (
      <sup key={i}>{p.text}</sup>
    ) : (
      p.text
    ),
  );

/** The article as a reader will see it. */
function Page({ text }: { text: string }) {
  return (
    <div className="ct-page">
      {blocks(text).map((b, i) => {
        if (b.kind === 'table') {
          const [head, ...rows] = b.rows;
          return (
            <div key={i} className="ct-table">
              <table>
                <thead>
                  <tr>{head.map((c, k) => <th key={k}><Words parts={c} /></th>)}</tr>
                </thead>
                <tbody>
                  {rows.map((r, k) => (
                    <tr key={k}>{r.map((c, n) => <td key={n}><Words parts={c} /></td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (b.kind === 'quote') return <blockquote key={i}>{b.items.map((q, k) => <p key={k}><Words parts={q} /></p>)}</blockquote>;
        if (b.kind === 'bullets' || b.kind === 'numbers') {
          const List = b.kind === 'bullets' ? 'ul' : 'ol';
          return <List key={i}>{b.items.map((q, k) => <li key={k}><Words parts={q} /></li>)}</List>;
        }
        if (b.kind === 'title') return <h1 key={i}><Words parts={b.text} /></h1>;
        if (b.kind === 'heading') return <h2 key={i}><Words parts={b.text} /></h2>;
        if (b.kind === 'small') return <h4 key={i}><Words parts={b.text} /></h4>;
        return <p key={i} data-kind={b.kind}><Words parts={b.text} /></p>;
      })}
    </div>
  );
}

/** A video from a post, a thread or an article: the agent writes the script first. */
function MakeVideo({ draft, running, onStarted }: { draft: ContentDraft; running: boolean; onStarted: () => void }) {
  const [length, setLength] = useState<Length>('script');
  const [style, setStyle] = useState<Style>('flat');
  const [error, setError] = useState('');
  const start = () =>
    agentsApi
      .run('content', { draft: draft.id, form: length, style })
      .then((r) => (r.ok ? onStarted() : setError(r.error ?? 'It could not start')))
      .catch((e: unknown) => setError(String(e)));
  return (
    <section className="ct-video ct-make" aria-label="Make a video of this">
      <h4>Make a video of this</h4>
      <span className="tfine">Length</span>
      <Choice<Length> label="Length of the video" value={length} among={LENGTHS} onPick={setLength} />
      <span className="tfine">Style</span>
      <Choice<Style> label="Style of the video" value={style} among={STYLES} onPick={setStyle} />
      <button type="button" className="tbtn" disabled={running} onClick={() => void start()}>
        <Clapperboard size={14} /> {running ? 'Writing…' : 'Write its script'}
      </button>
      {error && <p className="tnote bad">{error}</p>}
    </section>
  );
}

function Editor({ draft, running, onChange, onStarted }: { draft: ContentDraft; running: boolean; onChange: () => void; onStarted: () => void }) {
  const isArticle = draft.form === 'article';
  const [reading, setReading] = useState(isArticle);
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
  const copied = () =>
    isArticle && typeof ClipboardItem !== 'undefined'
      ? navigator.clipboard.write([
          new ClipboardItem({
            'text/html': new Blob([html(text)], { type: 'text/html' }),
            'text/plain': new Blob([text], { type: 'text/plain' }),
          }),
        ])
      : navigator.clipboard.writeText(text);
  const copy = () =>
    copied()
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
          {draft.edited && ' · edited by you'}
          {draft.source && ` · from ${draft.source}`}
        </p>
        {draft.request && <p className="tfine">You asked: “{draft.request}”</p>}
      </header>
      {isArticle && (
        <Choice<'read' | 'edit'>
          label="Read or edit"
          value={reading ? 'read' : 'edit'}
          among={{ read: 'Read', edit: 'Edit' }}
          onPick={(v) => setReading(v === 'read')}
        />
      )}
      {reading ? (
        <Page text={text} />
      ) : (
        <textarea aria-label="Draft" value={text} maxLength={24000} onChange={(e) => setText(e.target.value)} />
      )}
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
      {draft.notes.length > 0 && (
        <details open>
          <summary>Look at these before you post</summary>
          <ul className="ct-problems">
            {draft.notes.map((n) => (
              <li key={n}>{n.charAt(0).toUpperCase() + n.slice(1)}</li>
            ))}
          </ul>
        </details>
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
      {draft.state !== 'dismissed' &&
        (isScript(draft.form) ? <FilmDesk draft={draft} unsaved={changed} /> : <MakeVideo draft={draft} running={running} onStarted={onStarted} />)}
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
  // The new draft is the newest that waits, so it opens by itself when it lands.
  const started = () => {
    setOpen('');
    read();
  };

  if (error && !data) return <p className="tnote bad">The drafts could not be read: {error}</p>;
  if (!data) return <Skeleton label="Reading the drafts" />;
  const shown = data.drafts.find((d) => d.id === (open || first(data.drafts)));
  const today = new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10);
  return (
    <div className="ct">
      <header className="ct-head">
        <h2>Marketing and content</h2>
        <p>
          Drafts come from this project&apos;s own research and mistakes; articles also use published papers. The agent cannot post: you edit, approve, and
          paste it where you like.
        </p>
      </header>
      <Ask running={data.running} onStarted={started} />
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
          {shown && <Editor key={shown.id} draft={shown} running={data.running} onChange={read} onStarted={started} />}
        </div>
      )}
    </div>
  );
}
