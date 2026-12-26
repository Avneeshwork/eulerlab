/** One member of staff as a list row: the office on a phone, where the floor would be too small. */

'use client';

import { FileText, Hand, StickyNote, TriangleAlert } from 'lucide-react';

import type { OfficeDesk as Desk } from '@/lib/api';
import { STATES } from '@/lib/office';
import { Portrait } from './OfficePerson';

export function OfficeDesk({ desk, open, onOpen }: { desk: Desk; open: boolean; onOpen: (name: string) => void }) {
  const { word, tone } = STATES[desk.state];
  return (
    <button
      type="button"
      className="of-desk"
      data-tone={tone}
      aria-pressed={open}
      aria-label={`${desk.title}: ${word}. ${desk.line}`}
      onClick={() => onOpen(desk.name)}
    >
      <Portrait name={desk.name} state={desk.state} />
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
          {desk.skill?.weak && (
            <span className="of-weak" title="It got under 80% of its hidden skill cases right">
              <TriangleAlert size={12} /> Skill test {Math.round(desk.skill.share * 100)}%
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
