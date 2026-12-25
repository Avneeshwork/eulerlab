'use client';

/**
 * The (i) button on the Ideas page: what one model is, how it picks, how it has done
 * each year, where it is weak, and the way to its full report (ADR-263).
 *
 * The words come from `config/screener.yaml`; every figure is read from a stored report.
 */

import { useEffect } from 'react';

import type { IdeaEvidence, IdeaModel, ScreenerSelection } from '@/lib/api';
import { Move, signed, Stat, Stats } from '@/components/terminal/ui';

function Years({ test }: { test: IdeaEvidence }) {
  return (
    <div className="tscroll">
      <table className="ttable">
        <thead>
          <tr>
            <th>Year</th>
            <th>This model</th>
            <th>Nifty ETF</th>
            <th>Ahead by</th>
          </tr>
        </thead>
        <tbody>
          {[...(test.years ?? [])].reverse().map((y) => (
            <tr key={y.year}>
              <td>
                {y.year}
                {!y.to.slice(5).startsWith('12') && <small> to {y.to}</small>}
              </td>
              <td>
                <Move value={y.return} digits={0} />
              </td>
              <td>{signed(y.nifty, 0)}</td>
              <td>{y.nifty === null ? '—' : <Move value={y.return - y.nifty} digits={0} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Test({ test, open }: { test: IdeaEvidence; open: boolean }) {
  if (test.error)
    return (
      <p className="tnote">
        {test.label}: {test.error}.
      </p>
    );
  return (
    <details open={open}>
      <summary>{test.label}</summary>
      <Stats>
        <Stat label="A year" value={signed(test.annualised, 0)} sub="after costs" />
        <Stat label="Worst fall" value={signed(test.max_drawdown, 0)} tone="down" />
        <Stat label="Years up" value={`${test.years_up} of ${test.years?.length}`} />
        <Stat label="Ahead of Nifty" value={test.years_compared ? `${test.years_ahead} of ${test.years_compared}` : '—'} sub="years" />
        <Stat label="Sharpe" value={test.sharpe?.toFixed(2) ?? '—'} info="Return for each unit of ups and downs. Above 1 is good for a stock list held through whole years." />
      </Stats>
      <Years test={test} />
      <a className="tbtn sm" href={`#report/${encodeURIComponent(test.strategy)}`}>
        Open the full report
      </a>
    </details>
  );
}

function PastLists({ rows }: { rows: ScreenerSelection[] }) {
  return (
    <div className="tscroll">
      <table className="ttable">
        <thead>
          <tr>
            <th>List of</th>
            <th>Stocks</th>
            <th>Until</th>
            <th>Return</th>
            <th>Nifty ETF</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.as_of}>
              <td>{s.as_of}</td>
              <td>{s.n}</td>
              <td>
                {s.to}
                {!s.complete && <small> (still open)</small>}
              </td>
              <td>
                <Move value={s.return} />
              </td>
              <td>{signed(s.nifty)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function IdeaModelDialog({ model, caveats, onClose }: { model: IdeaModel; caveats: string[]; onClose: () => void }) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="pal-scrim" role="dialog" aria-modal="true" aria-label={`About ${model.title}`} onClick={onClose}>
      <div className="dlg wide tall" onClick={(event) => event.stopPropagation()}>
        <header className="dlg-head">
          <div>
            <div className="theyebrow">{model.kind === 'long' ? 'Long-term model' : 'Swing model'}</div>
            <h2>{model.title}</h2>
          </div>
          <button className="ticon" type="button" onClick={onClose} aria-label="Close" autoFocus>
            ✕
          </button>
        </header>
        <div className="dlg-body idea-about">
          <section>
            <h3>What it does</h3>
            <p>{model.what}</p>
            <ol>
              {model.how.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ol>
          </section>
          <section>
            <h3>What the rating means</h3>
            <p>{model.rating}</p>
          </section>
          <section>
            <h3>How it did each year</h3>
            <p>{model.gate}</p>
            {model.evidence.map((test, i) => (
              <Test key={`${test.strategy}${test.label}`} test={test} open={i === 0} />
            ))}
          </section>
          <section>
            <h3>Weak points</h3>
            <ul>
              {model.weak.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </section>
          <section>
            <h3>Since it went live here</h3>
            {model.paper ? (
              <p>
                With paper money: <b>{signed(model.paper.total_return)}</b> from {model.paper.since} to {model.paper.as_of}.{' '}
                <a href={`#deployment/${encodeURIComponent(model.paper.id)}`}>Open the paper book</a>
              </p>
            ) : (
              <p>No paper book of it is running on this machine.</p>
            )}
            {model.track.selections.length > 0 && (
              <details>
                <summary>What its past lists did next</summary>
                <p>
                  Each list bought in equal amounts at the next close and held {model.hold} sessions. The lists overlap, so
                  they are not separate tests.
                </p>
                <PastLists rows={model.track.selections} />
              </details>
            )}
          </section>
          <section>
            <h3>Keep in mind</h3>
            <ul>
              {caveats.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
