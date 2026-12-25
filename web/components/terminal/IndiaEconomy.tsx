'use client';

/**
 * India → Economy: the official macro numbers, each as it was known (ADR-225).
 *
 * One large chart to work with (ADR-252): the four regime tiles and the small
 * cards below put their number on it, another can be drawn beside it, and it
 * is read, zoomed and stepped through with the mouse or the arrow keys. Then
 * the releases due in the next five weeks, and how much the market has moved
 * on each kind of release day. Self-contained like the FII/DII panel: its own
 * route (`/api/india-macro`), stylesheet (`economy.css`) and `--ec-*` tokens.
 * Numbers and pictures; the words are behind the info buttons (ADR-082).
 * Context, not a signal: nothing here has passed the gate.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { api } from '@/lib/api';
import type { IndiaMacro, MacroCard, ReleaseMove } from '@/lib/api';
import { periodLabel, toPoints } from '@/lib/timeChart';
import { TimeChart } from './TimeChart';
import { Info, Seg, Sparkline } from './ui';
import './economy.css';

type Ready = Extract<IndiaMacro, { available: true }>;

/** How often the tab asks again on its own. The API rebuilds when a store file changes. */
const REFRESH_MS = 5 * 60 * 1000;

/**
 * The economy as of now, kept fresh: read on mount, every five minutes, and
 * when the window comes back into view, so a release that lands while the tab
 * is open shows up without a reload. `reload(true)` skips the API's cache.
 */
function useIndiaMacro(): {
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
const macroName = (card: Pick<MacroCard, 'name' | 'label'>) => card.label || card.name;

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

const RANGES: [string, string][] = [
  ['1', '1Y'],
  ['3', '3Y'],
  ['5', '5Y'],
  ['0', 'All'],
];

/** The moment `years` before the newest reading; 0 for everything. */
function since(points: { at: number }[], years: number) {
  if (!years || !points.length) return 0;
  const last = new Date(points[points.length - 1].at);
  return Date.UTC(last.getUTCFullYear() - years, last.getUTCMonth(), last.getUTCDate());
}

/** RBI's target band, for the one series it is set on. */
const CPI_BAND = { low: 2, high: 6, label: 'RBI’s 2 to 6% band' };

/** The number being looked at, large, with another beside it if wanted. */
function Explorer({ cards, picked, onPick }: { cards: MacroCard[]; picked: string; onPick: (name: string) => void }) {
  const [years, setYears] = useState('3');
  const [beside, setBeside] = useState('');
  const [zoomed, setZoomed] = useState(false);
  const at = Math.max(0, cards.findIndex((c) => c.name === picked));
  const card = cards[at];
  const second = cards.find((c) => c.name === beside && c.name !== card.name);
  const series = (c: MacroCard) => ({
    name: macroName(c),
    points: toPoints(c.history.periods, c.history.values),
    show: (v: number) => fmt(v, c.unit ?? ''),
    held: c.name === 'repo_rate',
  });
  const main = useMemo(() => series(card), [card]);
  const other = useMemo(() => second && series(second), [second]);
  // A series held for a few months has nothing to say about "3 years".
  const span = main.points.length ? (main.points[main.points.length - 1].at - main.points[0].at) / (365.25 * 86_400_000) : 0;
  const ranges = RANGES.filter(([n]) => n === '0' || Number(n) < span);
  const range = ranges.some(([n]) => n === years) ? years : '0';
  const step = (by: number) => onPick(cards[(at + by + cards.length) % cards.length].name);
  return (
    <section className="tpanel ec-explorer" aria-label="Chart">
      <header>
        <span className="ec-step">
          <button type="button" className="ticon sm" aria-label="Previous number" onClick={() => step(-1)}>
            <ChevronLeft size={16} aria-hidden="true" />
          </button>
          <select aria-label="Number on the chart" value={card.name} onChange={(event) => onPick(event.target.value)}>
            {cards.map((c) => (
              <option key={c.name} value={c.name}>
                {macroName(c)}
              </option>
            ))}
          </select>
          <button type="button" className="ticon sm" aria-label="Next number" onClick={() => step(1)}>
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        </span>
        <label className="ec-beside">
          beside
          <select value={second ? beside : ''} onChange={(event) => setBeside(event.target.value)}>
            <option value="">nothing</option>
            {cards
              .filter((c) => c.name !== card.name)
              .map((c) => (
                <option key={c.name} value={c.name}>
                  {macroName(c)}
                </option>
              ))}
          </select>
        </label>
        {ranges.length > 1 && <Seg label="Range" value={range} options={ranges} onChange={setYears} />}
      </header>
      <TimeChart main={main} other={other} from={since(main.points, Number(range))} band={card.name === 'cpi_yoy' ? CPI_BAND : undefined} onZoom={setZoomed} />
      <footer>
        <span>
          {card.about}
          {card.sectors ? ` Usually read for: ${card.sectors}.` : ''}
          {card.known_at ? ` The latest reading became public ${card.known_at.slice(0, 16).replace('T', ' ')} IST.` : ''}
        </span>
        <span className="ec-hint">{zoomed ? 'Double-click to see it all again' : 'Drag across the chart to look closer'}</span>
      </footer>
    </section>
  );
}

function Card({ card, on, onPick }: { card: MacroCard; on: boolean; onPick: () => void }) {
  if (!card.available)
    return (
      <div className="ec-card" data-empty>
        <span className="ec-card-k">{macroName(card)}</span>
        <span className="ec-mute">Not held yet</span>
      </div>
    );
  return (
    <button type="button" className="ec-card" aria-pressed={on} onClick={onPick}>
      <span className="ec-card-k">{macroName(card)}</span>
      <b className="ec-big">{value(card)}</b>
      <span className="ec-meta">
        <Delta value={card.change_1m} unit={card.unit ?? ''} good={card.good || undefined} />
        <span className="ec-mute">{periodLabel(card.period ?? '')}</span>
      </span>
      <Sparkline values={card.history.values.slice(-36)} height={34} />
    </button>
  );
}

const BAND_WORD = { above: 'above band', inside: 'inside band', below: 'below band', unknown: '—' } as const;

function Regime({ r, picked, onPick }: { r: Ready['regime']; picked: string; onPick: (name: string) => void }) {
  const i = r.inflation;
  const g = r.growth;
  const m = r.money;
  const e = r.external;
  return (
    <div className="ec-regime">
      <button type="button" className={`ec-tile ec-${i.band}`} aria-pressed={picked === 'cpi_yoy'} onClick={() => onPick('cpi_yoy')}>
        <span className="ec-tile-k">Inflation</span>
        <b>{pct(i.cpi, 2)}</b>
        <span className="ec-tile-v">
          {BAND_WORD[i.band]} · {i.trend}
        </span>
        <span className="ec-gauge" role="img" aria-label={`CPI ${pct(i.cpi)} against RBI's ${i.band_low}-${i.band_high}% band`}>
          <span className="ec-gauge-band" style={{ left: `${(i.band_low / 10) * 100}%`, width: `${((i.band_high - i.band_low) / 10) * 100}%` }} />
          {i.cpi !== null && <span className="ec-gauge-dot" style={{ left: `${Math.min(100, Math.max(0, (i.cpi / 10) * 100))}%` }} />}
        </span>
        <span className="ec-tile-f">WPI − CPI {i.wpi_minus_cpi === null ? '—' : `${i.wpi_minus_cpi > 0 ? '+' : ''}${i.wpi_minus_cpi} pts`}</span>
      </button>
      <button type="button" className="ec-tile" aria-pressed={picked === 'gdp_real_yoy'} onClick={() => onPick('gdp_real_yoy')}>
        <span className="ec-tile-k">Growth</span>
        <b>{pct(g.gdp, 1)}</b>
        <span className="ec-tile-v">real GDP · IIP {pct(g.iip)} {g.trend}</span>
        <span className="ec-tile-f">Capital goods {pct(g.capex)}</span>
      </button>
      <button type="button" className="ec-tile" aria-pressed={picked === 'repo_rate'} onClick={() => onPick('repo_rate')}>
        <span className="ec-tile-k">Money & rates</span>
        <b>{pct(m.repo, 2)}</b>
        <span className="ec-tile-v">repo · real {m.real_repo === null ? '—' : fmt(m.real_repo, '%').replace('-', '−')}</span>
        <span className="ec-tile-f">
          Credit {pct(m.credit)} vs deposits {pct(m.deposits)}
        </span>
      </button>
      <button type="button" className="ec-tile" aria-pressed={picked === 'fx_reserves_usd'} onClick={() => onPick('fx_reserves_usd')}>
        <span className="ec-tile-k">External</span>
        <b>{e.reserves_usd_bn === null ? '—' : `$${e.reserves_usd_bn}bn`}</b>
        <span className="ec-tile-v">forex reserves · {e.trend}</span>
        <span className="ec-tile-f">
          3 months {e.reserves_3m_usd_bn === null ? '—' : `${e.reserves_3m_usd_bn > 0 ? '+' : '−'}$${Math.abs(e.reserves_3m_usd_bn)}bn`}
        </span>
      </button>
    </div>
  );
}

const istDay = (at: string | number | Date) => new Date(at).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

/** What the page says about a release past its time: late from the next morning, until then expected. */
function overdueWord(item: Ready['overdue'][number]) {
  if (item.status === 'late') return 'late';
  return istDay(item.due) === istDay(Date.now()) ? 'due today' : 'not out yet';
}

/** When the release job last looked. A day without a look means its schedule is off or the Mac was. */
function Checked({ checks }: { checks: Ready['checks'] }) {
  const at = checks.at ? new Date(checks.at) : null;
  if (!at || Date.now() - at.getTime() > 24 * 3_600_000)
    return <span className="tfine ec-warned">New releases are not being checked for{at ? ` since ${at.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })}` : ''}</span>;
  const time = at.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' });
  const day = istDay(at) === istDay(Date.now()) ? '' : 'yesterday ';
  return (
    <span className="tfine">
      checked for releases {day}
      {time}
      {checks.problems.length > 0 && <span className="ec-warned"> · no answer from {checks.problems.map((p) => SOURCE_NAME[p] ?? p).join(', ')}</span>}
    </span>
  );
}

const SOURCE_NAME: Record<string, string> = { mospi: 'MoSPI', rbi: 'RBI', ppac: 'PPAC', oea: 'OEA', gstn: 'GSTN', grid_india: 'Grid-India' };

function Upcoming({ items, overdue, onPick }: { items: Ready['upcoming']; overdue: Ready['overdue']; onPick: (name: string) => void }) {
  if (!items.length && !overdue.length) return null;
  return (
    <section>
      <h3 className="report-h">
        Releases due
        <Info>
          When each next number is expected, from the official release calendar (CPI the 12th, WPI the 14th at noon, IIP
          and fuel demand the next month, GDP the end of the second month after the quarter, RBI&apos;s weekly statistics
          on Fridays, core sector the 20th, GST the 1st, the month&apos;s power demand the day after it ends), moved past
          weekends and NSE holidays. RBI policy decisions are the last day of each meeting on RBI&apos;s published schedule,
          at 10:00. Times err late: a number may come a little earlier. A release past its time stays at the top until it is
          held; it is called late from 9:00 the next morning, and the job that fetches it keeps asking.
        </Info>
      </h3>
      <ol className="tpanel ec-cal">
        {overdue.map((r) => (
          <li key={`${r.release}-${r.due}`} data-status={r.status}>
            <time>{new Date(r.due).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })}</time>
            <button type="button" onClick={() => onPick(r.signal)}>
              {r.release}
            </button>
            <span className="ec-status">
              {overdueWord(r)}
              {r.period ? `, for ${periodLabel(r.period)}` : ''}
            </span>
          </li>
        ))}
        {items.map((r) => (
          <li key={`${r.release}-${r.due}`}>
            <time>{new Date(r.due).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })}</time>
            <button type="button" onClick={() => onPick(r.signal)}>
              {r.release}
            </button>
            <span className="ec-mute">{r.period ? `for ${periodLabel(r.period)}` : ''}</span>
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
                Nifty moved {n.mean_abs_pct.toFixed(2)}% on {m.events} release days{b ? `, Bank Nifty ${b.ratio.toFixed(2)}× its usual` : ''}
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

export function IndiaEconomy() {
  const { data, error, loading, checked, reload } = useIndiaMacro();
  const [picked, setPicked] = useState('cpi_yoy');
  const [group, setGroup] = useState('');
  const top = useRef<HTMLDivElement>(null);
  const groups = useMemo(() => (data?.available ? data.groups : []), [data]);
  const cards = useMemo(() => groups.flatMap((g) => g.cards).filter((c) => c.available && c.history.values.length > 1), [groups]);
  const shown = groups.find((g) => g.key === group) ?? groups[0];
  /** Put a number on the chart, and open the group it is in. */
  const pick = (name: string) => {
    if (!cards.some((c) => c.name === name)) return;
    setPicked(name);
    setGroup(groups.find((g) => g.cards.some((c) => c.name === name))?.key ?? '');
    top.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  };
  return (
    <section className="ec">
      <h3 className="report-h ec-h">
        Economy
        {data?.available && <span className="tfine">as of {data.as_of.slice(0, 16).replace('T', ' ')} IST</span>}
        {data?.available && <Checked checks={data.checks} />}
        <button
          type="button"
          className="tbtn sm ghost-line ec-refresh"
          onClick={() => reload(true)}
          disabled={loading}
          title={checked ? `Checked ${checked.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}; refreshes every 5 minutes` : 'Refresh'}
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
        <Info>
          {data && !data.available
            ? `Not available: ${data.reason}.`
            : "India's official numbers from MoSPI (CPI, WPI, IIP, GDP), RBI (rates, reserves, credit, money), PPAC (fuel demand), OEA (core sector), GSTN (GST) and Grid-India (power demand), each shown only once it was public. The tab refreshes itself every five minutes, so a release shows up without a reload. Arrows are the change on the month and on three months before; green and red say which way is usually good for Indian equities. Press a tile, a card or a release to put its number on the chart. Numbers published before 28 Nov 2026 carry today's revised values (S-079). Context, not a signal: nothing here has passed the gate."}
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
          <Regime r={data.regime} picked={picked} onPick={pick} />
          {cards.length > 0 && shown && (
            <div className="ec-work" ref={top}>
              <Explorer cards={cards} picked={picked} onPick={pick} />
              <div>
                <Seg label="Group" value={shown.key} options={data.groups.map((g) => [g.key, g.label.split(':')[0]] as [string, string])} onChange={setGroup} />
                <div className="ec-cards">
                  {shown.cards.map((c) => (
                    <Card key={c.name} card={c} on={c.name === picked} onPick={() => pick(c.name)} />
                  ))}
                </div>
              </div>
            </div>
          )}
          <div className="ec-under">
            <Upcoming items={data.upcoming} overdue={data.overdue} onPick={pick} />
            {data.release_moves && <Moves study={data.release_moves} />}
          </div>
        </div>
      )}
    </section>
  );
}
