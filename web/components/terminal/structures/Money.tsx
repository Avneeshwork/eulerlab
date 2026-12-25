'use client';

/** Paper or real money for option structures, and the switch that real money needs. */

import { useState } from 'react';
import { WHOSE } from '@/components/terminal/MoneyBar';
import { rupees } from '@/lib/paperMath';
import type { BookMoney, StructureBook } from '@/lib/structures';
import type { Act } from './useBook';

const PHRASE = 'REAL MONEY';

export function PickBook({ money, onPick }: { money: BookMoney; onPick: (money: BookMoney) => void }) {
  return (
    <div className="mkttoggle tmoney" role="group" aria-label="Whose money">
      {(['paper', 'real'] as const).map((one) => (
        <button key={one} type="button" data-money={one} className={money === one ? 'on' : ''} aria-pressed={money === one} title={one === 'paper' ? 'Pretend money, filled here at live bids and offers' : 'Your Dhan account. Nothing can open until you switch it on'} onClick={() => onPick(one)}>
          {WHOSE[one]}
        </button>
      ))}
    </div>
  );
}

export function RealBar({ book, act }: { book: StructureBook | null; act: Act }) {
  const [typed, setTyped] = useState('');
  return (
    <div className="tmoneybar" data-money="real" data-on={book?.on || undefined} role="status">
      <b>REAL MONEY</b>
      {!book ? (
        <span>Opening the book</span>
      ) : book.killed ? (
        <span>The kill switch is on: nothing new opens. You can still close</span>
      ) : book.on ? (
        <>
          <span>Structures go to your Dhan account{book.free !== null && `, which has ${rupees(book.free)} free`}. Switches itself off at midnight</span>
          <button type="button" onClick={() => void act('off')}>Switch off</button>
        </>
      ) : (
        <>
          <span>Switched off. {book.problem || (book.missing.length ? `Still needed: ${book.missing.join(', ')}` : 'You can still close what is open')}</span>
          {!book.problem && !book.missing.length && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void act('on', { phrase: typed.trim() }).then((done) => done && setTyped(''));
              }}
            >
              <label>
                Type {PHRASE} to switch it on until midnight
                <input className="tframe" autoComplete="off" spellCheck={false} value={typed} onChange={(event) => setTyped(event.target.value)} />
              </label>
              <button type="submit" disabled={typed.trim() !== PHRASE}>Switch on</button>
            </form>
          )}
        </>
      )}
    </div>
  );
}
