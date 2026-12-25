'use client';

/** The live chain: calls on the left, puts on the right, strikes down the middle. Pressing
 *  a bid sells that option, pressing an offer buys it: each adds a leg beside the chain. */

import { useEffect, useMemo, useRef, useState } from 'react';
import { follow } from '@/lib/liveStream';
import type { LiveTick } from '@/lib/live';
import { fresher, partsOf, type AskedLeg, type Board, type Cell } from '@/lib/structures';

const price = (value: number | null) => (value === null ? '—' : value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const lots = (value: number | null, lot: number) => (value === null || !lot ? '—' : Math.round(value / lot).toLocaleString('en-IN', { notation: 'compact', maximumFractionDigits: 1 }));

/** Prices from the live stream, drawn at most four times a second. */
function useTicks(keys: string[]): Map<string, LiveTick> {
  const [ticks, setTicks] = useState(() => new Map<string, LiveTick>());
  const wanted = keys.join(' ');
  useEffect(() => {
    const fresh = new Map<string, LiveTick>();
    let timer = 0;
    const stops = (wanted ? wanted.split(' ') : []).map((key) =>
      follow(key, {
        onTicks: (some: LiveTick[]) => {
          fresh.set(key, some[some.length - 1]);
          if (!timer)
            timer = window.setTimeout(() => {
              timer = 0;
              setTicks(new Map(fresh));
            }, 250);
        },
      }),
    );
    return () => {
      window.clearTimeout(timer);
      stops.forEach((stop) => stop());
    };
  }, [wanted]);
  return ticks;
}

function Price({ cell, side, picked, onPress }: { cell: Cell; side: 1 | -1; picked?: AskedLeg; onPress: (key: string, side: 1 | -1) => void }) {
  const value = side > 0 ? cell.ask : cell.bid;
  const { strike, right } = partsOf(cell.key);
  const word = `${side > 0 ? 'Buy' : 'Sell'} the ${strike} ${right === 'CE' ? 'call' : 'put'}`;
  const on = picked?.side === side;
  return (
    <button
      type="button"
      data-side={side > 0 ? 'buy' : 'sell'}
      aria-pressed={on}
      aria-label={`${word} at ${price(value)}`}
      title={on ? 'Press again to take this leg out' : word}
      onClick={() => onPress(cell.key, side)}
    >
      {price(value)}
    </button>
  );
}

export function Chain({ board, legs, onPress }: { board: Board; legs: AskedLeg[]; onPress: (key: string, side: 1 | -1) => void }) {
  const keys = useMemo(() => board.rows.flatMap((row) => [row.call?.key, row.put?.key]).filter((key): key is string => Boolean(key)), [board]);
  const ticks = useTicks(keys);
  const box = useRef<HTMLDivElement>(null);
  const centred = useRef('');
  const which = `${board.name} ${board.expiry} ${board.rows.length}`;
  useEffect(() => {
    const row = box.current?.querySelector<HTMLElement>('tr[data-near]');
    if (!row || !box.current || centred.current === which) return;
    centred.current = which;
    box.current.scrollTop = row.offsetTop - box.current.clientHeight / 2;
  }, [which]);
  const most = Math.max(1, ...board.rows.flatMap((row) => [row.call?.oi ?? 0, row.put?.oi ?? 0]));

  const side = (cell: Cell | null, right: 'call' | 'put') => {
    if (!cell) return <td colSpan={6} />;
    const now = fresher(cell, ticks.get(cell.key));
    const picked = legs.find((leg) => leg.key === cell.key);
    const move = now.last !== null && now.close ? now.last / now.close - 1 : null;
    const cells = [
      <td key="oi" className="so-oi" title={`${lots(now.oi, board.lot)} lots held open${now.oi_change === null ? '' : `, ${now.oi_change >= 0 ? 'up' : 'down'} ${lots(Math.abs(now.oi_change), board.lot)} today`}`}>
        <i style={{ width: `${((now.oi ?? 0) / most) * 100}%` }} />
        <span>{lots(now.oi, board.lot)}</span>
      </td>,
      <td key="iv">{now.iv === null ? '—' : (now.iv * 100).toFixed(1)}</td>,
      <td key="delta">{now.delta === null ? '—' : now.delta.toFixed(2)}</td>,
      <td key="last" className="so-last">
        {price(now.last)}
        <small data-way={move === null ? undefined : move >= 0 ? 'up' : 'down'}>{move === null ? '' : `${move >= 0 ? '+' : '−'}${Math.abs(move * 100).toFixed(0)}%`}</small>
      </td>,
      <td key="bid" className="so-price"><Price cell={now} side={-1} picked={picked} onPress={onPress} /></td>,
      <td key="ask" className="so-price"><Price cell={now} side={1} picked={picked} onPress={onPress} /></td>,
    ];
    return right === 'call' ? cells : [cells[4], cells[5], cells[3], cells[2], cells[1], cells[0]];
  };

  const after = board.rows.find((row) => row.strike > board.level)?.strike;
  return (
    <div className="so-chain" ref={box}>
      <table>
        <thead>
          <tr>
            <th title="Open interest, in lots">OI</th><th title="Implied volatility, % a year">IV</th><th>Delta</th><th>Last</th><th><span className="so-phone">Call </span>Bid <small>sell</small></th><th><span className="so-phone">Call </span>Offer <small>buy</small></th>
            <th className="so-strike">Strike</th>
            <th><span className="so-phone">Put </span>Bid <small>sell</small></th><th><span className="so-phone">Put </span>Offer <small>buy</small></th><th>Last</th><th>Delta</th><th title="Implied volatility, % a year">IV</th><th title="Open interest, in lots">OI</th>
          </tr>
          <tr className="so-sides"><th colSpan={6}>Calls</th><th className="so-strike" /><th colSpan={6}>Puts</th></tr>
        </thead>
        <tbody>
          {board.rows.map((row) => (
            <tr
              key={row.strike}
              data-near={row.strike === board.near || undefined}
              data-in={row.strike < board.level ? 'call' : 'put'}
              data-after={row.strike === after || undefined}
            >
              {side(row.call, 'call')}
              <th scope="row" className="so-strike">{row.strike.toLocaleString('en-IN')}</th>
              {side(row.put, 'put')}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
