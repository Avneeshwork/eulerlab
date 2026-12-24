/**
 * The trade desk (ADR-087): one ticket per live deployment, one row each
 * (ADR-208); a row opens to its orders, failing checks and decision.
 *
 * Each ticket shows what the book will sell and buy at its next rebalance, an
 * estimated cost, why, and the pre-trade checks. A paper ticket's decision is
 * a record only. A live deployment (not enabled yet) will not send a day's
 * orders until that day's ticket is approved here, and a blocked ticket
 * cannot be approved.
 */

'use client';

import { useCallback, useEffect, useState } from 'react';

import { agentsApi, api } from '@/lib/api';
import type { Deployment, DeskTicket } from '@/lib/api';
import { useSay } from '@/lib/desk';
import { plainTitle } from '@/lib/strategyDesk';

function rupees(value: number): string {
  return `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

/**
 * One ticket as one row; its orders, checks and decision open beneath it.
 * Only the failing checks are listed; the passing ones are counted.
 */
function TicketRow({
  ticket,
  title,
  open,
  onToggle,
  onDone,
}: {
  ticket: DeskTicket;
  title: string;
  open: boolean;
  onToggle: () => void;
  onDone: () => void;
}) {
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const decide = (decision: 'approved' | 'rejected') =>
    agentsApi
      .decideTicket(ticket.id, decision, note)
      .then((r) => {
        setError(r.ok ? '' : r.error ?? 'not recorded');
        onDone();
      })
      .catch((e: unknown) => setError(String(e)));
  const failing = ticket.checks.filter((c) => !c.ok);
  const sold = sum(ticket.sells.map((x) => x.value));
  const bought = sum(ticket.buys.map((x) => x.target_value));
  const trades = ticket.sells.length + ticket.buys.length;
  const status = ticket.decision
    ? { tone: ticket.decision === 'approved' ? 'up' : '', text: ticket.decision }
    : ticket.blocked
      ? { tone: 'down', text: `blocked: ${failing[0]?.name ?? 'check'}` }
      : { tone: 'brand', text: 'ready' };
  return (
    <>
      <tr className="desk-row" onClick={onToggle} aria-expanded={open}>
        <td>
          <span className="desk-caret">{open ? '▾' : '▸'}</span>
          <b title={ticket.deployment}>{title}</b>
          {ticket.mode !== 'paper' && <span className="tbadge" data-tone="caveat">{ticket.mode}</span>}
        </td>
        <td className="r">{rupees(ticket.equity)}</td>
        <td>
          {trades === 0 ? (
            <span className="tdim">no trades</span>
          ) : (
            <>
              {ticket.sells.length > 0 && <span className="neg">{ticket.sells.length} sell {rupees(sold)}</span>}
              {ticket.sells.length > 0 && ticket.buys.length > 0 && ' · '}
              {ticket.buys.length > 0 && <span className="pos">{ticket.buys.length} buy {rupees(bought)}</span>}
            </>
          )}
        </td>
        <td className="r">{rupees(ticket.est_cost)}</td>
        <td className="tfine">{ticket.rebalance || '—'}</td>
        <td className="r">
          <span className="tbadge" data-tone={status.tone} title={failing.map((c) => `${c.name}: ${c.detail}`).join('\n')}>
            {status.text}
          </span>
        </td>
      </tr>
      {open && (
        <tr className="desk-detail">
          <td colSpan={6}>
            <div className="desk-orders">
              {ticket.sells.map((x) => (
                <span key={`s-${x.symbol}`} className="desk-order neg">
                  Sell <b>{x.symbol}</b> {x.quantity} · {rupees(x.value)}
                </span>
              ))}
              {ticket.buys.map((x) => (
                <span key={`b-${x.symbol}`} className="desk-order pos">
                  Buy <b>{x.symbol}</b> {rupees(x.target_value)}
                </span>
              ))}
              {ticket.holds.length > 0 && (
                <span className="tfine" title={ticket.holds.join(', ')}>
                  {ticket.holds.length} kept
                </span>
              )}
            </div>
            <div className="tfine desk-checks">
              {failing.map((c) => (
                <div key={c.name} className="neg">
                  ✕ {c.name}: {c.detail}
                </div>
              ))}
              <span title={ticket.checks.filter((c) => c.ok).map((c) => `${c.name}: ${c.detail}`).join('\n')}>
                ✓ {ticket.checks.length - failing.length} of {ticket.checks.length} checks pass
              </span>
            </div>
            {error && <div className="tnote bad">{error}</div>}
            {!ticket.decision && (
              <div className="desk-decide">
                <input
                  className="tinput sm"
                  aria-label="note"
                  placeholder="note (optional)"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                <button type="button" className="tbtn sm go" disabled={ticket.blocked} onClick={() => decide('approved')}>
                  Approve
                </button>
                <button type="button" className="tbtn sm" onClick={() => decide('rejected')}>
                  Reject
                </button>
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

/** What every paper book has bought and sold lately, newest first, and when each trades next. */
function PaperTape({ titles }: { titles: Record<string, string> }) {
  const [books, setBooks] = useState<Deployment[] | null>(null);
  const [many, setMany] = useState(25);
  useEffect(() => {
    let live = true;
    api
      .deployments()
      .then((r) => live && setBooks(r.deployments.filter((d) => d.status === 'active')))
      .catch(() => live && setBooks([]));
    return () => {
      live = false;
    };
  }, []);
  const name = (id: string) => plainTitle(books?.find((d) => d.strategy_id === id)?.title ?? titles[id] ?? id);
  const fills = (books ?? [])
    .flatMap((d) => (d.state?.fills ?? []).map((f) => ({ ...f, book: d.strategy_id })))
    .sort((a, b) => (a.day < b.day ? 1 : a.day > b.day ? -1 : 0));
  const last = fills.filter((f) => f.day === fills[0]?.day);
  const bought = last.filter((f) => f.side === 'buy');
  useSay(
    'live',
    books === null
      ? null
      : {
          line: last.length
            ? `On ${last[0].day} the paper books bought ${bought.length} and sold ${last.length - bought.length} times, across ${new Set(last.map((f) => f.book)).size} books. No real order has been sent.`
            : 'No paper book has traded yet. A book trades at the first close after it starts.',
          notes: last.length
            ? [
                { label: 'Bought', value: rupees(sum(bought.map((f) => f.quantity * f.price))) },
                { label: 'Sold', value: rupees(sum(last.filter((f) => f.side !== 'buy').map((f) => f.quantity * f.price))) },
                { label: 'Orders so far', value: fills.length.toLocaleString('en-IN') },
              ]
            : [],
          facts: fills.slice(0, 30).map((f) => `${f.day} ${f.side} ${f.quantity} ${f.symbol} at ${f.price.toFixed(2)} (${name(f.book)})`).join('\n'),
        }
  );
  return (
    <div className="tpanel desk">
      <h3>
        What the paper books traded <span className="tfine">newest first</span>
      </h3>
      {books === null ? (
        <div className="tempty">Reading the books…</div>
      ) : fills.length === 0 ? (
        <div className="tempty">No paper book has traded yet.</div>
      ) : (
        <>
          <table className="ttable">
            <thead>
              <tr>
                <th>Day</th>
                <th>Order</th>
                <th className="r">Shares</th>
                <th className="r">Price</th>
                <th>Book</th>
              </tr>
            </thead>
            <tbody>
              {fills.slice(0, many).map((f, i) => (
                <tr key={`${f.book}-${f.day}-${f.symbol}-${i}`}>
                  <td className="tfine">{f.day}</td>
                  <td>
                    <span className={f.side === 'buy' ? 'pos' : 'neg'}>{f.side === 'buy' ? 'Bought' : 'Sold'}</span>{' '}
                    <a className="tsym" href={`/terminal/company/${encodeURIComponent(f.symbol)}`}>
                      {f.symbol}
                    </a>
                  </td>
                  <td className="r">{f.quantity.toLocaleString('en-IN')}</td>
                  <td className="r">{f.price.toFixed(2)}</td>
                  <td className="tfine" title={name(f.book)}>{name(f.book).slice(0, 60)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {fills.length > many && (
            <button className="tbtn sm st-more" type="button" onClick={() => setMany(many + 50)}>
              Show more ({(fills.length - many).toLocaleString('en-IN')} left)
            </button>
          )}
        </>
      )}
    </div>
  );
}

export function DeskTab({ titles = {} }: { titles?: Record<string, string> }) {
  const [tickets, setTickets] = useState<DeskTicket[] | null>(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState('');
  const read = useCallback(() => {
    agentsApi
      .tickets()
      .then((r) => {
        // Live books only (operator, 2026-11-16): a paper ticket's decision is a
        // record only, so paper books are not shown here.
        setTickets(r.tickets.filter((t) => t.mode !== 'paper'));
        setError(r.ok ? '' : r.error ?? '');
      })
      .catch((e: unknown) => setError(String(e)));
  }, []);
  useEffect(() => {
    read();
  }, [read]);
  return (
    <>
    <PaperTape titles={titles} />
    {(error || (tickets?.length ?? 0) > 0) && (
    <div className="tpanel desk">
      <h3>
        Live books: next rebalance{' '}
        <span className="tfine">a live book sends nothing until its ticket is approved</span>
      </h3>
      {error && <div className="tnote bad">{error}</div>}
      {tickets && tickets.length > 0 && (
        <table className="ttable desk-table">
          <thead>
            <tr>
              <th>Book</th>
              <th className="r">Equity</th>
              <th>Orders</th>
              <th className="r">Est. cost</th>
              <th>Rebalance</th>
              <th className="r">Status</th>
            </tr>
          </thead>
          <tbody>
            {tickets.map((t) => (
              <TicketRow
                key={t.id}
                ticket={t}
                title={titles[t.strategy] ?? t.strategy}
                open={open === t.id}
                onToggle={() => setOpen(open === t.id ? '' : t.id)}
                onDone={read}
              />
            ))}
          </tbody>
        </table>
      )}
    </div>
    )}
    </>
  );
}
