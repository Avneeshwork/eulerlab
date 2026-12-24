/**
 * One desk on the office floor, drawn (ADR-243).
 *
 * Every part of the drawing is a fact. The lamp is the desk's state. Somebody sits there
 * only while a run is open, and the screen is lit only while that run is moving. The
 * paper pile is the tasks on the desk, and the note on the edge is one you left that has
 * not been read yet. Nothing here moves for show.
 */

'use client';

import { FileText, Hand, StickyNote } from 'lucide-react';

import type { OfficeDesk as Desk } from '@/lib/api';
import { STATES } from '@/lib/office';

/** Five haircuts, so a desk's owner is the same person every time you look. */
const HAIR = [
  'M50 27 q10 -13 20 0 q-3 -4 -10 -4 t-10 4z',
  'M49 31 q-1 -17 11 -17 t11 17 q-2 -10 -11 -10 t-11 10z',
  'M50 27 q3 -12 14 -10 q8 1 6 10 q-6 -7 -20 0z',
  'M48 38 q-3 -24 12 -24 t12 24 q-2 0 -3 -3 q0 -13 -9 -13 t-9 13 q-1 3 -3 3z',
  'M51 25 q0 -9 9 -9 t9 9 q-9 -4 -18 0z M57 16 a3.4 3.4 0 1 1 6 0z',
];

function haircut(name: string): string {
  let sum = 0;
  for (const c of name) sum = (sum * 31 + c.charCodeAt(0)) % 997;
  return HAIR[sum % HAIR.length];
}

export function DeskArt({ name, seated, papers }: { name: string; seated: boolean; papers: number }) {
  return (
    <svg className="of-art" viewBox="0 0 120 76" aria-hidden="true">
      <path className="of-glow" d="M22 24 L4 56 H44 Z" />
      {seated ? (
        <g className="of-person">
          <path className="of-shirt" d="M42 58 q0 -17 18 -17 t18 17z" />
          <circle className="of-face" cx="60" cy="29" r="9.5" />
          <path className="of-hair" d={haircut(name)} />
        </g>
      ) : (
        <path className="of-chair" d="M46 57 V36 q0 -8 8 -8 h12 q8 0 8 8 v21" />
      )}
      <rect className="of-top" x="4" y="56" width="112" height="7" rx="3" />
      <path className="of-legs" d="M12 63 v11 M108 63 v11" />
      <path className="of-stem" d="M20 56 V26 l6 -6" />
      <path className="of-shade" d="M20 14 l12 8 l-8 8 z" />
      <g className="of-screen">
        <rect className="of-bezel" x="80" y="31" width="30" height="20" rx="2.5" />
        <path className="of-stand" d="M95 51 v5 M89 56 h12" />
        <path className="of-text" d="M85 37 h14 M85 41.5 h19 M85 46 h9" />
      </g>
      {Array.from({ length: Math.min(papers, 5) }, (_, i) => (
        <rect key={i} className="of-paper" x={42 + (i % 2)} y={53 - i * 2.4} width="17" height="2.2" rx="0.6" />
      ))}
    </svg>
  );
}

export function OfficeDesk({ desk, open, onOpen }: { desk: Desk; open: boolean; onOpen: (name: string) => void }) {
  const { word, tone } = STATES[desk.state];
  return (
    <button
      type="button"
      className="of-desk"
      data-desk={desk.name}
      data-state={desk.state}
      data-tone={tone}
      aria-pressed={open}
      aria-label={`${desk.title}: ${word}. ${desk.line}`}
      onClick={() => onOpen(desk.name)}
    >
      <DeskArt name={desk.name} seated={desk.seated} papers={desk.tasks} />
      <span className="of-plate">
        <b>{desk.title}</b>
        <span className="of-word">
          <i />
          {word}
        </span>
        <span className="of-line">{desk.line}</span>
        <span className="of-flags">
          {desk.notes > 0 && (
            <span title="Your note, not read yet">
              <StickyNote size={12} /> {desk.notes}
            </span>
          )}
          {desk.today && (
            <span title="A rule for today is in force">
              <Hand size={12} /> Today only
            </span>
          )}
          {desk.tasks > 0 && (
            <span title="Tasks on this desk">
              <FileText size={12} /> {desk.tasks}
            </span>
          )}
        </span>
      </span>
    </button>
  );
}

/** A seat the plan names and nobody fills yet. */
export function OpenSeat({ title }: { title: string }) {
  return (
    <div className="of-desk of-open">
      <svg className="of-art" viewBox="0 0 120 76" aria-hidden="true">
        <path className="of-chair" d="M46 57 V36 q0 -8 8 -8 h12 q8 0 8 8 v21" />
        <rect className="of-top" x="4" y="56" width="112" height="7" rx="3" />
        <path className="of-legs" d="M12 63 v11 M108 63 v11" />
      </svg>
      <span className="of-plate">
        <b>{title}</b>
        <span className="of-line">Open seat, not built yet</span>
      </span>
    </div>
  );
}
