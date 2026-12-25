'use client';

/** Whose money the Trade page uses: paper, Delta's demo account, or a real account at
 *  Delta (ADR-265) or an Indian broker (ADR-281).
 *  Real money is red from edge to edge, off until its words are typed, and every
 *  order that opens something is read back before it goes. */

import { useEffect, useRef, useState } from 'react';
import { fmt } from '@/lib/chartBars';
import { act, answer, pickMoney, type Money, type Review } from '@/lib/paper';
import { digitsOf, rupees, sizeOf } from '@/lib/paperMath';
import { symbolName } from '@/lib/symbols';
import { WHOSE, choicesFor, isReal, isShares, toneOf, whoOf } from '@/lib/whose';
import { usePaper } from '@/lib/usePaper';

const PHRASE = 'REAL MONEY';
const broker = (name: string) => `Your ${name} account, with real money. Opening this only reads it; no order can open until you switch it on`;
const ABOUT: Record<Money, string> = {
  paper: 'Pretend money, filled here at live prices',
  demo: "Pretend money at Delta's own demo exchange, which has its own prices",
  real: broker('Delta Exchange'),
  dhan: broker('Dhan'),
  zerodha: broker('Zerodha'),
  angel: broker('Angel One'),
};

export function PickMoney({ symbol }: { symbol: string | null }) {
  const money = usePaper((s) => s.money);
  return (
    <div className="mkttoggle tmoney" role="group" aria-label="Whose money">
      {choicesFor(symbol, money).map((value) => (
        <button key={value} type="button" data-money={toneOf(value)} className={money === value ? 'on' : ''} aria-pressed={money === value} title={ABOUT[value]} onClick={() => pickMoney(value)}>
          {WHOSE[value]}
        </button>
      ))}
    </div>
  );
}

function SwitchOn({ money }: { money: Money }) {
  const [typed, setTyped] = useState('');
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void act('on', { phrase: typed.trim() }).then((done) => done && setTyped(''));
      }}
    >
      <label>
        Type {PHRASE} to switch it on until midnight{money === 'real' && '. This also sets your Delta account to isolated margin'}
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
    <div className="tmoneybar" data-money={toneOf(money)} data-on={account?.on || undefined} role="status">
      <b>{isReal(money) ? 'REAL MONEY' : 'Demo account'}</b>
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
          <span>Orders go to your {whoOf(money)} account. Switches itself off at midnight</span>
          <button type="button" onClick={() => void act('off', {})}>Switch off</button>
        </>
      ) : missing.length ? (
        <span>Switched off. Still needed: {missing.join(', ')}</span>
      ) : (
        <>
          <span>Switched off: your {whoOf(money)} account is only read. You can still close and cancel</span>
          <SwitchOn key={money} money={money} />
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
  const shares = isShares(money);
  const who = whoOf(money);
  const price = (value: number) => fmt(value, digitsOf(tick));
  const word = asked.side === 'buy' ? 'Buy' : 'Sell';
  const rows: [string, string][] = [
    ['Order', asked.kind === 'now' ? `At the market, no worse than ${price(asked.price)}` : `${asked.kind === 'stop' ? 'Stop' : 'Limit'} at ${price(asked.price)}`],
    ['Worth', rupees(review.value)],
    ...(shares
      ? ([['Kept', asked.product === 'intraday' ? 'For today only' : 'As delivery shares'], [`${who} sets aside`, rupees(review.margin)]] as [string, string][])
      : ([['Leverage', `${asked.leverage}x`], ['Margin set aside', rupees(review.margin)]] as [string, string][])),
    ['Stop', asked.stop === null ? 'None' : price(asked.stop)],
    ['Target', asked.target === null ? 'None' : price(asked.target)],
    ...(shares ? [] : ([['Liquidation', review.liquidation === null ? 'Joins your position: see its line after' : `About ${price(review.liquidation)}`]] as [string, string][])),
    ['Charges, in and out', rupees(review.both ?? 2 * review.fee)],
    [asked.stop === null ? 'Most you can lose' : 'Loss if the stop is hit', review.worst === null ? 'No limit: the price can rise without end' : `About ${rupees(review.worst)}`],
  ];
  const guards = asked.stop !== null || asked.target !== null;
  const small = shares
    ? [
        asked.stop !== null && `The stop goes to ${who} once this fills. In a fast market it can fill at a worse price.`,
        asked.target !== null && 'The target works only while the workbench runs.',
        guards && 'Both end when the market closes.',
        asked.product === 'intraday' && `${who} closes this itself from about 3:15 pm, and may charge for it.`,
      ].filter(Boolean).join(' ')
    : asked.stop === null ? 'Funding can add to this.' : 'In a fast market the stop can fill at a worse price. Funding can add to this.';
  return (
    <dialog
      ref={node}
      className="tconfirm"
      data-money={toneOf(money)}
      aria-label="Check the order"
      onCancel={(event) => {
        event.preventDefault();
        answer(false);
      }}
    >
      <header>{isReal(money) ? `REAL MONEY at ${who}` : 'Demo account'}</header>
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
      {small && <p>{small}</p>}
      <footer>
        <button type="button" autoFocus onClick={() => answer(false)}>Go back</button>
        <button type="button" className="tconfirm-go" data-side={asked.side} onClick={() => answer(true)}>
          {isReal(money) ? `${word} with real money` : `${word} on the demo account`}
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
