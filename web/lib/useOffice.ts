'use client';

import { useCallback, useEffect, useState } from 'react';
import { agentsApi, type OfficeView } from './api';
import { AGENTS_TAB } from './poll';
import { usePoll } from './usePoll';

/**
 * The office as it is now, or as it stood at `at`.
 *
 * Live, the server sends the whole view each time a record changes. When the line is
 * down it is asked on the AI page's usual poll instead, so the screen never freezes
 * without saying so. A replayed moment is asked for once.
 */
export function useOffice(at: string): { view: OfficeView | null; lineUp: boolean; error: string; read: () => void } {
  const [view, setView] = useState<OfficeView | null>(null);
  const [lineUp, setLineUp] = useState(true);
  const [error, setError] = useState('');

  const read = useCallback(() => {
    agentsApi
      .office(at)
      .then((v) => {
        setView(v);
        setError('');
      })
      .catch((e: unknown) => setError(String(e)));
  }, [at]);

  useEffect(() => {
    if (at) {
      read();
      return undefined;
    }
    let source: EventSource;
    let retry: number | undefined;
    const open = () => {
      source = new EventSource('/api/agents/office/stream');
      source.addEventListener('office', (event) => {
        setView(JSON.parse((event as MessageEvent<string>).data) as OfficeView);
        setLineUp(true);
        setError('');
      });
      source.onerror = () => {
        setLineUp(false);
        // The browser retries a dropped line, but gives up on an error page.
        if (source.readyState === EventSource.CLOSED) retry = window.setTimeout(open, 3000);
      };
    };
    open();
    return () => {
      window.clearTimeout(retry);
      source.close();
    };
  }, [at, read]);

  usePoll(read, AGENTS_TAB, true, !at && !lineUp);
  return { view, lineUp, error, read };
}
