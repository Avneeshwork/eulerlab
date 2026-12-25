'use client';

import { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import type { Signal, Strategy, StrategyTrades } from './marks';

/** The server has a finished candle from four seconds after its minute. */
const AFTER_MS = 6000;
const said = (problem: unknown) => (problem instanceof Error ? problem.message : String(problem));

/** The picked strategies' trades on one symbol, and what the minute rules among
 *  them say: asked again after each minute closes, while the chart is in view. */
export function useStrategies(key: string | null, ids: string[], hidden: boolean): {
  strategies: Strategy[];
  /** Picked, but with nothing on this symbol. */
  idle: number;
  problem: string;
} {
  const [stored, setStored] = useState<{ of: string; rows: StrategyTrades[]; problem: string }>({ of: '', rows: [], problem: '' });
  const [live, setLive] = useState<{ of: string; signals: Record<string, Signal[]>; problem: string }>({ of: '', signals: {}, problem: '' });
  const picked = ids.join(',');
  const name = key && picked ? `${key}|${picked}` : '';

  useEffect(() => {
    if (!key || !name) return undefined;
    let current = true;
    api
      .chartTrades(key, picked.split(','))
      .then(({ strategies: rows }) => current && setStored({ of: name, rows, problem: '' }))
      .catch((problem) => current && setStored({ of: name, rows: [], problem: said(problem) }));
    return () => {
      current = false;
    };
  }, [key, picked, name]);

  const rules = stored.of === name ? stored.rows.filter((one) => one.live).map((one) => one.id).join(',') : '';
  useEffect(() => {
    if (!key || !rules || hidden) return undefined;
    let current = true;
    let timer = 0;
    const ask = async () => {
      const next = await api.chartSignals(key, rules.split(',')).catch((problem) => ({ signals: {}, problem: said(problem) }));
      if (!current) return;
      // A failed check keeps what was already said, and says that it failed.
      setLive((held) => ({ of: name, problem: next.problem, signals: next.problem && held.of === name ? held.signals : next.signals }));
      timer = window.setTimeout(() => void ask(), 60_000 - ((Date.now() - AFTER_MS) % 60_000));
    };
    void ask();
    return () => {
      current = false;
      window.clearTimeout(timer);
    };
  }, [key, rules, name, hidden]);

  return useMemo(() => {
    const signals = live.of === name ? live.signals : {};
    const known = Boolean(name) && stored.of === name && !stored.problem;
    const rows = known ? stored.rows.filter((one) => one.past || one.paper || one.live) : [];
    return {
      strategies: rows.map((one) => ({ ...one, signals: signals[one.id] ?? [] })),
      idle: known ? name.split('|')[1].split(',').length - rows.length : 0,
      problem: name ? (stored.of === name && stored.problem) || (live.of === name && live.problem) || '' : '',
    };
  }, [stored, live, name]);
}
