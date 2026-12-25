'use client';

/**
 * What is on your desk today, with the buttons that act on it (ADR-258): the decisions
 * that wait, how each paper book stands, and the next session's stock ideas. It asks
 * again every minute while the page is in front of you.
 */

import { useCallback, useState } from 'react';
import type { ReactNode } from 'react';
import { ArrowRight, CandlestickChart, Inbox, Lightbulb, NotebookTabs, RotateCw } from 'lucide-react';

import { agentsApi, api, stockResearch } from '@/lib/api';
import type { AgentItem, Deployment, StockResearch } from '@/lib/api';
import { bookTotals, groupOf } from '@/lib/books';
import { plainReason } from '@/lib/plainReason';
import { plainTitle } from '@/lib/strategyDesk';
import { openTrade } from '@/lib/symbols';
import { usePoll } from '@/lib/usePoll';
import { INBOX_NOTE, InboxList } from './InboxList';
import { Info, inr, signed } from './ui';
import './todaydesk.css';

const DESK = { busyMs: 4_000, idleMs: 60_000 };

function Panel({ icon, title, sum, info, more, children }: { icon: ReactNode; title: string; sum?: string; info: string; more: [string, string]; children: ReactNode }) {
  return (
    <section className="tpanel td-panel">
      <header>
        {icon}
        <h3>
          {title}
          <Info>{info}</Info>
        </h3>
        {sum && <span>{sum}</span>}
      </header>
      <div className="td-list">{children}</div>
      <a className="td-more" href={`#${more[0]}`}>
        {more[1]} <ArrowRight size={14} aria-hidden="true" />
      </a>
    </section>
  );
}

function Books({ books, onChanged, onProblem }: { books: Deployment[]; onChanged: () => void; onProblem: (why: string) => void }) {
  const rows = books
    .filter((b) => groupOf(b) === 'stuck' || groupOf(b) === 'trading')
    .sort((a, b) => Number(groupOf(b) === 'stuck') - Number(groupOf(a) === 'stuck') || (b.state.total_return ?? 0) - (a.state.total_return ?? 0));
  if (!rows.length) return <p className="tempty">No paper book has traded yet. Open a strategy and press Deploy.</p>;
  return rows.map((b) => {
    const stuck = groupOf(b) === 'stuck';
    const back = b.state.total_return ?? 0;
    return (
      <div key={b.id} className="td-row">
        <a href={`#deployment/${encodeURIComponent(b.id)}`} title="Open this book's report">
          <b>{plainTitle(b.title ?? b.strategy_id)}</b>
          <em data-tone={stuck ? 'down' : undefined}>
            {b.running ? 'Running now' : stuck ? plainReason(b.status_reason || b.state.reason || '') || 'Stopped on an error' : `to ${b.state.traded_through}`}
          </em>
        </a>
        {stuck ? (
          <button
            type="button"
            className="tbtn sm"
            disabled={!!b.running}
            title="Bring this paper book up to the latest close. Safe to repeat: nothing is sent twice."
            onClick={() =>
              api
                .runDeployment(b.id)
                .then((r) => onProblem(r.ok ? '' : r.error ?? 'It did not start.'))
                .catch((e) => onProblem(String(e)))
                .finally(onChanged)
            }
          >
            <RotateCw size={13} aria-hidden="true" /> Run again
          </button>
        ) : (
          <span className="td-fig">
            <b>{inr(b.state.equity ?? b.capital)}</b>
            <em data-tone={back >= 0 ? 'up' : 'down'}>{signed(back)}</em>
          </span>
        )}
      </div>
    );
  });
}

type Kind = 'swing' | 'intraday';

function Ideas({ ideas, kind }: { ideas: StockResearch; kind: Kind }) {
  const list = ideas.books?.[kind]?.ideas ?? [];
  if (!list.length) return <p className="tempty">No idea cleared its costs in the last list.</p>;
  return list.map((i) => (
    <div key={i.symbol} className="td-row">
      <a href={`/terminal/company/${encodeURIComponent(i.symbol)}`} title="Open the company page">
        <b>
          {i.symbol} <span className="tbadge" data-tone={i.side === 'long' ? 'up' : 'down'}>{i.side === 'long' ? 'Buy' : 'Sell'}</span>
        </b>
        <em>
          {i.close ? `₹${i.close.toLocaleString('en-IN')}` : i.sector} · {signed(i.edge_over_cost_bps / 10_000, 2)} forecast after costs
          {i.results_due ? ` · results ${i.results_due}` : ''}
        </em>
      </a>
      <button type="button" className="tbtn sm" title="Open the live chart, with the paper order ticket beside it" onClick={() => openTrade(`NSE:${i.symbol}`)}>
        <CandlestickChart size={13} aria-hidden="true" /> Chart
      </button>
    </div>
  ));
}

export function TodayDesk() {
  const [items, setItems] = useState<AgentItem[] | null>(null);
  const [books, setBooks] = useState<Deployment[] | null>(null);
  const [ideas, setIdeas] = useState<StockResearch | null>(null);
  const [kind, setKind] = useState<Kind>('swing');
  const [failed, setFailed] = useState<Record<string, string>>({});
  const read = useCallback(() => {
    // Each keeps what it last showed when a read fails, and says the read failed.
    const note = (what: string, why = '') => setFailed((held) => (held[what] === why ? held : { ...held, [what]: why }));
    const get = <T,>(what: string, ask: Promise<T>, take: (got: T) => void) =>
      ask.then((got) => (take(got), note(what))).catch((e) => note(what, e instanceof Error ? e.message : String(e)));
    void get('inbox', agentsApi.inbox(), (r) => setItems(r.items));
    void get('books', api.deployments(), (r) => setBooks(r.deployments));
    void get('ideas', stockResearch(), (r) => (r.ok ? setIdeas(r) : undefined));
  }, []);
  const running = (books ?? []).some((b) => b.running);
  usePoll(read, DESK, running);
  const total = books && bookTotals(books);
  const wait = (what: string) => (failed[what] ? <p className="tnote bad">Could not be read: {failed[what]}</p> : <p className="tempty is-wait">Looking…</p>);
  return (
    <div className="td">
      <Panel
        icon={<Inbox size={18} aria-hidden="true" />}
        title="To decide"
        sum={items?.length ? String(items.length) : undefined}
        info={`What the agents ask you. ${INBOX_NOTE}`}
        more={['agents/results', 'Everything the agents found']}
      >
        {items ? <InboxList items={items} onDone={read} /> : wait('inbox')}
      </Panel>
      <Panel
        icon={<NotebookTabs size={18} aria-hidden="true" />}
        title="Paper books"
        sum={total && total.trading ? `${signed(total.back)} on ${inr(total.put)}` : undefined}
        info="Each strategy trading with paper money, stopped ones first, then the best. Press one for its report."
        more={['live', total ? `All books: ${[`${total.trading} trading`, total.waiting && `${total.waiting} waiting`, total.stuck && `${total.stuck} stuck`].filter(Boolean).join(', ')}` : 'All books']}
      >
        {failed.act && <p className="tnote bad">{failed.act}</p>}
        {books ? <Books books={books} onChanged={read} onProblem={(why) => setFailed((held) => ({ ...held, act: why }))} /> : wait('books')}
      </Panel>
      <Panel
        icon={<Lightbulb size={18} aria-hidden="true" />}
        title="Stock ideas"
        sum={ideas ? `after ${ideas.as_of}` : undefined}
        info="The research models' ranking for the next session. The percent is the forecast move less costs. None of these models has passed the gate, so they are ideas, not signals."
        more={['screener', 'The full lists and screener']}
      >
        {ideas ? (
          <>
            <div className="mkttoggle" role="group" aria-label="How long to hold">
              {(['swing', 'intraday'] as const).map((k) => (
                <button key={k} type="button" className={kind === k ? 'on' : ''} aria-pressed={kind === k} onClick={() => setKind(k)}>
                  {k === 'swing' ? `Swing, ${ideas.books?.swing?.hold_sessions ?? 5} days` : 'Intraday'}
                </button>
              ))}
            </div>
            <Ideas ideas={ideas} kind={kind} />
          </>
        ) : failed.ideas === '' ? (
          <p className="tempty">No list has been made yet.</p>
        ) : (
          wait('ideas')
        )}
      </Panel>
    </div>
  );
}
