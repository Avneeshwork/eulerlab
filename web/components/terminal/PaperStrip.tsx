'use client';

/** What the book holds, what is waiting, and what happened today. */

import { useRef, useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { fmt } from '@/lib/chartBars';
import { act, type Limits, type PaperOrder, type PaperPosition } from '@/lib/paper';
import { digitsOf, leverOf, rupeeMove, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { usePaper, useProfits } from '@/lib/usePaper';
import { PickMoney, WHOSE } from './MoneyBar';

type Tab = 'positions' | 'orders' | 'done' | 'limits';
const NONE: PaperPosition[] = [];
const ROLES = { entry: '', close: 'Close', stop: 'Stop', target: 'Target', liquidation: 'Liquidated:' };
const clock = (at: string) => new Date(at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' });
const priceOf = (price: number, tick: number) => fmt(price, Math.max(2, digitsOf(tick)));

function Settle({ position }: { position: PaperPosition }) {
  const [price, setPrice] = useState('');
  return (
    <form
      className="tstrip-settle"
      onSubmit={(event) => {
        event.preventDefault();
        if (price.trim() && Number(price) >= 0) void act('settle', { key: position.key, price: Number(price) });
      }}
    >
      <input className="tframe" inputMode="decimal" aria-label="Settlement price" placeholder="Expired at" title="What the option was worth at expiry; 0 if nothing" value={price} onChange={(event) => setPrice(event.target.value)} />
      <button type="submit">Settle</button>
    </form>
  );
}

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
  const cells = useRef(new Map<string, { price: HTMLElement | null; made: HTMLElement | null }>());
  const positions = book?.positions ?? NONE;
  const settled = book?.settled ?? 0;
  useProfits(positions, (made) => {
    let sum = settled;
    for (const { key, tick } of positions) {
      const [rupee, price] = made.get(key) ?? [0, 0];
      sum += rupee;
      const row = cells.current.get(key);
      if (row?.price) row.price.textContent = priceOf(price, tick);
      if (row?.made) {
        row.made.textContent = rupeeMove(rupee);
        row.made.dataset.way = rupee >= 0 ? 'up' : 'down';
      }
    }
    if (today.current) {
      today.current.textContent = rupeeMove(sum);
      today.current.dataset.way = sum > 0 ? 'up' : sum < 0 ? 'down' : '';
    }
  });
  const cell = (key: string, part: 'price' | 'made') => (node: HTMLElement | null) => {
    const row = cells.current.get(key) ?? { price: null, made: null };
    row[part] = node;
    cells.current.set(key, row);
  };
  const wallet = book?.wallet;
  const crypto = positions.some((p) => p.liquidation !== null);
  const orders = book?.orders ?? [];
  const done = book?.done ?? [];
  const pick = (next: Tab) => {
    setOpen(!(open && tab === next));
    setTab(next);
  };
  const tabs: [Tab, string][] = [
    ['positions', `Positions ${positions.length || ''}`],
    ['orders', `Waiting orders ${orders.length || ''}`],
    ['done', 'History'],
    ['limits', 'Limits'],
  ];
  const what = (o: PaperOrder) => `${ROLES[o.role]} ${o.side === 'buy' ? 'Buy' : 'Sell'}`.trim();
  const how = (o: PaperOrder) => (o.kind === 'now' ? 'at the market' : `${o.kind} ${priceOf(o.price, o.tick)}`);
  const name = (key: string) => (
    <button type="button" className="tstrip-name" title="Put it on the active chart" onClick={() => onOpen(key)}>
      {symbolName(key)}
    </button>
  );

  return (
    <section className="tstrip" data-money={money} aria-label={`${WHOSE[money]} trading`}>
      <div className="tstrip-head">
        <PickMoney />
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
        {wallet && (
          <span className="tfine" title={`${money === 'paper' ? 'Pretend money for crypto.' : 'Your wallet at Delta, at its fixed rate of ₹85 a dollar.'} Margin is set aside from it; profit, charges and funding go in and out`}>
            {money === 'paper' ? 'Crypto' : 'Delta'} wallet {rupees(wallet.money)}, {rupees(wallet.free)} free
          </span>
        )}
        <div className="mkttoggle">
          {tabs.map(([value, label]) => (
            <button key={value} type="button" className={open && tab === value ? 'on' : ''} onClick={() => pick(value)}>
              {label}
            </button>
          ))}
        </div>
        {(positions.length > 0 || orders.length > 0) && (
          <button type="button" className="tframe" title="Cancel every waiting order and close every position now" onClick={() => void act('close-all', {})}>
            Close everything
          </button>
        )}
        <button type="button" className="ttrade-toggle" aria-label={open ? 'Hide the list' : 'Show the list'} aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <ChevronDown size={15} /> : <ChevronUp size={15} />}
        </button>
      </div>
      {open && (
        <div className="tstrip-rows">
          {tab === 'limits' && book && <LimitsForm key={JSON.stringify(book.limits)} limits={book.limits} />}
          {tab === 'positions' &&
            (positions.length ? (
              <table>
                <thead>
                  <tr><th>Symbol</th><th>Side</th><th>Size</th><th>Average</th><th>Price now</th>{crypto && <><th>Margin</th><th>Liquidation</th><th>Funding</th></>}<th>Profit</th><th /></tr>
                </thead>
                <tbody>
                  {positions.map((p) => (
                    <tr key={p.key}>
                      <td>{name(p.key)}</td>
                      <td data-way={p.quantity > 0 ? 'up' : 'down'}>{p.quantity > 0 ? 'Long' : 'Short'}</td>
                      <td>{sizeOf(p.key, p.quantity, p.lot)}</td>
                      <td>{priceOf(p.average, p.tick)}</td>
                      <td ref={cell(p.key, 'price')} />
                      {crypto && (
                        <>
                          <td>{p.liquidation === null ? '' : `${rupees(p.margin)} · ${leverOf(p)}`}</td>
                          <td>{p.liquidation === null ? '' : priceOf(p.liquidation, p.tick)}</td>
                          <td>{p.liquidation === null ? '' : p.funding ? rupeeMove(p.funding) : 'none yet'}</td>
                        </>
                      )}
                      <td ref={cell(p.key, 'made')} />
                      <td>{p.expired ? <Settle position={p} /> : <button type="button" onClick={() => void act('close', { key: p.key })}>Close</button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p>No open positions. Click the plus beside the price scale, or use the ticket.</p>
            ))}
          {tab === 'orders' &&
            (orders.length ? (
              <table>
                <thead>
                  <tr><th>Symbol</th><th>Order</th><th>Size</th><th>Filled</th><th>Price</th><th>Sent</th><th /></tr>
                </thead>
                <tbody>
                  {orders.map((o) => (
                    <tr key={o.id}>
                      <td>{name(o.key)}</td>
                      <td data-way={o.side === 'buy' ? 'up' : 'down'}>{what(o)}</td>
                      <td>{sizeOf(o.key, o.quantity, o.lot)}</td>
                      <td>{o.filled ? sizeOf(o.key, o.filled, o.lot) : ''}</td>
                      <td>{how(o)}</td>
                      <td>{clock(o.at)}</td>
                      <td><button type="button" onClick={() => void act('cancel', { id: o.id })}>Cancel</button></td>
                    </tr>
                  ))}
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
                      <td>{clock(o.at)}</td>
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
