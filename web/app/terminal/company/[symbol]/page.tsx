'use client';

/**
 * One company's page: what is held about it, on one screen.
 *
 * Built from the screener.in fundamentals file, the price panel and the news
 * archive (`features/company_page.py`). Modelled on a broker's stock page, with
 * one difference: panels that page fills from data not held here (analyst
 * ratings, targets, estimates) are listed as not held, not drawn empty
 * and not filled with a guess.
 */

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  companyPage,
  companySearch,
  type CompanyHit,
  type CompanyPage,
  type CompanyTable,
  type FairValue,
} from '@/lib/api';
import { Chip, Empty, Heading, Info, Move, Seg, Stat, Stats } from '@/components/terminal/ui';
import './company.css';

/* ---------- numbers ---------- */

const DASH = '—';
const fixed = (value: number, digits = 2) =>
  value.toLocaleString('en-IN', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const price = (value?: number | null) => (value == null ? DASH : `₹${fixed(value)}`);
const plain = (value?: number | null, digits = 2) => (value == null ? DASH : fixed(value, digits));
const percent = (value?: number | null, digits = 1) =>
  value == null ? DASH : `${fixed(value, digits)}%`;
const share = (value?: number | null) =>
  value == null ? DASH : `${value >= 0 ? '+' : ''}${fixed(value * 100, 1)}%`;
/** ₹ crore, as the statements print it. */
const crore = (value?: number | null) =>
  value == null ? DASH : `₹${value.toLocaleString('en-IN', { maximumFractionDigits: 0 })} Cr`;
/** A ₹ amount as crore, or lakh crore once it is large. */
function bigRupees(value?: number | null): string {
  if (value == null) return DASH;
  const inCrore = value / 1e7;
  return inCrore >= 1e5 ? `₹${fixed(inCrore / 1e5)} lakh Cr` : crore(inCrore);
}
function volume(value?: number | null): string {
  if (value == null) return DASH;
  if (value >= 1e7) return `${fixed(value / 1e7)} Cr`;
  if (value >= 1e5) return `${fixed(value / 1e5)} lakh`;
  return value.toLocaleString('en-IN');
}
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** `2026-03-31` as `Mar 26`. */
function period(iso: string): string {
  const [year, month] = iso.split('-');
  return `${MONTHS[Number(month) - 1] ?? ''} ${year.slice(2)}`;
}
const longDate = (iso: string) => {
  const [year, month, day] = iso.slice(0, 10).split('-');
  return `${Number(day)} ${MONTHS[Number(month) - 1]} ${year}`;
};

/* ---------- fair value ---------- */

const ESTIMATES: ['industry_model' | 'similar' | 'history', string, string][] = [
  ['industry_model', 'Model for its industry', 'What its own profits and growth are worth'],
  ['similar', 'Similar companies', 'What the market pays for the same figures'],
  ['history', 'Its own history', 'What the market usually pays for it'],
];

function FairValuePanel({ value, series }: { value: FairValue; series: [string, number][] }) {
  const range = value.model_range;
  if (value.status !== 'available' || value.fair_value_per_share == null || !range) {
    return (
      <section className="tpanel co-fair-value">
        <Heading title="Fair value">
          <Chip tone="down">Unavailable</Chip>
        </Heading>
        <Empty reason={value.reason} />
      </section>
    );
  }
  const now = value.current_price;
  const position =
    now == null ? DASH : now < range.low ? 'Below the range' : now > range.high ? 'Above the range' : 'Inside the range';
  return (
    <section className="tpanel co-fair-value">
      <Heading
        title="Fair value"
        sub={value.industry || 'Industry not known'}
        info={
          <>
            {value.valuation_method}.
            <span className="co-info-line">
              The blend of up to three estimates. In past years it did not predict which shares
              would rise, so read it as a check on the price and not as a reason to buy.
            </span>
            <span className="co-info-line">{value.confidence_reason}</span>
            <Guide />
          </>
        }
      >
        <Chip tone="warn">{value.confidence === 'medium' ? 'Medium confidence' : 'Low confidence'}</Chip>
      </Heading>
      <div className="co-fv-summary">
        <Stats>
          <Stat label="Current price" value={price(now)} />
          <Stat
            label="Fair value"
            value={price(value.fair_value_per_share)}
            sub={value.upside == null ? undefined : <Move value={value.upside} text={`${share(value.upside)} against the price`} />}
          />
          <Stat label="Range" value={`${price(range.low)} – ${price(range.high)}`} sub={position} />
          <Stat
            label="Usual company today"
            value={share(value.typical_gap)}
            sub="fair value against price"
          />
        </Stats>
      </div>
      <PriceChart series={series} fairValue={value} />
      <div className="co-fv-models">
        {ESTIMATES.map(([key, label, meaning]) => (
          <div key={key} title={meaning}>
            <span>{label}</span>
            <b>{value.models?.[key] == null ? 'Not used' : price(value.models[key])}</b>
          </div>
        ))}
      </div>
      {(value.warnings ?? []).length > 0 && (
        <ul className="co-fv-notes">
          {(value.warnings ?? []).map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <div className="ui-foot">
        <Info align="right" label="How it was worked out">
          <Working value={value} />
        </Info>
      </div>
    </section>
  );
}

/** The model explained in full, from docs/METRICS, in its own tab. */
function Guide() {
  return (
    <a className="co-info-line" href="/handbook.html#fair-value-estimate" target="_blank" rel="noopener">
      Read how the model works
    </a>
  );
}

/** The figures behind the estimates: the explanation, so it opens from an
 *  info button (ADR-102). Spans, because the button can sit in a heading. */
function Working({ value }: { value: FairValue }) {
  const cost = value.cost_of_equity;
  const used = value.assumptions;
  const rate = (amount?: number | null) => (amount == null ? DASH : percent(amount * 100));
  return (
    <span className="co-fv-assumptions">
      {used && (
        <span>
          Profit a share {price(used.eps)}
          {Math.abs(used.profit_used - used.eps) > 0.005 ? `, ${price(used.profit_used)} at a mid-cycle margin` : ''} ·
          book value {price(used.book_value)} · usual return on equity {rate(used.return_on_equity)}
          {used.growth == null ? '' : ` · growth ${rate(used.growth)} a year, fading`}.
        </span>
      )}
      {cost && (
        <span>
          Return asked {rate(cost.rate)}: India 10-year yield {rate(cost.bond_yield)} less default
          risk {rate(cost.default_spread)}, plus {fixed(cost.beta)} times the share premium{' '}
          {rate(cost.premium)} ({cost.premium_as_of}).
        </span>
      )}
      {used?.textbook_value != null && used.usual_gap != null && (
        <span>
          On that return alone the industry model gives {price(used.textbook_value)} (
          {price(used.textbook_plus_1pp)} to {price(used.textbook_minus_1pp)} for one point more or
          less). Such models put this industry at {percent(used.usual_gap * 100, 0)} of its price
          over the past five years, so the figure is divided by that.
        </span>
      )}
      <span>
        Similar companies are compared on{' '}
        {value.similar_on === 'book' ? 'book value' : value.similar_on === 'sales' ? 'sales' : 'profit'}.
      </span>
      <span className="co-fv-provenance">
        Results {value.fundamentals_as_of || DASH} · price {value.price_as_of || DASH} · market{' '}
        {value.market_as_of || DASH} · {value.model_version}
      </span>
      <Guide />
    </span>
  );
}

function Search() {
  const [text, setText] = useState('');
  const [hits, setHits] = useState<CompanyHit[]>([]);
  useEffect(() => {
    const wanted = text.trim();
    if (wanted.length < 2) {
      setHits([]);
      return;
    }
    let live = true;
    const timer = window.setTimeout(() => {
      companySearch(wanted)
        .then((found) => live && setHits(found.rows))
        .catch(() => live && setHits([]));
    }, 150);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [text]);
  return (
    <div className="co-search">
      <input
        value={text}
        placeholder="Find a company by name or symbol"
        aria-label="Find a company"
        onChange={(event) => setText(event.target.value)}
      />
      {hits.length > 0 && (
        <ul>
          {hits.map((hit) => (
            <li key={hit.symbol}>
              <Link href={`/terminal/company/${encodeURIComponent(hit.symbol)}`}>
                <b>{hit.symbol}</b>
                <span>{hit.name || hit.industry}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ---------- price chart ---------- */

const RANGES: [string, number][] = [
  ['1M', 21],
  ['3M', 63],
  ['6M', 126],
  ['1Y', 252],
  ['3Y', 756],
  ['5Y', 1260],
];
const W = 900;
const H = 260;
const PAD = { top: 12, right: 56, bottom: 22, left: 4 };

function PriceChart({ series, fairValue }: { series: [string, number][]; fairValue?: FairValue }) {
  const [range, setRange] = useState('1Y');
  const [hover, setHover] = useState<number | null>(null);
  const frame = useRef<SVGSVGElement>(null);
  const gradId = useRef(`co-grad-${Math.random().toString(36).slice(2, 8)}`).current;
  const shown = useMemo(() => {
    const days = RANGES.find(([name]) => name === range)?.[1] ?? 252;
    return series.slice(-days);
  }, [series, range]);

  if (shown.length < 2) return <Empty reason="No price history is held for this company." />;

  const values = shown.map(([, close]) => close);
  const modelRange = fairValue?.model_range;
  const target = fairValue?.fair_value_per_share ?? null;
  const overlay = Boolean(modelRange && target != null);
  const chartRight = W - PAD.right;
  const allValues = overlay ? [...values, modelRange!.low, modelRange!.high, target!] : values;
  const low = Math.min(...allValues);
  const high = Math.max(...allValues);
  const span = high - low || 1;
  const x = (i: number) => PAD.left + (i / (shown.length - 1)) * (chartRight - PAD.left);
  const y = (v: number) => PAD.top + (1 - (v - low) / span) * (H - PAD.top - PAD.bottom);
  const line = shown.map(([, v], i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  const area = `${line.join(' ')} L${x(shown.length - 1)},${H - PAD.bottom} L${x(0)},${H - PAD.bottom} Z`;
  const change = values[values.length - 1] / values[0] - 1;
  const at = hover == null ? null : shown[hover];
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(f * (shown.length - 1)));
  const lastPrice = values[values.length - 1];

  function move(event: React.PointerEvent<SVGSVGElement>) {
    const box = frame.current?.getBoundingClientRect();
    if (!box) return;
    const inside = ((event.clientX - box.left) / box.width) * W;
    const index = Math.round(((inside - PAD.left) / (chartRight - PAD.left)) * (shown.length - 1));
    setHover(Math.max(0, Math.min(shown.length - 1, index)));
  }

  const forecastDays = Math.round(shown.length * 0.25);
  const forecastX1 = x(shown.length - 1);
  const forecastX2 = x(shown.length - 1 + forecastDays);
  const forecastXMid = (forecastX1 + Math.min(forecastX2, chartRight)) / 2;

  return (
    <div className="co-chart">
      <div className="co-chart-head">
        <p>
          {at ? (
            <>
              <b>{price(at[1])}</b> <span>{longDate(at[0])}</span>
            </>
          ) : (
            <>
              <b>
                <Move value={change} />
              </b>{' '}
              <span>
                {range} · {longDate(shown[0][0])} – {longDate(shown[shown.length - 1][0])}
              </span>
            </>
          )}
          <Info>
            Closing prices adjusted for splits and bonuses. Move the pointer over the chart for a
            day&apos;s close.
          </Info>
        </p>
        <div className="co-ranges" role="group" aria-label="Chart range">
          {RANGES.map(([name, days]) => (
            <button
              key={name}
              type="button"
              className={name === range ? 'is-on' : ''}
              disabled={series.length < Math.min(days, 22)}
              onClick={() => setRange(name)}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      <svg
        ref={frame}
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Adjusted closing price over ${range}: ${share(change)}${overlay ? `; fair value ${price(target!)}, range ${price(modelRange!.low)} to ${price(modelRange!.high)}` : ''}`}
        onPointerMove={move}
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--brand)" stopOpacity="0.20" />
            <stop offset="70%" stopColor="var(--brand)" stopOpacity="0.05" />
            <stop offset="100%" stopColor="var(--brand)" stopOpacity="0" />
          </linearGradient>
          {overlay && (
            <linearGradient id={`${gradId}-fan`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--up)" stopOpacity="0.12" />
              <stop offset="50%" stopColor="var(--caveat)" stopOpacity="0.08" />
              <stop offset="100%" stopColor="var(--down)" stopOpacity="0.12" />
            </linearGradient>
          )}
        </defs>
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <line
            key={f}
            className="co-grid"
            x1={PAD.left}
            x2={chartRight}
            y1={y(low + f * span)}
            y2={y(low + f * span)}
          />
        ))}
        {[0, 0.5, 1].map((f) => (
          <text key={f} className="co-axis" x={chartRight + 6} y={y(low + f * span) + 4}>
            {fixed(low + f * span, 0)}
          </text>
        ))}
        {ticks.map((i) => (
          <text
            key={i}
            className="co-axis"
            x={x(i)}
            y={H - 6}
            textAnchor={i === 0 ? 'start' : i === shown.length - 1 ? 'end' : 'middle'}
          >
            {period(shown[i][0])}
          </text>
        ))}
        <path className="co-area" d={area} fill={`url(#${gradId})`} />
        <path className="co-line" d={line.join(' ')} />
        {overlay && modelRange && target != null && (
          <g className="co-forecast">
            <path
              className="co-forecast-band"
              d={`M${forecastX1},${y(lastPrice)} L${forecastXMid},${y(modelRange.high)} L${forecastXMid},${y(modelRange.low)} Z`}
              fill={`url(#${gradId}-fan)`}
            />
            <line className="co-forecast-line is-high" x1={forecastX1} y1={y(lastPrice)} x2={forecastXMid} y2={y(modelRange.high)} />
            <line className="co-forecast-line is-mid" x1={forecastX1} y1={y(lastPrice)} x2={forecastXMid} y2={y(target)} />
            <line className="co-forecast-line is-low" x1={forecastX1} y1={y(lastPrice)} x2={forecastXMid} y2={y(modelRange.low)} />
            <text className="co-forecast-label is-high" x={forecastXMid + 4} y={y(modelRange.high) + 4}>
              {price(modelRange.high)}
            </text>
            <text className="co-forecast-label is-mid" x={forecastXMid + 4} y={y(target) + 4}>
              {price(target)}
            </text>
            <text className="co-forecast-label is-low" x={forecastXMid + 4} y={y(modelRange.low) + 4}>
              {price(modelRange.low)}
            </text>
            {modelRange.high > lastPrice && (
              <text className="co-forecast-pct is-high" x={forecastXMid + 4} y={y(modelRange.high) - 6}>
                +{fixed((modelRange.high / lastPrice - 1) * 100, 0)}%
              </text>
            )}
            {modelRange.low < lastPrice && (
              <text className="co-forecast-pct is-low" x={forecastXMid + 4} y={y(modelRange.low) + 16}>
                {fixed((modelRange.low / lastPrice - 1) * 100, 0)}%
              </text>
            )}
            <circle className="co-forecast-current" cx={forecastX1} cy={y(lastPrice)} r={5} />
            <text className="co-forecast-current-label" x={forecastX1 - 8} y={y(lastPrice) - 10} textAnchor="end">
              {price(lastPrice)}
            </text>
          </g>
        )}
        {hover != null && at && (
          <g>
            <line
              className="co-cross"
              x1={x(hover)}
              x2={x(hover)}
              y1={PAD.top}
              y2={H - PAD.bottom}
            />
            <circle className="co-dot" cx={x(hover)} cy={y(at[1])} r={5} />
          </g>
        )}
      </svg>
      {overlay && (
        <div className="co-chart-legend" aria-label="Chart legend">
          <span><i className="is-price" /> Share price</span>
          <span><i className="is-fair" /> Fair value</span>
          <span><i className="is-range" /> Estimate range</span>
        </div>
      )}
    </div>
  );
}

/* ---------- bars: one measure, by period ---------- */

function Bars({ title, table, label }: { title: string; table: CompanyTable; label: string }) {
  const row = table.rows.find((r) => r.label === label);
  const points = (row?.values ?? [])
    .map((value, i) => ({ value, when: table.periods[i] }))
    .filter((p): p is { value: number; when: string } => p.value != null)
    .slice(-8);
  if (points.length < 2) return null;
  const top = Math.max(...points.map((p) => p.value), 0);
  const bottom = Math.min(...points.map((p) => p.value), 0);
  const span = top - bottom || 1;
  const BH = 150;
  const zero = (top / span) * BH;
  const last = points[points.length - 1];
  return (
    <figure className="co-bars">
      <figcaption>
        {title}
        <span className="ui-sub">
          {crore(last.value)}, {period(last.when)}
        </span>
        <Info>
          The last {points.length} periods held, in ₹ crore; a negative figure is drawn below
          the line in red. Hover or tap a bar for its figure.
        </Info>
      </figcaption>
      <div className="co-bars-plot" style={{ height: BH }}>
        <i className="co-zero" style={{ top: zero }} />
        {points.map((p) => {
          const size = (Math.abs(p.value) / span) * BH;
          return (
            <div
              key={p.when}
              className="co-bar-slot"
              title={`${period(p.when)}: ${crore(p.value)}`}
            >
              <span
                className={`co-bar${p.value < 0 ? ' is-neg' : ''}`}
                style={{ height: Math.max(size, 2), top: p.value >= 0 ? zero - size : zero }}
              />
            </div>
          );
        })}
      </div>
      <div className="co-bars-axis">
        {points.map((p) => (
          <span key={p.when}>{period(p.when)}</span>
        ))}
      </div>
    </figure>
  );
}

/* ---------- statements ---------- */

const STATEMENTS: [Statement, string][] = [
  ['quarters', 'Quarterly results'],
  ['profit-loss', 'Profit and loss'],
  ['balance-sheet', 'Balance sheet'],
  ['cash-flow', 'Cash flow'],
  ['ratios', 'Ratios'],
  ['shareholding', 'Shareholding'],
];

type Statement = 'quarters' | 'profit-loss' | 'balance-sheet' | 'cash-flow' | 'ratios' | 'shareholding';

function Statements({ tables }: { tables: Record<string, CompanyTable> }) {
  const [which, setWhich] = useState<Statement>('quarters');
  const table = tables[which];
  const periods = table?.periods.slice(-8) ?? [];
  const skip = (table?.periods.length ?? 0) - periods.length;
  const isShare = which === 'shareholding';
  return (
    <section className="tpanel">
      <Heading
        title="Statements"
        sub={isShare ? '% of shares' : '₹ crore'}
        info="The last eight periods in the screener.in file. Swipe the table sideways on a phone; the first column stays put."
      />
      <div className="co-tabs">
        <Seg value={which} options={STATEMENTS} onChange={setWhich} label="Statement" />
      </div>
      {!table || table.rows.length === 0 ? (
        <Empty reason="This statement is not in the file for this company." />
      ) : (
        <div className="co-table-wrap">
          <table className="co-table">
            <thead>
              <tr>
                <th scope="col">{isShare ? 'Holder, % of shares' : '₹ crore'}</th>
                {periods.map((p) => (
                  <th key={p} scope="col">
                    {period(p)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row) => (
                <tr key={row.label}>
                  <th scope="row">{row.label}</th>
                  {row.values.slice(skip).map((value, i) => (
                    <td key={periods[i]} className={value != null && value < 0 ? 'is-neg' : ''}>
                      {value == null
                        ? DASH
                        : value.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/* ---------- the page ---------- */

type View = 'overview' | 'financials' | 'peers' | 'news';
const VIEWS: [View, string][] = [
  ['overview', 'Overview'],
  ['financials', 'Financials'],
  ['peers', 'Peers'],
  ['news', 'News'],
];

// Read with `useParams`: Next 15 passes a page's `params` prop as a promise (T-4362).
export default function CompanyPageView() {
  const params = useParams<{ symbol: string }>();
  const symbol = decodeURIComponent(params?.symbol ?? '').toUpperCase();
  const [page, setPage] = useState<CompanyPage | null>(null);
  const [error, setError] = useState('');
  const [view, setViewState] = useState<View>('overview');
  // The tab is kept in the address (?view=peers), so a reload or a shared
  // link opens the same tab.
  useEffect(() => {
    const asked = new URLSearchParams(window.location.search).get('view');
    if (asked && VIEWS.some(([key]) => key === asked)) setViewState(asked as View);
  }, []);
  const setView = (next: View) => {
    setViewState(next);
    const url = new URL(window.location.href);
    url.searchParams.set('view', next);
    window.history.replaceState(null, '', url);
  };

  useEffect(() => {
    let live = true;
    setPage(null);
    setError('');
    companyPage(symbol)
      .then((reply) => {
        if (!live) return;
        if (reply.ok) setPage(reply);
        else setError(reply.error);
      })
      .catch((reason) => live && setError(String(reason)));
    return () => {
      live = false;
    };
  }, [symbol]);

  const top = (
    <div className="co-top">
      <Link href="/terminal" className="co-back">
        ← Back
      </Link>
      <Search />
    </div>
  );

  if (error)
    return (
      <main className="co-page">
        {top}
        <p className="co-error">{error}</p>
      </main>
    );
  if (!page)
    return (
      <main className="co-page">
        {top}
        <p className="tfine">Loading {symbol}…</p>
      </main>
    );

  const { profile, metrics, price: px, peers } = page;
  const move = px.close != null && px.previous_close ? px.close / px.previous_close - 1 : null;
  const position =
    px.close != null && px.high_52w != null && px.low_52w != null && px.high_52w > px.low_52w
      ? Math.max(0, Math.min(1, (px.close - px.low_52w) / (px.high_52w - px.low_52w)))
      : null;

  return (
    <main className="co-page">
      {top}
      <div className="co-grid-main">
        <aside className="co-side">
          <section className="tpanel co-id">
            <h1>{page.name || symbol}</h1>
            <p className="co-sym">
              NSE: {symbol}
              {profile.industry && ` · ${profile.industry}`}
            </p>
            <div className="co-price">
              <b>{price(px.close ?? profile.price)}</b>
              {move != null && <Move value={move} />}
              <Info>
                {px.day ? `Close on ${longDate(px.day)}` : 'Price from the fundamentals file'}
                {px.previous_close != null && `, previous close ${price(px.previous_close)}`}. The
                move is against the previous close.
              </Info>
            </div>
            <span className="co-price-date">{px.day ? longDate(px.day) : 'Fundamentals file'}</span>
            {px.provisional && (
              <p className="co-provisional">
                <Chip tone="warn">
                  Provisional {price(px.provisional.close)} on {longDate(px.provisional.d)}
                </Chip>
                <Info>
                  {longDate(px.provisional.d)}: {price(px.provisional.close)} at 15:29 from minute
                  bars ({share(px.close ? px.provisional.close / px.close - 1 : 0)}). NSE&apos;s
                  bhavcopy for that day is missing; this is replaced when it lands.
                </Info>
              </p>
            )}
            {px.low_52w != null && px.high_52w != null && px.close != null && px.high_52w > px.low_52w && (
              <div className="co-day-range">
                <span>{price(px.low_52w)}</span>
                <div className="co-day-range-track">
                  <span
                    className="co-day-range-fill"
                    style={{ width: `${Math.max(0, Math.min(1, (px.close - px.low_52w) / (px.high_52w - px.low_52w))) * 100}%` }}
                  />
                  <span
                    className="co-day-range-dot"
                    style={{ left: `${Math.max(0, Math.min(1, (px.close - px.low_52w) / (px.high_52w - px.low_52w))) * 100}%` }}
                  />
                </div>
                <span>{price(px.high_52w)}</span>
              </div>
            )}
            <Stats>
              <Stat label="Market cap" value={bigRupees(profile.market_cap)} />
              <Stat label="Volume" value={volume(px.volume)} />
            </Stats>
          </section>

          <section className="tpanel">
            <Heading title="Vitals" />
            <Stats>
              <Stat label="P/E" value={plain(profile.pe, 1)} />
              <Stat
                label="Industry median P/E"
                value={plain(peers.median_pe, 1)}
                info={
                  peers.median_pe != null
                    ? `The median P/E of the ${peers.pe_count} companies in ${peers.industry || 'the industry'} with positive earnings.`
                    : 'Too few companies in the industry have earnings to give a median.'
                }
              />
              <Stat label="ROCE" value={percent(profile.roce)} />
              <Stat label="ROE" value={percent(profile.roe)} />
              <Stat label="Debt to equity" value={plain(metrics.debt_to_equity)} />
              <Stat label="Dividend yield" value={percent(profile.dividend_yield, 2)} />
              <Stat label="Book value / share" value={price(profile.book_value)} />
              <Stat label="Promoter holding" value={percent(metrics.promoter_holding, 2)} />
            </Stats>
          </section>

          {profile.sector_levels.length > 0 && (
            <section className="tpanel">
              <Heading title="Classification" />
              <p className="co-crumbs">{profile.sector_levels.join(' › ')}</p>
              {profile.indices.length > 0 && (
                <ul className="co-chips">
                  {profile.indices.map((name) => (
                    <li key={name}>{name}</li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {page.not_held.length > 0 && (
            <section className="tpanel co-missing">
              <Heading
                title="Not held"
                sub={`${page.not_held.length} panels`}
                info="A broker's stock page often shows these. No file on this platform holds them, so they are listed rather than drawn empty or filled with a guess."
              />
              <ul className="co-chips">
                {page.not_held.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          )}

          <p className="co-source">
            screener.in · {longDate(page.as_of)}
            <Info>
              Fundamentals from screener.in, file of {longDate(page.as_of)}
              {page.consolidated === true && ', consolidated'}
              {page.consolidated === false && ', standalone'}. Not investment advice.
            </Info>
          </p>
        </aside>

        <div className="co-main">
          <div className="co-views">
            <Seg value={view} options={VIEWS} onChange={setView} label="Company view" />
          </div>

          {view === 'overview' && (
            <>
              {page.fair_value ? (
                <FairValuePanel value={page.fair_value} series={px.series} />
              ) : (
                <section className="tpanel">
                  <Heading title="Performance" />
                  <PriceChart series={px.series} />
                </section>
              )}

              <section className="tpanel">
                <Heading title="Key metrics" />
                <Stats>
                  <Stat
                    label="Operating margin"
                    value={share(metrics.operating_margin).replace('+', '')}
                  />
                  <Stat
                    label="Net profit margin"
                    value={share(metrics.net_margin).replace('+', '')}
                  />
                  <Stat
                    label="EPS, last 4 quarters"
                    value={price(metrics.eps_ttm)}
                    sub={metrics.eps != null ? `Annual ${price(metrics.eps)}` : undefined}
                  />
                  <Stat
                    label="Sales growth, year"
                    value={<Move value={metrics.sales_growth} />}
                    sub={metrics.annual_period ? `to ${period(metrics.annual_period)}` : undefined}
                  />
                  <Stat label="Profit growth, year" value={<Move value={metrics.profit_growth} />} />
                  <Stat
                    label="Last reported quarter"
                    value={metrics.quarter_period ? period(metrics.quarter_period) : DASH}
                    sub={
                      metrics.quarter_profit_growth != null ? (
                        <>
                          Profit <Move value={metrics.quarter_profit_growth} /> y/y
                        </>
                      ) : undefined
                    }
                  />
                </Stats>
                {position != null && (
                  <>
                    <Heading
                      title="52-week range"
                      sub="closing prices"
                      info="Where the last close sits between the lowest and highest close of the last 52 weeks."
                    />
                    <div className="co-range">
                      <span>{price(px.low_52w)}</span>
                      <div className="co-range-track">
                        <i style={{ left: `${position * 100}%` }} />
                      </div>
                      <span>{price(px.high_52w)}</span>
                    </div>
                  </>
                )}
              </section>

              <section className="tpanel">
                <Heading title="Earnings and revenue" />
                <div className="co-bars-row">
                  <Bars title="Sales, by quarter" table={page.tables.quarters} label="Sales" />
                  <Bars
                    title="Net profit, by quarter"
                    table={page.tables.quarters}
                    label="Net Profit"
                  />
                  <Bars title="Sales, by year" table={page.tables['profit-loss']} label="Sales" />
                  <Bars
                    title="Free cash flow, by year"
                    table={page.tables['cash-flow']}
                    label="Free Cash Flow"
                  />
                </div>
              </section>
            </>
          )}

          {view === 'financials' && <Statements tables={page.tables} />}

          {view === 'peers' && (
            <section className="tpanel">
              <Heading
                title={`Peers in ${peers.industry || 'the industry'}`}
                sub={`${peers.count} companies`}
                info="The largest companies in the same industry by market cap; this company is the bold first row. Swipe the table sideways on a phone."
              />
              {peers.rows.length === 0 ? (
                <Empty reason="No other company in the file shares this industry." />
              ) : (
              <div className="co-table-wrap">
                <table className="co-table">
                  <thead>
                    <tr>
                      <th scope="col">Company</th>
                      <th scope="col">Market cap</th>
                      <th scope="col">P/E</th>
                      <th scope="col">ROCE</th>
                      <th scope="col">ROE</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="is-self">
                      <th scope="row">{page.name || symbol}</th>
                      <td>{bigRupees(profile.market_cap)}</td>
                      <td>{plain(profile.pe, 1)}</td>
                      <td>{percent(profile.roce)}</td>
                      <td>{percent(profile.roe)}</td>
                    </tr>
                    {peers.rows.map((peer) => (
                      <tr key={peer.symbol}>
                        <th scope="row">
                          <Link href={`/terminal/company/${encodeURIComponent(peer.symbol)}`}>
                            {peer.name || peer.symbol}
                          </Link>
                        </th>
                        <td>{bigRupees(peer.market_cap)}</td>
                        <td>{plain(peer.pe, 1)}</td>
                        <td>{percent(peer.roce)}</td>
                        <td>{percent(peer.roe)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              )}
            </section>
          )}

          {view === 'news' && (
            <section className="tpanel">
              <Heading
                title="News"
                sub={`${page.news.length} headlines`}
                info={`Headlines from the news archive tagged ${symbol} in the last three months. Links open the publisher's page.`}
              />
              {page.news_tone && (
                <p className="co-news-tone">
                  News tone over {page.news_tone.days} days: {page.news_tone.mean >= 0 ? '+' : ''}
                  {page.news_tone.mean.toFixed(2)} from {page.news_tone.n} headlines ({page.news_tone.positive} positive,{' '}
                  {page.news_tone.negative} negative), on a scale of -1 to +1. Scored by a news-sentiment model and
                  corrected by the news rules; not a signal.
                </p>
              )}
              {page.news.length === 0 ? (
                <Empty reason={`No headline in the last three months is tagged ${symbol}.`} />
              ) : (
                <ul className="co-news">
                  {page.news.map((item) => (
                    <li key={item.link}>
                      <a href={item.link} target="_blank" rel="noreferrer noopener">
                        {item.title}
                      </a>
                      <small>
                        {item.publisher}
                        {item.time && ` · ${longDate(item.time)}`}
                        {item.tone && ` · tone ${item.tone}`}
                        {item.rule && ` (rule ${item.rule})`}
                      </small>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </div>
      </div>
    </main>
  );
}
