'use client';

/** An agent's request as a document: read it, save it as a PDF, and answer beside it (ADR-295). */

import { FileDown, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

import { DocPage } from '@/components/terminal/DocPage';
import { agentsApi } from '@/lib/api';
import type { AgentItem, RequestDoc } from '@/lib/api';
import { printPage } from '@/lib/printPage';

import './request.css';

export type Answer = (decision: 'approved' | 'dismissed', views: string, next: string) => void;

export function RequestDialog({ item, sending, error, onAnswer, onClose }: { item: AgentItem; sending: boolean; error: string; onAnswer: Answer; onClose: () => void }) {
  const box = useRef<HTMLDialogElement>(null);
  const [doc, setDoc] = useState<RequestDoc | null>(null);
  const [failed, setFailed] = useState('');
  const [views, setViews] = useState('');
  const [next, setNext] = useState('');

  useEffect(() => {
    const shown = box.current;
    shown?.showModal();
    return () => shown?.close();
  }, []);
  useEffect(() => {
    let live = true;
    agentsApi
      .requestDoc(item.id)
      .then((r) => live && (r.document ? setDoc(r.document) : setFailed(r.error ?? 'no answer')))
      .catch((e: unknown) => live && setFailed(e instanceof Error ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [item.id]);

  return (
    // The browser's own dialog: it sits above every panel, and Escape closes this and nothing under it.
    <dialog
      ref={box}
      className="rq"
      aria-label={item.title}
      onKeyDown={(e) => e.key === 'Escape' && e.stopPropagation()}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <header className="rq-head">
        <button type="button" className="tbtn sm" disabled={!doc} onClick={() => doc && printPage(doc.title, doc.markdown)}>
          <FileDown size={14} aria-hidden="true" /> Save as PDF
        </button>
        <button type="button" className="ticon" aria-label="Close" onClick={onClose}>
          <X size={16} aria-hidden="true" />
        </button>
      </header>
      {/* Focusable, so the arrow keys scroll the document. */}
      <div className="rq-page" tabIndex={0} role="region" aria-label="The request">
        {doc ? (
          <DocPage text={doc.markdown} />
        ) : failed ? (
          <>
            <p className="tnote bad">The document could not be made: {failed}. This is what the agent wrote.</p>
            <DocPage text={`# ${item.title}\n\n${item.body}`} />
          </>
        ) : (
          <p className="tempty is-wait">Opening…</p>
        )}
      </div>
      <form className="rq-answer" onSubmit={(e) => e.preventDefault()}>
        <label>
          Your views <span>optional</span>
          <textarea value={views} maxLength={500} rows={3} placeholder="What you think of it, or why you say no" onChange={(e) => setViews(e.target.value)} />
        </label>
        <label>
          What should happen next <span>optional</span>
          <textarea value={next} maxLength={300} rows={2} placeholder="Test it on large companies only" onChange={(e) => setNext(e.target.value)} />
        </label>
        <p className="tfine">Kept with your decision. The agent reads both before its next job.</p>
        {error && <p className="tnote bad">{error}</p>}
        <div className="rq-acts">
          <button type="button" className="tbtn ok" disabled={sending} onClick={() => onAnswer('approved', views, next)}>
            Approve
          </button>
          <button type="button" className="tbtn" disabled={sending} onClick={() => onAnswer('dismissed', views, next)}>
            Dismiss
          </button>
        </div>
        {doc && (
          <p className="tfine">
            <b>Approve:</b> {doc.approve}
          </p>
        )}
        {doc?.next_step && (
          <p className="tfine">
            <b>Your next step:</b> {doc.next_step.replaceAll('`', '')}
          </p>
        )}
      </form>
    </dialog>
  );
}
