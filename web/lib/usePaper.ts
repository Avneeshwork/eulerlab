'use client';

import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { LiveTick } from './live';
import { follow } from './liveStream';
import { paperState, termsOf, watchPaper, type Money, type PaperPosition, type Terms } from './paper';
import { gain } from './paperMath';

/** One part of the paper book. Re-renders only when that part changes. */
export function usePaper<T>(pick: (state: ReturnType<typeof paperState>) => T): T {
  return useSyncExternalStore(watchPaper, () => pick(paperState()), () => pick(paperState()));
}

/** What can be traded, and in what steps. Null until known. */
export function useTerms(key: string | null): Terms | null {
  const money = usePaper((s) => s.money);
  const [held, setHeld] = useState<{ key: string; money: Money; terms: Terms } | null>(null);
  useEffect(() => {
    if (!key) return undefined;
    let current = true;
    void termsOf(money, key).then((terms) => current && setHeld({ key, money, terms }));
    return () => {
      current = false;
    };
  }, [money, key]);
  return held && held.key === key && held.money === money ? held.terms : null;
}

/** Calls `draw` with each position's profit, at most five times a second and
 *  outside React: `[rupees, price]` by symbol. */
export function useProfits(positions: PaperPosition[], draw: (made: Map<string, [number, number]>) => void) {
  const run = useRef(draw);
  run.current = draw;
  useEffect(() => {
    const marks = new Map<string, number>(positions.map((p) => [p.key, p.mark]));
    let timer = 0;
    const show = () => {
      timer = 0;
      run.current(
        new Map(
          positions.map((p) => {
            const mark = marks.get(p.key) ?? p.average;
            return [p.key, [gain(p.quantity, p.average, mark, p.worth), mark]];
          }),
        ),
      );
    };
    show();
    const stops = positions.filter(({ own }) => !own).map(({ key }) =>
      follow(key, {
        onTicks: (ticks: LiveTick[]) => {
          marks.set(key, ticks[ticks.length - 1].p);
          if (!timer) timer = window.setTimeout(show, 200);
        },
      }),
    );
    return () => {
      window.clearTimeout(timer);
      stops.forEach((stop) => stop());
    };
  }, [positions]);
}
