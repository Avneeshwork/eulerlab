'use client';

import { useState } from 'react';

/** The operator's own limits. An empty box means no limit. */
export function LimitsForm<K extends string>({ rows, limits, counts, onSave }: {
  /** Name, label and explanation of each. */
  rows: readonly (readonly [K, string, string])[];
  limits: Record<K, number | null>;
  /** Those that count things, so take whole numbers only. */
  counts: K[];
  onSave: (limits: Record<K, number | null>) => Promise<boolean>;
}) {
  const [typed, setTyped] = useState(() => Object.fromEntries(rows.map(([name]) => [name, limits[name]?.toString() ?? ''])) as Record<K, string>);
  const [saved, setSaved] = useState(false);
  const read = (name: K) => (typed[name].trim() ? Number(typed[name].replace(/,/g, '')) : null);
  const wrong = rows.some(([name]) => {
    const value = read(name);
    return value !== null && !(value > 0 && Number.isFinite(value) && (!counts.includes(name) || Number.isInteger(value)));
  });
  return (
    <form
      className="tstrip-limits"
      onSubmit={(event) => {
        event.preventDefault();
        if (!wrong) void onSave(Object.fromEntries(rows.map(([name]) => [name, read(name)])) as Record<K, number | null>).then(setSaved);
      }}
    >
      {rows.map(([name, label, title]) => (
        <label key={name} title={title}>
          {label}
          <input
            className="tframe"
            inputMode="decimal"
            placeholder="No limit"
            value={typed[name]}
            onChange={(event) => {
              setSaved(false);
              setTyped({ ...typed, [name]: event.target.value });
            }}
          />
        </label>
      ))}
      <button type="submit" className="tframe" disabled={wrong}>Save limits</button>
      <span className="tfine" role="status">{wrong ? 'Use numbers above zero, or leave a box empty' : saved ? 'Saved' : 'Empty means no limit'}</span>
    </form>
  );
}
