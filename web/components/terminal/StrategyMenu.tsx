'use client';

/** The Strategies button on a chart, and the line each picked strategy gets
 *  under the candle readout (ADR-252). */

import { useEffect, useState } from 'react';
import { Workflow } from 'lucide-react';
import { api } from '@/lib/api';
import { MOST, scoreWords, signalWords, strategyTone, type Strategy, type StrategyChoice } from '@/lib/marks';

const GATE: Record<string, string> = {
  PROMOTE: 'The gate passed this strategy',
  PAPER: 'The gate allows paper trading only, to gather more evidence',
  KILL: 'The gate rejected this strategy: its results did not hold up',
  '': 'This strategy has not been through the gate',
};
const Verdict = ({ verdict }: { verdict: string }) => (
  <em className="tverdict" data-verdict={verdict || 'none'} title={GATE[verdict] ?? verdict}>
    {verdict || 'Not gated'}
  </em>
);

export function StrategyMenu({ symbol, picked, onChange }: { symbol: string; picked: string[]; onChange: (next: string[]) => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [held, setHeld] = useState<{ of: string; rows: StrategyChoice[]; problem: string }>({ of: '', rows: [], problem: '' });
  useEffect(() => {
    if (!open) return undefined;
    let current = true;
    api
      .chartStrategies(symbol)
      .then(({ strategies }) => current && setHeld({ of: symbol, rows: strategies, problem: '' }))
      .catch((problem) => current && setHeld({ of: symbol, rows: [], problem: String(problem) }));
    return () => {
      current = false;
    };
  }, [open, symbol]);
  const ready = held.of === symbol;
  const words = text.trim().toLowerCase();
  const rows = held.rows.filter(({ id, title }) => `${id} ${title}`.toLowerCase().includes(words));
  const elsewhere = ready ? picked.filter((id) => !held.rows.some((row) => row.id === id)) : [];
  return (
    <div
      className="tchart-menu"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}
    >
      <button type="button" className="tbtn" onClick={() => setOpen(!open)} aria-expanded={open} aria-label="Strategies on this chart" title="Strategies on this chart">
        <Workflow size={13} aria-hidden="true" />
        <span className="tlong">Strategies</span>
        {picked.length > 0 && ` · ${picked.length}`}
      </button>
      {open && (
        <div className="tchart-pop tstudies tstrats" role="dialog" aria-label="Strategies" tabIndex={-1}>
          <input type="search" className="tstrat-find" placeholder="Find a strategy" aria-label="Find a strategy" value={text} onChange={(event) => setText(event.target.value)} />
          {!ready && <p>Reading stored results…</p>}
          {held.problem && ready && <p>{held.problem}</p>}
          {ready && !held.problem && !rows.length && <p>{held.rows.length ? 'No strategy by that name.' : 'No strategy has traded this symbol.'}</p>}
          {ready &&
            rows.map(({ id, title, verdict, past, paper, live }) => {
              const on = picked.includes(id);
              return (
                <label key={id} className="tstrat">
                  <input
                    type="checkbox"
                    checked={on}
                    disabled={!on && picked.length >= MOST}
                    onChange={() => onChange(on ? picked.filter((one) => one !== id) : [...picked, id])}
                  />
                  <span>
                    {title}
                    <small>{[past && `${past} past trade${past === 1 ? '' : 's'}`, paper && 'paper trades', live && 'live signals'].filter(Boolean).join(' · ')}</small>
                  </span>
                  <Verdict verdict={verdict} />
                </label>
              );
            })}
          {elsewhere.length > 0 && (
            <p>
              {elsewhere.length} more picked, with nothing on this symbol.{' '}
              <button type="button" onClick={() => onChange(picked.filter((id) => !elsewhere.includes(id)))}>
                Remove
              </button>
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function StrategyLines({ strategies, idle, problem, venue }: { strategies: Strategy[]; idle: number; problem: string; venue: string }) {
  const now = Date.now() / 1000 + 19_800;
  return (
    <>
      {strategies.map((one, order) => {
        const { past, paper } = one;
        const period = past?.period ? `Backtest from ${past.period[0]} to ${past.period[1]}, this symbol only` : undefined;
        return (
          <div key={one.id} className="tstrat-line">
            <b data-tone={strategyTone(order)}>{one.title}</b>
            <Verdict verdict={one.verdict} />
            {past && <span title={period}>Past: {scoreWords(past)}</span>}
            {paper && <span>Paper: {scoreWords(paper)}</span>}
            {one.live && (
              <span>
                Live: <b>{signalWords(one, venue, now)}</b>
              </span>
            )}
            {one.live && !past && <span>not tested on this symbol</span>}
          </div>
        );
      })}
      {idle > 0 && <div className="tstrat-line">{idle} more picked, with nothing on this symbol</div>}
      {problem && <div className="tstrat-line">Live signals could not be checked: {problem}</div>}
    </>
  );
}
