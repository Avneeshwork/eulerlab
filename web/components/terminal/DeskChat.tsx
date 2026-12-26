/**
 * Talking with one desk (ADR-245). "Ask" gets an answer now, from the desk's own records,
 * and starts nothing. "Give as instruction" leaves a note its next piece of work carries.
 * Both stay in one conversation, in the order they were said.
 */

'use client';

import { useEffect, useRef, useState } from 'react';

import { agentsApi } from '@/lib/api';
import type { DeskDetail, OfficeControl } from '@/lib/api';
import { clock, conversation } from '@/lib/office';
import { answered, hush, isAloud, spoke } from '@/lib/voice';
import { AloudButton, MicButton, ReadButton } from './Voice';
import { WrongButton } from './WrongButton';

const QUICK = ['What are you doing now?', 'What did you find last?', 'Is anything stuck?', 'What do you need from me?'];

export function DeskChat({
  desk,
  act,
  onAnswer,
  onChanged,
}: {
  desk: DeskDetail;
  act: (what: OfficeControl) => Promise<boolean>;
  onAnswer: (text: string) => void;
  onChanged: () => void;
}) {
  const [text, setText] = useState('');
  const [asked, setAsked] = useState('');
  const [error, setError] = useState('');
  const end = useRef<HTMLDivElement>(null);
  const byVoice = useRef(false);
  const lines = conversation(desk.talk, desk.said);
  useEffect(() => {
    const box = end.current?.parentElement;
    if (box) box.scrollTop = box.scrollHeight;
  }, [lines.length, asked]);

  const ask = (question: string) => {
    hush();
    if (byVoice.current) spoke();
    byVoice.current = false;
    setAsked(question);
    setText('');
    setError('');
    agentsApi
      .talk(desk.name, question, isAloud())
      .then((r) => {
        if (r.ok && r.answer) {
          onAnswer(r.answer.text);
          answered(r.answer.text);
        } else {
          setError(r.error ?? 'no answer');
          setText(question);
        }
        onChanged();
      })
      .catch((e: unknown) => {
        setError(String(e));
        setText(question);
      })
      .finally(() => setAsked(''));
  };
  const instruct = (start: boolean) =>
    void act({ action: 'note', desk: desk.name, reason: text.trim(), start }).then((ok) => ok && setText(''));
  const ready = text.trim() !== '' && !asked;

  return (
    <div className="dc">
      <div className="dc-lines" role="log" aria-label={`Talk with ${desk.title}`}>
        {lines.length === 0 && !asked && <p className="tfine">You have not talked with this desk yet.</p>}
        {lines.map((l, i) => (
          <div key={l.id} className="dc-line" data-mine={l.mine}>
            <p>{l.text}</p>
            <span>
              {l.instruction && (l.readAt ? `Instruction, read at ${clock(l.readAt)}` : `Instruction, left at ${clock(l.at)}, not read yet`)}
              {!l.instruction && clock(l.at)}
              {!l.mine && l.how === 'records' && ' · from its records, no model'}
              {!l.mine && <ReadButton text={l.text} />}
              {!l.mine && lines[i - 1]?.mine && !lines[i - 1].instruction && (
                <WrongButton question={lines[i - 1].text} answer={l.text} desk={desk.name} />
              )}
              {l.instruction && !l.readAt && (
                <button type="button" className="of-link" onClick={() => void act({ action: 'unsay', desk: desk.name, note: l.id })}>
                  Take it back
                </button>
              )}
            </span>
          </div>
        ))}
        {asked && (
          <>
            <div className="dc-line" data-mine="true">
              <p>{asked}</p>
            </div>
            <div className="dc-line">
              <p className="dc-wait">Looking through its records…</p>
            </div>
          </>
        )}
        <div ref={end} />
      </div>
      {error && <p className="tnote bad">{error}</p>}
      <div className="dc-quick">
        {QUICK.map((q) => (
          <button key={q} type="button" disabled={Boolean(asked)} onClick={() => ask(q)}>
            {q}
          </button>
        ))}
      </div>
      <textarea
        aria-label={`Say something to ${desk.title}`}
        rows={2}
        maxLength={1000}
        placeholder={desk.uses_model ? 'Ask something, or give an instruction' : 'Ask something'}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && ready) {
            e.preventDefault();
            ask(text.trim());
          }
        }}
      />
      <span className="of-row">
        {/* It fills the box and waits: here the same words can be a question or an instruction. */}
        <MicButton disabled={Boolean(asked)} onWords={(words) => {
            setText(words);
            byVoice.current = true;
          }} />
        <AloudButton />
        <button type="button" className="tbtn sm go" disabled={!ready} onClick={() => ask(text.trim())}>
          Ask
        </button>
        {desk.uses_model && (
          <button type="button" className="tbtn sm" disabled={!ready} onClick={() => instruct(false)}>
            Give as instruction
          </button>
        )}
        {desk.uses_model && !desk.cli_only && !desk.seated && !desk.paused && (
          <button type="button" className="tbtn sm" disabled={!ready} onClick={() => instruct(true)}>
            Start this work now
          </button>
        )}
      </span>
      {!desk.uses_model && <p className="tfine">This desk runs on fixed rules, so it can answer but not take instructions.</p>}
    </div>
  );
}
