/**
 * The Ideas page (ADR-136, ADR-263): the stocks one long-term and one swing model hold
 * today, how each rates, and why it was picked. Which two models is `config/screener.yaml`.
 */

'use client';

import { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Info as InfoIcon, MessageCircle } from 'lucide-react';

import { screener } from '@/lib/api';
import type { IdeaModel, Screener, ScreenerStock, StockIdea } from '@/lib/api';
import { useSay } from '@/lib/desk';
import { COMPARE, dayOf, sayIdeas, sorted } from '@/lib/ideas';
import type { SortKey } from '@/lib/ideas';
import { Chip, inr, Info, Move, Seg, signed, Stat, Stats } from '@/components/terminal/ui';
import { askIdeas, IdeaDesk } from './IdeaDesk';
import { IdeaModelDialog } from './IdeaModelDialog';
import './screener.css';

type Kind = IdeaModel['kind'];
type Sort = { key: SortKey; down: boolean };

/** The best new ones first on the swing list, where only a new one can be bought as tested. */
const FIRST: Record<Kind, Sort> = { long: { key: 'rating', down: true }, swing: { key: 'day', down: false } };

/** Reasons with a column of their own; any after these show when the row is opened. */
const IN_TABLE = 3;

function Rating({ value }: { value: number | null }) {
  if (value === null) return <>—</>;
  return (
    <span className="idea-rating" title={`Rated ${value} of 100`}>
      <b>{value}</b>
      <i aria-hidden="true">
        <i style={{ width: `${value}%` }} />
      </i>
    </span>
  );
}

function Facts({ stock, more }: { stock: ScreenerStock | undefined; more: StockIdea['reasons'] }) {
  if (!stock) return <p className="ui-sub">No other figures are held for this stock.</p>;
  const n = (v: number | null | undefined, digits = 1) => v?.toFixed(digits) ?? '—';
  return (
    <Stats>
      {more.map((r) => (
        <Stat key={r.label} label={r.label} value={r.value} />
      ))}
      <Stat label="Sector" value={stock.sector ?? '—'} />
      <Stat label="Below its 1-year high" value={stock.near_high === null ? '—' : `${((1 - stock.near_high) * 100).toFixed(0)}%`} />
      <Stat label="Quality" value={stock.quality_pct ?? '—'} info="Out of 100, against the 250 most-traded stocks: return on equity, profit on assets, low debt and dividends." />
      <Stat label="Return on equity" value={signed(stock.roe, 0)} />
      <Stat label="Price to book" value={n(stock.pb)} />
      <Stat label="Debt to equity" value={n(stock.debt_equity, 2)} />
      <Stat label="News tone" value={n(stock.news_tone?.mean, 2)} info="The last seven days of headlines that name the stock, from −1 to +1." />
      <Stat label="Traded a day" value={stock.turnover_cr === null ? '—' : `₹${n(stock.turnover_cr, 0)} cr`} />
    </Stats>
  );
}

function StockTable({ model, page, picked, onPick }: { model: IdeaModel; page: Screener; picked: string[]; onPick: (symbol: string) => void }) {
  const [sort, setSort] = useState<Sort>(FIRST[model.kind]);
  const [open, setOpen] = useState('');
  const reasons = model.ideas[0]?.reasons.slice(0, IN_TABLE).map((r) => r.label) ?? [];
  const timed = model.ideas.some((i) => i.day !== undefined);
  const columns = 8 + reasons.length;

  const head = (key: SortKey, label: string, info?: string, first = true) => (
    <th aria-sort={sort.key === key ? (sort.down ? 'descending' : 'ascending') : undefined}>
      <button type="button" className="idea-sort" onClick={() => setSort({ key, down: sort.key === key ? !sort.down : first })}>
        {label}
        {sort.key === key && (sort.down ? <ChevronDown size={12} aria-hidden="true" /> : <ChevronUp size={12} aria-hidden="true" />)}
      </button>
      {info && <Info>{info}</Info>}
    </th>
  );

  const row = (idea: StockIdea) => {
    const s = page.stocks[idea.symbol];
    const shown = open === idea.symbol;
    const both = page.models.length > 1 && page.models.every((m) => m.ideas.some((i) => i.symbol === idea.symbol));
    return [
      <tr key={idea.symbol} data-open={shown || undefined}>
        <td>
          <input
            type="checkbox"
            aria-label={`Compare ${idea.symbol}`}
            checked={picked.includes(idea.symbol)}
            disabled={!picked.includes(idea.symbol) && picked.length >= COMPARE}
            onChange={() => onPick(idea.symbol)}
          />
        </td>
        <td>
          <span className="idea-stock">
            <button type="button" className="idea-open" aria-expanded={shown} aria-label={`More about ${idea.symbol}`} onClick={() => setOpen(shown ? '' : idea.symbol)}>
              {shown ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
            </button>
            <a className="tsym" href={`/terminal/company/${encodeURIComponent(idea.symbol)}`}>
              {idea.symbol}
            </a>
            {both && <Chip tone="up">Both lists</Chip>}
            {s?.results_on && <Chip tone="warn">Results {s.results_on.slice(5)}</Chip>}
          </span>
        </td>
        <td>
          <Rating value={idea.rating} />
        </td>
        {reasons.map((label) => {
          const value = idea.reasons.find((r) => r.label === label)?.value ?? '—';
          return (
            <td key={label} className="idea-why" title={value}>
              {value}
            </td>
          );
        })}
        {timed ? (
          <>
            <td>{idea.day === 0 ? <Chip tone="up">{dayOf(idea)}</Chip> : dayOf(idea)}</td>
            <td>{idea.since === null ? '—' : <Move value={idea.since} />}</td>
          </>
        ) : (
          <td>{idea.weight === undefined ? '—' : `${(idea.weight * 100).toFixed(1)}%`}</td>
        )}
        <td>{s ? inr(s.close) : '—'}</td>
        <td>
          <Move value={s?.change_1m} digits={0} />
        </td>
        <td>
          <Move value={s?.momentum_12_1} digits={0} />
        </td>
        <td>{s?.pe?.toFixed(0) ?? '—'}</td>
      </tr>,
      shown && (
        <tr key={`${idea.symbol}-more`} className="idea-more-row">
          <td colSpan={columns + (timed ? 1 : 0)}>
            <Facts stock={s} more={idea.reasons.slice(IN_TABLE)} />
            <button type="button" className="tbtn sm" onClick={() => askIdeas(`Why is ${idea.symbol} on the list?`)}>
              <MessageCircle size={13} aria-hidden="true" /> Ask why it is here
            </button>
          </td>
        </tr>
      ),
    ];
  };

  return (
    <div className="tscroll">
      <table className="ttable scr-table">
        <thead>
          <tr>
            <th aria-label="Compare" />
            <th>Stock</th>
            {head('rating', 'Rating', model.rating)}
            {reasons.map((label) => (
              <th key={label}>{label}</th>
            ))}
            {timed ? (
              <>
                {head('day', 'Holding', `The model sells at the close ${model.hold} sessions after it buys. Buying part way through is not what was tested.`, false)}
                {head('since', 'Since bought')}
              </>
            ) : (
              head('weight', 'Share of money', 'How much of the money the model puts in this stock. Jumpier stocks get less.')
            )}
            <th>Price</th>
            {head('month', '1 month')}
            {head('year', '1 year', 'From 12 months ago to 1 month ago.')}
            {head('pe', 'P/E', 'Price over the last known yearly earnings per share.', false)}
          </tr>
        </thead>
        <tbody>{sorted(model.ideas, page.stocks, sort.key, sort.down).map(row)}</tbody>
      </table>
    </div>
  );
}

function ModelHead({ model, onAbout }: { model: IdeaModel; onAbout: () => void }) {
  const test = model.evidence.find((e) => !e.error);
  return (
    <header className="idea-head">
      <div>
        <h2>
          {model.title}
          <button type="button" className="tbtn sm" onClick={onAbout}>
            <InfoIcon size={14} aria-hidden="true" /> About this model
          </button>
        </h2>
        <p>{model.what}</p>
      </div>
      {test ? (
        <Stats>
          <Stat label="Return a year" value={signed(test.annualised, 0)} sub={test.window ? `${test.window[0].slice(0, 4)} to ${test.window[1].slice(0, 4)}, after costs` : ''} />
          <Stat label="Years up" value={`${test.years_up} of ${test.years?.length}`} sub={test.years_compared ? `ahead of Nifty in ${test.years_ahead}` : ''} />
          <Stat label="Worst fall" value={signed(test.max_drawdown, 0)} tone="down" sub="from a high to a low" />
          <Stat label="Paper money" value={model.paper ? signed(model.paper.total_return) : '—'} sub={model.paper ? `since ${model.paper.since}` : 'not running'} />
        </Stats>
      ) : (
        <p className="ui-sub">Its reports are not stored on this machine.</p>
      )}
    </header>
  );
}

export function ScreenerTab() {
  const [page, setPage] = useState<Screener | null>(null);
  const [error, setError] = useState('');
  const [kind, setKind] = useState<Kind>('long');
  const [about, setAbout] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);

  useEffect(() => {
    screener()
      .then((got) => (got.ok ? setPage(got) : setError(got.error)))
      .catch((exc: unknown) => setError(String(exc)));
  }, []);

  const model = page?.models.find((m) => m.kind === kind);
  useSay('screener', page && model ? sayIdeas(page, model) : null);

  if (error) return <p className="tnote bad">{error}</p>;
  if (!page) return <p className="ui-sub">Loading today&rsquo;s ideas…</p>;

  const toggle = (symbol: string) => setPicked((held) => (held.includes(symbol) ? held.filter((s) => s !== symbol) : [...held, symbol].slice(0, COMPARE)));

  return (
    <section className="scr">
      <div className="scr-bar">
        <Seg<Kind>
          label="How long to hold"
          value={kind}
          options={[
            ['long', 'Long term'],
            ['swing', 'Swing'],
          ]}
          onChange={setKind}
        />
        <span className="ui-sub">
          Prices of {page.as_of}
          {model?.disclosures_to && ` · disclosures to ${model.disclosures_to}`}
        </span>
      </div>
      {!model ? (
        <p className="tnote">No {kind === 'long' ? 'long-term' : 'swing'} model is set in config/screener.yaml.</p>
      ) : (
        <div className="idea-page">
          <div className="tpanel idea-main">
            <ModelHead model={model} onAbout={() => setAbout(true)} />
            {model.error ? (
              <p className="tnote bad">This model did not run today: {model.error}</p>
            ) : model.ideas.length ? (
              <StockTable key={model.id} model={model} page={page} picked={picked} onPick={toggle} />
            ) : (
              <p className="tempty">The model holds nothing today.</p>
            )}
            <p className="ui-sub">
              The model holds every stock listed. A higher rating has not been tested to earn more.
            </p>
          </div>
          <IdeaDesk picked={picked} onDrop={toggle} first={model.ideas[0]?.symbol} />
        </div>
      )}
      {about && model && <IdeaModelDialog model={model} caveats={page.caveats} onClose={() => setAbout(false)} />}
    </section>
  );
}
