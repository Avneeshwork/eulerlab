'use client';

/**
 * The trader's first screen.
 *
 * Designed against Finviz, Benzinga Pro and Koyfin (docs/RESEARCH/021), each of
 * which contributes one thing: the map, the why, and the cross-asset context.
 * The cross-asset counts and the evidence band were removed on the operator's
 * request (2026-11-04): the dashboard is for the market, not the platform's census.
 *
 * The band order is the design. Most dashboards open with a price, and a price
 * without regime is nearly useless — +0.4% in a calm uptrend and +0.4% inside a
 * volatility spike are different facts about different markets. So the shape of
 * the session comes first and the numbers come second.
 *
 * Bands that cannot be filled say so. A panel reading "no news source is
 * connected" is a shopping list; the same panel quietly omitted is invisible,
 * and the reader never learns their movers have no reasons attached.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { agentsApi, api } from '@/lib/api';
import { useSay } from '@/lib/desk';
import type { Say } from '@/lib/desk';
import { marketHours } from '@/lib/rooms';
import { usePoll } from '@/lib/usePoll';
import { Skeleton } from '@/components/terminal/Skeleton';
import { Info } from './ui';
import { FiiDiiFlows } from './FiiDiiFlows';
import { IndiaEconomy } from './IndiaEconomy';
import { DealsFilings } from './DealsFilings';
import type { IndexLevel, MarketBrief, MarketContext, Snapshot, Story, Tile, WorldMover } from '@/lib/api';
import {
  PLAIN_NAME,
  PositioningContext,
  PulseCards,
  SectorContext,
  SectorRotation,
  ValuationContext,
  WatchContext,
  useMarketContext,
} from './MarketContext';
import { MarketBoard } from './MarketBoard';
import { TodayDesk } from './TodayDesk';

/** A sign only when the rounded number has one: -0.0004 read "−0.0%". */
const signed = (shown: string, value: number) =>
  Number(shown) === 0 ? `${shown}%` : `${value >= 0 ? '+' : '−'}${shown}%`;

const pct = (value: number, digits = 2) => signed(Math.abs(value * 100).toFixed(digits), value);

/** Already-percent values. `pct` takes a fraction and multiplies by 100, which
 *  is right for the panel's returns and wrong for anything a quote API hands
 *  over — those arrive as percent already, and running them through `pct`
 *  rendered NIFTY's +0.20% as "+20.00%" and INDIA VIX's -3.30% as "-330.00%". */
const pctRaw = (value: number, digits = 2) => signed(Math.abs(value).toFixed(digits), value);

const crore = (value: number) =>
  value >= 1e7 ? `₹${(value / 1e7).toFixed(1)}Cr` : `₹${(value / 1e5).toFixed(1)}L`;

/** Six steps rather than a continuous ramp.
 *
 * A gradient makes every tile a slightly different colour and none of them
 * readable; steps let the eye bin a tile instantly, which is the whole reason
 * the map beats a table. */
/** "40m", "5h", "2d" — an age is only useful if it reads at a glance. */
function age(hours: number): string {
  if (hours < 0) return '';
  if (hours < 1) return `${Math.round(hours * 60)}m`;
  if (hours < 48) return `${Math.round(hours)}h`;
  return `${Math.round(hours / 24)}d`;
}

/** One index cell. Level above, change below, colour carrying the sign. */
function IndexCell({ level, muted = false }: { level: IndexLevel; muted?: boolean }) {
  const up = level.change_pct >= 0;
  return (
    <div
      className={muted ? 'ixcell muted' : 'ixcell'}
      title={`${level.name} · ${level.symbol} · via ${level.source}`}
    >
      <span className="ixname">{level.name}</span>
      <span className="ixlast">
        {level.last.toLocaleString('en-IN', {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })}
      </span>
      <span className={up ? 'ixchg up' : 'ixchg dn'}>{pctRaw(level.change_pct, 2)}</span>
    </div>
  );
}

/** The ribbon: India first because it is the market being traded, then the
 *  overnight context that set the tone before it opened. */
function IndexRibbon({
  groups,
  market,
}: {
  groups: Record<Market, IndexLevel[]>;
  market: Market;
}) {
  // The selected market leads; everything else stays visible but demoted.
  // Hiding the rest would be worse than the old undifferentiated strip — an
  // Indian trader reads NIFTY against last night's S&P and this morning's
  // USD/INR, and a view with only one of those is missing the comparison that
  // makes the strip worth its height.
  const lead = groups[market] ?? [];
  const rest = (Object.keys(groups) as Market[])
    .filter((k) => k !== market)
    .flatMap((k) => groups[k] ?? []);
  if (!lead.length && !rest.length) return null;
  return (
    <div className="ixribbon">
      {lead.map((l) => (
        <IndexCell key={l.symbol} level={l} />
      ))}
      {lead.length > 0 && rest.length > 0 && <span className="ixsplit" aria-hidden="true" />}
      {rest.map((l) => (
        <IndexCell key={l.symbol} level={l} muted />
      ))}
    </div>
  );
}

/** World movers, grouped by kind. Separate from the India movers table
 *  because they answer a different question — that one asks what moved in the
 *  book being traded, this one asks what moved everywhere else overnight. */
function WorldMovers({ rows }: { rows: WorldMover[] }) {
  const groups: [string, string][] = [
    ['gainer', 'Gainers'],
    ['loser', 'Losers'],
    ['active', 'Most active'],
  ];
  return (
    <div className="tgrid">
      {groups.map(([kind, label]) => {
        const kept = rows.filter((r) => r.kind === kind).slice(0, 6);
        return (
          <div className="tpanel" key={kind}>
            <h3>{label}</h3>
            <table className="ttable">
              <tbody>
                {kept.map((r) => (
                  <tr key={`${kind}-${r.symbol}`}>
                    <td>
                      <b>{r.symbol}</b>
                      <div className="tfine">{r.name.slice(0, 26) || r.exchange}</div>
                    </td>
                    <td className="r">
                      <b className={r.change_pct >= 0 ? 'up' : 'dn'}>{pctRaw(r.change_pct, 1)}</b>
                      <div className="tfine">${r.price.toFixed(2)}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {kept.length === 0 && <div className="tempty">Nothing to show.</div>}
          </div>
        );
      })}
    </div>
  );
}

/** US sectors, ranked. The US view's answer to India's constituent map — this
 *  platform holds no US price panel, so eleven named sectors with an average
 *  change is the most honest shape-of-the-session it can draw. */
function SectorStrip({ rows }: { rows: { sector: string; change_pct: number }[] }) {
  if (!rows.length) return null;
  const widest = Math.max(...rows.map((r) => Math.abs(r.change_pct)), 0.01);
  return (
    <div className="secstrip">
      {rows.map((r) => (
        <div className="secrow" key={r.sector}>
          <span className="secname">{r.sector}</span>
          <span className="secbar">
            <i
              className={r.change_pct >= 0 ? 'up' : 'dn'}
              style={{ width: `${(Math.abs(r.change_pct) / widest) * 100}%` }}
            />
          </span>
          <b className={r.change_pct >= 0 ? 'up' : 'dn'}>{pctRaw(r.change_pct, 2)}</b>
        </div>
      ))}
    </div>
  );
}

type Market = 'IN' | 'US' | 'CRYPTO' | 'FX';

/** The India view's tabs (research 121): the verdict first, detail a click away. */
type View = 'overview' | 'sectors' | 'money' | 'economy' | 'deals' | 'watch';
const VIEWS: [View, string, string][] = [
  ['overview', 'Overview', 'What is on your desk, the market pulse, the indices'],
  ['sectors', 'Sectors', 'Which sectors lead and lag Nifty, their rotation, the map, and how dear the market is'],
  ['money', 'Big money', 'FII/DII cash flows, who holds index futures, and what options price'],
  ['economy', 'Economy', 'CPI, WPI, IIP, GDP, RBI rates, reserves and credit, fuel demand, and the releases due'],
  ['deals', 'Deals & filings', 'Bulk and block deals, F&O ban, margin funding, shorts, promoter filings, pledges, IPOs'],
  ['watch', 'Stocks to watch', 'Movers, new highs and lows, delivery spikes'],
];

const MARKETS: [Market, string, string][] = [
  ['IN', 'India', 'NSE — full panel, breadth and constituent map'],
  ['US', 'United States', 'Indices, movers and sector performance. No constituent map: this platform holds no US price panel.'],
  [
    'CRYPTO',
    'Crypto',
    'Live majors, plus a landed 1-minute archive of 20 pairs. No breadth: six majors is not a market to count advancers in.',
  ],
  [
    'FX',
    'Forex',
    'Live majors, plus a landed 1-minute archive of 10 pairs with bid and ask. USD/INR is second because it is the pair that reprices an Indian book.',
  ],
];

/** Ranked movers for a quoted group. Crypto and FX have no constituent panel
 *  here, so the six majors ranked by move *are* the detail — there is nothing
 *  deeper to drill into, and inventing a grid would say otherwise. */
function QuotedMovers({ rows, unit }: { rows: IndexLevel[]; unit: string }) {
  const ranked = [...rows].sort((a, b) => b.change_pct - a.change_pct);
  if (!ranked.length) return null;
  const widest = Math.max(...ranked.map((r) => Math.abs(r.change_pct)), 0.01);
  return (
    <div className="secstrip">
      {ranked.map((r) => (
        <div className="secrow" key={r.symbol}>
          <span className="secname">
            {r.name}
            <i className="tfine" style={{ marginLeft: 8, fontStyle: 'normal' }}>
              {unit}
              {r.last.toLocaleString('en-US', {
                minimumFractionDigits: 2,
                maximumFractionDigits: r.last < 10 ? 4 : 2,
              })}
            </i>
          </span>
          <span className="secbar">
            <i
              className={r.change_pct >= 0 ? 'up' : 'dn'}
              style={{ width: `${(Math.abs(r.change_pct) / widest) * 100}%` }}
            />
          </span>
          <b className={r.change_pct >= 0 ? 'up' : 'dn'}>{pctRaw(r.change_pct, 2)}</b>
        </div>
      ))}
    </div>
  );
}

/** When the numbers on screen were taken. Always visible, never inferred.
 *
 *  The page used to carry a settled panel date while quoting live prices
 *  underneath it — a disagreement the reader had no way to notice. Now the
 *  stamp says which it is, and a stale one is a fact on the screen rather than
 *  an assumption in the reader's head. */
function Stamp({ snap, market }: { snap: Snapshot; market: Market }) {
  const f = snap.freshness;
  const taken = market === 'IN' ? f?.taken_at : snap.world?.taken_at;
  const live = market === 'IN' ? Boolean(f?.live) : Boolean(taken);

  // The first paint can be newer than the panel without being live: the last
  // prices seen here. It says so, with their time, and the day when not today.
  const seen = market === 'IN' && !f?.live && Boolean(f?.last_seen);

  let when = market === 'IN' ? snap.as_of : '—';
  if (taken) {
    const d = new Date(taken);
    if (!Number.isNaN(d.getTime())) {
      when = d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
      if (seen && d.toDateString() !== new Date().toDateString()) {
        when = `${d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })} ${when}`;
      }
    }
  }

  const detail =
    market === 'IN'
      ? f?.live
        ? `${f.quoted.toLocaleString('en-IN')} of ${f.of.toLocaleString('en-IN')} quoted live via ${f.source === 'angel' ? 'Angel One' : 'Zerodha'}. Panel close ${f.panel_date}.`
        : seen && f
          ? `${f.quoted.toLocaleString('en-IN')} of ${f.of.toLocaleString('en-IN')} from the last prices seen (${f.reason}). The rest are the ${f.panel_date} close.`
          : `End-of-day panel, ${snap.as_of}.${f?.reason ? ` No live quote: ${f.reason}.` : ''}`
      : taken
        ? `Swept at ${taken.slice(0, 19).replace('T', ' ')} UTC by \`make world\`.`
        : 'No sweep landed — run `make world`.';

  return (
    <span className={live ? 'stamp live' : 'stamp'} title={detail}>
      {live && <span className="tdot" />}
      {live ? 'live' : seen ? 'last seen' : 'EOD'} {when}
    </span>
  );
}

function band(move: number): string {
  if (move >= 0.05) return 'up3';
  if (move >= 0.02) return 'up2';
  if (move > 0) return 'up1';
  if (move <= -0.05) return 'dn3';
  if (move <= -0.02) return 'dn2';
  return 'dn1';
}

/** Sectors ordered by weight, so the biggest block reads first. Unclassified
 * names go last under their own heading rather than being dropped — a missing
 * sector is a gap in the data, not a reason to hide the company. */
function groupBySector(tiles: Tile[]): [string, Tile[]][] {
  const groups = new Map<string, Tile[]>();
  for (const tile of tiles) {
    const key = tile.sector || 'Unclassified';
    const bucket = groups.get(key);
    if (bucket) bucket.push(tile);
    else groups.set(key, [tile]);
  }
  return [...groups.entries()].sort((a, b) => {
    if (a[0] === 'Unclassified') return 1;
    if (b[0] === 'Unclassified') return -1;
    return weight(b[1]) - weight(a[1]);
  });
}

const weight = (tiles: Tile[]) =>
  tiles.reduce((sum, t) => sum + (t.market_cap ?? t.turnover), 0);

/** Cap-weighted move for the sector, not the average of its members: a sector
 * is what its large companies did, and equal-weighting lets a microcap swing
 * the headline. */
function sectorMove(tiles: Tile[]): number {
  const total = weight(tiles);
  if (total <= 0) return 0;
  return tiles.reduce((sum, t) => sum + t.return * (t.market_cap ?? t.turnover), 0) / total;
}

function Cell({ tile, rank }: { tile: Tile; rank: number }) {
  return (
    <a
      className="tile"
      href={`/terminal/company/${encodeURIComponent(tile.symbol)}`}
      data-band={band(tile.return)}
      data-size={rank < 2 ? 'xl' : rank < 6 ? 'lg' : 'sm'}
      title={`${tile.symbol}  ${pct(tile.return)}  ${
        tile.market_cap ? `${crore(tile.market_cap)} mcap` : `${crore(tile.turnover)} traded`
      }${tile.pe ? `  P/E ${tile.pe}` : ''}${
        tile.industry ? `  ${tile.industry}` : ''
      }`}
    >
      <b>{tile.symbol}</b>
      <span>{pct(tile.return, 1)}</span>
    </a>
  );
}

/** What the market desk says: the day in a sentence, and the figures behind it. */
function sayMarket(snap: Snapshot, ctx: MarketContext | null, brief: MarketBrief | null): Say {
  const r = snap.regime;
  const all = r.advancers + r.decliners + r.unchanged;
  const strip = ctx?.strip.available ? ctx.strip : null;
  const nifty = strip?.indices.find((i) => i.name === 'Nifty 50') ?? strip?.indices[0];
  const day = nifty?.change['1d'] ?? null;
  const cards = ctx?.pulse.available ? ctx.pulse.cards : [];
  const moved =
    nifty && day !== null
      ? `${PLAIN_NAME[nifty.name] ?? nifty.name} ${Math.abs(day) < 0.0005 ? 'was flat' : `${day > 0 ? 'rose' : 'fell'} ${Math.abs(day * 100).toFixed(1)}%`} to ${nifty.close.toLocaleString('en-IN')} on ${nifty.as_of}. `
      : '';
  const wide = `${r.advancers.toLocaleString('en-IN')} stocks rose and ${r.decliners.toLocaleString('en-IN')} fell.`;
  return {
    line: `${moved}${wide}${brief && brief.as_of === snap.as_of ? ` ${brief.headline}` : ''}`,
    tips: [
      ...cards.map((c) => `${c.title}: ${c.word.toLowerCase()}. ${c.info}`),
      ...(brief?.as_of === snap.as_of ? brief.matters : []).map((m) => `${m.title}. ${m.meaning}`),
    ],
    spark: nifty?.spark,
    notes: [
      ...(nifty ? [{ label: PLAIN_NAME[nifty.name] ?? nifty.name, value: nifty.close.toLocaleString('en-IN'), tone: day === null ? undefined : day >= 0 ? ('up' as const) : ('down' as const) }] : []),
      ...(day !== null ? [{ label: 'On the day', value: pct(day), tone: day >= 0 ? ('up' as const) : ('down' as const) }] : []),
      { label: 'Stocks up', value: all ? `${Math.round((r.advancers / all) * 100)}%` : '—', title: wide },
      ...(strip?.vix ? [{ label: 'Fear (VIX)', value: strip.vix.level.toFixed(1), title: strip.vix.note }] : []),
    ],
    facts: [
      `As of ${snap.as_of}${snap.freshness?.live ? ', prices live' : ', end of day'}. Average stock over 20 sessions ${pct(r.proxy_return_20d)}, volatility ${(r.volatility * 100).toFixed(1)}%.`,
      ...(strip?.indices ?? []).map((i) => `${i.name} ${i.close} (1 day ${i.change['1d'] === null ? 'n/a' : pct(i.change['1d'] ?? 0)}, 1 month ${i.change['1m'] === null ? 'n/a' : pct(i.change['1m'] ?? 0)}, 1 year ${i.change['1y'] === null ? 'n/a' : pct(i.change['1y'] ?? 0)})`),
      ...cards.map((c) => `${c.title}: ${c.word}`),
    ].join('\n'),
  };
}

/** Every two minutes in market hours, every ten outside them. */
const SNAPSHOT = { busyMs: 120_000, idleMs: 600_000 };

export function SnapshotTab({ workspace }: { workspace: string }) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState('');
  // Which market the detail bands describe. India is the default because it is
  // the book being traded; the US view is context, and says so.
  const [market, setMarket] = useState<Market>('IN');
  const [view, setViewState] = useState<View>('overview');
  // The tab is kept in the address (?view=sectors), so a tab can be
  // bookmarked and a reload keeps it.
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
  // The world's tape and calendar belong to the other markets; India has its own news.
  const india = (which: View) => market === 'IN' && view === which;
  const general = market !== 'IN';
  // Fetched beside the snapshot, not inside it: these bands need the panel
  // and the participant history, and the session line should not wait for them.
  const { data: ctx } = useMarketContext();
  /** The first two reads are over, so the timer may ask again. */
  const settled = useRef(false);

  useEffect(() => {
    let live = true;
    // Two requests. The first is answered from held data in well under a
    // second, so the screen paints at once on the last settled closes. The
    // second waits on the broker (seconds) and swaps live prices in. If the
    // second fails, the settled screen stays: it is still correct.
    api
      .snapshot(workspace, false)
      .then((next) => {
        if (!live) return;
        if (next.ok) setSnap((current) => current ?? next);
        else setError(next.error ?? 'snapshot unavailable');
      })
      .catch((problem) => live && setError(String(problem)))
      .then(() => api.snapshot(workspace, true))
      .then((next) => {
        if (live && next.ok) {
          setSnap(next);
          setError('');
        }
      })
      .catch(() => undefined)
      .finally(() => {
        settled.current = true;
      });
    return () => {
      live = false;
    };
  }, [workspace]);

  const [brief, setBrief] = useState<MarketBrief | null>(null);
  useEffect(() => {
    agentsApi
      .marketBrief()
      .then((b) => setBrief(b.ok && b.brief ? b.brief : null))
      .catch(() => undefined);
  }, []);
  useSay('dashboard', snap && sayMarket(snap, ctx, brief));

  // Prices move while the page is open, so the snapshot is read again.
  const again = useCallback(() => {
    if (!settled.current) return;
    api
      .snapshot(workspace, true)
      .then((next) => next.ok && setSnap(next))
      .catch(() => undefined);
  }, [workspace]);
  usePoll(again, SNAPSHOT, marketHours(Date.now()).open);

  if (error) {
    return (
      <div className="tnote bad">
        <span className="mk">▲</span>
        <div>{error}</div>
      </div>
    );
  }
  if (!snap) return <Skeleton label="Reading the market" />;

  const r = snap.regime;
  const sessionGap =
    market === 'US'
      ? snap.us?.available
        ? ''
        : `No session line for the US yet: ${snap.us?.reason ?? 'no US panel built'}. The indices and sectors are quotes, not a panel.`
      : market === 'CRYPTO'
        ? 'No session line for crypto: breadth needs a population to count advancers in, and six majors is not one. The 1-minute archive underneath covers 20 pairs.'
        : market === 'FX'
          ? 'No session line for FX: a currency pair has no advancers and decliners. The 1-minute archive underneath covers 10 pairs with bid and ask.'
          : '';
  return (
    <>
      {/* --- band 0: the ribbon --------------------------------------------
          Index levels come first because every number below is relative to
          them. The page spent its whole existence saying "there is no index
          here", which meant breadth had nothing to diverge from and a mover
          could not be read against its own market. */}
      <div className="mktbar">
        {market === 'IN' && (
          <nav className="mc-tabs" role="tablist" aria-label="India view">
            {VIEWS.map(([key, label, hint]) => (
              <button key={key} type="button" role="tab" aria-selected={view === key} className={view === key ? 'on' : ''} title={hint} onClick={() => setView(key)}>
                {label}
              </button>
            ))}
          </nav>
        )}
        <span className="mktend">
          <Stamp snap={snap} market={market} />
          <Info>
            {MARKETS.find(([key]) => key === market)?.[2]}
            {market !== 'IN' && sessionGap ? ` ${sessionGap}` : ''}
            {market === 'IN' && snap.gaps.length > 0 ? ` Not shown yet: ${snap.gaps.join('; ')}.` : ''}
          </Info>
          <select className="tinput" aria-label="Market" value={market} onChange={(e) => setMarket(e.target.value as Market)}>
            {MARKETS.map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </span>
      </div>

      {snap.world?.available ? (
        <IndexRibbon
          groups={{
            // India's own indices are on the board below, live; this sweep is older.
            IN: market === 'IN' ? [] : snap.world.india ?? [],
            US: snap.world.world ?? [],
            CRYPTO: snap.world.crypto ?? [],
            FX: snap.world.fx ?? [],
          }}
          market={market}
        />
      ) : null}

      {/* Overview: the live market with its news, the pulse, then what is on your desk
          (ADR-258; the desk moved to the bottom at the operator's word, 2026-12-25). The rest is a tab away: valuation and rotation under Sectors, highs and lows
          under Stocks. */}
      {india('overview') &&
        (ctx ? (
          <>
            <MarketBoard ctx={ctx} />
            <PulseCards ctx={ctx} onOpen={setView} />
          </>
        ) : (
          <Skeleton label="Reading the market context" />
        ))}
      {india('overview') && <TodayDesk />}
      {india('sectors') && ctx && <SectorRotation ctx={ctx} />}

      {/* --- band 2: the map — India only ------------------------------------
          Gated rather than emptied. There is no US price panel here, so a US
          map would be a blank grid claiming the data exists. */}
      {india('sectors') && ctx && <SectorContext ctx={ctx} />}
      {india('sectors') && ctx && <ValuationContext ctx={ctx} />}
      {india('sectors') && (
      <section>
        <h3 className="report-h">
          The map
          <Info>
            {snap.map.note}
            {!snap.map.grouped ? ` Ungrouped: no ${snap.map.missing} is connected.` : ''} Colour is
            today&apos;s move; a tile&apos;s size is its weight.
          </Info>
        </h3>
        {snap.map.grouped ? (
          <div className="sectors mapscroll">
            {groupBySector(snap.map.tiles).map(([sector, tiles]) => (
              <div className="sector" key={sector}>
                <div className="sector-head">
                  <b>{sector}</b>
                  <i className={sectorMove(tiles) >= 0 ? 'up' : 'dn'}>
                    {pct(sectorMove(tiles), 1)}
                  </i>
                  <span>{tiles.length}</span>
                </div>
                <div className="heatmap">
                  {tiles.map((tile, index) => (
                    <Cell key={tile.symbol} tile={tile} rank={index} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="heatmap">
            {snap.map.tiles.map((tile, index) => (
              <Cell key={tile.symbol} tile={tile} rank={index} />
            ))}
          </div>
        )}

      </section>
      )}


      {/* --- band 1-US: the session, from our own bars ----------------------
          The US view showed a quote ribbon and sector averages because there
          was no US price panel to compute anything from. There is now, so it
          gets the same shape India has: a count of advancers and decliners
          and an equal-weighted proxy, both from bars this platform holds. */}
      {market === 'US' && snap.us?.available && (
        <section className="regime tight">
          <div className="regime-lead">
            <div className="theyebrow">The session</div>
            <div className="thnum">
              <b className={(snap.us.proxy_return ?? 0) >= 0 ? 'up' : 'dn'}>
                {pct(snap.us.proxy_return ?? 0)}
              </b>
              <span className="unit">
                {snap.us.as_of}
                <Info>
                  Equal-weighted across every S&amp;P constituent in the panel. There is no index here,
                  so this is the average stock rather than the cap-weighted benchmark: a different
                  number, and the more honest one for breadth.
                </Info>
              </span>
            </div>
          </div>
          <div className="regime-stats">
            <div className="rstat">
              <span>Breadth</span>
              <b className={(snap.us.advancers ?? 0) >= (snap.us.decliners ?? 0) ? 'up' : 'dn'}>
                {(snap.us.advancers ?? 0).toLocaleString('en-US')} /{' '}
                {(snap.us.decliners ?? 0).toLocaleString('en-US')}
              </b>
              <i>{(snap.us.unchanged ?? 0).toLocaleString('en-US')} unchanged</i>
            </div>
            <div className="rstat">
              <span>Symbols</span>
              <b>{(snap.us.symbols ?? 0).toLocaleString('en-US')}</b>
              <i>{snap.us.sectors_known ?? 0} with a sector</i>
            </div>
            <div className="rstat">
              <span>As of</span>
              <b>{snap.us.as_of}</b>
              <i>{snap.us.source}</i>
            </div>
          </div>
        </section>
      )}

      {/* --- band 2-US: the map, from our own bars --------------------------- */}
      {market === 'US' && snap.us?.available && snap.us.tiles.length > 0 && (
        <section>
          <h3 className="report-h">
            The map
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              {snap.us.tiles.length} S&amp;P constituents
            </span>
          </h3>
          <div className="sectors mapscroll">
            {groupBySector(snap.us.tiles).map(([sector, tiles]) => (
              <div className="sector" key={sector}>
                <div className="sector-head">
                  <b>{sector}</b>
                  <i className={sectorMove(tiles) >= 0 ? 'up' : 'dn'}>
                    {pct(sectorMove(tiles), 1)}
                  </i>
                  <span>{tiles.length}</span>
                </div>
                <div className="heatmap">
                  {tiles.map((tile, index) => (
                    <Cell key={tile.symbol} tile={tile} rank={index} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* --- band 3-US: movers, from our own bars ---------------------------- */}
      {market === 'US' && snap.us?.available && (
        <section>
          <h3 className="report-h">
            Movers
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              from our own bars
            </span>
          </h3>
          <div className="tgrid">
            <Movers title="Gainers" rows={snap.us.movers.gainers} />
            <Movers title="Losers" rows={snap.us.movers.losers} />
          </div>
        </section>
      )}

      {/* --- band 2-US: sectors ---------------------------------------------
          The US counterpart to the map. Ranked rather than gridded, because
          eleven averages is what the free data supports and a treemap drawn
          from eleven numbers would imply constituents it does not have. */}
      {market === 'US' && snap.world?.sectors?.length ? (
        <section>
          <h3 className="report-h">
            Sectors
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              last US close
            </span>
          </h3>
          <SectorStrip rows={snap.world.sectors} />
        </section>
      ) : null}

      {/* --- band 2-alt: crypto and FX ---------------------------------------
          The quoted majors, ranked. These markets have a landed minute archive
          but no daily panel, so there is no breadth to count and no map to
          draw — six ranked moves is the whole honest answer. */}
      {(market === 'CRYPTO' || market === 'FX') && (
        <section>
          <h3 className="report-h">
            {market === 'CRYPTO' ? 'Majors' : 'Pairs'}
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              live
            </span>
            <Info>
              {market === 'CRYPTO'
                ? 'Live quotes, ranked by move. The archive underneath is 1-minute bars for 20 pairs, which is what a strategy backtests against.'
                : 'Live quotes, ranked by move. The archive underneath is 1-minute bars for 10 pairs carrying bid and ask separately, so spread is measured rather than assumed.'}
            </Info>
          </h3>
          <QuotedMovers
            rows={(market === 'CRYPTO' ? snap.world?.crypto : snap.world?.fx) ?? []}
            unit={market === 'CRYPTO' ? '$' : ''}
          />
        </section>
      )}

      {/* --- band 3: movers ------------------------------------------------ */}
      {india('watch') && (
      <section>
        <h3 className="report-h">
          Movers
          {/* Two stacked paragraphs became one line on the heading. Both facts
              still have to be reachable — how many are quoted live, and how
              many carry a reason — but they are status, not prose, and stacked
              above the table they read as an apology for it. */}
          <span className="tfine hstat">
            {snap.quotes?.available && <span className="tdot" />}
            {snap.quotes?.available ? `${Object.keys(snap.quotes.quotes).length} live` : 'EOD'}
            {' · '}
            {snap.news?.covered ?? 0}/{snap.news?.asked ?? 0} news
          </span>
          <Info>
            {[
              'Gainers and losers are the day\'s biggest moves; unusual volume is turnover against the stock\'s own normal. The first figure is how many are quoted live, the second how many have a news story attached.',
              snap.quotes?.note,
              snap.quotes?.errors?.zerodha ? `Zerodha: ${snap.quotes.errors.zerodha}` : '',
              snap.quotes?.errors?.angel ? `Angel One: ${snap.quotes.errors.angel}` : '',
              snap.quotes?.errors?.yahoo ? `Yahoo: ${snap.quotes.errors.yahoo}` : '',
              snap.news?.available
                ? snap.news.note
                : `No news source reachable${snap.news?.reason ? ` (${snap.news.reason})` : ''}`,
            ]
              .filter(Boolean)
              .join(' ')}
          </Info>
        </h3>
        <div className="tgrid">
          <Movers
            title="Gainers"
            rows={snap.movers.gainers}
            stories={snap.news?.stories}
            quotes={snap.quotes?.quotes}
          />
          <Movers
            title="Losers"
            rows={snap.movers.losers}
            stories={snap.news?.stories}
            quotes={snap.quotes?.quotes}
          />
          <Movers
            title="Unusual volume"
            rows={snap.movers.unusual_volume}
            stories={snap.news?.stories}
            quotes={snap.quotes?.quotes}
            showVolume
          />
        </div>
      </section>
      )}

      {/* --- Stocks to watch: highs, lows, delivery ------------------------ */}
      {india('watch') && ctx && <WatchContext ctx={ctx} />}

      {/* --- Big money: who holds the index, and what options price -------- */}
      {india('money') && <FiiDiiFlows />}
      {india('money') &&
        (ctx ? <PositioningContext ctx={ctx} /> : <div className="tempty">Reading positions…</div>)}

      {/* --- Economy: official macro numbers, as each was known (ADR-225) --- */}
      {india('economy') && <IndiaEconomy />}

      {/* --- Deals & filings: NSE's evening reports (ADR-096) --------------- */}
      {india('deals') && <DealsFilings />}

      {general && (
      <>
      {/* --- band 3½: the world --------------------------------------------
          In the India view this is overnight context: NSE opens after Wall
          Street closes and while Asia trades, so what happened there is
          already priced into the first minute here. In the US view it is the
          subject, so the heading says which it is. */}
      {snap.world?.movers?.length && market === 'US' ? (
        <section>
          <h3 className="report-h">
            Movers
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              US · $5+
            </span>
            <Info>
              US listings filtered to $5 and above: the raw feed&apos;s median mover was a $4.75
              micro-cap. Leveraged ETFs still slip through, so one underlying can appear under several
              tickers.
            </Info>
          </h3>
          <WorldMovers rows={snap.world.movers} />
        </section>
      ) : null}

      {/* --- band 3a: the tape ---------------------------------------------- */}
      {snap.news?.available && snap.news.tape.length > 0 && (
        <section>
          <h3 className="report-h">
            The tape
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              {snap.news.window ?? '1d'}
            </span>
            <Info>
              Headlines, newest first, tagged with every listed company they name. A headline must
              carry the ticker or two words of the registered name to be tagged: &lsquo;Reliance
              Communications&rsquo; is not a Reliance Industries story.
            </Info>
          </h3>
          <div className="tpanel tscroll">
            <ul className="ttape">
              {snap.news.tape.map((story) => (
                <li key={story.link || story.title}>
                  <span className="tage mono">{age(story.age_hours)}</span>
                  <a href={story.link} target="_blank" rel="noreferrer">
                    {story.title}
                  </a>
                  <span className="tfine">
                    {(story.affects?.length ? story.affects : story.symbols).join(', ')}
                    {story.sectors?.length ? (
                      <span className="tsector">{story.sectors.join(' · ')}</span>
                    ) : null}
                    {story.publisher ? ` · ${story.publisher}` : ''}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {/* --- band 3b: the calendar ------------------------------------------ */}
      {snap.catalysts.available && snap.catalysts.events?.length ? (
      <section>
        <h3 className="report-h">
          The calendar
          {snap.catalysts.high_impact !== undefined && (
            <span className="tfine" style={{ marginLeft: 10, fontWeight: 400 }}>
              {snap.catalysts.high_impact}/{snap.catalysts.total} high
            </span>
          )}
          <Info>
            Scheduled economic releases, with their expected impact as the calendar rates it. The
            figure is high-impact events of all listed.
          </Info>
        </h3>
          <div className="tpanel tscroll">
            <table className="ttable">
              <tbody>
                {snap.catalysts.events.map((event) => (
                  // Country in the key: the US and Canada both publish an
                  // "Unemployment Rate" at 13:30 UTC, and a key of time and
                  // title alone collided (React warned on 2026-11-02).
                  <tr key={`${event.country}-${event.at}-${event.title}`} data-past={event.past}>
                    <td style={{ width: 54 }}>
                      <span className="ccy">{event.country}</span>
                    </td>
                    <td>
                      <b>{event.title}</b>
                      <div className="tfine">
                        {new Date(event.at).toLocaleString('en-IN', {
                          weekday: 'short',
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                        {event.past ? ' · released' : ' · upcoming'}
                      </div>
                    </td>
                    <td className="r">
                      <span className="impact" data-level={event.impact.toLowerCase()}>
                        {event.impact}
                      </span>
                    </td>
                    <td className="r tfine" style={{ width: 130 }}>
                      {event.forecast && <>forecast {event.forecast}</>}
                      {event.previous && <div>prev {event.previous}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
      </section>
      ) : null}
      </>
      )}
    </>
  );
}

function Movers({
  title,
  rows,
  stories,
  quotes,
  showVolume = false,
}: {
  title: string;
  rows: Tile[];
  stories?: Record<string, Story>;
  quotes?: Record<string, { last: number; change_pct: number; source: string }>;
  showVolume?: boolean;
}) {
  return (
    <div className="tpanel">
      <h3>{title}</h3>
      <table className="ttable">
        <tbody>
          {rows.map((row) => (
            <tr key={row.symbol}>
              <td>
                <a className="tsym" href={`/terminal/company/${encodeURIComponent(row.symbol)}`}>
                  <b>{row.symbol}</b>
                </a>
                <div className="tfine">{crore(row.turnover)} traded</div>
                {stories &&
                  (stories[row.symbol] ? (
                    <a
                      className="tstory"
                      href={stories[row.symbol].link}
                      target="_blank"
                      rel="noreferrer"
                      title={stories[row.symbol].title}
                    >
                      {stories[row.symbol].title}
                      <span className="tage">
                        {stories[row.symbol].publisher} · {age(stories[row.symbol].age_hours)}
                      </span>
                    </a>
                  ) : (
                    // Stated, not left blank. A large move with no news is a
                    // different fact from one with news, and an empty cell
                    // would read as "not checked".
                    <div className="tnostory">no story in 24h</div>
                  ))}
              </td>
              <td className="r">
                <b className={row.return >= 0 ? 'up' : 'dn'}>{pct(row.return, 1)}</b>
                {showVolume && row.relative_volume !== null && (
                  <div className="tfine">{row.relative_volume}× normal</div>
                )}
                {quotes?.[row.symbol] && (
                  // The live price sits under the settled one rather than
                  // replacing it: they answer different questions, and
                  // overwriting the close would quietly change what the
                  // percentage column is a percentage of.
                  <div className="tlivepx" title={`live via ${quotes[row.symbol].source}`}>
                    {quotes[row.symbol].last.toLocaleString('en-IN', {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                    <span className={quotes[row.symbol].change_pct >= 0 ? 'up' : 'dn'}>
                      {' '}
                      {pctRaw(quotes[row.symbol].change_pct, 2)}
                    </span>
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <div className="tempty">Nothing to show.</div>}
    </div>
  );
}
