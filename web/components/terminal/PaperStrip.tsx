'use client';

/** What the book holds, what is waiting, and what happened today. */

import { useRef, useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { fmt } from '@/lib/chartBars';
import { act, type Limits, type PaperOrder, type PaperPosition } from '@/lib/paper';
import { digitsOf, rupeeMove, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { usePaper, useProfits } from '@/lib/usePaper';
import { WHOSE, isShares, toneOf } from '@/lib/whose';
import { TwoPress } from '@/components/terminal/ui';
import { Bots } from './Bots';
import { ClosedTrades, when } from './ClosedTrades';
import { OpenTrades } from './OpenTrades';
import { PriceCell } from './PriceCell';
import { Safety } from './Safety';

type Tab = 'positions' | 'orders' | 'closed' | 'done' | 'bots' | 'limits' | 'safety';
const NONE: PaperPosition[] = [];
const ROLES = { entry: '', close: 'Close', stop: 'Stop', target: 'Target', liquidation: 'Liquidated:' };
const priceOf = (price: number, tick: number) => fmt(price, Math.max(2, digitsOf(tick)));

const LIMITS: [keyof Limits, string, string][] = [
  ['loss', 'Loss in one day (₹)', 'After charges, counting open positions. New orders stop until tomorrow; closing always works'],
  ['order', 'One order (₹)', 'At full value, not the margin'],
  ['position', 'One symbol (₹)', 'Everything held and waiting in it, at full value'],
  ['orders', 'New orders in one day', 'Orders that close a position are not counted'],
];

function LimitsForm({ limits }: { limits: Limits }) {
  const [typed, setTyped] = useState(() => Object.fromEntries(LIMITS.map(([name]) => [name, limits[name]?.toString() ?? ''])));
  const [saved, setSaved] = useState(false);
  const read = (name: keyof Limits) => (typed[name].trim() ? Number(typed[name].replace(/,/g, '')) : null);
  const wrong = LIMITS.some(([name]) => {
    const value = read(name);
    return value !== null && !(value > 0 && Number.isFinite(value) && (name !== 'orders' || Number.isInteger(value)));
  });
  return (
    <form
      className="tstrip-limits"
      onSubmit={(event) => {
        event.preventDefault();
        if (!wrong) void act('limits', Object.fromEntries(LIMITS.map(([name]) => [name, read(name)]))).then(setSaved);
      }}
    >
      {LIMITS.map(([name, label, title]) => (
        <label key={name} title={title}>
          {label}
          <input
            className="tframe"
            inputMode="decimal"
            placeholder="No limit"
            value={typed[name]}
            onChange={(event) => {
              setSaved(false);
              setTyped({ ...typed, [name]: event.target.value });
            }}
          />
        </label>
      ))}
      <button type="submit" className="tframe" disabled={wrong}>Save limits</button>
      <span className="tfine" role="status">{wrong ? 'Use numbers above zero, or leave a box empty' : saved ? 'Saved' : 'Empty means no limit'}</span>
    </form>
  );
}

export function PaperStrip({ onOpen }: { onOpen: (key: string) => void }) {
  const book = usePaper((s) => s.book);
  const problem = usePaper((s) => s.problem);
  const money = usePaper((s) => s.money);
  const [tab, setTab] = useState<Tab>('positions');
  const [open, setOpen] = useState(true);
  const today = useRef<HTMLElement | null>(null);
  const positions = book?.positions ?? NONE;
  const settled = book?.settled ?? 0;
  useProfits(positions, (made) => {
    const sum = [...made.values()].reduce((all, [, , part]) => all + part, settled);
    if (today.current) {
      today.current.textContent = rupeeMove(sum);
      today.current.dataset.way = sum > 0 ? 'up' : sum < 0 ? 'down' : '';
    }
  });
  const orders = book?.orders ?? [];
  const shares = isShares(money);
  const others = book?.account?.others ?? [];
  const closable = positions.some((p) => !shares || p.product === 'intraday') || orders.some((o) => !shares || o.role === 'entry');
  const done = book?.done ?? [];
  const pick = (next: Tab) => {
    setOpen(!(open && tab === next));
    setTab(next);
  };
  const tabs: [Tab, string][] = [
    ['positions', `Open trades ${positions.length || ''}`],
    ['orders', `Waiting orders ${orders.length || ''}`],
    ['closed', 'Closed trades'],
    ['done', 'All orders'],
    ['bots', 'Bots'],
    ['limits', 'Limits'],
    ['safety', book?.killed ? 'Safety: killed' : 'Safety'],
  ];
  const what = (o: PaperOrder) => `${ROLES[o.role]} ${o.side === 'buy' ? 'Buy' : 'Sell'}`.trim();
  const how = (o: PaperOrder) => (o.kind === 'now' ? 'at the market' : `${o.kind} ${priceOf(o.price, o.tick)}`);
  const name = (key: string) => (
    <button type="button" className="tstrip-name" title="Put it on the active chart" onClick={() => onOpen(key)}>
      {symbolName(key)}
    </button>
  );

  return (
    <section className="tstrip" data-money={toneOf(money)} aria-label={`${WHOSE[money]} trading`}>
      <div className="tstrip-head">
        <span className="tpaper" data-money={toneOf(money)}>{WHOSE[money]}</span>
        <span>
          Today <b className="tstrip-today" ref={today} />
        </span>
        {problem ? (
          <span className="tfine">{problem}</span>
        ) : (
          book && (
            <button type="button" className="tstrip-limit" data-none={book.limits.loss === null || undefined} title="Set or change your limits" onClick={() => pick('limits')}>
              {book.limits.loss === null ? 'No loss limit set' : book.stopped ? `Loss limit of ${rupees(book.limits.loss)} reached: no new orders today` : `Stops at −${rupees(book.limits.loss)}`}
            </button>
          )
        )}
        <div className="mkttoggle">
          {tabs.map(([value, label]) => (
            <button key={value} type="button" className={open && tab === value ? 'on' : ''} onClick={() => pick(value)}>
              {label}
            </button>
          ))}
        </div>
        {closable && (
          <TwoPress className="tframe" title={shares ? 'Cancel every order that could open something and close every same-day trade. Delivery shares are never sold' : 'Cancel every waiting order and close every trade now'} sure="Press again to close" onSure={() => void act('close-all', {})}>
            {shares ? 'Close today’s trades' : 'Close everything'}
          </TwoPress>
        )}
        <button type="button" className="ttrade-toggle" aria-label={open ? 'Hide the list' : 'Show the list'} aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
        </button>
      </div>
      {open && (
        <div className="tstrip-rows" data-tall={(tab !== 'limits' && tab !== 'orders' && tab !== 'positions') || positions.length + orders.length > 1 || undefined}>
          {tab === 'bots' && <Bots />}
          {tab === 'safety' && book && <Safety book={book} money={money} onLimits={() => setTab('limits')} />}
          {tab === 'limits' && book && <LimitsForm key={JSON.stringify(book.limits)} limits={book.limits} />}
          {tab === 'positions' && <OpenTrades positions={positions} orders={orders} money={money} onOpen={onOpen} />}
          {tab === 'positions' && others.length > 0 && <p className="tfine">Also held there, but not traded here: {others.join(', ')}</p>}
          {tab === 'closed' && book && <ClosedTrades key={money} money={money} version={`${money} ${book.version} ${positions.length}`} onOpen={onOpen} />}
          {tab === 'orders' &&
            (orders.length ? (
              <table>
                <thead>
                  <tr><th>Symbol</th><th>Order</th><th>Size</th><th>Filled</th><th>Price</th><th>Stop</th><th>Target</th><th>Sent</th><th /></tr>
                </thead>
                <tbody>
                  {orders.map((o) => {
                    const move = (part: object) => act('move', { id: o.id, ...part });
                    const guard = (role: 'stop' | 'target') =>
                      o.role === 'entry' ? (
                        <PriceCell label={role === 'stop' ? 'Stop' : 'Target'} value={o[role]} tick={o.tick} onSave={(price) => move({ [role]: price })} onRemove={() => move({ clear: [role] })} />
                      ) : null;
                    return (
                      <tr key={o.id}>
                        <td>{name(o.key)}</td>
                        <td data-way={o.side === 'buy' ? 'up' : 'down'}>{what(o)}<small>{o.role === 'entry' ? 'Opens or adds' : 'Closes the trade'}</small></td>
                        <td>{sizeOf(o.key, o.quantity, o.lot)}</td>
                        <td>{o.filled ? sizeOf(o.key, o.filled, o.lot) : ''}</td>
                        <td>{o.kind === 'now' ? 'at the market' : <PriceCell label="Price" value={o.price} tick={o.tick} note={o.kind === 'limit' ? 'or better' : 'once it trades there'} onSave={(price) => move({ price })} />}</td>
                        <td>{guard('stop')}</td>
                        <td>{guard('target')}</td>
                        <td>{when(o.at)}</td>
                        <td><button type="button" onClick={() => void act('cancel', { id: o.id })}>Cancel</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : (
              <p>Nothing is waiting.</p>
            ))}
          {tab === 'done' &&
            (done.length ? (
              <table className="tstrip-done">
                <thead>
                  <tr><th>Sent</th><th>Symbol</th><th>Order</th><th>Size</th><th>Price</th><th>What happened</th></tr>
                </thead>
                <tbody>
                  {done.map((o) => (
                    <tr key={o.id}>
                      <td>{when(o.at)}</td>
                      <td>{name(o.key)}</td>
                      <td data-way={o.side === 'buy' ? 'up' : 'down'}>{what(o)}</td>
                      <td>{sizeOf(o.key, o.quantity, o.lot)}</td>
                      <td>{how(o)}</td>
                      <td>
                        {o.filled ? `Filled ${o.filled < o.quantity ? `${sizeOf(o.key, o.filled, o.lot)} ` : ''}at ${priceOf(o.average, o.tick)}` : 'Not filled'}
                        {o.reason && <span className="tfine"> · {o.reason}</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p>No orders yet.</p>
            ))}
        </div>
      )}
    </section>
  );
}

/** Fills, and refusals in the server's own words. */
export function PaperNews() {
  const said = usePaper((s) => s.said);
  return (
    <div className="tnews" role="status" aria-live="polite">
      {said.map(({ id, text, tone }) => (
        <div key={id} data-tone={tone || undefined}>{text}</div>
      ))}
    </div>
  );
}
