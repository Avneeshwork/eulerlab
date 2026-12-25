'use client';

/** The legs being put together: what they cost, what they can make and lose, and the
 *  button that sends them. Paper goes on one press. Real money is read back first. */

import { useEffect, useRef, useState } from 'react';
import { Minus, Plus, X } from 'lucide-react';
import { Info } from '@/components/terminal/ui';
import { api } from '@/lib/api';
import { say } from '@/lib/paper';
import { rupeeMove, rupees } from '@/lib/paperMath';
import { change, keyOf, partsOf, scaled, type AskedLeg, type Board, type BookMoney, type Look, type Shape, type StructureBook, type StructureReview } from '@/lib/structures';
import { usePoll } from '@/lib/usePoll';
import { Payoff } from './Payoff';
import { wordsOf, type Act } from './useBook';

const VIEWS: Record<string, string> = { up: 'It goes up', down: 'It goes down', 'big move': 'A big move', calm: 'It stays calm' };
const LOOK_EVERY = { busyMs: 3_000, idleMs: 30_000 };
const day = (expiry: string) => new Date(`${expiry}T00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
const whole = (value: number) => value.toLocaleString('en-IN', { maximumFractionDigits: 0 });

/** The payoff of the legs, asked again every few seconds as prices move. */
function useLook(legs: AskedLeg[], open: boolean) {
  const [held, setHeld] = useState<{ of: string; look: Look } | null>(null);
  const [problem, setProblem] = useState('');
  const of = JSON.stringify(legs);
  const newest = useRef(of);
  newest.current = of;
  const read = useRef(() => undefined as void);
  read.current = () => {
    if (!legs.length) return;
    api.structureLook(legs).then(
      (look) => newest.current === of && (setHeld({ of, look }), setProblem('')),
      (failed) => newest.current === of && setProblem(wordsOf(failed)),
    );
  };
  useEffect(() => read.current(), [of]);
  const [again] = useState(() => () => read.current());
  usePoll(again, LOOK_EVERY, open, legs.length > 0);
  return { look: held?.of === of ? held.look : null, problem };
}

function useMargin(legs: AskedLeg[]) {
  const [held, setHeld] = useState<{ of: string; margin: number | null; why: string } | null>(null);
  const of = JSON.stringify(legs);
  useEffect(() => {
    if (of === '[]') return undefined;
    let current = true;
    const timer = window.setTimeout(() => {
      api.structureMargin(JSON.parse(of) as AskedLeg[]).then(
        (found) => current && setHeld({ of, ...found }),
        (failed) => current && setHeld({ of, margin: null, why: wordsOf(failed) }),
      );
    }, 700);
    return () => {
      current = false;
      window.clearTimeout(timer);
    };
  }, [of]);
  return held?.of === of ? held : null;
}

function Stepper({ label, value, onChange }: { label: string; value: number; onChange: (next: number) => void }) {
  return (
    <span className="so-step">
      <button type="button" aria-label={`Fewer ${label}`} disabled={value <= 1} onClick={() => onChange(value - 1)}><Minus size={11} /></button>
      <input
        inputMode="numeric"
        aria-label={label}
        value={value}
        onChange={(event) => {
          const next = Number(event.target.value.replace(/\D/g, ''));
          if (next >= 1 && next <= 10_000) onChange(next);
        }}
      />
      <button type="button" aria-label={`More ${label}`} onClick={() => onChange(value + 1)}><Plus size={11} /></button>
    </span>
  );
}

function Question({ name, legs, look, review, onAnswer }: { name: string; legs: AskedLeg[]; look: Look | null; review: StructureReview; onAnswer: (yes: boolean) => void }) {
  const node = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const box = node.current;
    box?.showModal();
    return () => box?.close();
  }, []);
  const rows: [string, string][] = [
    [review.net >= 0 ? 'You receive about' : 'You pay about', `${rupees(Math.abs(review.net))}, ${review.worst_net >= 0 ? 'at least' : 'at most'} ${rupees(Math.abs(review.worst_net))}`],
    ['Margin set aside', review.margin === null ? 'Dhan did not say' : rupees(review.margin)],
    ['Most it can make', look ? (look.most === null ? 'No limit' : `About ${rupees(look.most)}`) : '—'],
    ['Charges, in and out', `About ${rupees(review.costs)}`],
    ['Most you can lose', review.least === null ? 'NO LIMIT' : `About ${rupees(Math.max(0, -review.least) + review.costs)}`],
  ];
  return (
    <dialog ref={node} className="tconfirm" data-money="real" aria-label="Check the structure" onCancel={(event) => { event.preventDefault(); onAnswer(false); }}>
      <header>REAL MONEY</header>
      <h2>{partsOf(legs[0].key).name} {name}</h2>
      <dl>
        {legs.map((leg) => {
          const { strike, right, expiry } = partsOf(leg.key);
          return (
            <div key={leg.key} data-side={leg.side > 0 ? 'buy' : 'sell'}>
              <dt className="so-word">{leg.side > 0 ? 'Buy' : 'Sell'} {leg.lots} {leg.lots === 1 ? 'lot' : 'lots'}</dt>
              <dd>{whole(strike)} {right === 'CE' ? 'call' : 'put'}, {day(expiry)}</dd>
            </div>
          );
        })}
        {rows.map(([word, value]) => <div key={word}><dt>{word}</dt><dd>{value}</dd></div>)}
      </dl>
      <p>The legs go one after another, what is bought first. No leg goes past the worst price above.</p>
      <footer>
        <button type="button" autoFocus onClick={() => onAnswer(false)}>Go back</button>
        <button type="button" className="tconfirm-go" data-side="buy" onClick={() => onAnswer(true)}>Open with real money</button>
      </footer>
    </dialog>
  );
}

export function Builder({ board, shapes, legs, lots, name, money, book, act, onLegs, onLots, onShape }: {
  board: Board;
  shapes: Shape[];
  /** One lot's worth of the structure: `lots` multiplies it. */
  legs: AskedLeg[];
  lots: number;
  name: string;
  money: BookMoney;
  book: StructureBook | null;
  act: Act;
  onLegs: (legs: AskedLeg[]) => void;
  onLots: (lots: number) => void;
  onShape: (shape: string) => void;
}) {
  const asked = scaled(legs, lots);
  const { look, problem } = useLook(asked, board.open);
  const margin = useMargin(asked);
  const index = ['NIFTY', 'BANKNIFTY', 'FINNIFTY', 'MIDCPNIFTY', 'SENSEX', 'NIFTYNXT50', 'BANKEX'].includes(board.name);
  const [keep, setKeep] = useState(false);
  const [out, setOut] = useState<boolean | null>(null);
  const before = out ?? !index; // a share option left to expire ends in delivery
  const [sending, setSending] = useState(false);
  const [review, setReview] = useState<StructureReview | null>(null);

  const open = async (pass: string) => {
    if (await act('open', { ticket: crypto.randomUUID(), token: pass })) onLegs([]);
  };
  const go = async () => {
    setSending(true);
    try {
      const found = await api.structureReview(money, { name, legs: asked, keep, before_expiry: before });
      if (money === 'real') setReview(found);
      else await open(found.pass);
    } catch (failed) {
      say(wordsOf(failed), 'bad');
    }
    setSending(false);
  };

  const off = money === 'real' && !book?.on;
  const why = !board.open ? 'The market is closed. Options trade from 9:15 AM on trading days' : off ? 'Real money is switched off. Switch it on in the bar above' : !book ? 'The book is not answering' : '';
  const views = [...new Set(shapes.map((shape) => shape.view))];

  return (
    <aside className="so-build" data-money={money} aria-label="Structure">
      <div className="so-ready">
        {views.map((view) => (
          <div key={view}>
            <span>{VIEWS[view] ?? view}</span>
            {shapes.filter((shape) => shape.view === view).map((shape) => (
              <button key={shape.id} type="button" aria-pressed={name === shape.name && legs.length > 0} onClick={() => onShape(shape.id)}>{shape.name}</button>
            ))}
          </div>
        ))}
      </div>

      {!legs.length ? (
        <p className="so-none">Pick a ready-made structure, or press prices in the chain: an offer to buy, a bid to sell.</p>
      ) : (
        <>
          <div className="so-legs">
            <header>
              <b>{name}</b>
              <label>Lots <Stepper label="lots" value={lots} onChange={onLots} /></label>
              <button type="button" className="so-x" aria-label="Clear every leg" title="Clear every leg" onClick={() => onLegs([])}><X size={14} /></button>
            </header>
            {legs.map((leg, i) => {
              const { name: on, expiry, strike, right } = partsOf(leg.key);
              const strikes = expiry === board.expiry ? board.strikes : [strike];
              const at = strikes.indexOf(strike);
              const set = (part: Partial<AskedLeg>) => {
                const next = change(legs, i, part);
                if (next) onLegs(next);
                else say('That option is already another leg', 'bad');
              };
              return (
                <div key={leg.key} className="so-leg" data-side={leg.side > 0 ? 'buy' : 'sell'}>
                  <button type="button" className="so-way" title="Turn it round" onClick={() => set({ side: leg.side > 0 ? -1 : 1 })}>{leg.side > 0 ? 'Buy' : 'Sell'}</button>
                  <span className="so-step">
                    <button type="button" aria-label="Lower strike" disabled={at <= 0} onClick={() => set({ key: keyOf(on, expiry, strikes[at - 1], right) })}><Minus size={11} /></button>
                    <select aria-label="Strike" value={strike} onChange={(event) => set({ key: keyOf(on, expiry, Number(event.target.value), right) })}>
                      {strikes.map((one) => <option key={one} value={one}>{whole(one)}</option>)}
                    </select>
                    <button type="button" aria-label="Higher strike" disabled={at < 0 || at >= strikes.length - 1} onClick={() => set({ key: keyOf(on, expiry, strikes[at + 1], right) })}><Plus size={11} /></button>
                  </span>
                  <button type="button" className="so-right" title="Call or put" onClick={() => set({ key: keyOf(on, expiry, strike, right === 'CE' ? 'PE' : 'CE') })}>{right === 'CE' ? 'Call' : 'Put'}</button>
                  <span className="so-day">{day(expiry)}</span>
                  <label title="How many of this leg for each lot of the structure">×<input inputMode="numeric" aria-label="Lots of this leg for each lot of the structure" value={leg.lots} onChange={(event) => { const next = Number(event.target.value.replace(/\D/g, '')); if (next >= 1 && next <= 100) set({ lots: next }); }} /></label>
                  <output>{look ? look.prices[i]?.toFixed(2) : '…'}</output>
                  <button type="button" className="so-x" aria-label="Take this leg out" onClick={() => onLegs(legs.filter((one) => one !== leg))}><X size={13} /></button>
                </div>
              );
            })}
          </div>

          {problem && !look && <p className="so-none">{problem}</p>}
          {look && (
            <>
              <dl className="so-sums">
                <div><dt>{look.net >= 0 ? 'You receive' : 'You pay'}</dt><dd>{rupees(Math.abs(look.net))}</dd></div>
                <div><dt>Margin <Info>What Dhan would set aside for all the legs together. {money === 'paper' && 'Paper shows it but does not stop you.'}</Info></dt><dd title={margin?.why}>{margin ? (margin.margin === null ? 'Not known' : rupees(margin.margin)) : '…'}</dd></div>
                <div><dt>Most it can make</dt><dd data-way="up">{look.most === null ? 'No limit' : `${look.exact ? '' : '≈ '}${rupees(look.most)}`}</dd></div>
                <div><dt>Most it can lose</dt><dd data-way="down">{look.least === null ? 'NO LIMIT' : `${look.exact ? '' : '≈ '}${rupees(Math.max(0, -look.least))}`}</dd></div>
                <div><dt>Break-even</dt><dd>{look.breakevens.length ? look.breakevens.map(whole).join(' and ') : 'None'}</dd></div>
                <div><dt>Chance of profit <Info>From the volatility the options are priced at now, before charges. The market&rsquo;s guess, not a forecast.</Info></dt><dd>{look.chance === null ? '—' : `${Math.round(look.chance * 100)}%`}</dd></div>
                <div><dt>Charges, in and out</dt><dd>{rupees(look.costs)}</dd></div>
              </dl>
              <Payoff look={look} today="Now" />
              <dl className="so-feel">
                <div title="Rupees made for each point it goes up"><dt>Per point up</dt><dd>{rupeeMove(look.greeks.delta)}</dd></div>
                <div title="Rupees made by one day passing with nothing else changing"><dt>Per day</dt><dd>{rupeeMove(look.greeks.theta)}</dd></div>
                <div title="Rupees made if volatility rises by one percentage point"><dt>Per +1% IV</dt><dd>{rupeeMove(look.greeks.vega)}</dd></div>
              </dl>
            </>
          )}

          <div className="so-rules">
            {legs.length > 1 && (
              <label>If only some fill
                <select value={keep ? 'keep' : 'close'} onChange={(event) => setKeep(event.target.value === 'keep')}>
                  <option value="close">close them again</option>
                  <option value="keep">keep them</option>
                </select>
              </label>
            )}
            <label className="so-tick">
              <input type="checkbox" checked={before} onChange={(event) => setOut(event.target.checked)} />
              Close it at 3:15 PM on expiry day
              <Info>{index ? 'Index options left to expire are settled in cash at the closing average.' : 'Share options left to expire end in delivery of the shares, which needs the full money.'} Works only while the workbench runs.</Info>
            </label>
          </div>
          <button type="button" className="so-go" data-money={money} disabled={Boolean(why) || sending || !look} onClick={() => void go()}>
            {sending ? 'Checking' : money === 'real' ? 'Check it, with real money' : 'Open on paper'}
          </button>
          {why && <p className="so-none">{why}</p>}
        </>
      )}
      {review && (
        <Question
          name={name}
          legs={asked}
          look={look}
          review={review}
          onAnswer={(yes) => {
            setReview(null);
            if (yes) void open(review.pass);
          }}
        />
      )}
    </aside>
  );
}
