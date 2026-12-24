'use client';

import { useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import { X } from 'lucide-react';

/** The drawer that opens when you walk up to somebody. Escape or the cross closes it. */
export function SidePanel({
  title,
  head,
  portrait,
  onClose,
  children,
}: {
  title: string;
  head?: ReactNode;
  portrait?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const back = document.activeElement as HTMLElement | SVGElement | null;
    close.current?.focus({ preventScroll: true });
    return () => back?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <aside className="of-panel" role="dialog" aria-label={title}>
      <header>
        {portrait}
        <div>
          <h3>{title}</h3>
          {head}
        </div>
        <button ref={close} type="button" className="tbtn sm" aria-label="Close" onClick={onClose}>
          <X size={15} />
        </button>
      </header>
      {children}
    </aside>
  );
}
