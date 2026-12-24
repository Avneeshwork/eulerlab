'use client';

/** Find something to chart: an index, a coin, any NSE stock we hold, or an
 *  option contract. `onPick` gets the live feed's name for it. */

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { COINS, INDICES, symbolName } from '@/lib/symbols';
import { OptionPicker } from './OptionPicker';

export function SymbolSearch({ onPick, onClose }: { onPick: (key: string) => void; onClose: () => void }) {
  const [typed, setTyped] = useState('');
  const [stocks, setStocks] = useState<string[]>([]);
  const [note, setNote] = useState('');
  const [options, setOptions] = useState(false);
  const query = typed.trim().toUpperCase();

  useEffect(() => {
    let current = true;
    const timer = window.setTimeout(() => {
      api
        .instruments(query, '', 'equity', 30)
        .then((r) => {
          if (!current) return;
          setStocks(r.ok ? r.instruments.map((i) => `NSE:${i.symbol}`) : []);
          setNote(r.ok ? '' : (r.error ?? 'the stock list could not be read'));
        })
        .catch((problem) => current && setNote(String(problem)));
    }, 120);
    return () => {
      current = false;
      window.clearTimeout(timer);
    };
  }, [query]);

  const matches = (key: string) => symbolName(key).includes(query);
  const known = [...INDICES.filter(matches), ...COINS.filter(matches)];
  // Delta lists hundreds of coins; these are only the common ones.
  const coin = /^[A-Z0-9]{2,15}$/.test(query) && !known.length ? `DELTA:${query.replace(/USDT?$/, '')}USD` : null;
  const found = [...known, ...stocks, ...(coin ? [coin] : [])];

  return (
    <div
      className="tchart-pop tsymbols"
      role="dialog"
      aria-label="Choose a symbol"
      tabIndex={-1}
      onKeyDown={(event) => event.key === 'Escape' && onClose()}
      onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && onClose()}
    >
      <div className="mkttoggle">
        <button type="button" className={options ? '' : 'on'} onClick={() => setOptions(false)}>
          Stocks, indices, crypto
        </button>
        <button type="button" className={options ? 'on' : ''} onClick={() => setOptions(true)}>
          Options
        </button>
      </div>
      {options ? (
        <OptionPicker onPick={onPick} />
      ) : (
        <>
          <input
            className="tsearch"
            autoFocus
            placeholder="RELIANCE, NIFTY 50, BTCUSD"
            aria-label="Symbol"
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            onKeyDown={(event) => event.key === 'Enter' && found[0] && onPick(found.find((key) => symbolName(key) === query) ?? found[0])}
          />
          <div className="tsymbol-list" role="listbox" aria-label="Symbols">
            {found.map((key) => (
              <button key={key} type="button" role="option" aria-selected={false} onClick={() => onPick(key)}>
                {symbolName(key)}
                <span>{INDICES.includes(key) ? 'Index' : key.startsWith('DELTA') ? 'Delta Exchange' : 'NSE'}</span>
              </button>
            ))}
            {(note || !found.length) && <p className="tfine">{note || 'Nothing by that name'}</p>}
          </div>
        </>
      )}
    </div>
  );
}
