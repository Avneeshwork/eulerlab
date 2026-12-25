'use client';

/** Open trades: one row each, with its profit moving, its stop and target set in
 *  place, and a close that can take a part, now or at a price. */

import { Fragment, useEffect, useRef, useState } from 'react';
import { TwoPress } from '@/components/terminal/ui';
import { fmt } from '@/lib/chartBars';
import { act, idOf, place, type Money, type PaperOrder, type PaperPosition } from '@/lib/paper';
import { digitsOf, gain, leverOf, rupeeMove, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { isReal, isShares, whoOf } from '@/lib/whose';
import { heldFor, partOf } from '@/lib/trades';
import { useProfits } from '@/lib/usePaper';
import { PriceCell } from './PriceCell';

const priceOf = (price: number, tick: number) => fmt(price, Math.max(2, digitsOf(tick)));
const SHARES = [0.25, 0.5, 0.75, 1];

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

/** Close a part, or all, now or at a price that waits. */
function Closing({ p, money, onDone }: { p: PaperPosition; money: Money; onDone: () => void }) {
  const [share, setShare] = useState(1);
  const [typed, setTyped] = useState('');
  const quantity = Math.min(Math.abs(p.quantity), partOf(p.quantity, p.lot, share));
  const price = typed.trim() ? Number(typed) : null;
  const wrong = price !== null && !(price > 0);
  const signed = Math.sign(p.quantity) * quantity;
  const size = sizeOf(p.key, quantity, p.lot);
  const go = async () => {
    const all = quantity === Math.abs(p.quantity) && price === null;
    const done = all
      ? await act('close', { key: p.key, ...(isShares(money) ? { product: p.product } : {}) })
      : await place({ key: p.key, side: p.quantity > 0 ? 'sell' : 'buy', quantity, kind: price === null ? 'now' : 'limit', product: p.product, leverage: 1, ...(price === null ? {} : { price }) });
    if (done) onDone();
  };
  const word = price === null ? `Close ${size} now` : `Close ${size} at ${wrong ? '…' : priceOf(price, p.tick)}`;
  return (
    <div className="tclosing">
      <div className="mkttoggle" role="group" aria-label="How much to close">
        {SHARES.map((one) => (
          <button key={one} type="button" className={share === one ? 'on' : ''} disabled={one < 1 && partOf(p.quantity, p.lot, one) >= Math.abs(p.quantity)} onClick={() => setShare(one)}>
            {one * 100}%
          </button>
        ))}
      </div>
      <label>
        At
        <input className="tframe" inputMode="decimal" placeholder="the market" value={typed} onChange={(event) => setTyped(event.target.value)} />
      </label>
      {isReal(money) ? (
        <TwoPress className="tclosing-go" sure={`Press again: ${word}`} disabled={wrong} onSure={() => void go()}>{word}</TwoPress>
      ) : (
        <button type="button" className="tclosing-go" disabled={wrong} onClick={() => void go()}>{word}</button>
      )}
      <span className="tfine">
        {price !== null && !wrong && `Makes ${rupeeMove(gain(signed, p.average, price, p.worth))} before charges. `}
        {price === null ? 'Fills at once near the price shown' : 'Waits until the price gets there'}
      </span>
      <button type="button" onClick={onDone}>Back</button>
    </div>
  );
}

export function OpenTrades({ positions, orders, money, onOpen }: { positions: PaperPosition[]; orders: PaperOrder[]; money: Money; onOpen: (key: string) => void }) {
  const [closing, setClosing] = useState('');
  const cells = useRef(new Map<string, { price: HTMLElement | null; made: HTMLElement | null; share: HTMLElement | null }>());
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const clock = window.setInterval(() => setNow(Date.now()), 10_000);
    return () => window.clearInterval(clock);
  }, []);
  useProfits(positions, (made) => {
    for (const p of positions) {
      const { tick, margin } = p;
      const key = idOf(p);
      const [rupee, price] = made.get(key) ?? [0, 0];
      const row = cells.current.get(key);
      if (row?.price) row.price.textContent = priceOf(price, tick);
      if (row?.made) {
        row.made.textContent = rupeeMove(rupee);
        row.made.parentElement!.dataset.way = rupee >= 0 ? 'up' : 'down';
      }
      if (row?.share && margin > 0) row.share.textContent = `${rupee < 0 ? '−' : '+'}${Math.abs((rupee / margin) * 100).toFixed(2)}%`;
    }
  });
  const cell = (key: string, part: 'price' | 'made' | 'share') => (node: HTMLElement | null) => {
    const row = cells.current.get(key) ?? { price: null, made: null, share: null };
    row[part] = node;
    cells.current.set(key, row);
  };
  if (!positions.length) return <p>No open trades. Click the plus beside the price scale, or use the order panel.</p>;
  const crypto = positions.some((p) => p.liquidation !== null);
  return (
    <table className="topen">
      <thead>
        <tr>
          <th>Trade</th><th>Size</th><th>Entry</th><th>Price now</th>
          <th title="Before the charges for getting out. The percentage is of the money set aside">Profit</th>
          <th>Stop</th><th>Target</th>{crypto && <><th>Liquidation</th><th>Margin</th></>}<th>Open for</th><th />
        </tr>
      </thead>
      <tbody>
        {positions.map((p) => {
          const id = idOf(p);
          const guard = (role: 'stop' | 'target') => {
            const at = orders.find((o) => idOf(o) === id && o.role === role)?.price ?? null;
            const save = (price: number | null) => act('protect', { key: p.key, role, price, ...(isShares(money) ? { product: p.product } : {}) });
            return (
              <PriceCell
                label={role === 'stop' ? 'Stop' : 'Target'}
                value={at}
                tick={p.tick}
                note={at === null ? undefined : rupeeMove(gain(p.quantity, p.average, at, p.worth))}
                onSave={save}
                onRemove={() => save(null)}
              />
            );
          };
          return (
            <Fragment key={id}>
              <tr>
                <td>
                  <button type="button" className="tstrip-name" title="Put it on the active chart" onClick={() => onOpen(p.key)}>{symbolName(p.key)}</button>{' '}
                  <span data-way={p.quantity > 0 ? 'up' : 'down'}>{p.quantity > 0 ? 'Long' : 'Short'}{p.liquidation !== null && ` ${leverOf(p)}`}</span>
                  {isShares(money) && <small>{p.product === 'intraday' ? 'For today' : 'Delivery'}</small>}
                  {p.no_stop && <small data-way="down" title={p.no_stop}>NO STOP at {whoOf(money)}</small>}
                </td>
                <td>{sizeOf(p.key, p.quantity, p.lot)}<small>{rupees(Math.abs(p.quantity) * p.average * p.worth)}</small></td>
                <td>{priceOf(p.average, p.tick)}</td>
                <td ref={cell(id, 'price')} />
                <td className="tmade"><b ref={cell(id, 'made')} /><small ref={cell(id, 'share')} /></td>
                <td>{!p.expired && guard('stop')}</td>
                <td>{!p.expired && guard('target')}</td>
                {crypto && (
                  <>
                    <td>{p.liquidation !== null && <>{priceOf(p.liquidation, p.tick)}<small>{((Math.abs(p.liquidation - p.mark) / p.mark) * 100).toFixed(1)}% away</small></>}</td>
                    <td>{p.liquidation !== null && <>{rupees(p.margin)}<small>{p.funding ? `Funding ${rupeeMove(p.funding)}` : 'No funding yet'}</small></>}</td>
                  </>
                )}
                <td>{p.opened ? heldFor(p.opened, now) : ''}</td>
                <td>{p.expired ? <Settle position={p} /> : <button type="button" aria-expanded={closing === id} onClick={() => setClosing(closing === id ? '' : id)}>Close</button>}</td>
              </tr>
              {closing === id && !p.expired && (
                <tr className="tclosing-row"><td colSpan={crypto ? 11 : 9}><Closing p={p} money={money} onDone={() => setClosing('')} /></td></tr>
              )}
            </Fragment>
          );
        })}
      </tbody>
    </table>
  );
}
