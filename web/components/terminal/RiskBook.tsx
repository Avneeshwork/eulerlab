'use client';

/**
 * Risk on the deployed book (ADR-071): three views of one payload.
 *
 * Overview says what the book could lose and where that risk sits.
 * Performance says how each deployment is doing against its own backtest.
 * Stress & exposure says what a bad day costs and what the book is
 * concentrated in.
 *
 * Read-only. Every number comes from `/api/risk/book`; nothing here can stop,
 * reduce or place a trade. Rows marked "watch" are warning levels the operator
 * sets in `config/risk_watch.yaml`.
 */

import { useEffect, useMemo, useRef, useState } from 'react';

import { api } from '@/lib/api';
import type { RiskBook, RiskBookResponse, RiskDeployment, RiskLimit } from '@/lib/api';
import { useSay } from '@/lib/desk';
import type { Say } from '@/lib/desk';
import { plainTitle } from '@/lib/strategyDesk';
import { niceTicks, toPoints } from '@/lib/timeChart';
import { TimeChart } from '@/components/terminal/TimeChart';
import { Info, Seg, Stat } from '@/components/terminal/ui';
import './riskbook.css';

type View = 'overview' | 'performance' | 'stress';

const SERIES = ['var(--rk-1)', 'var(--rk-2)', 'var(--rk-3)', 'var(--rk-4)', 'var(--rk-5)'];
/** Colour follows the deployment's slot: its place in the order deployments were
 * created, stopped ones included. Adding or stopping one never repaints the rest.
 * A sixth folds to grey. */
const colourOf = (slot: number) => SERIES[slot] ?? 'var(--rk-quiet)';

const rupees = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });

function inr(value: number): string {
  const sign = value < 0 ? '−' : '';
  return `${sign}₹${rupees.format(Math.abs(Math.round(value)))}`;
}

/** ₹21.14 L for a headline; exact rupees below a lakh. */
function lakh(value: number): string {
  if (Math.abs(value) < 100_000) return inr(value);
  return `${value < 0 ? '−' : ''}₹${(Math.abs(value) / 100_000).toFixed(2)} L`;
}

function pct(value: number | null | undefined, digits = 1, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  const text = `${Math.abs(value * 100).toFixed(digits)}%`;
  if (value < 0) return `−${text}`;
  return signed ? `+${text}` : text;
}

/** A plain percentage for an axis: a true minus sign, two decimals. */
function axisPct(value: number): string {
  return `${value < 0 ? '−' : ''}${Math.abs(value).toFixed(2)}%`;
}

function signedInr(value: number): string {
  return value > 0 ? `+${inr(value)}` : inr(value);
}

const VERDICT: Record<RiskDeployment['against_backtest']['verdict'], string> = {
  inside: 'Inside its band',
  below: 'Below the band',
  above: 'Above the band',
  too_early: 'Too early to say',
  no_backtest: 'No backtest stored',
  not_started: 'Not started',
};

const STATE_LABEL: Record<RiskLimit['state'], string> = { ok: 'OK', near: 'Near', over: 'Over' };

export function RiskBookView({ view, onReport }: { view: View; onReport?: (deploymentId: string) => void }) {
  const [data, setData] = useState<RiskBookResponse | null>(null);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    let live = true;
    api
      .riskBook()
      .then((loaded) => live && setData(loaded))
      .catch((error) => live && setProblem(error instanceof Error ? error.message : String(error)));
    return () => {
      live = false;
    };
  }, []);

  useSay(view === 'stress' ? 'live-stress' : 'live', data?.ok && !data.empty ? sayRisk(data) : null);
  const risk = useMemo(() => (data?.ok && !data.empty ? onlyHolding(data) : null), [data]);

  if (problem) return <div className="tnote bad"><span className="mk">▲</span><div>The risk figures could not be read: {problem}</div></div>;
  if (!data) return <div className="tempty">Working out the risk on the deployed book…</div>;
  if (!data.ok) return <div className="tnote bad"><span className="mk">▲</span><div>The risk figures could not be read: {data.error}</div></div>;
  if (data.empty) return <div className="tempty">{data.reason} Deploy a strategy from the Strategies page to see its risk here.</div>;

  return (
    <div className="rk">
      {view !== 'stress' && <Caveats risk={data} />}
      {view === 'overview' && risk && <Overview risk={risk} />}
      {view === 'performance' && risk && <Performance risk={risk} onReport={onReport} />}
      {view === 'stress' && risk && <Stress risk={risk} />}
    </div>
  );
}

/**
 * The books that hold or have made something. 24 of 36 had not traded yet, and a row of
 * dashes for each pushed the twelve that matter off the screen. The totals still count
 * all of them, and the line above says how many are left out.
 */
function onlyHolding(risk: RiskBook): RiskBook {
  const keep = risk.deployments.filter((d) => !d.flat || d.days_live > 0 || d.made !== 0);
  return {
    ...risk,
    deployments: (keep.length ? keep : risk.deployments).map((d) => ({ ...d, title: plainTitle(d.title) })),
    stopped: risk.stopped.filter((d) => d.days_live > 0 || d.made !== 0),
  };
}

/** What the risk desk says, from the whole book. */
function sayRisk(risk: RiskBook): Say {
  const b = risk.book;
  const worst = [...risk.stress].sort((x, y) => x.share - y.share)[0];
  const near = risk.limits.filter((l) => l.state !== 'ok');
  const heavy = [...risk.deployments].sort((x, y) => y.var_share - x.var_share)[0];
  const day = b.today === 0 ? 'was flat' : `${b.today > 0 ? 'made' : 'lost'} ${inr(Math.abs(b.today))}`;
  return {
    line: `The book ${day} in the last session.${risk.enough_history ? ` On one day in twenty it could lose more than ${inr(b.var95)}.` : ''} ${
      near.length ? `Look at this: ${near[0].name.toLowerCase()} is ${near[0].state === 'over' ? 'past' : 'close to'} its limit.` : 'No limit is close.'
    }`,
    tone: near.some((l) => l.state === 'over') ? 'warn' : undefined,
    spark: b.curve.map((point) => point[1]),
    notes: [
      { label: 'Last session', value: pct(b.today_pct, 2, true), tone: b.today >= 0 ? 'up' : 'down' },
      ...(risk.enough_history ? [{ label: 'Bad day (VaR)', value: inr(b.var95), title: 'Lost or worse on one day in twenty' }] : []),
      { label: 'Invested', value: pct(b.exposure, 0) },
      { label: 'Below its high', value: pct(b.drawdown.now, 1) },
    ],
    tips: [
      ...(worst ? [`The worst case I tested is "${worst.label}": ${inr(worst.loss)}, ${pct(worst.share, 1)} of the book.`] : []),
      ...(heavy && risk.enough_history ? [`"${heavy.title}" carries the most risk, ${pct(heavy.var_share, 0)} of it.`] : []),
      ...(risk.sectors[0] ? [`${pct(risk.sectors[0].share, 0)} of what is invested sits in ${risk.sectors[0].sector}.`] : []),
    ],
    facts: risk.deployments.filter((d) => !d.flat).map((d) => `${d.title}: ${inr(d.equity)}, made ${pct(d.made_pct, 1, true)}, ${pct(d.var_share, 0)} of the risk`).join('\n'),
  };
}

/** What the figures cannot see, said before they are read. Nothing when all is in order. */
function Caveats({ risk }: { risk: RiskBook }) {
  const flat = risk.deployments.filter((d) => d.flat);
  const flatShare = flat.reduce((sum, d) => sum + d.capital_share, 0);
  const lines: string[] = [];
  if (!risk.enough_history) {
    lines.push(`Only ${risk.history_days} days of prices are held for these names, so no value at risk is given: fewer than 60 days is a guess.`);
  }
  if (flat.length > 0) {
    lines.push(
      `${flat.length === 1 ? `"${flat[0].title}" holds` : `${flat.length} books hold`} nothing yet (${pct(flatShare, 0)} of the money), so they add no risk and are left out of the lists.`
    );
  }
  for (const d of risk.deployments.filter((x) => x.gap)) {
    const g = d.gap!;
    lines.push(
      g.notional > 0
        ? `"${d.title}" trades only overnight. It is in these figures as it has been run: in position on ${g.nights_held} of the last ${g.nights} nights. ` +
            (g.holds_tonight ? `It holds ${lakh(g.held_now)} of the future tonight.` : 'It holds nothing tonight.')
        : `"${d.title}" cannot buy one lot of the future with its money, so it carries no risk.`
    );
  }
  if (risk.book.coverage < 0.999) {
    lines.push(`${pct(1 - risk.book.coverage, 0)} of the holdings by value lack a full year of prices; those names count as flat on the days they are missing.`);
  }
  if (lines.length === 0) return null;
  return (
    <div className="rk-note tfine" role="note">
      {lines.map((line) => (
        <div key={line}>{line}</div>
      ))}
    </div>
  );
}

function Overview({ risk }: { risk: RiskBook }) {
  const b = risk.book;
  const historical = risk.var.methods[0];
  return (
    <>
      <section className="rk-tiles" aria-label="The book in one line">
        <div className="rk-tile">
          <span>Equity</span>
          <b>{lakh(b.equity)}</b>
          <span>on {lakh(b.capital)} put in{b.moved ? ` (${b.moved > 0 ? 'with' : 'after'} ${lakh(Math.abs(b.moved))} ${b.moved > 0 ? 'added' : 'withdrawn'})` : ''} · {b.deployments} deployment{b.deployments === 1 ? '' : 's'}</span>
        </div>
        <div className="rk-tile">
          <span>Last session{risk.as_of ? `, ${risk.as_of}` : ''}</span>
          <b className={b.today > 0 ? 'rk-up' : b.today < 0 ? 'rk-down' : ''}>{signedInr(b.today)}</b>
          <span>{pct(b.today_pct, 2, true)} · since start {signedInr(b.since_start)} ({pct(b.since_start_pct, 2, true)})</span>
        </div>
        <div className="rk-tile">
          <span>VaR, 1 day, 95%</span>
          <b>{risk.enough_history ? inr(b.var95) : '—'}</b>
          <span>{risk.enough_history ? `${pct(b.var95_pct, 2)} of equity` : 'not enough history'}</span>
        </div>
        <div className="rk-tile">
          <span>Expected shortfall, 95%</span>
          <b>{risk.enough_history ? inr(b.es95) : '—'}</b>
          <span>average loss on the worst 1 day in 20</span>
        </div>
        <div className="rk-tile">
          <span>Invested</span>
          <b>{pct(b.exposure, 1)}</b>
          <span>{lakh(b.invested)} in {b.names} names · {lakh(b.cash)} cash</span>
        </div>
        <div className="rk-tile">
          <span>Drawdown now</span>
          <b>{pct(b.drawdown.now, 1)}</b>
          <span>deepest so far {pct(b.drawdown.deepest, 1)}{b.drawdown.deepest_day ? ` on ${b.drawdown.deepest_day}` : ''}</span>
        </div>
      </section>

      {risk.enough_history && historical && (
        <div className="rk-row">
          <section className="rk-card wide">
            <h3 className="rk-h">Value at risk<Info>Today&rsquo;s holdings run through the last {risk.history_days} trading days. Each bar is how many of those days would have ended in that range.</Info></h3>
            <Histogram risk={risk} />
            <div className="rk-legend">
              <span className="rk-key"><span className="rk-dot" style={{ background: 'var(--rk-1)' }} />Days inside the 95% range</span>
              <span className="rk-key"><span className="rk-dot" style={{ background: 'var(--rk-loss)' }} />Days beyond it</span>
              {risk.var.worst_day && (
                <span>Worst of the {risk.history_days}: {inr(risk.var.worst_day.pnl)} ({pct(risk.var.worst_day.pct, 2)}) on {risk.var.worst_day.day}</span>
              )}
            </div>
          </section>

          <section className="rk-card narrow">
            <h3 className="rk-h">The same question, three ways<Info>When the methods disagree, the largest is the one to plan around.</Info></h3>
            <div className="rk-scroll">
              <table className="rk-table">
                <thead>
                  <tr><th scope="col">One day</th><th scope="col">95% VaR</th><th scope="col">99% VaR</th><th scope="col">Shortfall 95%</th></tr>
                </thead>
                <tbody className="rk-num">
                  {risk.var.methods.map((m) => (
                    <tr key={m.method}><td>{m.label}</td><td>{inr(m.var95)}</td><td>{inr(m.var99)}</td><td>{inr(m.es95)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            {b.deployments > 1 && (
              <div className="rk-call">
                <Stat
                  label="Saved by holding them together"
                  value={inr(Math.max(0, b.diversification))}
                  tone="up"
                  sub={`${inr(b.standalone_sum)} apart → ${inr(b.var95)} as one book`}
                  info="The deployments' own VaRs added up, against the VaR of the book as one. The book's is smaller because they do not all lose on the same days."
                />
              </div>
            )}
            <div className="rk-foot"><Info>VaR is the loss to expect to exceed on one day in twenty. It says nothing about how bad that day gets; the shortfall column does.</Info></div>
          </section>
        </div>
      )}

      {risk.deployments.filter((d) => d.gap && d.gap.notional > 0).map((d) => (
        <GapCard key={d.id} deployment={d} risk={risk} />
      ))}

      <div className="rk-row">
        <RiskShare risk={risk} />
        <section className="rk-card narrow rk-tall">
          <h3 className="rk-h">Where the money is<Info>All {lakh(b.equity)}: what is in shares, what is in cash, and which books hold the shares. Books that have not traded yet are all cash.</Info></h3>
          <div className="rk-split" role="img" aria-label={`Invested ${pct(b.exposure, 0)}, cash ${pct(1 - b.exposure, 0)}`}>
            <div style={{ flex: Math.max(0.02, b.exposure) }} data-part="in" />
            <div style={{ flex: Math.max(0.02, 1 - b.exposure) }} />
          </div>
          <div className="rk-trio">
            <Stat label="Invested" value={pct(b.exposure, 0)} sub={lakh(b.invested)} />
            <Stat label="Cash" value={pct(1 - b.exposure, 0)} sub={lakh(b.cash)} />
          </div>
          <div className="rk-facts">
            {[...risk.deployments].sort((one, two) => two.invested - one.invested).filter((d) => d.invested > 0).slice(0, 8).map((d) => (
              <div key={d.id} title={plainTitle(d.title)}><span>{plainTitle(d.title)}</span><b className="rk-num">{lakh(d.invested)}</b></div>
            ))}
          </div>
          <div className="rk-facts">
            <div><span>Names held</span><b className="rk-num">{b.names}</b></div>
            <div><span>Held by more than one book</span><b className="rk-num">{b.shared_names}</b></div>
            <div><span>Largest name</span><b className="rk-num">{risk.names[0] ? `${risk.names[0].symbol} · ${pct(risk.names[0].share, 1)}` : '—'}</b></div>
          </div>
        </section>
      </div>

      <section className="rk-card">
        <h3 className="rk-h">Limits and headroom<Info>Every limit, how much of it is used, and what happens when it is reached. {risk.watch_note}</Info></h3>
        <div className="rk-scroll">
          <table className="rk-table" style={{ minWidth: 760 }}>
            <thead>
              <tr><th scope="col">Limit</th><th scope="col" className="l" style={{ width: '24%' }}>Used</th><th scope="col">Now</th><th scope="col">Limit</th><th scope="col" className="l">State</th><th scope="col" className="l">When reached</th></tr>
            </thead>
            <tbody>
              {[...risk.limits].sort((one, two) => two.used - one.used).map((row) => (
                <tr key={row.name}>
                  <td className="name" title={row.name}>{row.name} <span className="rk-fine">· {row.kind === 'watch' ? 'watch' : 'kill switch'}</span></td>
                  <td className="l"><div className="rk-meter" data-state={row.state}><div style={{ width: `${Math.min(1, row.used) * 100}%` }} /></div></td>
                  <td className="rk-num">{row.unit === 'INR' ? inr(row.now) : `${row.now.toFixed(2)}%`}</td>
                  <td className="rk-num">{row.unit === 'INR' ? inr(row.limit) : `${row.limit.toFixed(2)}%`}</td>
                  <td className="l"><span className="rk-pill" data-state={row.state}><span aria-hidden="true">{row.state === 'ok' ? '●' : '▲'}</span>{STATE_LABEL[row.state]}, {pct(row.used, 0)}</span></td>
                  <td className="l rk-fine">{row.when}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

/** Money beside risk, the riskiest first: a blue bar past its grey one carries more than its size. */
function RiskShare({ risk }: { risk: RiskBook }) {
  const share = (d: RiskDeployment) => (risk.enough_history ? d.var_share : d.capital_share);
  const held = risk.deployments.filter((d) => !d.flat).sort((a, b) => share(b) - share(a));
  const top = Math.max(0.01, ...held.flatMap((d) => [d.var_share, d.capital_share]));
  const money = held.reduce((sum, d) => sum + d.capital_share, 0);
  const wide = (value: number) => ({ width: `${(Math.max(0, value) / top) * 100}%` });
  return (
    <section className="rk-card wide rk-tall">
      <h3 className="rk-h">Where the risk is<Info>Each book&rsquo;s share of the value at risk beside its share of the money, the riskiest first. The rupees are what it adds to the book&rsquo;s VaR; they sum to the total. A book that holds nothing adds none and is left out.</Info></h3>
      {risk.enough_history && held.length > 1 && (
        <p className="rk-lead">
          The top {Math.min(3, held.length)} carry <b>{pct(held.slice(0, 3).reduce((sum, d) => sum + d.var_share, 0), 0)}</b> of the risk. All {held.length} together use {pct(money, 0)} of the money.
        </p>
      )}
      <div className="rk-legend">
        <span className="rk-key"><span className="rk-dot" style={{ background: 'var(--rk-1)' }} />Share of the risk</span>
        <span className="rk-key"><span className="rk-dot" style={{ background: 'var(--rk-quiet)' }} />Share of the money</span>
      </div>
      <div className="rk-rows">
        {held.map((d) => (
          <div className="rk-share" key={d.id}>
            <span title={plainTitle(d.title)}>{plainTitle(d.title)}</span>
            <span className="rk-share-bars" aria-hidden="true"><i style={wide(risk.enough_history ? d.var_share : 0)} /><i style={wide(d.capital_share)} /></span>
            <b className="rk-num">{risk.enough_history ? pct(d.var_share, 0) : '—'}</b>
            <span className="rk-num rk-fine">{pct(d.capital_share, 0)} of money</span>
            <span className="rk-num">{risk.enough_history ? inr(d.var_component) : '—'}</span>
          </div>
        ))}
        {held.length === 0 && <p className="rk-fine">Nothing is held.</p>}
      </div>
    </section>
  );
}

/** The overnight future: what one night in position can cost (ADR-072). */
function GapCard({ deployment, risk }: { deployment: RiskDeployment; risk: RiskBook }) {
  const g = deployment.gap!;
  const dailyLoss = risk.limits.find((row) => row.name === 'Loss today');
  const over = dailyLoss && g.enough && g.var95_when_held > dailyLoss.limit;
  return (
    <section className="rk-card">
      <h3 className="rk-h">Gap risk: the overnight future<Info>{deployment.title}. It buys {g.lots} lot{g.lots === 1 ? '' : 's'} of {g.contract} ({g.lot_size} units a lot, {lakh(g.notional)}) at the close on a signal day and sells at the next open. Whatever the market does in between, it takes in full.</Info></h3>
      <div className="rk-tiles">
        <div className="rk-tile">
          <span>Tonight</span>
          <b>{g.holds_tonight ? lakh(g.held_now) : 'Not held'}</b>
          <span>{g.holds_tonight ? 'in position until the open' : 'no signal on the last close'}</span>
        </div>
        <div className="rk-tile">
          <span>VaR on a night it holds, 95%</span>
          <b>{g.enough ? inr(g.var95_when_held) : '—'}</b>
          <span>{g.enough ? `from the ${g.nights_held} nights it held, of the last ${g.nights}` : `only ${g.nights_held} nights held: too few`}</span>
        </div>
        <div className="rk-tile">
          <span>Expected shortfall on such a night</span>
          <b>{g.enough ? inr(g.es95_when_held) : '—'}</b>
          <span>average of its worst 1 night in 20</span>
        </div>
        <div className="rk-tile">
          <span>Worst night it held, last year</span>
          <b>{g.worst_night ? inr(g.worst_night.pnl) : '—'}</b>
          <span>{g.worst_night ? `the open of ${g.worst_night.day}` : 'no losing night'}</span>
        </div>
        <div className="rk-tile">
          <span>Worst gap on record</span>
          <b>{g.worst_ever ? inr(g.worst_ever.pnl) : '—'}</b>
          <span>{g.worst_ever ? `${pct(g.worst_ever.gap, 1)} at the open of ${g.worst_ever.day}, at today's size` : ''}</span>
        </div>
        <div className="rk-tile">
          <span>VaR as it is run, 95%</span>
          <b>{deployment.var95 === null ? '—' : inr(deployment.var95)}</b>
          <span>counting the {pct(1 - g.held_share, 0)} of nights it sits out</span>
        </div>
      </div>
      {over && dailyLoss && (
        <div className="rk-call">
          <span className="ui-chip down">Gap beyond the daily loss limit</span>
          <Info>
            A 1-in-20 overnight gap costs {inr(g.var95_when_held)}; the kill switch&rsquo;s daily loss limit
            is {inr(dailyLoss.limit)}. The switch would trip after the open, with the loss already taken.
          </Info>
        </div>
      )}
      <div className="rk-foot"><Info>The book&rsquo;s VaR above counts this deployment as it is run, so a quiet night and a signal night are averaged. On a signal night, read the &ldquo;night it holds&rdquo; figure. A gap cannot be stopped out: there is no trading between the close and the open.</Info></div>
    </section>
  );
}

function Histogram({ risk }: { risk: RiskBook }) {
  const bins = risk.var.histogram;
  const most = Math.max(1, ...bins.map((bin) => bin.days));
  const left = 40;
  const width = 500;
  const base = 180;
  const tall = 150;
  const low = bins[0]?.from ?? -1;
  const high = bins[bins.length - 1]?.to ?? 1;
  const x = (value: number) => left + ((value - low) / (high - low)) * width;
  const step = width / Math.max(1, bins.length);
  const var95 = -risk.book.var95_pct * 100;
  const var99 = risk.book.equity > 0 ? (-risk.book.var99 / risk.book.equity) * 100 : 0;
  const label = `One-day profit and loss of today's holdings over ${risk.history_days} days, as a share of equity. 95% VaR is ${var95.toFixed(2)}%, 99% VaR is ${var99.toFixed(2)}%.`;
  return (
    <svg viewBox="0 0 560 232" role="img" aria-label={label}>
      <line className="axis" x1={left} y1={base} x2={left + width} y2={base} />
      <line className="grid" x1={left} y1={base - tall / 2} x2={left + width} y2={base - tall / 2} />
      <line className="grid" x1={left} y1={base - tall} x2={left + width} y2={base - tall} />
      <text x={left - 6} y={base + 4} textAnchor="end">0</text>
      <text x={left - 6} y={base - tall / 2 + 4} textAnchor="end">{Math.round(most / 2)}</text>
      <text x={left - 6} y={base - tall + 4} textAnchor="end">{most}</text>
      {bins.map((bin, i) => {
        const height = (bin.days / most) * tall;
        const beyond = bin.to <= var95;
        return (
          <rect key={bin.from} x={left + i * step + 2} y={base - height} width={Math.max(1, step - 4)} height={height} rx={Math.min(3, height / 2)} fill={beyond ? 'var(--rk-loss)' : 'var(--rk-1)'}>
            <title>{`${axisPct(bin.from)} to ${axisPct(bin.to)}: ${bin.days} day${bin.days === 1 ? '' : 's'}`}</title>
          </rect>
        );
      })}
      {var95 > low && (
        <>
          <line x1={x(var95)} y1={20} x2={x(var95)} y2={base} stroke="var(--ink)" strokeWidth={2} strokeDasharray="4 4" />
          <text className="strong" x={x(var95) + 6} y={28}>95% VaR {axisPct(var95)}</text>
        </>
      )}
      {var99 > low && var99 < var95 && (
        <>
          <line x1={x(var99)} y1={52} x2={x(var99)} y2={base} stroke="var(--ink-3)" strokeWidth={2} strokeDasharray="2 4" />
          <text x={Math.max(left, x(var99) - 4)} y={46} textAnchor={x(var99) > left + 90 ? 'end' : 'start'}>99% VaR {axisPct(var99)}</text>
        </>
      )}
      <text x={left} y={base + 18} textAnchor="middle">{axisPct(low)}</text>
      <text x={x(0)} y={base + 18} textAnchor="middle">0</text>
      <text x={left + width} y={base + 18} textAnchor="middle">+{high.toFixed(2)}%</text>
      <text x={left + width / 2} y={base + 44} textAnchor="middle">One day&rsquo;s profit or loss, % of the book&rsquo;s equity</text>
    </svg>
  );
}

function Performance({ risk, onReport }: { risk: RiskBook; onReport?: (deploymentId: string) => void }) {
  const [picked, setPicked] = useState(risk.deployments.find((d) => !d.flat)?.id ?? risk.deployments[0]?.id ?? '');
  const chosen = risk.deployments.find((d) => d.id === picked) ?? risk.deployments[0];
  const b = risk.book;

  return (
    <>
      <section className="rk-card">
        <h3 className="rk-h">Every deployment<Info>One row each. Click a row to draw it in the chart below{onReport ? '; its name opens the full report' : ''}. Put in: Starting capital plus deposits, less withdrawals. Since start: Rupees made, and the time-weighted return: adding or withdrawing money changes neither. Book VaR without it: The book&apos;s VaR if this deployment were stopped.</Info></h3>
        <div className="rk-scroll">
          <table className="rk-table" style={{ minWidth: 1240 }}>
            <thead>
              <tr>
                <th scope="col">Deployment</th><th scope="col">Put in</th><th scope="col">Equity</th><th scope="col">Since start</th><th scope="col">Last session</th>
                <th scope="col">Volatility, a year</th><th scope="col">VaR 95%, 1 day</th><th scope="col">Book VaR without it</th><th scope="col">Beta to Nifty</th><th scope="col">Drawdown now</th><th scope="col">Worst in backtest</th><th scope="col">Days live</th><th scope="col">Positions</th>
              </tr>
            </thead>
            <tbody className="rk-num">
              {risk.deployments.map((d) => (
                <tr key={d.id} className="pick" aria-selected={d.id === chosen?.id} tabIndex={0} onClick={() => setPicked(d.id)} onKeyDown={(event) => event.key === 'Enter' && setPicked(d.id)}>
                  <td className="name" title={d.title}>
                    <span className="rk-dot" style={{ display: 'inline-block', marginRight: 8, background: colourOf(d.slot) }} />
                    {onReport && d.days_live > 0 ? (
                      <button type="button" className="rk-link" onClick={(event) => { event.stopPropagation(); onReport(d.id); }}>{d.title}</button>
                    ) : d.title}
                  </td>
                  <td title={d.moved ? `${lakh(d.starting_capital)} at the start, ${d.moved > 0 ? '+' : '−'}${lakh(Math.abs(d.moved))} moved since` : undefined}>{lakh(d.capital)}</td>
                  <td>{lakh(d.equity)}</td>
                  <td>{signedInr(d.made)} ({pct(d.made_pct, 2, true)})</td>
                  <td>{signedInr(d.today)}</td>
                  <td>{d.flat ? '—' : pct(d.volatility, 0)}</td>
                  <td>{d.flat || d.var95 === null ? '—' : inr(d.var95)}</td>
                  <td>{d.var_without === null ? '—' : inr(d.var_without)}</td>
                  <td>{d.beta === null ? '—' : d.beta.toFixed(2)}</td>
                  <td>{pct(d.drawdown_now, 1)}</td>
                  <td>{pct(d.backtest_worst_drawdown, 0)}</td>
                  <td>{d.days_live}</td>
                  <td>{d.gap ? (d.gap.holds_tonight ? `${d.gap.lots} lot` : 'none tonight') : d.positions}</td>
                </tr>
              ))}
              <tr style={{ fontWeight: 600 }}>
                <td>The book</td><td>{lakh(b.capital)}</td><td>{lakh(b.equity)}</td><td>{signedInr(b.since_start)} ({pct(b.since_start_pct, 2, true)})</td><td>{signedInr(b.today)}</td>
                <td>{pct(b.volatility, 1)}</td><td>{risk.enough_history ? inr(b.var95) : '—'}</td><td>—</td><td>{b.beta === null ? '—' : b.beta.toFixed(2)}</td><td>{pct(b.drawdown.now, 1)}</td><td>—</td><td>{b.curve.length}</td><td>{b.names}</td>
              </tr>
            </tbody>
          </table>
        </div>
        {risk.stopped.length > 0 && (
          <>
            <h3 style={{ marginTop: 20 }}>Stopped</h3>
            <div className="rk-foot"><Info>No longer trading, so in none of the figures on these pages. Kept here with what each made.</Info></div>
            <div className="rk-scroll">
              <table className="rk-table">
                <thead><tr><th scope="col">Deployment</th><th scope="col">Put in</th><th scope="col">Ended at</th><th scope="col">Made</th><th scope="col">Days live</th><th scope="col">Last day</th></tr></thead>
                <tbody className="rk-num">
                  {risk.stopped.map((d) => (
                    <tr key={d.id}>
                      <td className="name" title={d.title}><span className="rk-dot" style={{ display: 'inline-block', marginRight: 8, background: colourOf(d.slot) }} />{d.title}</td>
                      <td>{lakh(d.capital)}</td><td>{lakh(d.equity)}</td><td>{signedInr(d.made)} ({pct(d.made_pct, 2, true)})</td><td>{d.days_live}</td><td>{d.last_day ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        <div className="rk-foot"><Info>&ldquo;Book VaR without it&rdquo; is the whole book&rsquo;s VaR if that deployment were stopped today: lower than the book&rsquo;s means it adds risk, higher means it offsets some. The book&rsquo;s VaR is less than the sum of the rows when the deployments do not all lose on the same days. Volatility and VaR come from today&rsquo;s holdings over the last {risk.history_days} days, not from the deployment&rsquo;s own short record.</Info></div>
      </section>

      <div className="rk-row">
        <section className="rk-card wide rk-tall">
          <h3 className="rk-h">Live against its backtest<Info>The shaded band is where its backtest says equity should be after this many days, nine times in ten. A line that leaves the band is not behaving as tested. Deposits and withdrawals are taken out of the line, as the backtest has none.</Info></h3>
          <select className="rk-pick" aria-label="Book on the chart" value={chosen?.id} onChange={(event) => setPicked(event.target.value)}>
            {risk.deployments.map((d) => <option key={d.id} value={d.id}>{plainTitle(d.title)}</option>)}
          </select>
          {chosen && <Band deployment={chosen} colour={colourOf(chosen.slot)} />}
        </section>
        <Behaving deployments={risk.deployments} picked={chosen?.id ?? ''} onPick={setPicked} />
      </div>

      <div className="rk-row">
        <BookPath risk={risk} />
        <WhoMade risk={risk} onPick={setPicked} picked={chosen?.id ?? ''} />
      </div>
    </>
  );
}

/** Each book's return on the range its backtest allows, one row each. A press charts it. */
function Behaving({ deployments, picked, onPick }: { deployments: RiskDeployment[]; picked: string; onPick: (id: string) => void }) {
  const tested = deployments.filter((d) => d.against_backtest.band.length > 1);
  const untested = deployments.filter((d) => d.against_backtest.band.length <= 1);
  const rows = tested.map((d) => {
    const band = d.against_backtest.band[d.against_backtest.band.length - 1];
    return { d, low: band.low - 100, high: band.high - 100, mid: band.mid - 100, got: d.since_start * 100 };
  });
  const reach = Math.max(1, ...rows.flatMap((r) => [Math.abs(r.low), Math.abs(r.high), Math.abs(r.got)])) * 1.04;
  const x = (value: number) => `${50 + (value / reach) * 50}%`;
  const outside = rows.filter((r) => r.d.against_backtest.verdict === 'below').length;
  return (
    <section className="rk-card narrow rk-tall">
      <h3 className="rk-h">Is each one behaving as tested?<Info>The bar is where its backtest puts the return after the same number of days, nine times in ten; the tick is the middle. The dot is what it made. A book is judged only after 20 days: before that, almost any path is inside the bar.</Info></h3>
      <p className="rk-lead" data-tone={outside ? 'down' : 'up'}>
        {rows.length === 0 ? 'No book here has a stored backtest to compare with.' : outside ? `${outside} of ${rows.length} is below its range` : `All ${rows.length} with a backtest are where it says they should be`}
      </p>
      <div className="rk-rows">
        {rows.map(({ d, low, high, mid, got }) => (
          <button type="button" key={d.id} className="rk-range" aria-pressed={d.id === picked} onClick={() => onPick(d.id)} title={`${VERDICT[d.against_backtest.verdict]}: ${low.toFixed(1)}% to ${high.toFixed(1)}%, middle ${mid.toFixed(1)}%`}>
            <span className="rk-range-name">{plainTitle(d.title)}</span>
            <b className="rk-num">{pct(d.since_start, 1, true)}</b>
            <span className="rk-range-track" aria-hidden="true">
              <i className="zero" />
              <i className="span" style={{ left: x(low), right: `calc(100% - ${x(high)})` }} />
              <i className="mid" style={{ left: x(mid) }} />
              <i className="dot" data-verdict={d.against_backtest.verdict} style={{ left: x(got) }} />
            </span>
            <span className="rk-fine">{VERDICT[d.against_backtest.verdict]} · day {d.days_live}</span>
          </button>
        ))}
      </div>
      {untested.length > 0 && rows.length > 0 && (
        <details className="rk-more">
          <summary>{untested.length} more without a stored backtest</summary>
          {untested.map((d) => (
            <button type="button" key={d.id} aria-pressed={d.id === picked} onClick={() => onPick(d.id)}>
              <span>{plainTitle(d.title)}</span>
              <b className="rk-num">{pct(d.since_start, 1, true)}</b>
            </button>
          ))}
        </details>
      )}
    </section>
  );
}

/** The whole book over time: what it is worth, or how far it is below its best. */
function BookPath({ risk }: { risk: RiskBook }) {
  const [show, setShow] = useState<'below' | 'value'>('below');
  const { path, now, deepest, deepest_day } = risk.book.drawdown;
  const main = useMemo(
    () =>
      show === 'below'
        ? { name: 'Below its best', points: toPoints(path.map(([day]) => day), path.map(([, value]) => value * 100)), show: axisPct }
        : { name: 'Value', points: toPoints(risk.book.curve.map(([day]) => day), risk.book.curve.map(([, value]) => value)), show: lakh },
    [show, path, risk.book.curve],
  );
  return (
    <section className="rk-card wide rk-tall">
      <div className="rk-top">
        <h3 className="rk-h">The book over time<Info>Below its best: how far the whole book&rsquo;s return sits under its high so far, with deposits and withdrawals taken out; zero is a new high. Value: what it is worth, so money added shows as a step up. Drag across the chart to look closer.</Info></h3>
        <Seg label="Show" value={show} options={[['below', 'Below its best'], ['value', 'Value']]} onChange={setShow} />
      </div>
      <div className="rk-trio">
        <Stat label="Now" value={pct(now, 1)} tone={now < 0 ? 'down' : ''} />
        <Stat label="Deepest" value={pct(deepest, 1)} sub={deepest_day ?? undefined} />
        <Stat label="Since start" value={signedInr(risk.book.since_start)} tone={risk.book.since_start < 0 ? 'down' : 'up'} sub={pct(risk.book.since_start_pct, 2, true)} />
      </div>
      <TimeChart main={main} from={0} height={330} />
    </section>
  );
}

/** Who made and who lost, best first, for the last session or since each started. */
function WhoMade({ risk, picked, onPick }: { risk: RiskBook; picked: string; onPick: (id: string) => void }) {
  const [over, setOver] = useState<'today' | 'made'>('today');
  const rows = [...risk.deployments].filter((d) => d[over] !== 0).sort((a, b) => b[over] - a[over]);
  const biggest = Math.max(1, ...rows.map((d) => Math.abs(d[over])));
  const total = rows.reduce((sum, d) => sum + d[over], 0);
  const up = rows.filter((d) => d[over] > 0).length;
  const words = [up && `${up} made money`, rows.length > up && `${rows.length - up} lost`].filter(Boolean).join(', ');
  return (
    <section className="rk-card narrow rk-tall">
      <div className="rk-top">
        <h3 className="rk-h">Who made and lost money<Info>Each book&rsquo;s profit or loss, not counting money added or withdrawn. Last session is {risk.as_of ?? 'the latest close'}.</Info></h3>
        <Seg label="Over" value={over} options={[['today', 'Last session'], ['made', 'Since start']]} onChange={setOver} />
      </div>
      <p className="rk-lead" data-tone={total < 0 ? 'down' : 'up'}><b>{signedInr(total)}</b> {words}</p>
      <div className="rk-rows">
        {rows.map((d) => (
          <button type="button" key={d.id} className="rk-gain" aria-pressed={d.id === picked} onClick={() => onPick(d.id)} title={plainTitle(d.title)}>
            <span>{plainTitle(d.title)}</span>
            <i aria-hidden="true"><i data-side={d[over] < 0 ? 'down' : 'up'} style={{ width: `${(Math.abs(d[over]) / biggest) * 50}%` }} /></i>
            <b className="rk-num">{signedInr(d[over])}</b>
          </button>
        ))}
        {rows.length === 0 && <p className="rk-fine">Nothing moved.</p>}
      </div>
    </section>
  );
}

function Band({ deployment, colour }: { deployment: RiskDeployment; colour: string }) {
  const { live, band, verdict } = deployment.against_backtest;
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(700);
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    if (!box.current) return undefined;
    const seen = new ResizeObserver(([entry]) => setWidth(Math.max(280, entry.contentRect.width)));
    seen.observe(box.current);
    return () => seen.disconnect();
  }, []);
  const height = 420;
  const floor = height - 28;
  if (live.length < 2) return <p className="rk-fine">This book has no trading days yet, so there is nothing to draw.</p>;

  const values = [...live.map((p) => p.value), ...band.flatMap((p) => [p.low, p.high])];
  const ticks = niceTicks(Math.min(...values, 99) - 100, Math.max(...values, 101) - 100, 5);
  const last = Math.max(1, live[live.length - 1].day, band[band.length - 1]?.day ?? 1);
  const x = (day: number) => 8 + (day / last) * (width - 72);
  const y = (value: number) => 10 + (1 - (value - 100 - ticks[0]) / (ticks[ticks.length - 1] - ticks[0])) * (floor - 10);
  const area = band.length > 1 ? [...band.map((p) => `${x(p.day)},${y(p.high)}`), ...[...band].reverse().map((p) => `${x(p.day)},${y(p.low)}`)].join(' ') : '';
  const here = live[at === null ? live.length - 1 : Math.min(at, live.length - 1)];
  const then = [...band].reverse().find((p) => p.day <= here.day);
  const from100 = (value: number) => pct((value - 100) / 100, 1, true);
  return (
    <>
      <div className="rk-trio">
        <Stat label={at === null ? `Now, day ${here.day}` : `Day ${here.day}`} value={from100(here.value)} tone={here.value < 100 ? 'down' : 'up'} />
        <Stat label="Backtest, middle" value={then ? from100(then.mid) : '—'} sub={then ? undefined : 'no backtest stored'} />
        <Stat label="Backtest, 9 times in 10" value={then ? `${from100(then.low)} to ${from100(then.high)}` : '—'} sub={at === null ? VERDICT[verdict] : undefined} />
      </div>
      <div
        ref={box}
        className="rk-band"
        tabIndex={0}
        role="img"
        aria-label={`${deployment.title}, day ${here.day}: ${from100(here.value)}. ${VERDICT[verdict]}. Left and right arrows step through the days.`}
        onPointerMove={(event) => {
          const left = box.current?.getBoundingClientRect().left ?? 0;
          setAt(Math.max(0, Math.min(live.length - 1, Math.round(((event.clientX - left - 8) / (width - 72)) * last))));
        }}
        onPointerLeave={() => setAt(null)}
        onKeyDown={(event) => {
          const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
          if (!step) return;
          event.preventDefault();
          setAt(Math.max(0, Math.min(live.length - 1, (at ?? live.length - 1) + step)));
        }}
      >
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
          {ticks.map((tick) => (
            <g key={tick}>
              <line className={tick === 0 ? 'axis' : 'grid'} x1={8} y1={y(tick + 100)} x2={width - 64} y2={y(tick + 100)} />
              <text x={width - 56} y={y(tick + 100) + 4}>{tick > 0 ? '+' : tick < 0 ? '−' : ''}{Math.abs(tick)}%</text>
            </g>
          ))}
          {area && <polygon points={area} fill={colour} fillOpacity={0.13} />}
          {band.length > 1 && <polyline points={band.map((p) => `${x(p.day)},${y(p.mid)}`).join(' ')} fill="none" stroke="var(--ink-3)" strokeWidth={2} strokeDasharray="5 5" />}
          <polyline points={live.map((p) => `${x(p.day)},${y(p.value)}`).join(' ')} fill="none" stroke={colour} strokeWidth={2.4} strokeLinejoin="round" strokeLinecap="round" />
          {at !== null && <line className="axis" x1={x(here.day)} x2={x(here.day)} y1={10} y2={floor} />}
          <circle cx={x(here.day)} cy={y(here.value)} r={5} fill={colour} stroke="var(--surface)" strokeWidth={2} />
          {[0, Math.round(last / 2), last].map((day) => (
            <text key={day} x={x(day)} y={height - 6} textAnchor={day === 0 ? 'start' : 'middle'}>{day === 0 ? 'Start' : `Day ${day}`}</text>
          ))}
        </svg>
      </div>
    </>
  );
}

function Stress({ risk }: { risk: RiskBook }) {
  const b = risk.book;
  const worst = Math.max(0.0001, ...risk.stress.map((row) => Math.abs(row.share)));
  const watchDrawdown = risk.limits.find((row) => row.name === 'Book drawdown');
  const limitShare = watchDrawdown ? watchDrawdown.limit / 100 : null;
  const scale = Math.max(worst, limitShare ?? 0) * 1.05;
  const topSector = Math.max(0.0001, ...risk.sectors.map((row) => row.share));
  const sectorLimit = risk.limits.find((row) => row.name.startsWith('Largest sector'));
  const sectorScale = Math.max(topSector, sectorLimit ? sectorLimit.limit / 100 : 0) * 1.05;
  const band = (value: number | null) => (value === null ? 0 : value >= 0.8 ? 4 : value >= 0.6 ? 3 : value >= 0.45 ? 2 : 1);
  const crossing = limitShare === null ? [] : risk.stress.filter((row) => Math.abs(row.share) >= limitShare);
  // The books that hold something: a row of dashes for each empty one hid the rest.
  const pairs = risk.correlation.ids
    .map((id, i) => ({ i, title: plainTitle(risk.correlation.titles[i]), held: risk.deployments.some((d) => d.id === id && !d.flat) }))
    .filter((row) => row.held && risk.correlation.matrix[row.i].some((value, j) => j !== row.i && value !== null))
    .slice(0, 14);

  return (
    <>
      <section className="rk-card">
        <h3 className="rk-h">If it happened tomorrow<Info>Today&rsquo;s holdings put through bad days. VaR describes an ordinary bad day; these are the days it does not cover.
          {limitShare !== null && ` The marker is the ${watchDrawdown?.limit}% drawdown watch level for the book.`}</Info></h3>
        <div className="rk-bars">
          {risk.stress.map((row) => (
            <div className="rk-bar-row" key={row.key}>
              <div className="rk-bar-name" style={{ flexBasis: 300 }} title={`${row.label} (${row.note})`}>{row.label} <span className="rk-fine">· {row.note}</span></div>
              <div className="rk-bar-track">
                <div className="rk-bar" style={{ width: `${(Math.abs(row.share) / scale) * 100}%`, background: 'var(--rk-loss)' }} title={`${inr(row.loss)}, ${pct(row.share, 2)} of equity`} />
                {limitShare !== null && <div className="rk-mark" style={{ left: `${(limitShare / scale) * 100}%` }} title={`Book drawdown watch level, ${watchDrawdown?.limit}%`} />}
              </div>
              <div className="rk-bar-value">{inr(row.loss)} · {pct(row.share, 2)}</div>
            </div>
          ))}
        </div>
        <div className="rk-legend" style={{ marginTop: 16 }}>
          <span className="rk-key"><span className="rk-dot" style={{ background: 'var(--rk-loss)' }} />Loss, % of the book&rsquo;s equity</span>
          {limitShare !== null && <span className="rk-key"><span style={{ width: 2, height: 14, background: 'var(--ink)' }} />Book drawdown watch level</span>}
          {limitShare !== null && <span>{crossing.length === 0 ? 'No scenario reaches the watch level.' : `${crossing.length} scenario${crossing.length === 1 ? '' : 's'} would pass the watch level.`}</span>}
        </div>
        <div className="rk-foot"><Info>A market fall reaches each holding through its own beta to the Nifty, measured over the last {risk.history_days} days; a holding with no measured beta is taken to fall with the market.</Info></div>
      </section>

      <div className="rk-row">
        <section className="rk-card">
          <h3 className="rk-h">By sector<Info>Share of the {lakh(b.invested)} invested.{sectorLimit ? ` The marker is the ${sectorLimit.limit}% watch level for any one sector.` : ''}</Info></h3>
          <div className="rk-bars">
            {risk.sectors.map((row) => (
              <div className="rk-bar-row" key={row.sector}>
                <div className="rk-bar-name" style={{ flexBasis: 190 }} title={row.sector}>{row.sector}</div>
                <div className="rk-bar-track">
                  <div className="rk-bar" style={{ width: `${(row.share / sectorScale) * 100}%`, background: row.sector === 'Unclassified' ? 'var(--rk-quiet)' : 'var(--rk-1)' }} title={`${row.sector}: ${inr(row.value)}`} />
                  {sectorLimit && <div className="rk-mark" style={{ left: `${(sectorLimit.limit / 100 / sectorScale) * 100}%` }} title={`Sector watch level, ${sectorLimit.limit}%`} />}
                </div>
                <div className="rk-bar-value" style={{ flexBasis: 48 }}>{pct(row.share, 0)}</div>
              </div>
            ))}
            {risk.sectors.length === 0 && <p className="rk-fine">Nothing is invested.</p>}
          </div>
        </section>

        <section className="rk-card">
          <h3 className="rk-h">Largest names<Info>Added up across every deployment that holds them. A name held by two deployments is one bet, not two.</Info></h3>
          <div className="rk-scroll">
            <table className="rk-table">
              <thead><tr><th scope="col">Name</th><th scope="col">Value</th><th scope="col">Of the book</th><th scope="col">Held by</th><th scope="col" className="l">Sector</th></tr></thead>
              <tbody className="rk-num">
                {risk.names.slice(0, 10).map((row) => (
                  <tr key={row.symbol}>
                    <td><a href={`/terminal/company/${encodeURIComponent(row.symbol)}`}>{row.symbol}</a></td>
                    <td>{inr(row.value)}</td>
                    <td>{pct(row.share, 2)}</td>
                    <td>{row.held_by}</td>
                    <td className="l name" style={{ maxWidth: 170 }}>{row.sector}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {risk.names.length === 0 && <p className="rk-fine">Nothing is held.</p>}
        </section>
      </div>

      <div className="rk-row">
        <section className="rk-card wide">
          <h3 className="rk-h">Do the books lose together?<Info>How closely each pair&rsquo;s daily results have moved together over {risk.history_days} days. 1.0 means identical; near zero means unrelated. A pair above 0.8 is close to being one strategy.</Info></h3>
          {pairs.length > 1 ? (
            <>
              <div className="rk-heat" role="img" aria-label={`How alike ${pairs.length} books are, pair by pair.`} style={{ gridTemplateColumns: `minmax(110px, 1.6fr) repeat(${pairs.length}, minmax(0, 1fr))` }}>
                <div />
                {pairs.map((row, n) => (
                  <div className="axis-label top" key={row.i} title={row.title}>{n + 1}</div>
                ))}
                {pairs.map((row, n) => (
                  <div key={row.i} style={{ display: 'contents' }}>
                    <div className="axis-label" title={row.title}><span>{n + 1}. {row.title}</span></div>
                    {pairs.map((column) => {
                      const value = risk.correlation.matrix[row.i][column.i];
                      return (
                        <div className="rk-cell" key={column.i} data-band={row.i === column.i ? 0 : band(value)} title={`${row.title} and ${column.title}: ${value === null ? 'not known' : value.toFixed(2)}`}>
                          {row.i === column.i ? '' : value === null ? '—' : value.toFixed(pairs.length > 8 ? 1 : 2)}
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>
              <div className="rk-legend">
                <span>Less alike</span>
                {[1, 2, 3, 4].map((step) => (
                  <span key={step} className="rk-cell" data-band={step} style={{ width: 28, height: 10, display: 'inline-block' }} />
                ))}
                <span>More alike, 0.8 and up</span>
              </div>
            </>
          ) : (
            <p className="rk-fine">Fewer than two books hold anything, so there is no pair to compare.</p>
          )}
        </section>

        <section className="rk-card narrow">
          <h3 className="rk-h">What this page is telling you<Info>Read from the numbers on this page, in plain words.</Info></h3>
          <Findings risk={risk} crossing={crossing.length} />
          <div className="rk-facts">
            <div><span>Beta of the book to the Nifty</span><b className="rk-num">{b.beta === null ? '—' : b.beta.toFixed(2)}</b></div>
            <div><span>Invested</span><b className="rk-num">{lakh(b.invested)} · {pct(b.exposure, 1)}</b></div>
            <div><span>Cash</span><b className="rk-num">{lakh(b.cash)}</b></div>
            <div><span>Short positions</span><b className="rk-num">{risk.names.some((n) => n.value < 0) ? 'yes' : 'none'}</b></div>
          </div>
        </section>
      </div>
    </>
  );
}

/** Sentences built only from figures in the payload. None when nothing stands out. */
function Findings({ risk, crossing }: { risk: RiskBook; crossing: number }) {
  const lines: { head: string; body: string }[] = [];
  for (const pair of risk.alike.slice(0, 2)) {
    lines.push({ head: 'Two deployments are close to one bet.', body: `"${pair.a}" and "${pair.b}" move together (${pair.correlation.toFixed(2)}).` });
  }
  const heavy = risk.deployments.find((d) => risk.enough_history && d.var_share > 0.25 && d.var_share > 2 * d.capital_share);
  if (heavy) {
    lines.push({ head: 'One deployment carries most of the risk.', body: `"${heavy.title}" is ${pct(heavy.capital_share, 0)} of the money and ${pct(heavy.var_share, 0)} of the VaR.` });
  }
  const idle = risk.deployments.filter((d) => d.flat).reduce((sum, d) => sum + d.capital_share, 0);
  if (idle > 0.5) {
    lines.push({ head: 'Most of the money holds nothing at the close.', body: `${pct(idle, 0)} of the book is in deployments with no position now, so the VaR here describes the other ${pct(1 - idle, 0)}.` });
  }
  for (const row of risk.limits.filter((l) => l.state !== 'ok').slice(0, 2)) {
    lines.push({ head: row.state === 'over' ? 'A limit is passed.' : 'A limit is close.', body: `${row.name}: ${pct(row.used, 0)} used.` });
  }
  if (crossing > 0) {
    lines.push({ head: 'A bad day would pass the drawdown watch level.', body: `${crossing} of the scenarios above reach it.` });
  }
  if (lines.length === 0) return <p className="rk-fine">Nothing on this page stands out: no limit is close, no pair of deployments moves as one, and no scenario reaches the watch level.</p>;
  return (
    <ol style={{ margin: 0, paddingLeft: 20, display: 'flex', flexDirection: 'column', gap: 12, fontSize: 13, lineHeight: 1.5, color: 'var(--ink-2)' }}>
      {lines.map((line) => (
        <li key={line.head + line.body}><b style={{ color: 'var(--ink)' }}>{line.head}</b> {line.body}</li>
      ))}
    </ol>
  );
}
