'use client';

/**
 * The assistant: whoever sits on this page (`lib/rooms.ts`, ADR-251), a click away on
 * every screen. The desk at the top of a page and this panel share one conversation
 * (`lib/desk.ts`), so a question asked at the desk is here to carry on.
 *
 * It answers from the operator's own data through read-only tools on the
 * server (ADR-064). Two things are always on show, because the request was
 * "no data leak": where a question goes, and under each answer exactly which
 * data was sent to produce it.
 */

import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';

import { assistantStatus, type AssistantStatus } from '@/lib/api';
import { ask, clearChat, openChat, restoreChat, useChat, useHere } from '@/lib/desk';
import { hostOf } from '@/lib/rooms';
import { MODEL_PICK, readPref, writePref } from '@/lib/prefs';
import { Portrait } from './terminal/OfficePerson';
import { AloudButton, MicButton, ReadButton } from './terminal/Voice';
import { WrongButton } from './terminal/WrongButton';
import './assistant.css';

function modelChoice(value: string): { provider: string; model: string } {
  const split = value.indexOf('::');
  return split < 0
    ? { provider: value, model: '' }
    : { provider: value.slice(0, split), model: value.slice(split + 2) };
}

export default function Assistant() {
  const { open, thread, busy } = useChat();
  const { page, title } = useHere();
  const host = hostOf(page);
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [draft, setDraft] = useState('');
  const [showTools, setShowTools] = useState(false);
  const [wide, setWide] = useState(false);
  /** The model picked from the list. Empty means the default in config/llm.yaml. */
  const [pick, setPick] = useState('');
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    restoreChat();
    // The model can also be picked in Settings, while this is on the page.
    const read = () => setPick(readPref(MODEL_PICK));
    read();
    window.addEventListener('storage', read);
    return () => window.removeEventListener('storage', read);
  }, []);

  function choose(name: string) {
    setPick(name);
    writePref(MODEL_PICK, name);
  }

  useEffect(() => {
    if (open) end.current?.scrollIntoView({ block: 'end' });
  }, [thread, busy, open]);

  useEffect(() => {
    if (!open) return;
    const selected = modelChoice(pick);
    assistantStatus(selected.provider, selected.model)
      .then(setStatus)
      .catch(() =>
        setStatus({ ready: false, reason: 'The API is not running.', tools: [], choices: [] }),
      );
    input.current?.focus();
  }, [open, pick]);

  // The list is `offered` in config/llm.yaml. A pick kept from when it held
  // other models (an OpenRouter model, Ollama) falls back to the default.
  useEffect(() => {
    if (pick && status && !status.choices.some((c) => c.name === pick)) choose('');
  }, [pick, status]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') openChat(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  function send(text: string) {
    if (!text.trim() || busy) return;
    setDraft('');
    if (input.current) input.current.style.height = 'auto';
    void ask(page, title, text, modelChoice(pick)).then(() => input.current?.focus());
  }

  const where = !status
    ? 'Checking…'
    : !status.ready
      ? 'Off'
      : status.local
        ? `Local model · ${status.model}`
        : `${status.host} · ${status.model}`;

  return (
    <>
      <button
        type="button"
        className={`asst-fab${open ? ' is-open' : ''}`}
        aria-label={open ? 'Close the chat' : `Talk to ${host.name}`}
        title={open ? 'Close' : `Talk to ${host.name}, ${host.role}`}
        aria-expanded={open}
        onClick={() => openChat(!open)}
      >
        {open ? <X aria-hidden="true" /> : <Portrait name={host.agent} state={busy ? 'working' : 'idle'} />}
      </button>

      {open && (
        <section
          className={`asst-panel${wide ? ' is-wide' : ''}`}
          role="dialog"
          aria-label={`Chat with ${host.name}`}
        >
          <header className="asst-head">
            <div>
              <Portrait name={host.agent} state={busy ? 'working' : 'idle'} />
              <strong>
                {host.name} <small>{host.role}</small>
              </strong>
              <span className={`asst-where${status && !status.ready ? ' is-off' : ''}`}>
                {where}
              </span>
              {status?.ready && status.policy && (
                <span className="asst-policy">{status.policy}</span>
              )}
            </div>
            <div className="asst-head-actions">
              <button type="button" onClick={() => setWide((v) => !v)}>
                {wide ? 'Smaller' : 'Larger'}
              </button>
              <button type="button" onClick={() => setShowTools((v) => !v)}>
                {showTools ? 'Chat' : 'What it can read'}
              </button>
              {thread.length > 0 && (
                <button type="button" onClick={clearChat}>
                  Clear
                </button>
              )}
            </div>
          </header>

          {status && status.choices.length > 0 && (
            <label className="asst-model">
              <span>Model</span>
              <select value={pick} onChange={(event) => choose(event.target.value)}>
                <option value="">
                  Default
                  {status.choices.find((c) => c.is_default)
                    ? ` · ${status.choices.find((c) => c.is_default)?.model}`
                    : ''}
                </option>
                {status.choices.map((choice) => (
                  <option
                    key={choice.name}
                    value={choice.name}
                    disabled={!choice.ready}
                    title={choice.reason}
                  >
                    {choice.name} · {choice.model}
                    {choice.ready ? (choice.free ? '' : ' · paid') : ` — ${choice.blocked}`}
                  </option>
                ))}
              </select>
            </label>
          )}

          {showTools ? (
            <div className="asst-body">
              <p className="asst-note">
                It can only read, through these tools. It cannot place orders, run backtests or see
                your keys. Only your question and the tool answers it asks for are sent.
              </p>
              <ul className="asst-tools">
                {(status?.tools ?? []).map((tool) => (
                  <li key={tool.name}>
                    <code>{tool.name}</code>
                    <span>{tool.description}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="asst-body" aria-live="polite">
              {status && !status.ready && (
                <p className="asst-off">
                  {status.reason} Until then {host.name} answers what your own data holds, and says so when it does not.
                </p>
              )}
              {thread.length === 0 && (
                <div className="asst-starters">
                  <p className="asst-note">Ask about what is on screen, or anything in your data, strategies, research and trades.</p>
                  {host.asks.map((text) => (
                    <button key={text} type="button" onClick={() => send(text)}>
                      {text}
                    </button>
                  ))}
                </div>
              )}
              {thread.map((entry, index) => (
                <div
                  key={index}
                  className={`asst-msg is-${entry.role}${entry.failed ? ' is-failed' : ''}`}
                >
                  {entry.role === 'assistant' && <em>{hostOf(entry.page).name}</em>}
                  <p>{entry.content}</p>
                  {entry.role === 'assistant' && <ReadButton text={entry.content} />}
                  {entry.role === 'assistant' && thread[index - 1]?.role === 'user' && (
                    <WrongButton question={thread[index - 1].content} answer={entry.content} desk={hostOf(entry.page).agent} />
                  )}
                  {entry.records && (
                    <small>From your own data.{entry.why ? ` The AI model did not answer: ${entry.why}` : ''}</small>
                  )}
                  {entry.role === 'assistant' && !entry.failed && !entry.records && (
                    <small>
                      {entry.used && entry.used.length > 0
                        ? `Sent: ${entry.used
                            .map((u) => `${u.tool} (${u.characters.toLocaleString()} chars)`)
                            .join(', ')}`
                        : 'Sent: your question only'}
                    </small>
                  )}
                </div>
              ))}
              {busy && <div className="asst-msg is-assistant is-waiting">Looking it up…</div>}
              <div ref={end} />
            </div>
          )}

          <form
            className="asst-form"
            onSubmit={(event) => {
              event.preventDefault();
              void send(draft);
            }}
          >
            <textarea
              ref={input}
              value={draft}
              rows={1}
              maxLength={2000}
              placeholder={`Ask ${host.name}`}
              disabled={busy}
              onChange={(event) => setDraft(event.target.value)}
              onInput={(event) => {
                // One line until more is typed, then grow with the text.
                const box = event.currentTarget;
                box.style.height = 'auto';
                box.style.height = `${Math.min(box.scrollHeight, 132)}px`;
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault();
                  void send(draft);
                }
              }}
            />
            <MicButton disabled={busy} onWords={setDraft} onSaid={send} />
            <AloudButton />
            <button type="submit" disabled={busy || !draft.trim()}>
              Send
            </button>
          </form>
        </section>
      )}
    </>
  );
}
