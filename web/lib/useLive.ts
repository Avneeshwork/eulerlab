'use client';

import { useEffect, useRef, useState } from 'react';
import type { FeedStatus, LiveTick } from './live';
import { follow } from './liveStream';

/**
 * One symbol's live prices, from the page's shared stream. `onTicks` gets every
 * price in order and outside React, so a fast market does not re-render the
 * page. `onOpen` runs each time the stream (re)opens: prices in the gap were
 * missed, so the caller should fetch the venue's candles again.
 */
export function useLive(
  key: string | null,
  onTicks: (ticks: LiveTick[]) => void,
  onOpen?: () => void,
): { status: FeedStatus | undefined; lineUp: boolean } {
  const [state, setState] = useState<{ status: FeedStatus | undefined; lineUp: boolean }>({ status: undefined, lineUp: true });
  const handlers = useRef({ onTicks, onOpen });
  handlers.current = { onTicks, onOpen };

  useEffect(() => {
    setState({ status: undefined, lineUp: true });
    if (!key) return undefined;
    return follow(key, {
      onTicks: (ticks) => handlers.current.onTicks(ticks),
      onOpen: () => handlers.current.onOpen?.(),
      onStatus: (status, lineUp) => setState({ status, lineUp }),
    });
  }, [key]);

  return state;
}
