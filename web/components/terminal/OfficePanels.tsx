/** Your own desk and the gate, opened (ADR-245). */

'use client';

import { useEffect, useState } from 'react';
import { Lock } from 'lucide-react';

import { agentsApi } from '@/lib/api';
import type { AgentTask, OfficeControl, OfficeView, OrgChart, TaskAction } from '@/lib/api';
import { clock, plural } from '@/lib/office';
import { Portrait } from './OfficePerson';
import { Reason } from './Reason';
import { SidePanel } from './SidePanel';
import { MicButton } from './Voice';

type Act = (what: OfficeControl) => Promise<boolean>;
type Said = { ok: boolean; text: string } | null;

/** The tasks that came back to you, each with the ways out of it. */
function Stuck({ onChanged }: { onChanged: () => void }) {
  const [tasks, setTasks] = useState<AgentTask[] | null>(null);
  const [error, setError] = useState('');
  const read = () =>
    agentsApi
      .tasks()
      .then((r) => setTasks(r.tasks.filter((t) => t.status === 'blocked')))
      .catch((e: unknown) => setError(String(e)));
  useEffect(() => {
    void read();
  }, []);
  const act = (id: string, action: TaskAction) =>
    agentsApi
      .actOnTask(id, action)
      .then((r) => {
        setError(r.ok ? '' : r.error ?? 'not done');
        onChanged();
        return read();
      })
      .catch((e: unknown) => setError(String(e)));
  if (error) return <p className="tnote bad">{error}</p>;
  if (!tasks) return <p className="tfine">Looking…</p>;
  return (
    <ul className="of-tasks">
      {tasks.map((t) => (
        <li key={t.id} className="of-task" data-status="blocked">
          <b>{t.title}</b>
          <p>{t.history[t.history.length - 1]?.note || t.summary || 'No reason was written down.'}</p>
          <span className="of-row">
            <button type="button" className="tbtn sm go" onClick={() => void act(t.id, 'retry')}>
              Try again
            </button>
            {!t.owner.startsWith('head_') && (
              <button type="button" className="tbtn sm" onClick={() => void act(t.id, 'assist')}>
                Ask AI for help
              </button>
            )}
            <button type="button" className="tbtn sm" onClick={() => void act(t.id, 'cancel')}>
              Drop it
            </button>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Work for a whole department: its head splits it among the agents that can do it. */
function GiveTask({ onChanged }: { onChanged: () => void }) {
  const [chart, setChart] = useState<OrgChart | null>(null);
  const [department, setDepartment] = useState('');
  const [title, setTitle] = useState('');
  const [said, setSaid] = useState('');
  useEffect(() => {
    agentsApi
      .org()
      .then((c) => {
        setChart(c);
        setDepartment(c.departments[0]?.id ?? '');
      })
      .catch(() => undefined);
  }, []);
  if (!chart?.departments.length) return null;
  const head = chart.departments.find((d) => d.id === department)?.head;
  return (
    <section>
      <h4>Give a department a task</h4>
      <form
        className="of-give"
        onSubmit={(e) => {
          e.preventDefault();
          agentsApi
            .createTask({ department, title: title.trim() })
            .then((r) => {
              setSaid(r.ok ? `Given to ${head?.title ?? 'its head'}, who splits it now.` : r.error ?? 'refused');
              if (r.ok) setTitle('');
              onChanged();
            })
            .catch((e2: unknown) => setSaid(String(e2)));
        }}
      >
        <select aria-label="Department" className="tinput" value={department} onChange={(e) => setDepartment(e.target.value)}>
          {chart.departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.head.title}
            </option>
          ))}
        </select>
        <input
          aria-label="Task"
          className="tinput"
          maxLength={200}
          placeholder="e.g. Find papers on low-volatility stocks in India"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <MicButton onWords={(words) => setTitle(words.slice(0, 200))} />
        <button type="submit" className="tbtn sm go" disabled={title.trim().length < 3}>
          Give it
        </button>
      </form>
      {said && <p className="tfine">{said}</p>}
    </section>
  );
}

export function YourPanel({
  view,
  said,
  act,
  onClose,
  onDecisions,
  onChanged,
}: {
  view: OfficeView;
  said: Said;
  act: Act;
  onClose: () => void;
  onDecisions: () => void;
  onChanged: () => void;
}) {
  const { decisions, stuck, yours } = view.you;
  const [asking, setAsking] = useState<{ action: 'finish' | 'hand_back'; task: string } | null>(null);
  const [words, setWords] = useState('');
  const [showStuck, setShowStuck] = useState(stuck > 0);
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
          <button type="button" className="of-pile" data-on={stuck > 0} aria-expanded={showStuck} onClick={() => setShowStuck((v) => !v)}>
            <b>{stuck}</b>
            <span>{stuck === 1 ? 'stuck task' : 'stuck tasks'}</span>
          </button>
        </div>
        {showStuck && stuck > 0 && !view.replay && <Stuck onChanged={onChanged} />}
        {!view.replay && <GiveTask onChanged={onChanged} />}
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
            <span className="of-row">
              <MicButton onWords={(heard) => setWords(heard.slice(0, 1000))} />
              <button
                type="button"
                className="tbtn sm go"
                disabled={!words.trim()}
                onClick={() => void act({ action: 'note', desk: 'all', reason: words.trim() }).then((ok) => ok && setWords(''))}
              >
                Tell everyone
              </button>
            </span>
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
