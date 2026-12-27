'use client';

/** What the agents ask you to decide, with the buttons that decide it. One list for the AI
 *  page, Today and each page's agent card (ADR-258), so all of them record the same thing.
 *  Press one to read it as a document and answer in your own words (ADR-295). */

import { useState } from 'react';
import { CheckCircle2, FileText } from 'lucide-react';

import { RequestDialog } from '@/components/terminal/RequestDialog';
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
  const [reading, setReading] = useState<AgentItem | null>(null);
  const [sending, setSending] = useState('');
  const decide = (id: string, decision: 'approved' | 'dismissed', views = '', next = '') => {
    setSending(id);
    agentsApi
      .decide(id, decision, views, next)
      .then((r) => {
        setError(r.ok ? '' : r.error ?? 'not recorded');
        setGate(r.gate ?? '');
        if (r.ok) setReading(null);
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
                {item.body && <p className="ai2-body">{item.body}</p>}
              </div>
              <span className="ai2-needs-acts">
                <button type="button" className="tbtn sm" aria-label={`Read: ${item.title}`} onClick={() => (setError(''), setReading(item))}>
                  <FileText size={13} aria-hidden="true" /> Read
                </button>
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
      {reading && (
        <RequestDialog
          key={reading.id}
          item={reading}
          sending={sending === reading.id}
          error={error}
          onAnswer={(decision, views, next) => decide(reading.id, decision, views, next)}
          onClose={() => setReading(null)}
        />
      )}
    </>
  );
}
