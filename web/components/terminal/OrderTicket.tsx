'use client';

/** The order ticket for the active chart: side, size, price, stop, target, the
 *  best five bids and offers, and what it will cost. Paper (ADR-249), or an account at
 *  Delta (ADR-265) or an Indian broker (ADR-281), where a second press sends it. */

import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { fmt } from '@/lib/chartBars';
import { freshness, type LiveTick } from '@/lib/live';
import { editDraft, keepLeverage, keepLots, keepProduct, leverageOf, lotsOf, place, productOf, setDraft, type Draft, type Kind, type Listed } from '@/lib/paper';
import { contractsFor, digitsOf, gain, kindAt, liquidationAt, onTick, rupeeMove, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { WHOSE, isReal, isShares, toneOf, whoOf } from '@/lib/whose';
import { PickMoney } from './MoneyBar';
import { useLive } from '@/lib/useLive';
import { usePaper, useTerms } from '@/lib/usePaper';

const KINDS: [Kind, string, string][] = [
  ['now', 'Now', 'Fills at once at the best price shown, up to a cap a little past it'],
  ['limit', 'Limit', 'Waits for your price or better'],
  ['stop', 'Stop', 'Starts once the price trades at your level'],
];
const PRODUCTS = { intraday: 'Intraday', delivery: 'Delivery', carry: '' };

/** A number you can type freely; it counts once it reads as a price. */
function PriceInput({ label, value, step, digits, optional, onChange, hint }: {
  label: string;
  value: number | null;
  step: number;
  digits: number;
  optional?: boolean;
  onChange: (next: number | null) => void;
  hint?: string;
}) {
  const [typed, setTyped] = useState<string | null>(null);
  const shown = typed ?? (value === null ? '' : value.toFixed(digits));
  return (
    <label className="tkt-row">
      <span>{label}</span>
      <input
        inputMode="decimal"
        placeholder={optional ? 'none' : ''}
        value={shown}
        onChange={(event) => {
          setTyped(event.target.value);
          const next = Number(event.target.value);
          if (!event.target.value.trim()) onChange(null);
          else if (next > 0) onChange(onTick(next, step));
        }}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
          event.preventDefault();
          setTyped(null);
          if (value !== null) onChange(onTick(value + (event.key === 'ArrowUp' ? step : -step), step));
        }}
        onBlur={() => setTyped(null)}
      />
      {hint && <small>{hint}</small>}
    </label>
  );
}

const FEW = 8;

function Depth({ tick, digits, lot, onPick }: { tick: LiveTick | null; digits: number; lot: number; onPick: (price: number) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? 16 : FEW;
  const bids = (tick?.b ?? []).slice(0, shown);
  const asks = (tick?.a ?? []).slice(0, shown);
  const more = Math.max(tick?.b?.length ?? 0, tick?.a?.length ?? 0) > FEW;
  const gap = bids[0] && asks[0] ? asks[0][0] - bids[0][0] : null;
  const most = Math.max(1, ...bids.map(([, q]) => q), ...asks.map(([, q]) => q));
  const rows = Math.max(bids.length, asks.length, 1);
  const cell = (level: readonly [number, number] | undefined, side: 'bid' | 'ask') => {
    if (!level) return <span className="tkt-level" data-side={side} />;
    const [price, size] = level;
    return (
      <button type="button" className="tkt-level" data-side={side} title={`Use ${fmt(price, digits)}`} style={{ '--share': `${(size / most) * 100}%` } as React.CSSProperties} onClick={() => onPick(price)}>
        <b>{fmt(price, digits)}</b>
        <span>{(size / lot).toLocaleString('en-IN', { maximumFractionDigits: 0 })}</span>
      </button>
    );
  };
  return (
    <div className="tkt-depth" aria-label="Best bids and offers">
      {gap !== null && (
        <p>
          Spread <b>{fmt(gap, digits)}</b> ({((gap / asks[0][0]) * 100).toFixed(3)}%)
          {more && <button type="button" onClick={() => setAll(!all)}>{all ? 'Fewer' : 'More levels'}</button>}
        </p>
      )}
      <span>Bid</span>
      <span>Offer</span>
      {Array.from({ length: rows }, (_, i) => [
        <div key={`b${i}`}>{cell(bids[i], 'bid')}</div>,
        <div key={`a${i}`}>{cell(asks[i], 'ask')}</div>,
      ])}
    </div>
  );
}

function Ticket({ terms, draft }: { terms: Listed; draft: Draft }) {
  const { key, tick: step, lot } = terms;
  const digits = digitsOf(step);
  const worth = terms.multiplier * terms.rate;
  const [tick, setTick] = useState<LiveTick | null>(null);
  const newest = useRef<LiveTick | null>(null);
  const timer = useRef(0);
  const { status, lineUp } = useLive(key, (ticks) => {
    newest.current = ticks[ticks.length - 1];
    if (!timer.current)
      timer.current = window.setTimeout(() => {
        timer.current = 0;
        setTick(newest.current);
      }, 150);
  });
  useEffect(
    () => () => {
      window.clearTimeout(timer.current);
      timer.current = 0; // else a second start waits for a timer that will never ring
    },
    [],
  );
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const clock = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(clock);
  }, []);
  const fresh = freshness(status, tick?.r ?? null, now, lineUp);

  const book = usePaper((s) => s.book);
  const problem = usePaper((s) => s.problem);
  const money = usePaper((s) => s.money);
  const shares = isShares(money);
  // A broker keeps a share for the day and for delivery apart; paper has one of the two.
  const position = book?.positions.find((p) => p.key === key && (!shares || p.product === draft.product));
  const quantity = draft.lots * lot;
  const signed = draft.side === 'buy' ? quantity : -quantity;
  const market = tick ? (draft.side === 'buy' ? tick.a?.[0]?.[0] : tick.b?.[0]?.[0]) ?? tick.p : null;
  const entry = draft.kind === 'now' ? market : draft.price;
  const closes = Boolean(position && position.quantity * signed < 0 && quantity <= Math.abs(position.quantity));

  const borrows = terms.leverages.length > 1;
  const opens = Math.max(0, quantity - (position && position.quantity * signed < 0 ? Math.abs(position.quantity) : 0));
  const margin = entry === null ? 0 : (opens * entry * worth) / draft.leverage;
  const free = book?.wallet.free ?? 0;
  // Joining a position moves its price; the page shows that one's once it is open.
  const ends = borrows && !position && entry !== null ? liquidationAt(draft.side, entry, draft.leverage, terms.maintenance) : null;
  const useless = ends !== null && draft.stop !== null && (draft.side === 'buy' ? draft.stop <= ends : draft.stop >= ends);

  const [bill, setBill] = useState<{ cost: number; round_trip: number; value: number } | null>(null);
  const asked = entry === null ? null : Number(entry.toPrecision(3)); // the bill barely moves with each price
  useEffect(() => {
    if (!asked || quantity <= 0) return setBill(null);
    let current = true;
    const wait = window.setTimeout(() => {
      api
        .paperCost(money, { key, side: draft.side, quantity, price: asked, product: draft.product })
        .then((next) => current && setBill(next))
        .catch(() => current && setBill(null));
    }, 250);
    return () => {
      current = false;
      window.clearTimeout(wait);
    };
  }, [money, key, draft.side, draft.product, quantity, asked]);

  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(0); // starts the price boxes afresh
  const why =
    problem ? problem
    : !book ? 'Opening the order book'
    : book.account && !book.account.read ? book.account.problem || `Asking ${whoOf(money)} about the account`
    : book.account?.problem ? book.account.problem
    : draft.lots < 1 ? 'Enter a size'
    : entry === null ? (draft.kind === 'now' ? 'Waiting for a price' : 'Enter a price')
    : shares && fresh.tone === 'closed' ? 'The market is closed'
    : closes ? ''
    : book.killed ? `The kill switch is on: ${book.killed}`
    : book.account && !book.account.on ? 'Real money is switched off. You can still close'
    : book.account?.unsure ? `${whoOf(money)} has not said yet what became of your last order`
    : book.stopped ? `Your loss limit of ${rupees(book.limits.loss ?? 0)} a day is reached`
    : borrows && margin > free ? `Needs ${rupees(margin)} of margin. Your ${WHOSE[money].toLowerCase()} wallet has ${rupees(Math.max(0, free))} free`
    : fresh.tone === 'closed' ? 'The market is closed'
    : fresh.tone !== 'live' ? 'Prices are late, so new orders wait'
    : '';
  const send = async () => {
    setSending(true);
    const done = await place({
      key,
      side: draft.side,
      quantity,
      kind: draft.kind,
      product: draft.product,
      leverage: borrows ? draft.leverage : 1,
      ...(draft.kind !== 'now' && draft.price !== null ? { price: draft.price } : {}),
      ...(!closes && draft.stop !== null ? { stop: draft.stop } : {}),
      ...(!closes && draft.target !== null ? { target: draft.target } : {}),
    });
    setSending(false);
    if (!done) return;
    setSent(sent + 1);
    editDraft({ kind: 'now', price: null, stop: null, target: null });
  };
  const setLots = (lots: number) => {
    editDraft({ lots });
    if (lots) keepLots(key, lots);
  };
  const charges = bill ? bill.round_trip / bill.value : 0.0012; // about Delta's, until the bill is in
  const word = draft.side === 'buy' ? 'Buy' : 'Sell';
  const goes = !isReal(money) ? `${WHOSE[money]} ${draft.side}` : closes ? `${word} with real money` : `Review real ${draft.side}`;
  const pickKind = (kind: Kind) => editDraft({ kind, price: kind === 'now' ? null : (draft.price ?? (tick ? onTick(tick.p, step) : null)) });
  const guardHint = (at: number | null) => (at !== null && entry !== null ? rupeeMove(gain(signed, entry, at, worth)) : undefined);

  return (
    <form
      className="tkt-body"
      onSubmit={(event) => {
        event.preventDefault();
        if (!why && !sending) void send();
      }}
    >
      <div className="tkt-sides" role="group" aria-label="Side">
        {(['buy', 'sell'] as const).map((side) => (
          <button key={side} type="button" data-side={side} aria-pressed={draft.side === side} onClick={() => editDraft({ side, stop: null, target: null })}>
            {side === 'buy' ? 'Buy' : 'Sell'}
          </button>
        ))}
      </div>
      <div className="mkttoggle" role="group" aria-label="Kind of order">
        {KINDS.map(([kind, label, title]) => (
          <button key={kind} type="button" className={draft.kind === kind ? 'on' : ''} title={title} onClick={() => pickKind(kind)}>
            {label}
          </button>
        ))}
      </div>
      {terms.products.length > 1 && (
        <div className="mkttoggle" role="group" aria-label="How long to hold">
          {terms.products.map((product) => (
            <button
              key={product}
              type="button"
              className={(position?.product ?? draft.product) === product ? 'on' : ''}
              disabled={!shares && Boolean(position) && position?.product !== product}
              title={product === 'intraday' ? `${shares ? `Close it yourself before 3:15 pm, or ${whoOf(money)} does` : 'Closes by itself at 3:25 pm'}. Lower tax, and you can sell first` : 'Keep for as long as you like. Higher tax, buy only'}
              onClick={() => {
                keepProduct(product);
                editDraft({ product });
              }}
            >
              {PRODUCTS[product]}
            </button>
          ))}
        </div>
      )}
      <label className="tkt-row">
        <span>{key.startsWith('OPT:') ? 'Lots' : key.startsWith('DELTA:') ? 'Contracts' : 'Shares'}</span>
        <input
          type="number"
          min={1}
          step={1}
          value={draft.lots || ''}
          onChange={(event) => setLots(Math.max(0, Math.floor(Number(event.target.value))))}
        />
        {lot > 1 && <small>{quantity} units</small>}
        {terms.multiplier !== 1 && <small>{Number((quantity * terms.multiplier).toPrecision(6))} {symbolName(key).replace(/USD$/, '')}{entry !== null && `, worth ${rupees(quantity * entry * worth)}`}</small>}
      </label>
      {borrows && !closes && entry !== null && free > 0 && (
        <div className="tkt-shares" role="group" aria-label="Size, as a share of your free money">
          {[0.1, 0.25, 0.5, 1].map((share) => {
            const lots = contractsFor(free, share, entry * worth * lot, draft.leverage, charges);
            return (
              <button key={share} type="button" disabled={lots < 1} title={lots < 1 ? 'Too little for one contract' : `${sizeOf(key, lots * lot, lot)}: ${share * 100}% of your free money as margin`} onClick={() => setLots(lots)}>
                {share === 1 ? 'Max' : `${share * 100}%`}
              </button>
            );
          })}
        </div>
      )}
      {borrows && !closes && <Leverage terms={terms} value={draft.leverage} />}
      {draft.kind !== 'now' && <PriceInput label="Price" value={draft.price} step={step} digits={digits} onChange={(price) => editDraft({ price })} />}
      {!closes && <PriceInput key={`stop${sent}`} label="Stop" value={draft.stop} step={step} digits={digits} optional onChange={(stop) => editDraft({ stop })} hint={useless ? 'Past the liquidation price: Delta closes it first' : guardHint(draft.stop)} />}
      {!closes && <PriceInput key={`target${sent}`} label="Target" value={draft.target} step={step} digits={digits} optional onChange={(target) => editDraft({ target })} hint={guardHint(draft.target)} />}
      {borrows && !closes && entry !== null && (
        <dl className="tkt-margin">
          <dt>Margin</dt>
          <dd>{rupees(margin)} {margin <= free && <span>{((margin / free) * 100).toFixed(margin < free / 10 ? 1 : 0)}% of free</span>}</dd>
          {ends !== null && (
            <>
              <dt title="Delta closes the position when its fair price gets here">Liquidation</dt>
              <dd>{fmt(ends, digits)} <span>{((Math.abs(ends - entry) / entry) * 100).toFixed(2)}% away</span></dd>
            </>
          )}
          {bill && (
            <>
              <dt title="Delta's fee and its tax, for getting in and out">Charges</dt>
              <dd>{rupees(bill.round_trip)} <span>in and out</span></dd>
            </>
          )}
        </dl>
      )}
      <button type="submit" className="tkt-go" data-side={draft.side} disabled={Boolean(why) || sending}>
        {goes} {sizeOf(key, quantity, lot)}
        {entry !== null && <small>{draft.kind === 'now' ? `at about ${fmt(entry, digits)}` : `${draft.kind} ${fmt(entry, digits)}`}</small>}
      </button>
      <p className="tkt-why" role="status">
        {why || (closes ? 'This closes what you hold' : bill && !borrows ? `Worth ${rupees(bill.value)}. Charges ${rupees(bill.cost)}, or ${rupees(bill.round_trip)} with the way out` : '')}
      </p>
      <Depth
        tick={tick}
        digits={digits}
        lot={lot}
        onPick={(price) => editDraft({ price, kind: tick ? kindAt(draft.side, price, tick.p) : 'limit' })}
      />
    </form>
  );
}

/** The money behind the orders: this page's paper wallet, or what is at Delta or the broker. */
function Balance() {
  const money = usePaper((s) => s.money);
  const book = usePaper((s) => s.book);
  const read = book && (!book.account || (book.account.read && !book.account.missing.some((one) => one.endsWith('in .env') && !one.startsWith('Delta_Stop'))));
  if (!read) return <div className="tkt-balance"><span>Balance</span><b>{book ? 'Not available' : '…'}</b></div>;
  const { money: all, margin, free } = book.wallet;
  return (
    <div className="tkt-balance" title={isShares(money) ? `Your trading money at ${whoOf(money)}, as it says` : `${money === 'paper' ? 'Pretend money for crypto.' : 'Your wallet at Delta, at its fixed rate of ₹85 a dollar.'} Profit, charges and funding go in and out of it`}>
      <span>Balance</span>
      <b>{rupees(all)}</b>
      <i style={{ '--used': `${all > 0 ? Math.min(100, (margin / all) * 100) : 0}%` } as React.CSSProperties} />
      <span>In use {rupees(margin)}</span>
      <span>Free {rupees(Math.max(0, free))}</span>
      {book.account?.problem && <span className="tkt-old">Last known. {book.account.problem}</span>}
    </div>
  );
}

/** Delta's own choices for the coin, or any whole number up to its maximum. */
function Leverage({ terms, value }: { terms: Listed; value: number }) {
  const { key, leverages } = terms;
  const most = leverages[leverages.length - 1];
  const pick = (next: number) => {
    const leverage = Math.min(most, Math.max(1, Math.floor(next) || 1));
    keepLeverage(key, leverage);
    editDraft({ leverage });
  };
  const at = leverages.findIndex((one) => one >= value);
  return (
    <div className="tkt-row tkt-leverage">
      <label htmlFor="tkt-leverage">Leverage</label>
      <input id="tkt-leverage" type="number" min={1} max={most} step={1} value={value} onChange={(event) => pick(Number(event.target.value))} />
      <input
        type="range"
        aria-label="Leverage, by Delta's choices"
        aria-valuetext={`${value}x`}
        min={0}
        max={leverages.length - 1}
        step={1}
        value={at < 0 ? leverages.length - 1 : at}
        onChange={(event) => pick(leverages[Number(event.target.value)])}
      />
      <small aria-hidden="true">
        {leverages.map((one) => (
          <button key={one} type="button" tabIndex={-1} data-on={one === value || undefined} onClick={() => pick(one)}>
            {one}x
          </button>
        ))}
      </small>
    </div>
  );
}

export function OrderTicket({ symbol }: { symbol: string | null }) {
  const terms = useTerms(symbol);
  const draft = usePaper((s) => s.draft);
  const money = usePaper((s) => s.money);
  useEffect(() => {
    if (!terms?.ok) return setDraft(null);
    setDraft({ key: terms.key, side: 'buy', kind: 'now', product: productOf(terms), lots: lotsOf(terms.key), leverage: leverageOf(terms), price: null, stop: null, target: null });
    return () => setDraft(null);
  }, [terms]);
  return (
    <aside className="tkt" aria-label={`${WHOSE[money]} order ticket`} data-money={toneOf(money)}>
      <div className="tkt-head">
        <b>{symbol ? symbolName(symbol) : 'No chart'}</b>
        <span className="tfine">Order</span>
      </div>
      <PickMoney symbol={symbol} />
      {(symbol?.startsWith('DELTA:') || isShares(money)) && <Balance />}
      {terms?.ok && draft?.key === terms.key ? (
        <Ticket key={terms.key} terms={terms} draft={draft} />
      ) : (
        <p className="tkt-none">{!symbol ? 'Open a chart to trade its symbol.' : terms && !terms.ok ? terms.error : 'Loading…'}</p>
      )}
    </aside>
  );
}
