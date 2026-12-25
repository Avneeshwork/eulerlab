'use client';

/** Structures that are open, those that are done, and the operator's limits. */

import { Fragment, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { when } from '@/components/terminal/ClosedTrades';
import { LimitsForm } from '@/components/terminal/LimitsForm';
import { WHOSE } from '@/components/terminal/MoneyBar';
import { PriceCell } from '@/components/terminal/PriceCell';
import { TwoPress } from '@/components/terminal/ui';
import { rupeeMove, rupees } from '@/lib/paperMath';
import { partsOf, type BookMoney, type HeldLeg, type HeldStructure, type StructureBook } from '@/lib/structures';
import type { Act } from './useBook';

const LIMITS = [
  ['loss', 'Loss in one day (₹)', 'After charges, counting what is open. Nothing new opens until tomorrow. What is open stays open, and closing always works'],
  ['risk', 'Most one structure can lose (₹)', 'At expiry. A structure that can lose without a limit is then refused'],
  ['count', 'New structures in one day', 'Closing is not counted'],
] as const;
const STATES = { opening: 'Opening', part: 'Only some legs', closing: 'Closing', open: '', closed: '' };
const way = (value: number) => (value > 0 ? 'up' : value < 0 ? 'down' : undefined);
const price = (value: number | null) => (value === null ? '—' : value.toFixed(2));
const strikes = (one: HeldStructure) =>
  one.legs.map(({ key, side, lots }) => {
    const { strike, right } = partsOf(key);
    return `${side > 0 ? '+' : '−'}${lots} ${strike} ${right}`;
  }).join('  ');
const day = (date: string) => new Date(`${date}T00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
const days = (one: HeldStructure) => [...new Set(one.legs.map(({ key }) => partsOf(key).expiry))].sort().map(day).join(' and ');

/** Real money asks twice before it closes; paper does not. */
function Close({ money, word, onSure }: { money: BookMoney; word: string; onSure: () => void }) {
  return money === 'real' ? (
    <TwoPress className="so-close" sure="Press again to close" onSure={onSure}>{word}</TwoPress>
  ) : (
    <button type="button" className="so-close" onClick={onSure}>{word}</button>
  );
}

function Settle({ one, act }: { one: HeldStructure; act: Act }) {
  const [level, setLevel] = useState('');
  return (
    <form
      className="tstrip-settle"
      onSubmit={(event) => {
        event.preventDefault();
        if (Number(level) > 0) void act('settle', { id: one.id, level: Number(level) });
      }}
    >
      <input className="tframe" inputMode="decimal" aria-label="Settlement level" placeholder={`${one.underlying} at`} title={`Where ${one.underlying} was settled that day`} value={level} onChange={(event) => setLevel(event.target.value)} />
      <button type="submit">Settle</button>
    </form>
  );
}

function Legs({ one, money, act }: { one: HeldStructure; money: BookMoney; act: Act }) {
  const made = (leg: HeldLeg) => {
    const now = leg.held ? leg.mark : leg.exit;
    return leg.entry === null || now === null ? null : leg.side * leg.filled * (now - leg.entry);
  };
  return (
    <table className="so-parts">
      <thead><tr><th>Leg</th><th>Filled</th><th>In at</th><th>Now</th><th>Out at</th><th title="Before charges">Profit</th><th /></tr></thead>
      <tbody>
        {one.legs.map((leg) => {
          const { strike, right, expiry } = partsOf(leg.key);
          const profit = made(leg);
          return (
            <tr key={leg.key}>
              <td><b data-side={leg.side > 0 ? 'buy' : 'sell'} className="so-word">{leg.side > 0 ? 'Bought' : 'Sold'}</b> {strike.toLocaleString('en-IN')} {right === 'CE' ? 'call' : 'put'}, {day(expiry)}</td>
              <td>{leg.filled / leg.lot} of {leg.lots} {leg.lots === 1 ? 'lot' : 'lots'}</td>
              <td>{price(leg.entry)}</td>
              <td>{price(leg.mark)}</td>
              <td>{price(leg.exit)}</td>
              <td data-way={profit === null ? undefined : way(profit)}>{profit === null ? '—' : rupeeMove(profit)}</td>
              <td>
                {leg.held !== 0 && !leg.expired && (one.state === 'open' || one.state === 'part') && one.legs.length > 1 && (
                  <Close money={money} word="Close this leg" onSure={() => void act('close', { id: one.id, leg: leg.key })} />
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Open({ one, money, act }: { one: HeldStructure; money: BookMoney; act: Act }) {
  const [more, setMore] = useState(false);
  const exits = (part: object) => act('exits', { id: one.id, stop: one.stop, target: one.target, before_expiry: one.before_expiry, ...part });
  const resting = one.state === 'open' || one.state === 'part';
  const expired = one.legs.some((leg) => leg.expired);
  const gone = money === 'real' && resting && one.legs.some((leg) => leg.held) && one.legs.every((leg) => !leg.held || !leg.at_dhan);
  const guard = (role: 'stop' | 'target') =>
    expired ? null : (
      <PriceCell label={role === 'stop' ? 'Stop' : 'Target'} value={one[role]} tick={1} note={one[role] === null ? undefined : role === 'stop' ? 'lost' : 'made'} onSave={(value) => exits({ [role]: value })} onRemove={() => exits({ [role]: null })} />
    );
  return (
    <Fragment>
      <tr>
        <td>
          <button type="button" className="tstrip-name so-more" aria-expanded={more} onClick={() => setMore(!more)}>
            {more ? <ChevronDown size={13} /> : <ChevronRight size={13} />}{one.underlying} {one.name}
          </button>
          <small>{days(one)}  {strikes(one)}</small>
        </td>
        <td data-way={way(one.made)}><b>{rupeeMove(one.made)}</b></td>
        <td>{one.most === null ? (one.legs.some((leg) => leg.held) ? 'No limit' : '—') : rupees(one.most)}</td>
        <td>{one.least === null ? (one.legs.some((leg) => leg.held) ? 'NO LIMIT' : '—') : rupees(Math.max(0, -one.least))}</td>
        <td>{one.breakevens.map((at) => at.toLocaleString('en-IN', { maximumFractionDigits: 0 })).join(', ') || '—'}</td>
        <td>{guard('stop')}</td>
        <td>{guard('target')}</td>
        <td><label className="so-tick" title="Close it at 3:15 PM on expiry day"><input type="checkbox" checked={one.before_expiry} disabled={expired} onChange={(event) => void exits({ before_expiry: event.target.checked })} /> 3:15 PM</label></td>
        <td className="so-does">
          {one.state !== 'open' && <span className="so-state">{one.unsure ? 'Asking Dhan about an order' : STATES[one.state]}</span>}
          {one.state === 'part' && !expired && !gone && <button type="button" onClick={() => void act('finish', { id: one.id })} title="Send the legs that did not fill again, at today's prices">Finish</button>}
          {expired ? <Settle one={one} act={act} /> : gone ? (
            <button type="button" title="Dhan holds none of it: it was closed outside EulerLab" onClick={() => void act('forget', { id: one.id })}>Take off the list</button>
          ) : (one.state !== 'closing' && <Close money={money} word="Close" onSure={() => void act('close', { id: one.id })} />)}
        </td>
      </tr>
      {one.why && one.state !== 'open' && <tr className="so-why"><td colSpan={9}>{one.why}</td></tr>}
      {more && <tr className="so-why"><td colSpan={9}><Legs one={one} money={money} act={act} /></td></tr>}
    </Fragment>
  );
}

function Closed({ one, money, act }: { one: HeldStructure; money: BookMoney; act: Act }) {
  const [more, setMore] = useState(false);
  return (
    <Fragment>
      <tr>
        <td>
          <button type="button" className="tstrip-name so-more" aria-expanded={more} onClick={() => setMore(!more)}>
            {more ? <ChevronDown size={13} /> : <ChevronRight size={13} />}{one.underlying} {one.name}
          </button>
          <small>{days(one)}  {strikes(one)}</small>
        </td>
        <td>{when(one.at)}</td>
        <td>{one.closed && when(one.closed)}</td>
        <td data-way={one.never ? undefined : way(one.made)}>{one.never ? 'Not opened' : <b>{rupeeMove(one.made)}</b>}</td>
        <td>{one.never ? '' : rupees(one.costs)}</td>
        <td className="so-reason">{one.why}</td>
      </tr>
      {more && <tr className="so-why"><td colSpan={6}><Legs one={one} money={money} act={act} /></td></tr>}
    </Fragment>
  );
}

export function Held({ book, problem, money, act }: { book: StructureBook | null; problem: string; money: BookMoney; act: Act }) {
  const [tab, setTab] = useState<'open' | 'closed' | 'limits'>('open');
  const limits = book?.limits;
  return (
    <section className="tstrip so-held" data-money={money} aria-label={`${WHOSE[money]} structures`}>
      <div className="tstrip-head">
        <span className="tpaper" data-money={money}>{WHOSE[money]}</span>
        {problem && <span className="tfine">{problem}</span>}
        {book && limits && (
          <>
            <span>Today <b className="tstrip-today" data-way={way(book.today)}>{rupeeMove(book.today)}</b></span>
            <button type="button" className="tstrip-limit" data-none={limits.loss === null || undefined} title="Set or change your limits" onClick={() => setTab('limits')}>
              {limits.loss === null ? 'No loss limit set' : book.stopped ? `Loss limit of ${rupees(limits.loss)} reached: nothing new opens today` : `Stops opening at −${rupees(limits.loss)}`}
            </button>
          </>
        )}
        <div className="mkttoggle">
          {([['open', `Open ${book?.open.length || ''}`], ['closed', 'Closed'], ['limits', 'Limits']] as const).map(([value, label]) => (
            <button key={value} type="button" className={tab === value ? 'on' : ''} onClick={() => setTab(value)}>{label}</button>
          ))}
        </div>
        {(book?.open.length ?? 0) > 0 && (
          <TwoPress className="tframe" title="Close every structure in this book now" sure="Press again to close all" onSure={() => void act('close-all')}>Close everything</TwoPress>
        )}
      </div>
      {book && tab === 'open' && (
        book.open.length ? (
          <div className="so-scroll">
            <table>
              <thead><tr><th>Structure</th><th title="After charges so far, at the middle of bid and offer">Profit</th><th title="At expiry, after charges so far">Can make</th><th title="At expiry, after charges so far">Can lose</th><th>Break-even</th><th title="Closes the whole structure once it has lost this much. Works only while the workbench runs">Stop ₹</th><th title="Closes the whole structure once it has made this much. Works only while the workbench runs">Target ₹</th><th>Expiry day</th><th /></tr></thead>
              <tbody>{book.open.map((one) => <Open key={one.id} one={one} money={money} act={act} />)}</tbody>
            </table>
          </div>
        ) : <p className="so-none">Nothing is open. Build a structure beside the chain.</p>
      )}
      {book && tab === 'closed' && (
        book.closed.length ? (
          <div className="so-scroll">
            <table>
              <thead><tr><th>Structure</th><th>Opened</th><th>Closed</th><th title="After every charge">Profit</th><th>Charges</th><th>Why</th></tr></thead>
              <tbody>{book.closed.map((one) => <Closed key={one.id} one={one} money={money} act={act} />)}</tbody>
            </table>
          </div>
        ) : <p className="so-none">Nothing is closed yet.</p>
      )}
      {limits && tab === 'limits' && <LimitsForm key={JSON.stringify(limits)} rows={LIMITS} limits={limits} counts={['count']} onSave={(next) => act('limits', next)} />}
    </section>
  );
}
