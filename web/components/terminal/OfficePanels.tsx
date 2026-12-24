/** Your own desk and the gate, opened (ADR-245). */

'use client';

import { useState } from 'react';
import { Lock } from 'lucide-react';

import type { OfficeControl, OfficeView } from '@/lib/api';
import { clock, plural } from '@/lib/office';
import { Portrait } from './OfficePerson';
import { Reason } from './Reason';
import { SidePanel } from './SidePanel';

type Act = (what: OfficeControl) => Promise<boolean>;
type Said = { ok: boolean; text: string } | null;

export function YourPanel({
  view,
  said,
  act,
  onClose,
  onDecisions,
  onTasks,
}: {
  view: OfficeView;
  said: Said;
  act: Act;
  onClose: () => void;
  onDecisions: () => void;
  onTasks: () => void;
}) {
  const { decisions, stuck, yours } = view.you;
  const [asking, setAsking] = useState<{ action: 'finish' | 'hand_back'; task: string } | null>(null);
  const [words, setWords] = useState('');
  return (
    <SidePanel title="Your desk" portrait={<Portrait name="ceo" state="you" />} onClose={onClose}>
      {said && (
        <p className={said.ok ? 'tnote of-said' : 'tnote bad'} role="status">
          {said.text}
        </p>
      )}
      <div className="of-panel-body">
        <div className="of-tray">
          <button type="button" className="of-pile" data-on={decisions > 0} onClick={onDecisions}>
            <b>{decisions}</b>
            <span>{decisions === 1 ? 'decision waiting' : 'decisions waiting'}</span>
          </button>
          <button type="button" className="of-pile" data-on={stuck > 0} onClick={onTasks}>
            <b>{stuck}</b>
            <span>{stuck === 1 ? 'stuck task' : 'stuck tasks'}</span>
          </button>
        </div>
        {!view.replay && (
          <section>
            <h4>Tell everyone</h4>
            <textarea
              aria-label="An instruction for every desk"
              rows={2}
              maxLength={1000}
              placeholder="Every desk with a model reads this before its next question"
              value={words}
              onChange={(e) => setWords(e.target.value)}
            />
            <button
              type="button"
              className="tbtn sm go"
              disabled={!words.trim()}
              onClick={() => void act({ action: 'note', desk: 'all', reason: words.trim() }).then((ok) => ok && setWords(''))}
            >
              Tell everyone
            </button>
          </section>
        )}
        <section>
          <h4>Tasks you took over</h4>
          {yours.length === 0 && <p className="tfine">None. Open a desk to take one of its tasks.</p>}
          <ul className="of-tasks">
            {yours.map((task) => (
              <li key={task.id} className="of-task">
                <b>{task.title}</b>
                {asking?.task === task.id ? (
                  <Reason
                    ask={asking.action === 'finish' ? 'What did you do?' : 'Anything the desk should know?'}
                    go={asking.action === 'finish' ? 'Finish it' : 'Hand it back'}
                    optional={asking.action === 'hand_back'}
                    onCancel={() => setAsking(null)}
                    onGo={(reason) => void act({ ...asking, reason }).then((ok) => ok && setAsking(null))}
                  />
                ) : (
                  !view.replay && (
                    <span className="of-row">
                      <button type="button" className="tbtn sm go" onClick={() => setAsking({ action: 'finish', task: task.id })}>
                        Finish
                      </button>
                      {task.from && (
                        <button type="button" className="tbtn sm" onClick={() => setAsking({ action: 'hand_back', task: task.id })}>
                          Hand back
                        </button>
                      )}
                    </span>
                  )
                )}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </SidePanel>
  );
}

export function GatePanel({ view, onClose }: { view: OfficeView; onClose: () => void }) {
  return (
    <SidePanel title="The gate" head={<Lock size={14} aria-hidden="true" />} onClose={onClose}>
      <div className="of-panel-body">
        <p>
          Every idea must pass the same fixed rules here before it can reach a paper book. No agent can change the rules,
          and no control in this office can open the door.
        </p>
        <section>
          <h4>{view.gate.length ? plural(view.gate.length, 'verdict') : 'No verdicts'} {view.replay ? 'that day' : 'today'}</h4>
          <ul className="of-moves">
            {view.gate.map((g) => (
              <li key={g.id}>
                <time dateTime={g.at}>{clock(g.at)}</time>
                <span>
                  {g.title}: {g.what}
                </span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </SidePanel>
  );
}
