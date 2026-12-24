'use client';

/**
 * Where a strategy came from: its links, and the research note itself, read here.
 *
 * The Source button used to open a search engine for most strategies (HISTORY,
 * 2026-12-24). The project already holds the note; this opens that.
 */

import { ExternalLink, X } from 'lucide-react';
import { useEffect, useState } from 'react';

import { api } from '@/lib/api';
import type { StrategySources } from '@/lib/api';
import { plainTitle } from '@/lib/strategyDesk';

/** The note as written, with headings, lists and code told apart and nothing interpreted as HTML. */
function Note({ text }: { text: string }) {
  const lines = text.split('\n').slice(1);
  return (
    <div className="src-note">
      {lines.map((line, i) => {
        const heading = /^(#{1,4})\s+(.*)/.exec(line);
        if (heading) return <h4 key={i}>{heading[2]}</h4>;
        if (/^\s*\|/.test(line)) return /^[\s|:-]+$/.test(line) ? null : <pre key={i}>{line}</pre>;
        if (!line.trim()) return <br key={i} />;
        return (
          <span key={i}>
            {line.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((part, k) =>
              part.startsWith('**') ? <b key={k}>{part.slice(2, -2)}</b> : part.startsWith('`') ? <code key={k}>{part.slice(1, -1)}</code> : part
            )}{' '}
          </span>
        );
      })}
    </div>
  );
}

export function SourceNote({ strategy, onClose }: { strategy: { id: string; title: string }; onClose: () => void }) {
  const [found, setFound] = useState<StrategySources | null>(null);
  const [problem, setProblem] = useState('');
  useEffect(() => {
    let live = true;
    api
      .strategySources(strategy.id)
      .then((r) => live && (r.ok ? setFound(r) : setProblem(r.error)))
      .catch((e: unknown) => live && setProblem(e instanceof Error ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [strategy.id]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="pal-scrim" role="dialog" aria-modal="true" aria-label="Where this strategy came from" onClick={onClose}>
      <div className="dlg wide" onClick={(event) => event.stopPropagation()}>
        <header className="dlg-head">
          <div style={{ minWidth: 0 }}>
            <div className="theyebrow">Where it came from</div>
            <h2>{plainTitle(strategy.title)}</h2>
          </div>
          <button className="ticon" type="button" onClick={onClose} aria-label="Close" autoFocus>
            <X size={16} />
          </button>
        </header>
        <div className="dlg-body">
          {problem && <div className="tnote bad">{problem}</div>}
          {!found && !problem && <div className="tempty">Looking it up…</div>}
          {found && (
            <>
              {found.citation && <p>{found.citation}</p>}
              {found.written_by && (
                <p className="tfine">
                  Written by {found.written_by}
                  {found.day ? `, ${found.day}` : ''}
                </p>
              )}
              {found.links.length > 0 && (
                <div className="src-links">
                  {found.links.map((link) => (
                    <a key={link.url} href={link.url} target="_blank" rel="noreferrer" title={link.url}>
                      <ExternalLink size={13} aria-hidden="true" /> {link.label}
                    </a>
                  ))}
                </div>
              )}
              {found.note ? (
                <details open={found.links.length === 0 || undefined}>
                  <summary>Research note {found.note.title}</summary>
                  <Note text={found.note.text} />
                </details>
              ) : (
                found.links.length === 0 && <p className="tfine">Written here, not taken from a paper. Its rule is on the strategy&apos;s own page.</p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
