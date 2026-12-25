'use client';

import { useState } from 'react';
import { digitsOf, onTick } from '@/lib/paperMath';
import { fmt } from '@/lib/chartBars';

/** A price in a table that a click turns into a box. Enter saves, Escape leaves it;
 *  an empty box removes it where that means something. */
export function PriceCell({ label, value, tick, note, onSave, onRemove }: {
  label: string;
  value: number | null;
  tick: number;
  note?: string;
  onSave: (price: number) => Promise<boolean>;
  onRemove?: () => Promise<boolean>;
}) {
  const [typed, setTyped] = useState<string | null>(null);
  const digits = Math.max(2, digitsOf(tick));
  if (typed === null)
    return (
      <button type="button" className="tcell" title={value === null ? `Set a ${label.toLowerCase()}` : `Change the ${label.toLowerCase()}`} onClick={() => setTyped(value === null ? '' : value.toFixed(digits))}>
        <u>{value === null ? 'Set' : fmt(value, digits)}</u>
        {note && <small>{note}</small>}
      </button>
    );
  const price = Number(typed);
  const save = async () => {
    const empty = !typed.trim();
    if (empty ? value !== null && !onRemove : !(price > 0)) return;
    const done = empty ? value === null || (await onRemove?.()) : onTick(price, tick) === value || (await onSave(onTick(price, tick)));
    if (done) setTyped(null);
  };
  return (
    <form
      className="tcell-edit"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <input
        className="tframe"
        autoFocus
        inputMode="decimal"
        aria-label={label}
        placeholder={onRemove ? 'none' : ''}
        value={typed}
        onChange={(event) => setTyped(event.target.value)}
        onKeyDown={(event) => event.key === 'Escape' && setTyped(null)}
      />
      <button type="submit">Save</button>
    </form>
  );
}
