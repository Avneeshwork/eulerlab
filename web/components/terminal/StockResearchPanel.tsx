/**
 * The stock research agent's ideas (ADR-222): tonight's ranked stocks for the next
 * session (intraday, long and short) and the next week (swing, long only), each with
 * the signal families behind its forecast, its fundamentals, results due and news,
 * the book's 2005-2023 screen and how past lists did. A forecast, not advice.
 */

'use client';

import { useEffect, useState } from 'react';
import { stockResearch } from '@/lib/api';
import type { StockResearch, StockResearchBook } from '@/lib/api';
import { Chip, Heading, Seg, Stat, Stats } from '@/components/terminal/ui';
import { MacroBackdrop } from '@/components/terminal/IndiaEconomy';

type Book = 'swing' | 'intraday';

const bps = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(1)}`);
const num = (v: number | null | undefined, digits = 2) => (v === null || v === undefined ? '—' : v.toFixed(digits));

function Ideas({ book }: { book: StockResearchBook }) {
  const bt = book.model.backtest;
  return (
    <>
      <Stats>
        <Stat
          label="Backtest net Sharpe"
          value={num(bt.net_sharpe)}
          sub={`${bt.years_positive ?? '—'} years positive · from ${bt.out_of_sample_from ?? '—'}`}
          info="The combined book screened once on 2005-2023 only, walk-forward, after Indian costs. A screen, not a gate verdict; the holdout is never read."
        />
        <Stat label="Sharpe at 2x costs" value={num(bt.sharpe_at_2x_costs)} />
        {book.realistic && (
          <Stat
            label="At 09:25 fills"
            value={num(book.realistic.sharpe_executable)}
            tone={(book.realistic.sharpe_executable ?? 0) < 0 ? 'down' : ''}
            sub={`${book.realistic.window}, official ${num(book.realistic.sharpe_official)}`}
            info="The same trades entered at the 09:25 bar and closed at the 15:10 bar, with the gate's costs plus the spread and impact model (uncalibrated). This is the figure to believe."
          />
        )}
        <Stat label="Net per trade" value={`${bps(bt.net_bps_each)} bps`} sub={`${bt.count ?? 0} trades`} />
        <Stat
          label="Cost band"
          value={`${book.cost_band_bps.toFixed(1)} bps`}
          info="A stock is listed only when its forecast beats the round trip's own cost."
        />
      </Stats>
      <div className="tscroll">
        <table className="ttable scr-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Stock</th>
              <th>Side</th>
              <th>Forecast</th>
              <th>Driven by (bps)</th>
              <th>P/E</th>
              <th>ROE</th>
              <th>F-score</th>
              <th>Results</th>
              <th>News</th>
            </tr>
          </thead>
          <tbody>
            {book.ideas.map((i) => (
              <tr key={`${i.side}-${i.symbol}`} title={i.note?.text ?? ''}>
                <td>{i.rank}</td>
                <td>
                  <b>{i.symbol}</b>
                  {i.sector && <span className="ui-sub"> {i.sector}</span>}
                </td>
                <td>
                  <Chip tone={i.side === 'long' ? 'up' : 'down'}>{i.side}</Chip>
                </td>
                <td>{bps(i.forecast_bps)} bps</td>
                <td>
                  {Object.entries(i.families_bps)
                    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
                    .slice(0, 3)
                    .map(([k, v]) => `${k} ${bps(v)}`)
                    .join(' · ')}
                </td>
                <td>{num(i.fundamentals.pe ?? null, 1)}</td>
                <td>{i.fundamentals.roe === null || i.fundamentals.roe === undefined ? '—' : `${(i.fundamentals.roe * 100).toFixed(0)}%`}</td>
                <td>{i.fundamentals.fscore ?? '—'}</td>
                <td>{i.results_due ? <Chip tone="warn">{i.results_due}</Chip> : ''}</td>
                <td>{i.news?.n ? `${bps(i.news.mean ?? 0)} (${i.news.n})` : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {book.ideas.some((i) => i.note) && (
        <details>
          <summary>Notes on the first ideas (model-written, checked against the evidence)</summary>
          <ul>
            {book.ideas
              .filter((i) => i.note)
              .map((i) => (
                <li key={i.symbol}>
                  <b>{i.symbol}</b>: {i.note?.text}
                </li>
              ))}
          </ul>
        </details>
      )}
    </>
  );
}

export function StockResearchPanel() {
  const [data, setData] = useState<StockResearch | null>(null);
  const [error, setError] = useState('');
  const [book, setBook] = useState<Book>('swing');

  useEffect(() => {
    stockResearch()
      .then((got) => (got.ok ? setData(got) : setError(got.error)))
      .catch((e: unknown) => setError(String(e)));
  }, []);

  if (error) return <p className="ui-sub">Research agent: {error}</p>;
  if (!data) return null;
  const shown = data.books[book];
  const forward = data.forward?.summary?.[book];
  return (
    <div className="tpanel sr-panel">
      <Heading
        title="Research agent ideas"
        sub={`for the session after ${data.as_of}`}
        info={data.note}
      >
        <Seg<Book>
          label="Book"
          value={book}
          options={[
            ['swing', 'Swing (5 days, long)'],
            ['intraday', 'Intraday (long and short)'],
          ]}
          onChange={setBook}
        />
      </Heading>
      <p className="ui-sub">
        {forward
          ? `Forward record: ${forward.ideas} ideas over ${forward.nights} nights, ${bps(forward.mean_net_bps)} bps net each, ${(forward.hit_rate * 100).toFixed(0)}% beat the market.`
          : 'Forward record: none scored yet. Each list is scored once its holding period has passed.'}
      </p>
      {/* The economy these ideas sit in (ADR-225): context beside the list, not an input to it. */}
      <MacroBackdrop />
      {shown ? <Ideas book={shown} /> : <p className="ui-sub">No {book} book fitted yet.</p>}
    </div>
  );
}
