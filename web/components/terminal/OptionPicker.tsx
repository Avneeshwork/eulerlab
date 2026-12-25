'use client';

/** Pick one option contract to chart: underlying, expiry, strike, call or put.
 *  The list is Dhan's own (ADR-241). `onPick` gets the live feed's name for it,
 *  `OPT:NIFTY:2026-12-29:26000:CE`. */

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

export const COMMON = ['NIFTY', 'BANKNIFTY', 'FINNIFTY', 'MIDCPNIFTY', 'SENSEX'];

export function OptionPicker({ onPick }: { onPick: (key: string) => void }) {
  const [underlying, setUnderlying] = useState('NIFTY');
  const [typed, setTyped] = useState('');
  const [chain, setChain] = useState<Record<string, number[]>>({});
  const [note, setNote] = useState('');
  const [expiry, setExpiry] = useState('');
  const [strike, setStrike] = useState('');
  const [right, setRight] = useState<'CE' | 'PE'>('CE');

  useEffect(() => {
    let current = true;
    setChain({});
    setExpiry('');
    setStrike('');
    setNote('loading contracts…');
    api
      .liveOptions(underlying)
      .then((result) => {
        if (!current) return;
        const dates = Object.keys(result.expiries);
        setNote(result.ok ? (dates.length ? '' : `Dhan lists no options on ${underlying}`) : (result.error ?? ''));
        setChain(result.expiries);
        setExpiry(dates[0] ?? '');
      })
      .catch((problem) => current && setNote(String(problem)));
    return () => {
      current = false;
    };
  }, [underlying]);

  useEffect(() => {
    if (expiry && strike) onPick(`OPT:${underlying}:${expiry}:${strike}:${right}`);
  }, [underlying, expiry, strike, right, onPick]);

  const strikes = chain[expiry] ?? [];
  return (
    <div className="ttools optpick">
      <div className="mkttoggle" role="group" aria-label="Underlying">
        {COMMON.map((name) => (
          <button key={name} type="button" className={underlying === name ? 'on' : ''} onClick={() => setUnderlying(name)}>
            {name}
          </button>
        ))}
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (typed.trim()) setUnderlying(typed.trim().toUpperCase());
        }}
      >
        <input
          className="tsearch"
          placeholder="Or a stock"
          aria-label="Stock underlying"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </form>
      <select
        className="tsearch"
        aria-label="Expiry"
        value={expiry}
        onChange={(event) => {
          setExpiry(event.target.value);
          setStrike(''); // the next expiry may not list this strike
        }}
      >
        {Object.keys(chain).map((date) => (
          <option key={date}>{date}</option>
        ))}
      </select>
      <select className="tsearch" aria-label="Strike" value={strike} onChange={(event) => setStrike(event.target.value)}>
        <option value="">Strike</option>
        {strikes.map((value) => (
          <option key={value} value={String(value)}>
            {value}
          </option>
        ))}
      </select>
      <div className="mkttoggle" role="group" aria-label="Call or put">
        {(['CE', 'PE'] as const).map((side) => (
          <button key={side} type="button" className={right === side ? 'on' : ''} onClick={() => setRight(side)}>
            {side === 'CE' ? 'Call' : 'Put'}
          </button>
        ))}
      </div>
      <span className="tfine">{note || (strike ? '' : 'Pick a strike to open its chart')}</span>
    </div>
  );
}
