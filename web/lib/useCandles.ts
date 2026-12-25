'use client';

/**
 * The stored candles for one chart: our own archive first, then the live
 * venue's for anything newer. Live prices are laid on top by `OwnChart`.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import type { Bar } from './api';
import { dayKey, fromDaily, isIntraday, type Frame } from './chartBars';
import { mergeOfficial, type LiveBar } from './live';

const DAY = 86_400;
const DAILY = 1440;
/** Calendar days of minutes fetched per candle size: enough for a few thousand
 *  candles without pulling the whole archive for a one-minute chart. */
const MINUTE_DAYS: Record<string, number> = { '1': 5, '5': 30, '15': 60, '30': 120, '60': 250, '240': 400 };

type Held<T> = { of: string; rows: T[]; note: string; done: boolean };
const nothing = { of: '', rows: [], note: '', done: false };
const said = (problem: unknown) => (problem instanceof Error ? problem.message : String(problem));

export function useCandles({ symbol, assetClass, days, live, frame }: {
  symbol: string;
  /** `live`: nothing stored here, every candle comes from the live venue. */
  assetClass: string;
  days: number;
  live: string | null;
  frame: Frame;
}) {
  const [daily, setDaily] = useState<Held<Bar>>(nothing);
  const [small, setSmall] = useState<Held<LiveBar>>(nothing);
  const [opened, setOpened] = useState(0);
  const minutes = isIntraday(frame) ? Number(frame) : null;
  const name = `${assetClass}|${symbol}|${live}`;
  const smallName = `${name}|${minutes}`;
  const wantDaily = minutes === null;

  // Daily rows, once per symbol: day, week and month are all drawn from them.
  const haveDaily = daily.of === name;
  useEffect(() => {
    if (!wantDaily || haveDaily) return undefined;
    let current = true;
    const keep = (rows: Bar[], note: string) => current && setDaily({ of: name, rows, note, done: true });
    if (assetClass === 'live')
      // What the server kept from last time is drawn at once; the venue's newest follow.
      (live ? api.liveRecent(live, DAILY, 0, true) : Promise.reject(new Error('no live venue')))
        .then((r) => keep(r.ok ? (r.bars as Bar[]) : [], ''))
        .catch(() => keep([], ''));
    else
      api
        // Split-adjusted, as a backtest reads them. Raw NIFTYBEES fell 90% on
        // its 2019 unit split (A-043) and the monthly chart showed it as a crash.
        .history(symbol, assetClass, days, assetClass === 'equity')
        // Named, not blank. "We hold nothing for this symbol" and "the
        // request failed" are different answers and the panel says which.
        .then((r) => (r.ok ? keep(r.bars, `${r.source}${r.adjusted ? ', split-adjusted' : ''} · to ${r.last}`) : keep([], r.error ?? 'no bars')))
        .catch((problem) => keep([], said(problem)));
    return () => {
      current = false;
    };
  }, [name, symbol, assetClass, live, days, wantDaily, haveDaily]);

  // Days the archive does not have yet, from the live venue; again after the
  // stream reconnects (`opened`).
  const last = haveDaily && daily.rows.length ? daily.rows[daily.rows.length - 1].time : '';
  useEffect(() => {
    if (!live || !wantDaily || !haveDaily) return undefined;
    let current = true;
    api
      .liveRecent(live, DAILY, last && assetClass !== 'live' ? dayKey(last) : 0)
      .then((r) => {
        if (!current) return;
        const bars = r.ok ? (r.bars as Bar[]) : [];
        // Drawn from the venue alone: its answer replaces what was kept from last time.
        if (assetClass === 'live' && bars.length) return setDaily((d) => ({ ...d, rows: bars, note: 'from the live venue' }));
        const fresh = bars.filter((bar) => bar.time > last);
        if (fresh.length) setDaily((d) => ({ ...d, rows: [...d.rows, ...fresh], note: d.rows.length ? d.note : 'from the live venue' }));
        else if (!last) setDaily((d) => ({ ...d, note: d.note || (r.error ?? 'no daily candles') }));
      })
      .catch(() => undefined); // the live badge already says when the server is away
    return () => {
      current = false;
    };
  }, [live, assetClass, wantDaily, haveDaily, last, opened]);

  /** The venue's own candles since a display key. Intraday only. */
  const official = useCallback(
    async (since: number): Promise<LiveBar[]> => {
      if (!live || minutes === null) return [];
      // `since` is a display key; the server takes real seconds.
      const result = await api.liveRecent(live, minutes, since ? since - 19_800 : 0);
      if (!result.ok) throw new Error(result.error ?? 'no recent candles');
      return result.bars.map(({ time, open, high, low, close, volume }) => ({ key: Number(time), open, high, low, close, volume }));
    },
    [live, minutes],
  );

  useEffect(() => {
    if (minutes === null) return undefined;
    let current = true;
    const keep = (rows: LiveBar[], note: string, done = true) => current && setSmall({ of: smallName, rows, note, done });
    const load = async () => {
      let rows: LiveBar[] = [];
      let note = '';
      if (assetClass === 'equity') {
        // An archive that cannot be read must not stop the live chart.
        const r = await api.historyIntraday(symbol, minutes, MINUTE_DAYS[String(minutes)] ?? 30).catch((problem: unknown) => said(problem));
        if (typeof r === 'string') note = r;
        else if (!r.ok) note = r.error ?? 'no minute bars';
        else {
          rows = r.bars.map(({ time, open, high, low, close, volume }) => ({ key: Number(time), open, high, low, close, volume }));
          note = `${r.source} · to ${r.last} IST`;
          keep(rows, note, false);
        }
      }
      if (live && assetClass === 'live') {
        const kept = await api.liveRecent(live, minutes, 0, true).catch(() => null);
        if (kept?.ok && kept.bars.length) {
          keep(kept.bars.map(({ time, open, high, low, close, volume }) => ({ key: Number(time), open, high, low, close, volume })), 'from the live venue', false);
        }
      }
      if (live && current) {
        try {
          // From the start of the archive's last day: that day may be half there.
          const fresh = await official(rows.length ? Math.floor(rows[rows.length - 1].key / DAY) * DAY : 0);
          if (fresh.length) note = rows.length ? `${note}, then the live venue` : 'from the live venue';
          rows = mergeOfficial(rows, fresh);
        } catch (problem) {
          note = [note, said(problem)].filter(Boolean).join(' · ');
        }
      }
      keep(rows, note || 'no minute bars');
    };
    void load();
    return () => {
      current = false;
    };
  }, [smallName, symbol, minutes, assetClass, live, official]);

  const rows = haveDaily ? daily.rows : nothing.rows;
  const bars = useMemo<LiveBar[]>(
    () => (minutes === null ? fromDaily(rows, frame) : small.of === smallName ? small.rows : []),
    [minutes, rows, frame, small, smallName],
  );
  const held = minutes === null ? (haveDaily ? daily : nothing) : small.of === smallName ? small : nothing;
  const askAgain = useCallback(() => setOpened((n) => n + 1), []);
  return { bars, daily: rows, note: held.note, official, askAgain };
}
