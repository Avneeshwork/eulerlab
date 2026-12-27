'use client';

/**
 * The market, live, on Today (ADR-258): the indices as buttons, a chart of the one you
 * picked, and Indian market news beside it.
 *
 * The chart opens on today's session and moves with the price. Before the open, on a
 * holiday or at the weekend it shows the last session and says which. When Angel One
 * cannot be reached it draws the year's closes instead, and says that.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUpRight, MessageCircleQuestion } from 'lucide-react';
import type { AutoscaleInfo, ISeriesApi, UTCTimestamp } from 'lightweight-charts';

import { api } from '@/lib/api';
import type { IndiaHeadlines, MarketContext } from '@/lib/api';
import { ask } from '@/lib/desk';
import { RANGES, ageOf, drawn, liveKeyOf, minutesOf, pointOf, pointsOf, quoteOf, sessionLabel, todayLabel } from '@/lib/indexChart';
import type { Point, Range } from '@/lib/indexChart';
import type { FeedStatus, LiveTick } from '@/lib/live';
import { follow } from '@/lib/liveStream';
import { openTrade } from '@/lib/symbols';
import { token } from '@/lib/tokens';
import { useLive } from '@/lib/useLive';
import { useNow } from '@/lib/useNow';
import { usePoll } from '@/lib/usePoll';
import { useTheme } from '@/lib/useTheme';
import { PLAIN_NAME, Sparkline } from './MarketContext';
import { Info, signed } from './ui';
import './marketboard.css';

type Strip = Extract<MarketContext['strip'], { available: true }>;
type Row = Strip['indices'][number];

const level = (value: number) => value.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const toneOf = (move: number | null) => (move === null || Math.abs(move) < 0.00005 ? undefined : move > 0 ? 'up' : 'down');
const at = (point: Point) => ({ time: point.time as UTCTimestamp, value: point.value });

/** The newest price of each index, once a second: a busy market must not redraw the page. */
function useTicks(keys: string[]): Record<string, LiveTick> {
  const [ticks, setTicks] = useState<Record<string, LiveTick>>({});
  const wanted = keys.join(',');
  useEffect(() => {
    const held: Record<string, LiveTick> = {};
    let changed = false;
    const stops = wanted.split(',').filter(Boolean).map((key) =>
      follow(key, {
        onTicks: (list) => {
          held[key] = list[list.length - 1];
          changed = true;
        },
      }),
    );
    const timer = window.setInterval(() => {
      if (!changed) return;
      changed = false;
      setTicks({ ...held });
    }, 1000);
    return () => {
      window.clearInterval(timer);
      stops.forEach((stop) => stop());
    };
  }, [wanted]);
  return ticks;
}

function IndexChart({ row, liveKey, range, now }: { row: Row; liveKey: string; range: Range; now: number }) {
  const holder = useRef<HTMLDivElement>(null);
  const series = useRef<ISeriesApi<'Baseline'> | null>(null);
  const newest = useRef(0);
  const [points, setPoints] = useState<Point[] | null>(null);
  const [problem, setProblem] = useState('');
  const theme = useTheme();
  const asked = useRef('');

  const load = useCallback(() => {
    const mine = `${liveKey} ${range}`;
    const { minutes, days } = RANGES[range];
    const since = Math.floor(Date.now() / 1000) - days * 86_400;
    if (asked.current !== mine) {
      asked.current = mine;
      setPoints(null);
      setProblem('');
      // What the server kept from last time draws at once; the venue's answer replaces it.
      api
        .liveRecent(liveKey, minutes, since, true)
        .then((r) => asked.current === mine && r.bars.length && setPoints((held) => held ?? pointsOf(r.bars)))
        .catch(() => undefined);
    }
    api
      .liveRecent(liveKey, minutes, since)
      .then((r) => {
        if (asked.current !== mine) return;
        setProblem(r.ok ? '' : r.error || 'no answer');
        if (r.bars.length) setPoints(pointsOf(r.bars));
      })
      .catch((e) => asked.current === mine && setProblem(e instanceof Error ? e.message : String(e)));
  }, [liveKey, range]);
  useEffect(load, [load]);

  const status = useLive(
    liveKey,
    (ticks) => {
      for (const tick of ticks) {
        const point = pointOf(range, tick);
        if (!point || !series.current || point.time < newest.current) continue;
        // A new day's first price needs the new day's chart, not a line across the night.
        if (range === 'today' && newest.current && Math.floor(point.time / 86_400) > Math.floor(newest.current / 86_400)) return load();
        newest.current = point.time;
        series.current.update(at(point));
      }
    },
    load,
  );

  const shown = points && drawn(range, points);
  const official = shown && shown.day === row.as_of && row.change['1d'] !== null ? row.close / (1 + (row.change['1d'] ?? 0)) : null;
  const base = shown ? (range === 'today' && official) || shown.base || shown.points[0]?.value || 0 : 0;

  useEffect(() => {
    const node = holder.current;
    const view = points && drawn(range, points);
    if (!node || !view || view.points.length < 2) return undefined;
    let gone = false;
    let remove = () => undefined as void;
    void import('lightweight-charts').then(({ BaselineSeries, ColorType, LineSeries, LineStyle, createChart }) => {
      if (gone) return;
      const [up, down, ink, rule] = [token('--up'), token('--down'), token('--ink-3'), token('--rule')];
      const fade = (color: string, share: number) => `color-mix(in srgb, ${color} ${share}%, transparent)`;
      // The library reads plain colours only, so the browser works the mixes out first.
      const probe = document.createElement('i');
      node.append(probe);
      const plain = (color: string) => {
        const canvas = document.createElement('canvas').getContext('2d');
        probe.style.color = color;
        if (!canvas) return 'transparent';
        canvas.fillStyle = getComputedStyle(probe).color;
        canvas.fillRect(0, 0, 1, 1);
        const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
        return `rgba(${r}, ${g}, ${b}, ${(a / 255).toFixed(3)})`;
      };
      const inked = plain(ink);
      const intraday = RANGES[range].minutes < 1440;
      const chart = createChart(node, {
        autoSize: true,
        layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: inked, fontSize: 12, attributionLogo: false },
        grid: { vertLines: { visible: false }, horzLines: { color: plain(rule) } },
        rightPriceScale: { borderVisible: false },
        timeScale: { borderVisible: false, timeVisible: intraday, secondsVisible: false, fixLeftEdge: true, fixRightEdge: true },
        // The page scrolls past the chart; zooming belongs to the full one.
        handleScroll: false,
        handleScale: false,
        localization: { priceFormatter: level },
      });
      const line = chart.addSeries(BaselineSeries, {
        baseValue: { type: 'price', price: base },
        topLineColor: plain(up),
        topFillColor1: plain(fade(up, 26)),
        topFillColor2: plain(fade(up, 2)),
        bottomLineColor: plain(down),
        bottomFillColor1: plain(fade(down, 2)),
        bottomFillColor2: plain(fade(down, 26)),
        lineWidth: 2,
        priceLineVisible: false,
        // The level the colour turns at stays in view, however far the price has gone.
        autoscaleInfoProvider: (own: () => AutoscaleInfo | null) => {
          const info = own();
          const range = info?.priceRange;
          return range ? { ...info, priceRange: { minValue: Math.min(range.minValue, base), maxValue: Math.max(range.maxValue, base) } } : info;
        },
      });
      probe.remove();
      line.setData(view.points.map(at));
      line.createPriceLine({ price: base, color: inked, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: '' });
      if (range === 'today') {
        const rest = chart.addSeries(LineSeries, { lastValueVisible: false, priceLineVisible: false });
        rest.setData(minutesOf(view.day).map((time) => ({ time: time as UTCTimestamp })));
      }
      chart.timeScale().fitContent();
      newest.current = view.points[view.points.length - 1].time;
      series.current = line;
      remove = () => {
        series.current = null;
        chart.remove();
      };
    });
    return () => {
      gone = true;
      remove();
    };
  }, [points, range, base, theme]);

  const word = shown ? (range === 'today' ? sessionLabel(shown.day, now) : `${RANGES[range].label} to ${shown.day}`) : '';
  return (
    <>
      <div className="mkb-chart" ref={holder} role="img" aria-label={`${PLAIN_NAME[row.name] ?? row.name}, ${word}`}>
        {!shown && !problem && <div className="tempty is-wait">Asking for the prices…</div>}
        {!shown && problem && <Sparkline values={row.spark} tone={(row.change['1y'] ?? 0) >= 0 ? 'up' : 'down'} height={300} />}
      </div>
      <p className="mkb-foot">
        <LiveState status={status.status} lineUp={status.lineUp} />
        {shown ? (
          <span>
            {word}
            {base > 0 && `. The dashed line is ${level(base)}, ${range === 'today' ? 'the close before it' : 'where it began'}.`}
          </span>
        ) : (
          problem && <span>Today&apos;s chart could not be read, so this is the past year of closes. {problem}</span>
        )}
      </p>
    </>
  );
}

function LiveState({ status, lineUp }: { status?: FeedStatus; lineUp: boolean }) {
  const [tone, text] = !lineUp
    ? ['down', 'No connection']
    : status?.state === 'down'
      ? ['down', 'Prices not reachable']
      : status?.state === 'live'
        ? status.open
          ? ['up', 'Live']
          : [undefined, 'Market closed']
        : ['warn', 'Connecting'];
  return (
    <span className="mkb-state" data-tone={tone} title={status?.detail || undefined}>
      {text}
    </span>
  );
}

function News({ now }: { now: number }) {
  const [news, setNews] = useState<IndiaHeadlines | null>(null);
  const [failed, setFailed] = useState('');
  const [topic, setTopic] = useState('');
  const read = useCallback(() => {
    api
      .indiaHeadlines()
      .then((next) => {
        setNews(next);
        setFailed('');
      })
      .catch((e) => setFailed(e instanceof Error ? e.message : String(e)));
  }, []);
  usePoll(read, NEWS, !news || (news.refreshing && !news.live));
  const items = (news?.items ?? []).filter((i) => !topic || i.topics.includes(topic));
  return (
    <section className="tpanel mkb-news" aria-label="Indian market news">
      <h3>
        Indian market news
        <Info align="right">
          Google News, India edition, newest first, asked again every five minutes. Headlines open at their publisher. They are for reading: no strategy
          or backtest uses them.
        </Info>
      </h3>
      <div className="mkb-topics" role="group" aria-label="Topic">
        {['', ...(news?.topics ?? [])].map((name) => (
          <button key={name || 'all'} type="button" className="tchip" aria-pressed={topic === name} onClick={() => setTopic(name)}>
            {name || 'All'}
          </button>
        ))}
      </div>
      <ul className="mkb-list">
        {items.map((item) => (
          <li key={item.link || item.title}>
            <a href={item.link} target="_blank" rel="noreferrer">
              {item.title}
            </a>
            <span>
              {item.publisher} · {ageOf(item.at, now)}
              <button
                type="button"
                title="Ask what this means for the market"
                aria-label={`Ask about: ${item.title}`}
                onClick={() => {
                  void ask('dashboard', 'Today', `What could this news mean for the Indian market? "${item.title}" (${item.publisher})`);
                  document.querySelector('.rd')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }}
              >
                <MessageCircleQuestion size={14} aria-hidden="true" /> Ask
              </button>
            </span>
          </li>
        ))}
        {news && !items.length && <li className="tempty">{news.refreshing ? 'Asking Google News…' : 'No story on this topic in the last day.'}</li>}
        {!news && <li className="tempty is-wait">{failed ? 'The news could not be read.' : 'Asking Google News…'}</li>}
      </ul>
      {news && (
        <p className="mkb-foot">
          {news.live ? `Google News, checked ${ageOf(news.as_of, now)} ago` : news.refreshing ? 'Stored stories, while Google News answers' : 'Stored stories. Google News could not be reached.'}
          {(news.problem || failed) && <Info align="right">{news.problem || failed}</Info>}
        </p>
      )}
    </section>
  );
}
const NEWS = { busyMs: 3_000, idleMs: 120_000 };

export function MarketBoard({ ctx }: { ctx: MarketContext }) {
  const strip = ctx.strip.available ? ctx.strip : null;
  const rows = strip?.indices ?? [];
  const [name, setName] = useState('Nifty 50');
  const [range, setRange] = useState<Range>('today');
  const now = useNow() || Date.now();
  const ticks = useTicks(rows.flatMap((r) => liveKeyOf(r.name) ?? []));
  const row = rows.find((r) => r.name === name) ?? rows[0];
  if (!row) return <News now={now} />;
  const key = liveKeyOf(row.name);
  const quote = (r: Row) => quoteOf({ close: r.close, as_of: r.as_of, change: r.change['1d'] }, ticks[liveKeyOf(r.name) ?? ''] ?? null);
  const picked = quote(row);
  return (
    <section className="mkb">
      <div className="mkb-tiles" role="group" aria-label="Pick an index to chart">
        {rows.map((r) => {
          const q = quote(r);
          return (
            <button key={r.name} type="button" aria-pressed={r === row} data-tone={r.name === 'India VIX' ? undefined : toneOf(q.move)} onClick={() => setName(r.name)}>
              <span>{PLAIN_NAME[r.name] ?? r.name}</span>
              <b>{level(q.level)}</b>
              <em>{q.move === null ? '—' : signed(q.move, 2)}</em>
            </button>
          );
        })}
      </div>
      <div className="mkb-pair">
        <section className="tpanel mkb-main">
          <header>
            <div>
              <h3>
                {PLAIN_NAME[row.name] ?? row.name}
                <Info>
                  Green is above the dashed line, red below it. The buttons above pick the index. {strip?.vix?.note} {strip?.gsec_note}
                </Info>
              </h3>
              <b>{level(picked.level)}</b>
              <em data-tone={row.name === 'India VIX' ? undefined : toneOf(picked.move)}>
                {picked.move === null ? '' : `${signed(picked.move, 2)} ${picked.live ? 'today' : `on ${row.as_of}`}`}
              </em>
            </div>
            {key && (
              <div className="mkb-tools">
                <div className="mkttoggle" role="group" aria-label="Range">
                  {(Object.keys(RANGES) as Range[]).map((r) => (
                    <button key={r} type="button" className={range === r ? 'on' : ''} aria-pressed={range === r} onClick={() => setRange(r)}>
                      {r === 'today' ? todayLabel(now) : RANGES[r].label}
                    </button>
                  ))}
                </div>
                <button type="button" className="tbtn sm" onClick={() => openTrade(key)}>
                  Full chart <ArrowUpRight size={14} aria-hidden="true" />
                </button>
              </div>
            )}
          </header>
          {key ? (
            <IndexChart row={row} liveKey={key} range={range} now={now} />
          ) : (
            <>
              <div className="mkb-chart">
                <Sparkline values={row.spark} tone={(row.change['1y'] ?? 0) >= 0 ? 'up' : 'down'} height={300} />
              </div>
              <p className="mkb-foot">The past year of closes, to {row.as_of}. NSE publishes this index once a day.</p>
            </>
          )}
          <dl className="mkb-moves">
            {(['1w', '1m', '3m', '1y'] as const).map((h) => (
              <div key={h}>
                <dt>{h.toUpperCase()}</dt>
                <dd data-tone={toneOf(row.change[h])}>{row.change[h] === null ? '—' : signed(row.change[h], 1)}</dd>
              </div>
            ))}
          </dl>
        </section>
        <News now={now} />
      </div>
    </section>
  );
}
