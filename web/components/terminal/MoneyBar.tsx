'use client';

/** Whose money the Trade page uses: paper, Delta's demo account, or real (ADR-265).
 *  Real money is red from edge to edge, off until its words are typed, and every
 *  order that opens something is read back before it goes. */

import { useEffect, useRef, useState } from 'react';
import { fmt } from '@/lib/chartBars';
import { act, answer, pickMoney, type Money, type Review } from '@/lib/paper';
import { digitsOf, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { usePaper } from '@/lib/usePaper';

export const WHOSE: Record<Money, string> = { paper: 'Paper', demo: 'Demo', real: 'Real money' };
const PHRASE = 'REAL MONEY';
const CHOICES: [Money, string][] = [
  ['paper', 'Pretend money, filled here at live prices'],
  ['demo', "Pretend money at Delta's own demo exchange, which has its own prices"],
  ['real', 'Your Delta Exchange account. Opening this reads it with your key; no order can open until you switch it on'],
];

export function PickMoney() {
  const money = usePaper((s) => s.money);
  return (
    <div className="mkttoggle tmoney" role="group" aria-label="Whose money">
      {CHOICES.map(([value, title]) => (
        <button key={value} type="button" data-money={value} className={money === value ? 'on' : ''} aria-pressed={money === value} title={title} onClick={() => pickMoney(value)}>
          {WHOSE[value]}
        </button>
      ))}
    </div>
  );
}

function SwitchOn() {
  const [typed, setTyped] = useState('');
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void act('on', { phrase: typed.trim() }).then((done) => done && setTyped(''));
      }}
    >
      <label>
        Type {PHRASE} to switch it on until midnight. This also sets your Delta account to isolated margin
        <input className="tframe" autoComplete="off" spellCheck={false} value={typed} onChange={(event) => setTyped(event.target.value)} />
      </label>
      <button type="submit" disabled={typed.trim() !== PHRASE}>Switch on</button>
    </form>
  );
}

/** Across the top of the page while it is not on paper. */
export function MoneyBar() {
  const money = usePaper((s) => s.money);
  const account = usePaper((s) => s.book?.account);
  const killed = usePaper((s) => s.book?.killed);
  if (money === 'paper') return null;
  const missing = account?.missing ?? [];
  return (
    <div className="tmoneybar" data-money={money} data-on={account?.on || undefined} role="status">
      <b>{money === 'real' ? 'REAL MONEY' : 'Demo account'}</b>
      {!account ? (
        <span>Opening the account</span>
      ) : account.problem ? (
        <span>{account.problem}</span>
      ) : money === 'demo' ? (
        <span>{missing.length ? `Still needed: ${missing.join(', ')}` : "Pretend money at Delta's demo exchange. Its prices differ a little from the chart"}</span>
      ) : killed ? (
        <span>The kill switch is on: no new orders. You can still close and cancel</span>
      ) : account.on ? (
        <>
          <span>Orders go to your Delta account. Switches itself off at midnight</span>
          <button type="button" onClick={() => void act('off', {})}>Switch off</button>
        </>
      ) : missing.length ? (
        <span>Switched off. Still needed: {missing.join(', ')}</span>
      ) : (
        <>
          <span>Switched off: your account is only read, with your key. You can still close and cancel</span>
          <SwitchOn />
        </>
      )}
    </div>
  );
}

function Question({ review, money }: { review: Review; money: Money }) {
  const node = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const box = node.current;
    box?.showModal();
    return () => box?.close();
  }, []);
  const { asked, lot, tick } = review;
  const price = (value: number) => fmt(value, digitsOf(tick));
  const word = asked.side === 'buy' ? 'Buy' : 'Sell';
  const rows: [string, string][] = [
    ['Order', asked.kind === 'now' ? `At the market, no worse than ${price(asked.price)}` : `${asked.kind === 'stop' ? 'Stop' : 'Limit'} at ${price(asked.price)}`],
    ['Worth', rupees(review.value)],
    ['Leverage', `${asked.leverage}x`],
    ['Margin set aside', rupees(review.margin)],
    ['Stop', asked.stop === null ? 'None' : price(asked.stop)],
    ['Target', asked.target === null ? 'None' : price(asked.target)],
    ['Liquidation', review.liquidation === null ? 'Joins your position: see its line after' : `About ${price(review.liquidation)}`],
    ['Charges, in and out', rupees(2 * review.fee)],
    [asked.stop === null ? 'Most you can lose' : 'Loss if the stop is hit', `About ${rupees(review.worst)}`],
  ];
  return (
    <dialog
      ref={node}
      className="tconfirm"
      data-money={money}
      aria-label="Check the order"
      onCancel={(event) => {
        event.preventDefault();
        answer(false);
      }}
    >
      <header>{money === 'real' ? 'REAL MONEY' : 'Demo account'}</header>
      <h2 data-side={asked.side}>
        {word} {sizeOf(asked.key, asked.quantity, lot)} of {symbolName(asked.key)}
      </h2>
      <dl>
        {rows.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p>{asked.stop === null ? 'Funding can add to this.' : 'In a fast market the stop can fill at a worse price. Funding can add to this.'}</p>
      <footer>
        <button type="button" autoFocus onClick={() => answer(false)}>Go back</button>
        <button type="button" className="tconfirm-go" data-side={asked.side} onClick={() => answer(true)}>
          {money === 'real' ? `${word} with real money` : `${word} on the demo account`}
        </button>
      </footer>
    </dialog>
  );
}

/** The second press. */
export function Confirm() {
  const review = usePaper((s) => s.review);
  const money = usePaper((s) => s.money);
  return review && <Question key={review.pass} review={review} money={money} />;
}
