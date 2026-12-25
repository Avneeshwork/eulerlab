'use client';

/** A button for something that cannot be taken back: the first press asks, the second does it.
 *  It goes back to its first words by itself, so a stray press never waits as a trap. */

import { useEffect, useState, type ReactNode } from 'react';

const ASKS_FOR_MS = 5000;

export function TwoPress({
  children,
  sure,
  onSure,
  className = 'tbtn sm ghost-line',
  disabled,
  title,
  label,
}: {
  children: ReactNode;
  /** What the second press says: name what will happen. */
  sure: string;
  onSure: () => void;
  className?: string;
  disabled?: boolean;
  title?: string;
  label?: string;
}) {
  const [asking, setAsking] = useState(false);
  useEffect(() => {
    if (!asking) return undefined;
    const timer = window.setTimeout(() => setAsking(false), ASKS_FOR_MS);
    return () => window.clearTimeout(timer);
  }, [asking]);
  return (
    <button
      type="button"
      className={asking ? 'tbtn sm danger' : className}
      disabled={disabled}
      title={title}
      aria-label={asking ? sure : label}
      onBlur={() => setAsking(false)}
      onClick={() => {
        if (asking) onSure();
        setAsking(!asking);
      }}
    >
      {asking ? sure : children}
    </button>
  );
}
