'use client';

/** Live prices beside the charts. Click a row to put it on the active chart.
 *  Prices are written straight to the page, at most ten times a second. */

import { useEffect, useRef, useState } from 'react';
import { Plus, X } from 'lucide-react';
import { api } from '@/lib/api';
import { digitsFor, fmt, fmtMove } from '@/lib/chartBars';
import type { LiveTick } from '@/lib/live';
import { symbolName } from '@/lib/symbols';
import { useLive } from '@/lib/useLive';
import { SymbolSearch } from './SymbolSearch';

/** The stream carries at most 50 symbols; this leaves room for the charts. */
const MOST = 35;

function Row({ symbol, on, onOpen, onRemove }: { symbol: string; on: boolean; onOpen: () => void; onRemove: () => void }) {
  const price = useRef<HTMLSpanElement | null>(null);
  const move = useRef<HTMLSpanElement | null>(null);
  const newest = useRef<LiveTick | null>(null);
  const close = useRef<number | null>(null);
  const timer = useRef(0);
  const venue = symbol.split(':')[0];

  const draw = () => {
    timer.current = 0;
    const tick = newest.current;
    if (!tick || !price.current || !move.current) return;
    const before = Number(price.current.dataset.price);
    if (before && before !== tick.p) price.current.dataset.way = tick.p > before ? 'up' : 'down';
    price.current.dataset.price = String(tick.p);
    price.current.textContent = fmt(tick.p, digitsFor(tick.p, venue));
    const from = tick.c ?? close.current;
    if (!from) return;
    move.current.textContent = fmtMove(tick.p / from - 1);
    move.current.dataset.way = tick.p >= from ? 'up' : 'down';
  };
  const later = () => {
    if (!timer.current) timer.current = window.setTimeout(draw, 100);
  };
  const { status, lineUp } = useLive(symbol, (ticks) => {
    newest.current = ticks[ticks.length - 1];
    later();
  });
  useEffect(() => () => window.clearTimeout(timer.current), []);
  // Delta sends no previous close with a trade: take it from the daily candles.
  useEffect(() => {
    if (venue !== 'DELTA') return undefined;
    let current = true;
    api
      .liveRecent(symbol, 1440, Math.floor(Date.now() / 1000) - 4 * 86_400)
      .then((r) => {
        if (!current || !r.ok || r.bars.length < 2) return;
        close.current = r.bars[r.bars.length - 2].close;
        later();
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, venue]);

  const down = !lineUp || status?.state === 'down';
  return (
    <div className="twatch-row" data-on={on || undefined} data-down={down || undefined} title={down ? (status?.detail ?? 'No live price') : undefined}>
      <button type="button" className="twatch-open" onClick={onOpen}>
        <span>{symbolName(symbol)}</span>
        <span className="twatch-price" ref={price} />
        <span className="twatch-move" ref={move} />
      </button>
      <button type="button" className="twatch-x" aria-label={`Remove ${symbolName(symbol)}`} onClick={onRemove}>
        <X size={12} />
      </button>
    </div>
  );
}

export function Watchlist({ symbols, active, onOpen, onChange }: {
  symbols: string[];
  /** The symbol on the active chart. */
  active: string | null;
  onOpen: (key: string) => void;
  onChange: (next: string[]) => void;
}) {
  const [adding, setAdding] = useState(false);
  const full = symbols.length >= MOST;
  return (
    <aside className="twatch" aria-label="Watchlist">
      <div className="twatch-head">
        <b>Watchlist</b>
        <button type="button" disabled={full} title={full ? `${MOST} symbols at most` : 'Add a symbol'} aria-label="Add a symbol" onClick={() => setAdding(true)}>
          <Plus size={15} />
        </button>
        {adding && (
          <SymbolSearch
            onClose={() => setAdding(false)}
            onPick={(key) => {
              if (!symbols.includes(key)) onChange([...symbols, key]);
              setAdding(false);
            }}
          />
        )}
      </div>
      <div className="twatch-rows">
        {symbols.map((key) => (
          <Row key={key} symbol={key} on={key === active} onOpen={() => onOpen(key)} onRemove={() => onChange(symbols.filter((s) => s !== key))} />
        ))}
      </div>
    </aside>
  );
}
