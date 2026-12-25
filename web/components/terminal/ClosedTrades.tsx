'use client';

/** Every closed trade with what it made after charges, and what a period added up to.
 *  Asked for when the list opens and when the book changes, not with every price. */

import { useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import { fmt } from '@/lib/chartBars';
import type { Money } from '@/lib/paper';
import { digitsOf, rupeeMove, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { isShares } from '@/lib/whose';
import { csvOf, heldFor, sumUp, within, type ClosedTrade, type Period } from '@/lib/trades';

const PERIODS: [Period, string][] = [['today', 'Today'], ['week', '7 days'], ['month', '30 days'], ['all', 'All']];
const HOW = { close: 'You', entry: 'You', stop: 'Stop', target: 'Target', liquidation: 'Liquidated' };
export const when = (at: string) => !at ? '' : new Date(at).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' });
const way = (value: number) => (value > 0 ? 'up' : value < 0 ? 'down' : undefined);

function save(trades: ClosedTrade[], money: Money) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([csvOf(trades)], { type: 'text/csv' }));
  link.download = `${money}-trades.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

export function ClosedTrades({ money, version, onOpen }: { money: Money; version: string; onOpen: (key: string) => void }) {
  const [trades, setTrades] = useState<ClosedTrade[] | null>(null);
  const [problem, setProblem] = useState('');
  const [period, setPeriod] = useState<Period>('today');
  const [symbol, setSymbol] = useState('');
  useEffect(() => {
    let current = true;
    api
      .closedTrades(money)
      .then(({ trades: next }) => {
        if (!current) return;
        setTrades(next);
        setProblem('');
      })
      .catch((error: unknown) => current && setProblem(error instanceof Error ? error.message : 'The list could not be read'));
    return () => {
      current = false;
    };
  }, [money, version]);
  const symbols = useMemo(() => [...new Set((trades ?? []).map((one) => one.key))].sort(), [trades]);
  if (!trades) return <p>{problem || 'Reading your closed trades'}</p>;
  const shown = within(symbol ? trades.filter((one) => one.key === symbol) : trades, period, Date.now());
  const sum = sumUp(shown);
  return (
    <>
      <div className="tclosed-head">
        <div className="mkttoggle" role="group" aria-label="Period">
          {PERIODS.map(([value, label]) => (
            <button key={value} type="button" className={period === value ? 'on' : ''} onClick={() => setPeriod(value)}>{label}</button>
          ))}
        </div>
        {symbols.length > 1 && (
          <select className="tframe" aria-label="Symbol" value={symbol} onChange={(event) => setSymbol(event.target.value)}>
            <option value="">Every symbol</option>
            {symbols.map((key) => <option key={key} value={key}>{symbolName(key)}</option>)}
          </select>
        )}
        {sum.count > 0 && (
          <>
            <span>After charges <b data-way={way(sum.net)}>{rupeeMove(sum.net)}</b></span>
            <span>{sum.count} closed, <b>{Math.round(sum.winShare * 100)}%</b> made money</span>
            <span>Average win <b>{rupees(sum.win)}</b>, loss <b>{rupees(sum.loss)}</b></span>
            <span>Charges <b>{rupees(sum.costs)}</b></span>
            <button type="button" className="tframe" title="A file for Excel or Numbers" onClick={() => save(shown, money)}>Download</button>
          </>
        )}
        {problem && <span className="tfine">{problem}</span>}
      </div>
      {shown.length ? (
        <table className="tclosed">
          <thead>
            <tr>
              <th>Closed</th><th>Trade</th><th>Size</th><th>Entry</th><th>Exit</th><th>Held</th><th>Closed by</th>
              <th title={money === 'paper' || isShares(money) ? 'In and out, with taxes' : 'In and out. Funding is not in it: Delta keeps that in the wallet, not by trade'}>Charges</th>
              {money === 'paper' && <th>Funding</th>}
              <th title="After charges. The percentage is of the money set aside">Result</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((one) => {
              const digits = Math.max(2, digitsOf(one.tick));
              return (
                <tr key={one.id}>
                  <td>{when(one.closed)}</td>
                  <td>
                    <button type="button" className="tstrip-name" title="Put it on the active chart" onClick={() => onOpen(one.key)}>{symbolName(one.key)}</button>{' '}
                    <span data-way={one.way === 'long' ? 'up' : 'down'}>{one.way === 'long' ? 'Long' : 'Short'}</span>
                  </td>
                  <td>{sizeOf(one.key, one.quantity, one.lot)}</td>
                  <td>{fmt(one.entry, digits)}</td>
                  <td>{fmt(one.exit, digits)}</td>
                  <td>{one.opened ? heldFor(one.opened, Date.parse(one.closed)) : ''}</td>
                  <td title={one.reason || undefined}>{HOW[one.how]}</td>
                  <td>{rupees(one.costs)}</td>
                  {money === 'paper' && <td>{one.funding ? rupeeMove(one.funding) : ''}</td>}
                  <td data-way={way(one.net)}><b>{rupeeMove(one.net)}</b>{one.margin > 0 && ` ${one.net < 0 ? '−' : '+'}${Math.abs((one.net / one.margin) * 100).toFixed(1)}%`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : (
        <p>{trades.length ? 'Nothing closed in this period.' : isShares(money) ? 'No closed trades yet. What fills while the workbench runs is kept here; your broker’s statement is the full record.' : 'No closed trades yet. Each one stays here once you close it.'}</p>
      )}
    </>
  );
}
