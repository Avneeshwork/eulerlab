'use client';

import { useEffect, useRef, useState } from 'react';
import type { FeedStatus, LiveTick } from './live';

/**
 * One symbol's live prices. `onTicks` gets every price in order, straight from
 * the stream and outside React, so a fast market does not re-render the page.
 * `onOpen` runs each time the stream (re)opens: prices in the gap were missed,
 * so the caller should fetch the venue's candles again.
 */
export function useLive(
  key: string | null,
  onTicks: (ticks: LiveTick[]) => void,
  onOpen: () => void,
): { status: FeedStatus | undefined; lineUp: boolean } {
  const [status, setStatus] = useState<FeedStatus | undefined>();
  const [lineUp, setLineUp] = useState(true);
  const handlers = useRef({ onTicks, onOpen });
  handlers.current = { onTicks, onOpen };

  useEffect(() => {
    setStatus(undefined);
    setLineUp(true);
    if (!key) return undefined;
    let source: EventSource;
    let retry: number | undefined;
    const open = () => {
      source = new EventSource(`/api/live/stream?keys=${encodeURIComponent(key)}`);
      source.onopen = () => {
        setLineUp(true);
        handlers.current.onOpen();
      };
      source.onerror = () => {
        setLineUp(false);
        // The browser retries a dropped line by itself, but gives up for good
        // on an error page, which is what the proxy sends while the API restarts.
        if (source.readyState === EventSource.CLOSED) retry = window.setTimeout(open, 3000);
      };
      source.addEventListener('status', (event) => {
        const all = JSON.parse((event as MessageEvent<string>).data) as Record<string, FeedStatus>;
        setStatus(all[key]);
      });
      source.addEventListener('ticks', (event) => {
        handlers.current.onTicks(JSON.parse((event as MessageEvent<string>).data) as LiveTick[]);
      });
    };
    open();
    return () => {
      window.clearTimeout(retry);
      source.close();
    };
  }, [key]);

  return { status, lineUp };
}
