'use client';

/** What the agents ask you to decide, with the buttons that decide it. One list for the AI
 *  page, Today and each page's agent card (ADR-258), so all of them record the same thing. */

import { useState } from 'react';
import { CheckCircle2 } from 'lucide-react';

import { agentsApi } from '@/lib/api';
import type { AgentItem } from '@/lib/api';
import './inbox.css';

const TONE: Record<AgentItem['severity'], string> = { info: 'brand', warn: 'caveat', critical: 'down' };

export const INBOX_NOTE = 'Approving an idea lab survivor sends it to the gate. Approving anything else only records your decision.';

function when(at: string): string {
  const d = new Date(at);
  return Number.isNaN(d.getTime()) ? at || '—' : d.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

export function InboxList({ items, onDone }: { items: AgentItem[]; onDone: () => void }) {
  const [error, setError] = useState('');
  const [gate, setGate] = useState('');
  const [open, setOpen] = useState('');
  const [sending, setSending] = useState('');
  const decide = (id: string, decision: 'approved' | 'dismissed') => {
    setSending(id);
    agentsApi
      .decide(id, decision)
      .then((r) => {
        setError(r.ok ? '' : r.error ?? 'not recorded');
        setGate(r.gate ?? '');
        onDone();
      })
      .catch((e: unknown) => setError(String(e)))
      .finally(() => setSending(''));
  };
  return (
    <>
      {error && <p className="tnote bad">{error}</p>}
      {gate && <p className="tnote">{gate}</p>}
      {items.length === 0 ? (
        <p className="ai2-calm">
          <CheckCircle2 size={16} aria-hidden="true" /> Nothing waiting on you. The agents carry on by themselves.
        </p>
      ) : (
        <ul className="ai2-needs-list">
          {items.map((item) => (
            <li key={item.id}>
              <div className="ai2-needs-main">
                <span className="ai2-meta">
                  <span className="tbadge" data-tone={TONE[item.severity]}>
                    {item.kind}
                  </span>
                  <span>
                    from {item.agent} · {when(item.at)}
                    {(item.repeats ?? 1) > 1 && ` · said ${item.repeats} times since ${when(item.first_at ?? item.at)}`}
                  </span>
                </span>
                <b>{item.title}</b>
                {item.body && (
                  <>
                    <p className={open === item.id ? 'ai2-body open' : 'ai2-body'}>{item.body}</p>
                    {item.body.length > 220 && (
                      <button type="button" className="ai2-more" onClick={() => setOpen(open === item.id ? '' : item.id)}>
                        {open === item.id ? 'Less' : 'Read all'}
                      </button>
                    )}
                  </>
                )}
              </div>
              <span className="ai2-needs-acts">
                <button type="button" className="tbtn sm ok" disabled={sending === item.id} onClick={() => decide(item.id, 'approved')}>
                  Approve
                </button>
                <button type="button" className="tbtn sm" disabled={sending === item.id} onClick={() => decide(item.id, 'dismissed')}>
                  Dismiss
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
