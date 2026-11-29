'use client';

/**
 * India → Economy: the official macro numbers, each as it was known (ADR-225).
 *
 * Four regime tiles, one card per signal with its last three years, the
 * releases due in the next five weeks, and how much the market has moved on
 * each kind of release day. Self-contained like the FII/DII panel: its own
 * route (`/api/india-macro`), stylesheet (`economy.css`) and `--ec-*` tokens.
 * Numbers and pictures; the words are behind the info buttons (ADR-082).
 * Context, not a signal: nothing here has passed the gate.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { IndiaMacro, MacroCard, ReleaseMove } from '@/lib/api';
import { Info } from './ui';
import './economy.css';

type Ready = Extract<IndiaMacro, { available: true }>;

/** How often the tab asks again on its own. The API rebuilds when a store file changes. */
const REFRESH_MS = 5 * 60 * 1000;

/**
 * The economy as of now, kept fresh: read on mount, every five minutes, and
 * when the window comes back into view, so a release that lands while the tab
 * is open shows up without a reload. `reload(true)` skips the API's cache.
 */
export function useIndiaMacro(): {
  data: IndiaMacro | null;
  error: string;
  loading: boolean;
  checked: Date | null;
  reload: (fresh?: boolean) => void;
} {
  const [data, setData] = useState<IndiaMacro | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [checked, setChecked] = useState<Date | null>(null);
  const alive = useRef(true);
  const reload = useCallback((fresh = false) => {
    setLoading(true);
    api
      .indiaMacro(fresh)
      .then((next) => {
        if (!alive.current) return;
        setData(next);
        setError('');
        setChecked(new Date());
      })
      .catch((e) => alive.current && setError(e instanceof Error ? e.message : String(e)))
      .finally(() => alive.current && setLoading(false));
  }, []);
  useEffect(() => {
    alive.current = true;
    reload();
    const timer = window.setInterval(() => reload(), REFRESH_MS);
    const onShow = () => {
      if (document.visibilityState === 'visible') reload();
    };
    document.addEventListener('visibilitychange', onShow);
    return () => {
      alive.current = false;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onShow);
    };
  }, [reload]);
  return { data, error, loading, checked, reload };
}

const num = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? '—' : value.toLocaleString('en-IN', { maximumFractionDigits: digits });

const pct = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? '—' : `${value.toFixed(digits)}%`;

/** A change with its sign and an arrow: colour is never the only signal. */
function Delta({ value, unit, good }: { value: number | null | undefined; unit: string; good?: 'up' | 'down' }) {
  if (value === null || value === undefined) return <span className="ec-delta">—</span>;
  const flat = Math.abs(value) < 0.05;
  const arrow = flat ? '→' : value > 0 ? '↑' : '↓';
  const tone = flat || !good ? '' : (value > 0) === (good === 'up') ? 'ec-good' : 'ec-bad';
  const size = Math.abs(value).toLocaleString('en-IN', { maximumFractionDigits: 2 });
  const shown =
    unit === '%'
      ? `${size} pts`
      : unit === 'US$ mn'
        ? `$${(Math.abs(value) / 1000).toFixed(1)}bn`
        : unit === '₹ crore'
          ? `₹${(Math.abs(value) / 1000).toFixed(0)}k cr`
          : unit === 'MW'
            ? `${(Math.abs(value) / 1000).toFixed(1)} GW`
            : size;
  return (
    <span className={`ec-delta ${tone}`}>
      <i aria-hidden="true">{arrow}</i>
      {flat ? 'flat' : `${value > 0 ? '+' : '−'}${shown}`}
    </span>
  );
}

/** A signal's display name; the API sends it with the card. */
export const macroName = (card: Pick<MacroCard, 'name' | 'label'>) => card.label || card.name;

function value(card: MacroCard) {
  if (card.unit === 'US$ mn') {
    const bn = (card.value ?? 0) / 1000;
    return `${bn < 0 ? '−' : ''}$${num(Math.abs(bn), 1)}bn`;
  }
  if (card.unit === '₹ crore') return `₹${num((card.value ?? 0) / 100000, 2)} lakh cr`;
  if (card.unit === 'MW') return `${num((card.value ?? 0) / 1000, 1)} GW`;
  if (card.unit === '%') return pct(card.value, 2);
  return num(card.value, 1);
}

/** One number in a card's unit, as the tooltip and the axis show it. */
function fmt(value: number, unit: string) {
  if (unit === 'US$ mn') return `${value < 0 ? '−' : ''}$${num(Math.abs(value) / 1000, 1)}bn`;
  if (unit === '₹ crore') return `₹${num(value / 100000, 2)} lakh cr`;
  if (unit === 'MW') return `${num(value / 1000, 1)} GW`;
  if (unit === '%') return pct(value, 2);
  return num(value, 1);
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** `2026-10` → "Oct 2026"; `2026-11-28` → "28 Nov 2026". */
function periodLabel(period: string) {
  const [y, m, d] = period.split('-');
  const month = MONTHS[Number(m) - 1] ?? m;
  return d ? `${Number(d)} ${month} ${y}` : `${month} ${y}`;
}

const RANGES: [string, number][] = [
  ['1Y', 1],
  ['3Y', 3],
  ['5Y', 5],
  ['All', 0],
];

/** Index of the first point within `years` of the newest one (0 for all). */
function within(periods: string[], years: number) {
  if (!years || !periods.length) return 0;
  const last = periods[periods.length - 1];
  const cut = `${Number(last.slice(0, 4)) - years}${last.slice(4)}`;
  const at = periods.findIndex((p) => p > cut);
  return at < 0 ? 0 : at;
}

/**
 * A card's history as a small interactive chart: a dot per reading, a
 * crosshair with the period and value under the pointer (mouse, touch or the
 * arrow keys), and 1Y / 3Y / 5Y / All ranges.
 */
function Chart({
  periods,
  values,
  unit,
  band,
}: {
  periods: string[];
  values: number[];
  unit: string;
  band?: [number, number];
}) {
  const [years, setYears] = useState(3);
  const [hover, setHover] = useState<number | null>(null);
  const [width, setWidth] = useState(240);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const seen = new ResizeObserver(([entry]) => setWidth(Math.max(120, entry.contentRect.width)));
    seen.observe(el);
    return () => seen.disconnect();
  }, []);
  if (values.length < 2) return <div className="ec-line ec-line-empty" />;
  const start = within(periods, years);
  const ps = periods.slice(start);
  const vs = values.slice(start);
  const h = 72;
  const pad = 4;
  const lo = Math.min(...vs, ...(band ?? []));
  const hi = Math.max(...vs, ...(band ?? []));
  const span = hi - lo || 1;
  const x = (i: number) => pad + (vs.length === 1 ? 0 : (i / (vs.length - 1)) * (width - 2 * pad));
  const y = (v: number) => h - pad - ((v - lo) / span) * (h - 2 * pad);
  const pts = vs.map((v, i) => `${x(i)},${y(v)}`).join(' ');
  const shown = hover === null ? vs.length - 1 : Math.min(hover, vs.length - 1);
  const pick = (clientX: number) => {
    const rect = box.current?.getBoundingClientRect();
    if (!rect) return;
    const at = Math.round(((clientX - rect.left - pad) / (width - 2 * pad)) * (vs.length - 1));
    setHover(Math.max(0, Math.min(vs.length - 1, at)));
  };
  const dots = vs.length <= 80;
  return (
    <div className="ec-chart">
      <div className="ec-chart-head">
        <span className={`ec-read${hover === null ? ' ec-read-rest' : ''}`} aria-live="polite">
          <b>{fmt(vs[shown], unit)}</b> {periodLabel(ps[shown])}
        </span>
        <span className="ec-ranges" role="group" aria-label="range">
        {RANGES.map(([label, n]) => (
          <button
            key={label}
            type="button"
            className={n === years ? 'ec-on' : ''}
            aria-pressed={n === years}
            onClick={() => {
              setYears(n);
              setHover(null);
            }}
          >
            {label}
          </button>
        ))}
        </span>
      </div>
      <div
        ref={box}
        className="ec-plot"
        tabIndex={0}
        role="img"
        aria-label={`${periodLabel(ps[shown])}: ${fmt(vs[shown], unit)}. Arrow keys move along the line.`}
        onPointerMove={(e) => pick(e.clientX)}
        onPointerDown={(e) => pick(e.clientX)}
        onPointerLeave={() => setHover(null)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowLeft') setHover(Math.max(0, shown - 1));
          if (e.key === 'ArrowRight') setHover(Math.min(vs.length - 1, shown + 1));
        }}
      >
        <svg width="100%" height={h} viewBox={`0 0 ${width} ${h}`} preserveAspectRatio="none">
          {band && <rect className="ec-band" x="0" width={width} y={y(band[1])} height={Math.max(0, y(band[0]) - y(band[1]))} />}
          {lo < 0 && hi > 0 && <line className="ec-zero" x1="0" x2={width} y1={y(0)} y2={y(0)} />}
          <polyline points={pts} />
          {dots && vs.map((v, i) => <circle key={ps[i]} className="ec-dot" cx={x(i)} cy={y(v)} r={2.2} />)}
          {hover !== null && <line className="ec-cross" x1={x(shown)} x2={x(shown)} y1={0} y2={h} />}
          <circle className="ec-dot-on" cx={x(shown)} cy={y(vs[shown])} r={3.5} />
        </svg>
      </div>
      <div className="ec-axis">
        <span>{periodLabel(ps[0])}</span>
        <span>
          {fmt(lo, unit)} – {fmt(hi, unit)}
        </span>
        <span>{periodLabel(ps[ps.length - 1])}</span>
      </div>
    </div>
  );
}

function Card({ card }: { card: MacroCard }) {
  const band = card.name === 'cpi_yoy' ? ([2, 6] as [number, number]) : undefined;
  return (
    <div className="ec-card">
      <div className="ec-card-head">
        <span>{macroName(card)}</span>
        <Info align="right">
          {card.about}
          {card.sectors ? ` Usually read for: ${card.sectors}.` : ''}
          {card.available && card.known_at
            ? ` This reading (${card.period}) became public ${card.known_at.slice(0, 16).replace('T', ' ')} IST.`
            : ''}
          {' '}Context, not a signal: not gated.
        </Info>
      </div>
      {!card.available ? (
        <div className="ec-empty">Not held yet</div>
      ) : (
        <>
          <b className="ec-big">{value(card)}</b>
          <div className="ec-meta">
            <span>{card.period}</span>
            <Delta value={card.change_1m} unit={card.unit ?? ''} good={card.good || undefined} />
            <span className="ec-mute">3m</span>
            <Delta value={card.change_3m} unit={card.unit ?? ''} good={card.good || undefined} />
          </div>
          <Chart periods={card.history.periods} values={card.history.values} unit={card.unit ?? ''} band={band} />
          {card.sectors && <div className="ec-sectors">{card.sectors}</div>}
        </>
      )}
    </div>
  );
}

const BAND_WORD = { above: 'above band', inside: 'inside band', below: 'below band', unknown: '—' } as const;

function Regime({ r }: { r: Ready['regime'] }) {
  const i = r.inflation;
  const g = r.growth;
  const m = r.money;
  const e = r.external;
  return (
    <div className="ec-regime">
      <div className={`ec-tile ec-${i.band}`}>
        <span className="ec-tile-k">Inflation</span>
        <b>{pct(i.cpi, 2)}</b>
        <span className="ec-tile-v">
          {BAND_WORD[i.band]} · {i.trend}
        </span>
        <div className="ec-gauge" role="img" aria-label={`CPI ${pct(i.cpi)} against RBI's ${i.band_low}-${i.band_high}% band`}>
          <span className="ec-gauge-band" style={{ left: `${(i.band_low / 10) * 100}%`, width: `${((i.band_high - i.band_low) / 10) * 100}%` }} />
          {i.cpi !== null && <span className="ec-gauge-dot" style={{ left: `${Math.min(100, Math.max(0, (i.cpi / 10) * 100))}%` }} />}
        </div>
        <span className="ec-tile-f">WPI − CPI {i.wpi_minus_cpi === null ? '—' : `${i.wpi_minus_cpi > 0 ? '+' : ''}${i.wpi_minus_cpi} pts`}</span>
      </div>
      <div className="ec-tile">
        <span className="ec-tile-k">Growth</span>
        <b>{pct(g.gdp, 1)}</b>
        <span className="ec-tile-v">real GDP · IIP {pct(g.iip)} {g.trend}</span>
        <span className="ec-tile-f">Capital goods {pct(g.capex)}</span>
      </div>
      <div className="ec-tile">
        <span className="ec-tile-k">Money & rates</span>
        <b>{pct(m.repo, 2)}</b>
        <span className="ec-tile-v">repo · real {m.real_repo === null ? '—' : `${m.real_repo.toFixed(2)}%`}</span>
        <span className="ec-tile-f">
          Credit {pct(m.credit)} vs deposits {pct(m.deposits)}
        </span>
      </div>
      <div className="ec-tile">
        <span className="ec-tile-k">External</span>
        <b>{e.reserves_usd_bn === null ? '—' : `$${e.reserves_usd_bn}bn`}</b>
        <span className="ec-tile-v">forex reserves · {e.trend}</span>
        <span className="ec-tile-f">
          3 months {e.reserves_3m_usd_bn === null ? '—' : `${e.reserves_3m_usd_bn > 0 ? '+' : '−'}$${Math.abs(e.reserves_3m_usd_bn)}bn`}
        </span>
      </div>
    </div>
  );
}

function Upcoming({ items }: { items: Ready['upcoming'] }) {
  if (!items.length) return null;
  return (
    <section>
      <h3 className="report-h">
        Releases due
        <Info>
          When each next number is expected, from the official release calendar (CPI the 12th, WPI the 14th at noon, IIP
          and fuel demand the next month, GDP the end of the second month after the quarter, RBI&apos;s weekly statistics
          on Fridays, core sector the 20th, GST the 1st, the month&apos;s power demand the day after it ends), moved past
          weekends and NSE holidays. RBI policy decisions are the last day of each meeting on RBI&apos;s published schedule,
          at 10:00. Times err late: a number may come a little earlier.
        </Info>
      </h3>
      <ol className="tpanel ec-cal">
        {items.map((r) => (
          <li key={`${r.release}-${r.due}`}>
            <time>{new Date(r.due).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })}</time>
            <span>{r.release}</span>
            <span className="ec-mute">{r.period ? `for ${r.period}` : ''}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function Moves({ study }: { study: NonNullable<Ready['release_moves']> }) {
  const rows = Object.entries(study.releases) as [string, ReleaseMove][];
  const top = Math.max(1.3, ...rows.map(([, m]) => m['Nifty 50']?.ratio ?? 0));
  return (
    <section>
      <h3 className="report-h">
        Does the market move on release days?
        <Info>
          For every release from {study.window[0].slice(0, 4)} to {study.window[1].slice(0, 4)} (the research window), the
          size of Nifty 50&apos;s close-to-close move on the first session after the number became public, against every
          other session. 1.0× is an ordinary day. &quot;Rose / fell&quot; compares the print with the one before, not with a
          forecast (forecasts are not held). Weekly RBI statistics react on Mondays, which move more after any weekend, so
          that row mixes the release with the weekend. Description, not a strategy: research 211.
        </Info>
      </h3>
      <div className="tpanel ec-moves">
        {rows.map(([label, m]) => {
          const n = m['Nifty 50'];
          const b = m['Nifty Bank'];
          if (!n) return null;
          const dir = Object.entries(m.nifty_by_direction).filter(([, d]) => d.n >= 5);
          return (
            <div className="ec-move" key={label}>
              <span className="ec-move-k">{label}</span>
              <span className="ec-bar" role="img" aria-label={`${n.ratio} times an ordinary day`}>
                <span style={{ width: `${(n.ratio / top) * 100}%` }} className={n.ratio >= 1.1 ? 'ec-hot' : ''} />
                <i style={{ left: `${(1 / top) * 100}%` }} aria-hidden="true" />
              </span>
              <b>{n.ratio.toFixed(2)}×</b>
              <span className="ec-mute">
                {m.events} prints · |move| {n.mean_abs_pct.toFixed(2)}% · Bank {b ? `${b.ratio.toFixed(2)}×` : '—'}
              </span>
              {m.sectors && <SectorChips sectors={m.sectors} />}
              <span className="ec-dir">
                {dir.map(([side, d]) => (
                  <span key={side}>
                    {side} {d.mean_pct === null ? '—' : `${d.mean_pct > 0 ? '+' : ''}${d.mean_pct.toFixed(2)}%`}
                    {d.t !== null && Math.abs(d.t) >= 2 ? ' *' : ''}
                  </span>
                ))}
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/** The three sector indices that move most (and least) on a release day, against their own ordinary days. */
function SectorChips({ sectors }: { sectors: Record<string, { ratio: number }> }) {
  const ranked = Object.entries(sectors).sort((a, b) => b[1].ratio - a[1].ratio);
  if (ranked.length < 2) return null;
  const shown = [...ranked.slice(0, 3), ...ranked.slice(-1)];
  return (
    <span className="ec-sector-moves" aria-label="sector indices on release days">
      {shown.map(([name, m], i) => (
        <span key={name} className={m.ratio >= 1.15 ? 'ec-hot' : ''}>
          {i === shown.length - 1 ? 'least: ' : ''}
          {name.replace(/^Nifty /, '')} {m.ratio.toFixed(2)}×
        </span>
      ))}
    </span>
  );
}

/** One line for India → Overview: the four regime readings. */
export function MacroBackdrop({ onOpen }: { onOpen?: () => void }) {
  const { data } = useIndiaMacro();
  if (!data || !data.available) return null;
  const r = data.regime;
  return (
    <div className="ec-backdrop" aria-label="Economy">
      <span>
        CPI <b>{pct(r.inflation.cpi)}</b> {BAND_WORD[r.inflation.band]}
      </span>
      <span>
        GDP <b>{pct(r.growth.gdp)}</b>
      </span>
      <span>
        IIP <b>{pct(r.growth.iip)}</b> {r.growth.trend}
      </span>
      <span>
        Repo <b>{pct(r.money.repo, 2)}</b>
      </span>
      <span>
        Credit <b>{pct(r.money.credit)}</b>
      </span>
      <span>
        Reserves <b>{r.external.reserves_usd_bn === null ? '—' : `$${r.external.reserves_usd_bn}bn`}</b>
      </span>
      {onOpen && (
        <button type="button" className="ec-open" onClick={onOpen}>
          Economy →
        </button>
      )}
    </div>
  );
}

export function IndiaEconomy() {
  const { data, error, loading, checked, reload } = useIndiaMacro();
  return (
    <section className="ec">
      <h3 className="report-h ec-h">
        Economy
        {data?.available && <span className="tfine">as of {data.as_of.slice(0, 16).replace('T', ' ')} IST</span>}
        <button
          type="button"
          className="ec-refresh"
          onClick={() => reload(true)}
          disabled={loading}
          title={checked ? `Checked ${checked.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}; refreshes every 5 minutes` : 'Refresh'}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
        <Info>
          {data && !data.available
            ? `Not available: ${data.reason}.`
            : "India's official numbers from MoSPI (CPI, WPI, IIP, GDP), RBI (rates, reserves, credit, money), PPAC (fuel demand), OEA (core sector), GSTN (GST) and Grid-India (power demand), each shown only once it was public. The tab refreshes itself every five minutes, so a release shows up without a reload. Arrows are the change on the month and on three months before; green and red say which way is usually good for Indian equities. CPI's shaded band is RBI's 2-6% target range. Numbers published before 28 Nov 2026 carry today's revised values (S-079). Context, not a signal: nothing here has passed the gate."}
        </Info>
      </h3>
      {error && !data ? (
        <div className="tpanel ec-empty">Could not read the economy: {error}</div>
      ) : !data ? (
        <div className="tpanel ec-empty">Reading the economy…</div>
      ) : !data.available ? (
        <div className="tpanel ec-empty">Not held yet</div>
      ) : (
        <div className="ec-body">
          <Regime r={data.regime} />
          {data.groups.map((g) => (
            <section key={g.key}>
              <h4 className="ec-group">{g.label}</h4>
              <div className="ec-cards">
                {g.cards.map((c) => (
                  <Card key={c.name} card={c} />
                ))}
              </div>
            </section>
          ))}
          <Upcoming items={data.upcoming} />
          {data.release_moves && <Moves study={data.release_moves} />}
        </div>
      )}
    </section>
  );
}
