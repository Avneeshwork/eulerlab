/**
 * The office (ADR-151, ADR-243, ADR-251): the agents, on three pages.
 *
 *   Floor     every agent at its desk, live or replayed, and the controls to step in
 *             (`OfficeView.tsx`): talk to one, run it, brief it, switch it off
 *   Results   what waits for your decision, the five steps an idea goes through with
 *             last week's numbers, and every outcome, newest first, with what it means
 *   Content   the drafts the content agent wrote (`ContentDesk.tsx`)
 *
 * There was an Agents page of sixteen cards beside the floor; both showed the same staff,
 * so what the cards could do is now on each desk. Old links (`#agents/inbox`,
 * `#agents/team`, ...) open the page that now holds them (`lib/aiFlow.openView`).
 * Nothing here places an order or spends a trial: approving an inbox item records a
 * decision (an idea lab survivor goes to the unchanged gate), and live money stays the
 * operator's.
 */

'use client';

import { Skeleton } from '@/components/terminal/Skeleton';
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  FileSearch,
  FlaskConical,
  Gavel,
  Lightbulb,
  LineChart,
  ListChecks,
  PenLine,
  ShieldAlert,
  XCircle,
} from 'lucide-react';

import { agentsApi } from '@/lib/api';
import { useNow } from '@/lib/useNow';
import { usePoll } from '@/lib/usePoll';
import { AGENTS_TAB } from '@/lib/poll';
import { ago, filterResults, openView } from '@/lib/aiFlow';
import type { AiView, ResultFilter } from '@/lib/aiFlow';
import { useSay } from '@/lib/desk';
import { ContentDesk } from './ContentDesk';
import { OfficeView } from './OfficeView';
import MarketBriefView from './MarketBriefView';
import type {
  ActivityResponse,
  AgentItem,
  FlowOutcome,
  FlowResponse,
  FlowResult,
  FlowStage,
  MarketBrief as MarketBriefData,
} from '@/lib/api';
import './aitab.css';

const FILTERS: [ResultFilter, string][] = [
  ['research', 'Research'],
  ['verdicts', 'Verdicts & paper books'],
  ['brief', 'Market brief'],
  ['checks', 'Agent checks'],
  ['all', 'Everything'],
];

type LogView = { verified: boolean; problem: string; entries: { seq: number; at: string; kind: string; agent: string }[] };
type Tone = 'brand' | 'up' | 'down' | 'caveat' | undefined;

function when(at: string): string {
  if (!at) return '—';
  const d = new Date(at);
  return Number.isNaN(d.getTime()) ? at : d.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

const OUTCOME: Record<FlowOutcome, [string, Tone]> = {
  pass: ['Passed', 'up'],
  partial: ['Worth a look', 'caveat'],
  fail: ['Failed', 'down'],
  info: ['Info', undefined],
};

const SEVERITY_TONE: Record<string, Tone> = { info: 'brand', warn: 'caveat', warning: 'caveat', critical: 'down' };

const STAGE_ICON = { find: FileSearch, write: PenLine, test: FlaskConical, gate: Gavel, paper: LineChart } as const;

const KIND_ICON: Record<FlowResult['kind'], typeof FileSearch> = {
  ideas: Lightbulb,
  batch: PenLine,
  test: FlaskConical,
  verdict: Gavel,
  paper: LineChart,
  attack: ShieldAlert,
  brief: FileSearch,
  check: ListChecks,
  problem: XCircle,
};

const KIND_LABEL: Record<FlowResult['kind'], string> = {
  ideas: 'Ideas',
  batch: 'Autopilot',
  test: 'Backtest',
  verdict: 'Gate verdict',
  paper: 'Paper book',
  attack: 'Skeptic',
  brief: 'Market brief',
  check: 'Agent check',
  problem: 'Problem',
};

function Badge({ tone, children }: { tone?: Tone; children: React.ReactNode }) {
  return (
    <span className="tbadge" data-tone={tone}>
      {children}
    </span>
  );
}

// ================================================================ overview

function NeedsYou({ items, onDone }: { items: AgentItem[]; onDone: () => void }) {
  const [error, setError] = useState('');
  const [gate, setGate] = useState('');
  const [open, setOpen] = useState<string>('');
  const decide = (id: string, decision: 'approved' | 'dismissed') => {
    agentsApi
      .decide(id, decision)
      .then((r) => {
        setError(r.ok ? '' : r.error ?? 'not recorded');
        setGate(r.gate ?? '');
        onDone();
      })
      .catch((e: unknown) => setError(String(e)));
  };
  return (
    <section className="tpanel ai2-needs" data-empty={items.length === 0}>
      <header className="ai2-head">
        <h3>
          Needs you <span className="ai-count">{items.length}</span>
        </h3>
        <p className="tfine">
          Approving an idea lab survivor sends it to the gate. Approving anything else only records your decision.
        </p>
      </header>
      {error && <p className="tnote bad">{error}</p>}
      {gate && <p className="tnote">{gate}</p>}
      {items.length === 0 ? (
        <p className="ai2-calm">
          <CheckCircle2 size={16} /> Nothing waiting on you. The agents carry on by themselves.
        </p>
      ) : (
        <ul className="ai2-needs-list">
          {items.map((item) => (
            <li key={item.id}>
              <div className="ai2-needs-main">
                <span className="ai2-meta">
                  <Badge tone={SEVERITY_TONE[item.severity]}>{item.kind}</Badge>
                  <span>
                    from {item.agent} · {when(item.at)}
                    {(item.repeats ?? 1) > 1 && ` · said ${item.repeats} times since ${when(item.first_at ?? item.at)}`}
                  </span>
                </span>
                <b>{item.title}</b>
                {item.body && (
                  <>
                    <p className={open === item.id ? 'ai2-body open' : 'ai2-body'}>{item.body}</p>
                    {item.body.length > 220 && (
                      <button type="button" className="ai2-more" onClick={() => setOpen(open === item.id ? '' : item.id)}>
                        {open === item.id ? 'Less' : 'Read all'}
                      </button>
                    )}
                  </>
                )}
              </div>
              <span className="ai2-needs-acts">
                <button type="button" className="tbtn sm ok" onClick={() => decide(item.id, 'approved')}>
                  Approve
                </button>
                <button type="button" className="tbtn sm" onClick={() => decide(item.id, 'dismissed')}>
                  Dismiss
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function StageCard({ stage, index, running, now }: { stage: FlowStage; index: number; running: string[]; now: number }) {
  const Icon = STAGE_ICON[stage.key];
  const busy = running.length > 0;
  const never = stage.last.status === 'never';
  const tone: Tone = busy ? 'brand' : never ? undefined : stage.last.status === 'ok' ? 'up' : 'down';
  return (
    <li className="ai2-stage" data-busy={busy}>
      <span className="ai2-stage-icon">
        <Icon size={18} />
        <em>{index + 1}</em>
      </span>
      <b className="ai2-stage-title">{stage.title}</b>
      <span className="ai2-stage-num">
        <strong>{stage.number}</strong> {stage.label}
      </span>
      <p className="ai2-stage-what">{stage.what}</p>
      <span className="ai2-stage-last">
        <span className="tdot" data-tone={tone} data-live={busy} />
        {busy
          ? `Working now: ${running.join(', ')}`
          : never
            ? stage.key === 'write'
              ? 'First run: today at 17:00 IST'
              : stage.last.summary
            : `${stage.last.agent ? `${stage.last.agent} · ` : ''}${ago(stage.last.at, now)}`}
      </span>
    </li>
  );
}

function Pipeline({ flow, activity, now }: { flow: FlowResponse; activity: ActivityResponse | null; now: number }) {
  const runningNames = new Set((activity?.agents ?? []).filter((a) => a.state === 'running').map((a) => a.name));
  const title = new Map((activity?.agents ?? []).map((a) => [a.name, a.title]));
  return (
    <section className="tpanel ai2-pipeline">
      <header className="ai2-head">
        <h3>How an idea becomes a trade</h3>
        <p className="tfine">
          Every evening the agents run these steps on Indian stocks without you. Numbers cover the last {flow.days} days.
          Only steps 4 and 5 can lead to money, and real money always waits for you.
        </p>
      </header>
      <ol className="ai2-stages">
        {flow.stages.map((stage, i) => (
          <StageCard
            key={stage.key}
            stage={stage}
            index={i}
            now={now}
            running={stage.agents.filter((n) => runningNames.has(n)).map((n) => title.get(n) ?? n)}
          />
        ))}
      </ol>
    </section>
  );
}

function ResultCard({ result, now }: { result: FlowResult; now: number }) {
  const [open, setOpen] = useState(false);
  const Icon = KIND_ICON[result.kind] ?? ListChecks;
  const [label, tone] = OUTCOME[result.outcome] ?? OUTCOME.info;
  const rows = open ? result.rows : result.rows.slice(0, 4);
  return (
    <article className="ai2-result" data-outcome={result.outcome}>
      <span className="ai2-result-icon" data-outcome={result.outcome}>
        <Icon size={16} />
      </span>
      <div className="ai2-result-main">
        <span className="ai2-meta">
          <span className="ai2-kind">{KIND_LABEL[result.kind]}</span>
          <span>{result.agent === 'gate' || result.agent === 'paper' ? '' : `${result.agent} · `}</span>
          <time dateTime={result.at} title={when(result.at)}>
            {ago(result.at, now)}
          </time>
        </span>
        <b className="ai2-result-title">{result.title}</b>
        {result.meaning && <p className="ai2-meaning">{result.meaning}</p>}
        {result.summary && result.summary !== result.title && <p className="tfine">{result.summary}</p>}
        {rows.length > 0 && (
          <ul className="ai2-rows">
            {rows.map((row, i) => (
              <li key={`${row.id}-${i}`}>
                <span className="tdot" data-tone={OUTCOME[row.tone]?.[1]} />
                <span className="ai2-row-main">
                  <span>
                    {row.id && row.id !== row.label && <code>{row.id}</code>} {row.label}
                  </span>
                  {open && row.detail && <span className="tfine">{row.detail}</span>}
                </span>
                <span className="ai2-row-status">{row.status}</span>
              </li>
            ))}
          </ul>
        )}
        {(result.rows.length > rows.length || (open && result.rows.length > 0)) && (
          <button type="button" className="ai2-more" onClick={() => setOpen((v) => !v)}>
            {open ? 'Show less' : `Show all ${result.rows.length} with details`}
          </button>
        )}
        {open && result.ref && (
          <p className="tfine">
            File: <code>{result.ref}</code>
          </p>
        )}
      </div>
      <Badge tone={tone}>{label}</Badge>
    </article>
  );
}

// ================================================================ results

function MarketBrief() {
  const [brief, setBrief] = useState<{ text?: string; brief?: MarketBriefData | null; at?: string; error?: string } | null>(null);
  useEffect(() => {
    agentsApi.marketBrief().then(setBrief).catch((e: unknown) => setBrief({ error: String(e) }));
  }, []);
  if (!brief) return null;
  if (brief.brief) return <MarketBriefView brief={brief.brief} at={brief.at} />;
  return (
    <div className="tpanel">
      <h3>Market brief</h3>
      {brief.text ? (
        <>
          <p className="tfine">{when(brief.at ?? '')} · an older brief, written before briefs were saved as data</p>
          <pre className="ai-pre">{brief.text}</pre>
        </>
      ) : (
        <div className="tempty">{brief.error}</div>
      )}
    </div>
  );
}

function Results({ flow, filter, setFilter }: { flow: FlowResponse | null; filter: ResultFilter; setFilter: (f: ResultFilter) => void }) {
  const now = useNow();
  const shown = useMemo(() => filterResults(flow?.results ?? [], filter), [flow, filter]);
  return (
    <>
      <div className="ai2-chips" role="tablist" aria-label="Which results">
        {FILTERS.map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={filter === id} onClick={() => setFilter(id)}>
            {label}
          </button>
        ))}
      </div>
      {filter === 'brief' && <MarketBrief />}
      {!flow ? (
        <div className="tempty">Reading results…</div>
      ) : shown.length === 0 ? (
        <div className="tempty">Nothing here yet.</div>
      ) : (
        <section className="tpanel">
          <p className="tfine ai2-legend">
            Newest first. Each result says what happened and what it means. Green passed, amber is worth a look, red
            failed. A failed idea is normal: most do.
          </p>
          <div className="ai2-results">
            {shown.map((r) => (
              <ResultCard key={r.id} result={r} now={now} />
            ))}
          </div>
        </section>
      )}
    </>
  );
}

function Log() {
  const [view, setView] = useState<LogView | null>(null);
  useEffect(() => {
    agentsApi.log(40).then(setView).catch(() => undefined);
  }, []);
  if (!view) return null;
  return (
    <details className="tpanel ai2-log" open={!view.verified}>
      <summary>
        <b>Agent log</b> <span className="tfine">{view.verified ? 'verified' : 'does not verify'}</span>
      </summary>
      <p className={view.verified ? 'tfine' : 'tnote bad'}>
        {view.verified
          ? 'Every agent action is written to a hash-chained log, and the chain verifies: nothing was edited afterwards.'
          : `The chain does not verify: ${view.problem}`}
      </p>
      {view.entries.length === 0 ? (
        <div className="tempty">Nothing logged yet.</div>
      ) : (
        <table className="ttable">
          <thead>
            <tr>
              <th>#</th>
              <th>When</th>
              <th>Agent</th>
              <th>What</th>
            </tr>
          </thead>
          <tbody>
            {view.entries.map((e) => (
              <tr key={e.seq}>
                <td className="tfine">{e.seq}</td>
                <td className="tfine">{when(e.at)}</td>
                <td>{e.agent}</td>
                <td>{e.kind}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </details>
  );
}

// ================================================================ the page

/** What the front desk says about the results: what waits, what ran, what failed. */
function sayResults(items: AgentItem[], flow: FlowResponse | null, activity: ActivityResponse | null) {
  if (!flow || !activity) return null;
  const working = activity.agents.filter((a) => a.state === 'running');
  const failed = activity.agents.filter((a) => a.state === 'failed' || a.state === 'stopped');
  const stages = flow.stages.map((s) => `${s.title}: ${s.number} ${s.label}`);
  const fresh = flow.results.find((r) => r.pipeline);
  return {
    line: items.length
      ? `${items.length} ${items.length === 1 ? 'thing waits' : 'things wait'} for your decision.`
      : 'Nothing waits for you. The agents carry on by themselves.',
    tips: [
      working.length ? `Working now: ${working.map((a) => a.title).join(', ')}.` : 'Nobody is working right now.',
      failed.length ? `Last run failed: ${failed.map((a) => a.title).join(', ')}.` : 'No agent failed on its last run.',
      ...(fresh ? [`Newest result: ${fresh.title}. ${fresh.meaning}`] : []),
    ],
    notes: [
      { label: 'Waiting for you', value: String(items.length), tone: items.length ? ('warn' as const) : undefined },
      { label: 'Working now', value: String(working.length) },
      ...flow.stages.slice(1, 3).map((s) => ({ label: s.label, value: String(s.number), title: `${s.title}, last ${flow.days} days` })),
    ],
    facts: [...stages, ...items.slice(0, 8).map((i) => `Waiting: ${i.title}`)].join('\n'),
  };
}

/** `#agents/<old or new view>` opens that view, so old links still land. */
export function AgentsTab({ open = '', onView }: { open?: string; onView: (view: AiView) => void }) {
  const wanted = openView(open);
  const [filter, setFilter] = useState<ResultFilter>(wanted.filter ?? 'research');
  useEffect(() => {
    const next = openView(open).filter;
    if (next) setFilter(next);
  }, [open]);

  if (wanted.view === 'office') return <OfficeView onDecisions={() => onView('results')} />;
  if (wanted.view === 'content') {
    return (
      <section className="tsection ai-section">
        <ContentDesk />
      </section>
    );
  }
  return <ResultsPage filter={filter} setFilter={setFilter} />;
}

function ResultsPage({ filter, setFilter }: { filter: ResultFilter; setFilter: (f: ResultFilter) => void }) {
  const now = useNow();
  const [items, setItems] = useState<AgentItem[] | null>(null);
  const [flow, setFlow] = useState<FlowResponse | null>(null);
  const [activity, setActivity] = useState<ActivityResponse | null>(null);
  const [error, setError] = useState('');
  const read = useCallback(() => {
    agentsApi
      .inbox()
      .then((r) => {
        setItems(r.items);
        setError('');
      })
      .catch((e: unknown) => setError(String(e)));
    agentsApi
      .flow()
      .then(setFlow)
      .catch(() => undefined);
    agentsApi
      .activity(1)
      .then(setActivity)
      .catch(() => undefined);
  }, []);
  // Faster while something runs, slow when nothing does, never while hidden.
  usePoll(read, AGENTS_TAB, (activity?.running ?? 0) > 0);
  useSay('agents', items && sayResults(items, flow, activity));

  if (error) return <p className="tnote bad">The agents could not be read: {error}</p>;
  if (!items) return <Skeleton label="Reading the agents" />;
  return (
    <section className="tsection ai-section ai2">
      <NeedsYou items={items} onDone={read} />
      {flow && <Pipeline flow={flow} activity={activity} now={now} />}
      <Results flow={flow} filter={filter} setFilter={setFilter} />
      <Log />
    </section>
  );
}
