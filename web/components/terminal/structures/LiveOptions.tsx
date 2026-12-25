'use client';

/** The live option chain, and structures built and traded from it (ADR-282). */

import '../trade.css';
import './structures.css';

import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { PaperNews } from '@/components/terminal/PaperStrip';
import { api } from '@/lib/api';
import { say } from '@/lib/paper';
import { nameOf, press, type AskedLeg, type Board, type BookMoney, type Shape } from '@/lib/structures';
import { usePoll } from '@/lib/usePoll';
import { COMMON } from '../OptionPicker';
import { Builder } from './Builder';
import { Chain } from './Chain';
import { Held } from './Held';
import { PickBook, RealBar } from './Money';
import { useBook, wordsOf } from './useBook';

/** Dhan answers for one chain every three seconds; the stream moves prices in between. */
const RATES = { busyMs: 2_500, idleMs: 20_000 };
const WIDTHS = [10, 20, 30] as const;
const LATE_S = 15;
const whole = (value: number) => value.toLocaleString('en-IN', { maximumFractionDigits: 0 });

function useBoard(name: string, expiry: string, around: number) {
  const [board, setBoard] = useState<Board | null>(null);
  const [problem, setProblem] = useState('');
  const wanted = `${name} ${expiry} ${around}`;
  const newest = useRef(wanted);
  newest.current = wanted;
  const read = useCallback(() => {
    if (!expiry) return;
    api.optionBoard(name, expiry, around).then(
      (found) => {
        if (newest.current !== wanted) return;
        if (found.ok) setBoard(found);
        setProblem(found.ok ? found.problem : found.error);
      },
      (failed) => newest.current === wanted && setProblem(wordsOf(failed)),
    );
  }, [name, expiry, around, wanted]);
  const held = board?.name === name && board.expiry === expiry ? board : null;
  usePoll(read, RATES, held?.open ?? true, Boolean(expiry));
  return { board: held, problem };
}

function Facts({ board, problem }: { board: Board; problem: string }) {
  const [tone, text] = !board.open ? ['closed', 'Market closed'] : problem ? ['down', problem] : board.age > LATE_S ? ['late', `Last price ${Math.round(board.age)}s ago`] : ['live', 'Live'];
  const facts: [string, string, string][] = [
    [board.name, board.level.toLocaleString('en-IN', { maximumFractionDigits: 2 }), 'The index or share now'],
    ['Expected move', board.straddle === null ? '—' : `±${whole(board.straddle)}`, 'What the nearest call and put cost together: about how far the market expects it to move by expiry'],
    ['IV', board.vol === null ? '—' : `${(board.vol * 100).toFixed(1)}%`, 'Implied volatility at the money, a year'],
    ['Put/call', board.put_call === null ? '—' : board.put_call.toFixed(2), 'Puts held open for each call'],
    ['Max pain', board.pain === null ? '—' : whole(board.pain), 'Where options held open would pay out least'],
    ['Days left', board.days.toFixed(board.days < 10 ? 1 : 0), 'Until the option expires'],
    ['Lot', String(board.lot), 'Units in one lot'],
  ];
  return (
    <dl className="so-facts">
      {facts.map(([word, value, title]) => <div key={word} title={title}><dt>{word}</dt><dd>{value}</dd></div>)}
      <span className="tlive" data-tone={tone}>{text}</span>
    </dl>
  );
}

/** `lead` goes first in the bar: the switch to the end-of-day page. */
export function LiveOptions({ lead }: { lead: ReactNode }) {
  const [name, setName] = useState('NIFTY');
  const [typed, setTyped] = useState('');
  const [expiries, setExpiries] = useState<string[]>([]);
  const [expiry, setExpiry] = useState('');
  const [trouble, setTrouble] = useState('');
  const [around, setAround] = useState<number>(WIDTHS[0]);
  const [shapes, setShapes] = useState<Shape[]>([]);
  const [legs, setLegs] = useState<AskedLeg[]>([]);
  const [lots, setLots] = useState(1);
  const [called, setCalled] = useState('');
  const [money, setMoney] = useState<BookMoney>('paper');
  const { board, problem } = useBoard(name, expiry, around);
  const { book, problem: unread, act } = useBook(money);

  useEffect(() => {
    api.structureShapes().then(({ shapes: found }) => setShapes(found)).catch((failed) => setTrouble(wordsOf(failed)));
  }, []);
  useEffect(() => {
    let current = true;
    setExpiries([]);
    setExpiry('');
    setTrouble('');
    api.optionExpiries(name).then(
      (found) => {
        if (!current) return;
        setExpiries(found.expiries);
        setExpiry(found.expiries[0] ?? '');
        setTrouble(found.ok ? (found.expiries.length ? '' : `Dhan lists no options on ${name}`) : (found.error ?? ''));
      },
      (failed) => current && setTrouble(wordsOf(failed)),
    );
    return () => {
      current = false;
    };
  }, [name]);

  const change = (next: AskedLeg[]) => {
    setLegs(next);
    if (next.length !== legs.length) setCalled('');
    if (!next.length) setLots(1);
  };
  const pick = (next: string) => {
    if (!next || next === name) return;
    setName(next);
    change([]);
  };
  const ready = (shape: string) =>
    api.readyStructure(shape, name, expiry).then(
      (found) => {
        setLegs(found.legs);
        setCalled(found.name);
      },
      (failed) => say(wordsOf(failed), 'bad'),
    );

  return (
    <div className="so-page">
      <div className="so-bar">
        {lead}
        <div className="mkttoggle" role="group" aria-label="Index">
          {COMMON.map((one) => <button key={one} type="button" className={name === one ? 'on' : ''} aria-pressed={name === one} onClick={() => pick(one)}>{one}</button>)}
        </div>
        <form onSubmit={(event) => { event.preventDefault(); pick(typed.trim().toUpperCase()); }}>
          <input className="tframe" placeholder={COMMON.includes(name) ? 'Or a stock' : name} aria-label="Stock" value={typed} onChange={(event) => setTyped(event.target.value)} />
        </form>
        {expiries.length > 0 && (
          <label>Expiry
            <select className="tframe" value={expiry} onChange={(event) => setExpiry(event.target.value)}>
              {expiries.map((one) => <option key={one} value={one}>{new Date(`${one}T00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}</option>)}
            </select>
          </label>
        )}
        <label>Strikes
          <select className="tframe" value={around} onChange={(event) => setAround(Number(event.target.value))}>
            {WIDTHS.map((one) => <option key={one} value={one}>{one} each side</option>)}
          </select>
        </label>
        <PickBook money={money} onPick={setMoney} />
      </div>
      {money === 'real' && <RealBar book={book} act={act} />}
      {board && <Facts board={board} problem={problem} />}
      <div className="so-main">
        <div className="so-left">
          {board ? <Chain board={board} legs={legs} onPress={(key, side) => change(press(legs, key, side))} /> : <p className="tempty">{trouble || problem || 'Reading the chain from Dhan'}</p>}
          <Held book={book} problem={unread} money={money} act={act} />
        </div>
        {board && (
          <Builder board={board} shapes={shapes} legs={legs} lots={lots} name={called || nameOf(legs)} money={money} book={book} act={act} onLegs={change} onLots={setLots} onShape={(shape) => void ready(shape)} />
        )}
      </div>
      <PaperNews />
    </div>
  );
}
