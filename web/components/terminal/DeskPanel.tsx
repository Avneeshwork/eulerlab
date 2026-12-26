/**
 * One desk, opened (ADR-243): what it is doing, what you can do about it, and the
 * evidence behind today's work. Every control posts to `/api/agents/office/control`
 * and is logged with your reason. In a replay the controls are away: the past is read-only.
 */

'use client';

import { useCallback, useEffect, useState } from 'react';
import { Pause, Play } from 'lucide-react';

import { agentsApi } from '@/lib/api';
import type { AgentRow, DeskDetail, OfficeControl, OfficeRun, OfficeTask, OfficeView, TaskAction } from '@/lib/api';
import { ago } from '@/lib/aiFlow';
import { clock, place, plural, rupees, STATES } from '@/lib/office';
import { useNow } from '@/lib/useNow';
import { DeskChat } from './DeskChat';
import { Portrait } from './OfficePerson';
import { Reason } from './Reason';
import { SidePanel } from './SidePanel';

type Act = (what: OfficeControl) => Promise<boolean>;

/** The command that runs an agent too heavy for the web server. */
const CLI_RUN: Record<string, string> = { autopilot: 'make agents-autopilot' };

/** Its standing instructions and its switch, which last until you change them. */
function Standing({ name }: { name: string }) {
  const [row, setRow] = useState<AgentRow | null>(null);
  const [text, setText] = useState('');
  const [said, setSaid] = useState('');
  useEffect(() => {
    agentsApi
      .list()
      .then((r) => {
        const mine = r.agents.find((a) => a.name === name) ?? null;
        setRow(mine);
        setText(mine?.brief ?? '');
      })
      .catch((e: unknown) => setSaid(String(e)));
  }, [name]);
  if (!row) return said ? <p className="tnote bad">{said}</p> : null;
  const keep = (done: Promise<{ ok: boolean; error?: string }>, change: Partial<AgentRow>) =>
    done
      .then((r) => {
        setSaid(r.ok ? 'Saved.' : r.error ?? 'not saved');
        if (r.ok) setRow({ ...row, ...change });
      })
      .catch((e: unknown) => setSaid(String(e)));
  return (
    <section>
      <h4>Standing instructions</h4>
      <textarea
        aria-label="Standing instructions"
        rows={3}
        maxLength={2000}
        placeholder="What should it focus on? It cannot change its rules, tools or limits."
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setSaid('');
        }}
      />
      <span className="of-row">
        <button type="button" className="tbtn sm go" disabled={text === row.brief} onClick={() => void keep(agentsApi.brief(name, text), { brief: text })}>
          Save
        </button>
        <label className="of-check">
          <input
            type="checkbox"
            checked={row.enabled}
            onChange={(e) => void keep(agentsApi.setting(name, { enabled: e.target.checked }), { enabled: e.target.checked })}
          />{' '}
          {row.enabled ? 'On: runs on its schedule' : 'Off: will not run'}
        </label>
      </span>
      {said && <p className="tfine">{said}</p>}
    </section>
  );
}

const TASK_WORD: Record<OfficeTask['status'], string> = {
  open: 'Not given out yet',
  assigned: 'Waiting to start',
  doing: 'Being done',
  review: 'Being checked by its head',
  done: 'Done, waiting for you',
  blocked: 'Stuck',
  closed: 'Closed',
  cancelled: 'Dropped',
};

function TodayOnly({ desk, act, onDone }: { desk: DeskDetail; act: Act; onDone: () => void }) {
  const [off, setOff] = useState(false);
  const [requests, setRequests] = useState('');
  return (
    <Reason
      ask={desk.uses_model && !off ? 'The rule for today, or your reason' : 'Your reason'}
      go="Set for today"
      onCancel={onDone}
      onGo={(reason) =>
        void act({
          action: 'today',
          desk: desk.name,
          reason,
          off,
          daily_requests: !off && requests !== '' ? Number(requests) : undefined,
        }).then((ok) => ok && onDone())
      }
    >
      <label className="of-check">
        <input type="checkbox" checked={off} onChange={(e) => setOff(e.target.checked)} /> Day off: it does not start again
        today
      </label>
      {desk.uses_model && !off && (
        <label>
          Fewer model requests (now {desk.daily_requests})
          <input
            type="number"
            min={0}
            max={Math.max(0, desk.daily_requests - 1)}
            value={requests}
            onChange={(e) => setRequests(e.target.value)}
          />
        </label>
      )}
      <p className="tfine">It ends by itself at midnight. It can tighten limits, never loosen them.</p>
    </Reason>
  );
}

function Controls({ desk, stopped, act, onChanged }: { desk: DeskDetail; stopped: boolean; act: Act; onChanged: () => void }) {
  const [ran, setRan] = useState('');
  const run = () =>
    agentsApi
      .run(desk.name)
      .then((r) => {
        setRan(r.ok ? 'Started.' : r.error ?? 'It did not start.');
        onChanged();
      })
      .catch((e: unknown) => setRan(String(e)));
  const [asking, setAsking] = useState<'' | 'pause' | 'today'>('');
  return (
    <div className="of-controls">
      {desk.paused && <p className="tfine">You paused this desk: {desk.paused_for || 'no reason given'}</p>}
      {desk.rule && (
        <p className="tfine">
          Until midnight:{' '}
          {[
            desk.rule.off && 'day off',
            desk.rule.daily_requests !== undefined &&
              desk.rule.daily_requests !== null &&
              `at most ${plural(desk.rule.daily_requests, 'model request')}`,
            desk.rule.words || desk.rule.reason,
          ]
            .filter(Boolean)
            .join('. ')}
        </p>
      )}
      {asking === 'pause' && (
        <Reason
          ask="Why are you pausing it?"
          go="Pause this desk"
          onCancel={() => setAsking('')}
          onGo={(reason) => void act({ action: 'pause', desk: desk.name, reason }).then((ok) => ok && setAsking(''))}
        >
          <p className="tfine">It stops after its current step and later carries on from there.</p>
        </Reason>
      )}
      {asking === 'today' && <TodayOnly desk={desk} act={act} onDone={() => setAsking('')} />}
      {!asking && (
        <span className="of-row">
          {!desk.paused && !desk.cli_only && !stopped && (
            <button type="button" className="tbtn sm go" disabled={desk.state === 'working' || !desk.enabled} onClick={() => void run()}>
              <Play size={14} /> {desk.state === 'working' ? 'Working' : 'Run now'}
            </button>
          )}
          {desk.paused ? (
            <button type="button" className="tbtn sm go" onClick={() => void act({ action: 'resume', desk: desk.name })}>
              <Play size={14} /> {stopped ? 'End its pause' : 'Resume'}
            </button>
          ) : (
            <button type="button" className="tbtn sm" onClick={() => setAsking('pause')}>
              <Pause size={14} /> Pause
            </button>
          )}
          {desk.rule ? (
            <button type="button" className="tbtn sm" onClick={() => void act({ action: 'today_over', desk: desk.name })}>
              End today&apos;s rule
            </button>
          ) : (
            <button type="button" className="tbtn sm" onClick={() => setAsking('today')}>
              Rule for today
            </button>
          )}
        </span>
      )}
      {ran && <p className="tfine">{ran}</p>}
      {desk.cli_only && (
        <p className="tfine">
          Too heavy for this page. It runs on its schedule, or from a terminal: <code>{CLI_RUN[desk.name] ?? `make agent NAME=${desk.name}`}</code>
        </p>
      )}
    </div>
  );
}

/** Reject finished work. The reason can be kept as a lesson every later run reads. */
function SendBack({ what, act, onDone }: { what: OfficeControl; act: Act; onDone: () => void }) {
  const [lesson, setLesson] = useState(false);
  return (
    <Reason
      ask="What is wrong with it?"
      go="Send it back"
      onCancel={onDone}
      onGo={(reason) => void act({ ...what, reason, lesson }).then((ok) => ok && onDone())}
    >
      <label className="of-check">
        <input type="checkbox" checked={lesson} onChange={(e) => setLesson(e.target.checked)} /> Keep this as a lasting
        lesson for the desk
      </label>
    </Reason>
  );
}

function TaskCard({
  task,
  titles,
  live,
  act,
  onTask,
}: {
  task: OfficeTask;
  titles: Map<string, string>;
  live: boolean;
  act: Act;
  onTask: (id: string, action: TaskAction) => void;
}) {
  const [asking, setAsking] = useState<'' | 'take_over' | 'send_back'>('');
  const finished = task.status === 'done' || task.status === 'closed';
  const active = !finished && task.status !== 'cancelled';
  const isHead = task.owner.startsWith('head_');
  return (
    <li className="of-task" data-status={task.status}>
      <b>{task.title}</b>
      <span className="of-dim">
        {TASK_WORD[task.status]} · from {place(task.created_by, titles)}
      </span>
      {(task.status === 'blocked' ? task.last : task.summary) && (
        <p>{task.status === 'blocked' ? task.last : task.summary}</p>
      )}
      {live && asking === 'take_over' && (
        <Reason
          ask="Why are you taking it over?"
          go="Take it over"
          optional
          onCancel={() => setAsking('')}
          onGo={(reason) => void act({ action: 'take_over', task: task.id, reason }).then((ok) => ok && setAsking(''))}
        >
          <p className="tfine">The task becomes yours and the desk moves on. You can hand it back later.</p>
        </Reason>
      )}
      {live && asking === 'send_back' && (
        <SendBack what={{ action: 'send_back', task: task.id }} act={act} onDone={() => setAsking('')} />
      )}
      {live && !asking && (
        <span className="of-row">
          {task.status === 'assigned' && !isHead && (
            <button type="button" className="tbtn sm go" onClick={() => onTask(task.id, 'run')}>
              Run now
            </button>
          )}
          {task.status === 'blocked' && (
            <>
              <button type="button" className="tbtn sm go" onClick={() => onTask(task.id, 'retry')}>
                Try again
              </button>
              {!isHead && (
                <button type="button" className="tbtn sm" onClick={() => onTask(task.id, 'assist')}>
                  Ask AI for help
                </button>
              )}
            </>
          )}
          {finished && (
            <button type="button" className="tbtn sm" onClick={() => setAsking('send_back')}>
              Send back
            </button>
          )}
          {active && (
            <button type="button" className="tbtn sm" onClick={() => setAsking('take_over')}>
              Take over
            </button>
          )}
          {active && task.status !== 'doing' && (
            <button type="button" className="tbtn sm" onClick={() => onTask(task.id, 'cancel')}>
              Drop it
            </button>
          )}
        </span>
      )}
    </li>
  );
}

function RunCard({ desk, run, live, first, act }: { desk: string; run: OfficeRun; live: boolean; first: boolean; act: Act }) {
  const [asking, setAsking] = useState(false);
  const going = run.state === 'working' || run.state === 'held';
  return (
    <details className="of-run" open={first && going}>
      <summary>
        <time dateTime={run.started}>{clock(run.started)}</time>
        <b>{run.state === 'held' ? 'Paused' : going ? 'Going on now' : run.state === 'ok' ? 'Done' : run.state.replace('_', ' ')}</b>
        <span>{run.summary || run.steps[run.steps.length - 1]?.text || 'No steps recorded'}</span>
      </summary>
      <p className="of-dim">
        {[
          run.finished && `Finished ${clock(run.finished)}`,
          run.requests > 0 && `${plural(run.requests, 'model request')}${run.model ? ` to ${run.model}` : ''}`,
          run.tokens > 0 && `${run.tokens.toLocaleString('en-IN')} tokens`,
        ]
          .filter(Boolean)
          .join(' · ')}
      </p>
      {run.items.length > 0 && (
        <ul className="of-items">
          {run.items.map((item) => (
            <li key={item.id}>
              <b>{item.title}</b>
              {item.body && <p>{item.body}</p>}
              {item.ref && <code>{item.ref}</code>}
            </li>
          ))}
        </ul>
      )}
      <ol className="of-steps">
        {run.steps.map((s, i) => (
          <li key={i} data-kind={s.kind}>
            <time dateTime={s.at}>{clock(s.at)}</time>
            <span>{s.text}</span>
          </li>
        ))}
      </ol>
      {live && !going && !asking && (
        <button type="button" className="tbtn sm" onClick={() => setAsking(true)}>
          Send this work back
        </button>
      )}
      {live && asking && (
        <SendBack what={{ action: 'send_back', desk, run: run.run }} act={act} onDone={() => setAsking(false)} />
      )}
    </details>
  );
}

type Tab = 'talk' | 'work' | 'tasks' | 'job';

export function DeskPanel({
  name,
  at,
  view,
  titles,
  said,
  act,
  onAnswer,
  onClose,
  onDecisions,
  onChanged,
}: {
  name: string;
  at: string;
  view: OfficeView;
  titles: Map<string, string>;
  said: { ok: boolean; text: string } | null;
  act: Act;
  onAnswer: (text: string) => void;
  onClose: () => void;
  onDecisions: () => void;
  onChanged: () => void;
}) {
  const now = useNow();
  const live = !view.replay;
  const [desk, setDesk] = useState<DeskDetail | null>(null);
  const [error, setError] = useState('');
  const [picked, setTab] = useState<Tab>('talk');
  // The past cannot answer, so a replay opens on the work.
  const tab = !live && picked === 'talk' ? 'work' : picked;

  // The floor's own answer changes when a record does, so the panel reads again with it.
  useEffect(() => {
    let mine = true;
    agentsApi
      .desk(name, at)
      .then((d) => {
        if (!mine) return;
        if (d.ok) setDesk(d);
        setError(d.ok ? '' : d.error ?? 'not found');
      })
      .catch((e: unknown) => mine && setError(String(e)));
    return () => {
      mine = false;
    };
  }, [name, at, view]);

  const onTask = useCallback(
    (id: string, action: TaskAction) => {
      agentsApi
        .actOnTask(id, action)
        .then((r) => {
          setError(r.ok ? '' : r.error ?? 'not done');
          onChanged();
        })
        .catch((e: unknown) => setError(String(e)));
    },
    [onChanged],
  );

  const state = desk ? STATES[desk.state] : null;
  const tabs: [Tab, string][] = [
    ...(live ? ([['talk', 'Talk']] as [Tab, string][]) : []),
    ['work', live ? "Today's work" : 'Work that day'],
    ['tasks', `Tasks${desk?.tasks.length ? ` ${desk.tasks.length}` : ''}`],
    ['job', 'The job'],
  ];
  return (
    <SidePanel
      title={titles.get(name) ?? name}
      portrait={<Portrait name={name} state={desk?.state ?? 'idle'} />}
      head={
        state && (
          <span className="tbadge" data-tone={state.tone}>
            {state.word}
          </span>
        )
      }
      onClose={onClose}
    >
      {error && <p className="tnote bad">{error}</p>}
      {said && (
        <p className={said.ok ? 'tnote of-said' : 'tnote bad'} role="status">
          {said.text}
        </p>
      )}
      {!desk && !error && <p className="tempty">Walking over…</p>}
      {desk && (
        <>
          <p className="of-doing">
            {desk.line}
            {desk.since && live && <span className="of-dim"> · {ago(desk.since, now)}</span>}
          </p>
          {live ? (
            <Controls desk={desk} stopped={Boolean(view.stopped)} act={act} onChanged={onChanged} />
          ) : (
            <p className="tfine">This is the past, so there is nothing to press. Go back to live to step in.</p>
          )}
          {desk.asks > 0 && live && (
            <button type="button" className="tbtn sm of-asks" onClick={onDecisions}>
              Open what waits for your decision
            </button>
          )}
          <div className="tseg" role="tablist" aria-label={titles.get(name) ?? name}>
            {tabs.map(([id, label]) => (
              <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>
                {label}
              </button>
            ))}
          </div>
          <div className="of-panel-body" role="tabpanel">
            {tab === 'talk' && <DeskChat desk={desk} act={act} onAnswer={onAnswer} onChanged={onChanged} />}
            {tab === 'tasks' && (
              <ul className="of-tasks">
                {desk.tasks.length === 0 && <li className="tfine">No tasks on this desk.</li>}
                {desk.tasks.map((t) => (
                  <TaskCard key={t.id} task={t} titles={titles} live={live} act={act} onTask={onTask} />
                ))}
              </ul>
            )}
            {tab === 'work' && (
              <>
                <section>
                  <p className="of-dim">
                    {plural(desk.runs_today, 'run')} · {desk.requests} of {desk.daily_requests} model requests ·{' '}
                    {rupees(desk.inr)}
                  </p>
                  {desk.skill && (
                    <p className={desk.skill.weak ? 'of-weak' : 'of-dim'}>
                      Skill test: {Math.round(desk.skill.share * 100)}% of the hidden cases right
                      {desk.skill.weak && ', under the 80% it should reach'}
                    </p>
                  )}
                  {desk.runs.map((r, i) => (
                    <RunCard key={r.run} desk={desk.name} run={r} live={live} first={i === 0} act={act} />
                  ))}
                </section>
                {desk.folders.length > 0 && (
                  <section>
                    <h4>Folders in and out</h4>
                    <ul className="of-moves">
                      {desk.folders.map((f) => (
                        <li key={f.id}>
                          <time dateTime={f.at}>{clock(f.at)}</time>
                          <span>
                            {f.from === desk.name ? `To ${place(f.to, titles)}` : `From ${place(f.from, titles)}`},{' '}
                            {f.what}: {f.title}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </>
            )}
            {tab === 'job' && (
              <section>
                <p>{desk.job}</p>
                <p className="of-dim">
                  {desk.schedule}
                  {desk.reports_to && `. Reports to ${place(desk.reports_to, titles)}`}
                </p>
                {desk.never.length > 0 && (
                  <>
                    <h4>It may never</h4>
                    <ul className="of-never">
                      {desk.never.map((n) => (
                        <li key={n}>{n}</li>
                      ))}
                    </ul>
                  </>
                )}
                {live && <Standing name={desk.name} />}
              </section>
            )}
          </div>
        </>
      )}
    </SidePanel>
  );
}
