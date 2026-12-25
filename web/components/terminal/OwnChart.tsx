'use client';

/**
 * A trading chart drawn from **this platform's own bars**.
 *
 * The TradingView embed refuses NSE listings in its free form (NIFTYBEES said
 * "only available on TradingView" on the operator's Mac, 2026-11-01), so this
 * is the main chart for anything we hold. It renders `/api/history`, the same
 * rows a backtest reads, so a chart and a result cannot disagree. With `live`
 * set, the last candle moves with the venue's price (ADR-241).
 *
 * This file joins the parts up: `useCandles` fetches, `ChartEngine` draws,
 * `DrawTools`, `StudyMenu` and `StrategyMenu` are the controls. Prices go straight to the
 * engine once a frame; React sees them four times a second, for the readout.
 *
 * On the Charts page it stands alone and remembers its settings in the
 * browser. On the Trade page (`fill`) it fills its panel and the workspace
 * holds the settings (ADR-244).
 */

import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import type { DrawingManager } from 'lightweight-charts-drawing';
import { rollUp } from '@/lib/bars';
import {
  dayKey, digitsFor, fmt, fmtMove, fmtVolume, FRAMES, isIntraday, isoDay, spanOf, stampLabel, type Frame,
} from '@/lib/chartBars';
import type { ChartEngine } from '@/lib/chartEngine';
import { joinCrosshair, pointCrosshair } from '@/lib/crosshair';
import { DrawingBook, type BookState } from '@/lib/drawings';
import { applyTick, candleKey, freshness, mergeOfficial, tradedSince, type LiveBar, type LiveTick } from '@/lib/live';
import { readStudies, studyName, STUDIES, type Study } from '@/lib/studies';
import { token } from '@/lib/tokens';
import { leaveTurns, takeTurn } from '@/lib/turns';
import { useCandles } from '@/lib/useCandles';
import { place as placeOrder, lotsOf, paperState, productOf } from '@/lib/paper';
import { sizeOf } from '@/lib/paperMath';
import { useLive } from '@/lib/useLive';
import { useStrategies } from '@/lib/useStrategies';
import { useTerms } from '@/lib/usePaper';
import { DrawingText, DrawRail, SelectedDrawing } from './DrawTools';
import { StrategyLines, StrategyMenu } from './StrategyMenu';
import { StudyMenu } from './StudyMenu';
import { TradeLayer } from './TradeLayer';

const DAY = 86_400;
/** Wait after a candle closes before asking the venue for its own version. */
const OFFICIAL_AFTER_MS = 5000;

/** Ranges are spans of time, not counts of bars, so 3M means three months
 *  on a 5-minute chart and on a weekly one. */
const RANGES: [string, number | null][] = [
  ['1D', DAY],
  ['5D', 5 * DAY],
  ['1M', 31 * DAY],
  ['3M', 92 * DAY],
  ['6M', 183 * DAY],
  ['1Y', 366 * DAY],
  ['5Y', 1827 * DAY],
  ['All', null],
];

/** `strategies` are drawn on the Trade page only. Layouts saved before them have none. */
export type ChartSettings = { frame: Frame; studies: Study[]; log: boolean; strategies?: string[] };

export const readFrame = (saved: unknown): Frame => FRAMES.find(([value]) => value === saved)?.[0] ?? 'D';

/** What the Charts page last used. Storage can be missing or blocked; the
 *  chart works without it, it just forgets. */
function remembered(): ChartSettings {
  try {
    const { localStorage } = window;
    return {
      frame: readFrame(localStorage.getItem('eulerlab.chart.frame')),
      studies: readStudies(JSON.parse(localStorage.getItem('eulerlab.chart.indicators') ?? 'null')),
      log: false,
    };
  } catch {
    return { frame: 'D', studies: readStudies(null), log: false };
  }
}
function remember({ frame, studies }: ChartSettings) {
  try {
    window.localStorage.setItem('eulerlab.chart.frame', frame);
    window.localStorage.setItem('eulerlab.chart.indicators', JSON.stringify(studies));
  } catch {
    /* not remembered */
  }
}

/** The header's price, written straight to the page on every redraw, so it is
 *  never behind the candle. Up or down is against the day's previous close. */
function showPrice(price: HTMLElement | null, quote: HTMLElement | null, tick: LiveTick, venue: string) {
  const digits = digitsFor(tick.p, venue);
  if (price) {
    const change = tick.c ? tick.p / tick.c - 1 : null;
    price.textContent = fmt(tick.p, digits) + (change === null ? '' : ` ${fmtMove(change)}`);
    price.dataset.way = change === null ? '' : change >= 0 ? 'up' : 'down';
  }
  if (!quote) return;
  const [bid, ask] = [tick.b?.[0]?.[0], tick.a?.[0]?.[0]].map((p) => (p === undefined ? '' : fmt(p, digits)));
  const parts = quote.querySelectorAll('b');
  if (parts.length === 2) {
    parts[0].textContent = bid;
    parts[1].textContent = ask;
  } else quote.textContent = bid && ask ? `Bid ${bid} · Ask ${ask}` : '';
}

/** Changes when the page turns light or dark: the chart is drawn, not styled. */
function useTheme(): string {
  const [theme, setTheme] = useState('');
  useEffect(() => {
    const root = document.querySelector('.terminal');
    const night = window.matchMedia('(prefers-color-scheme: dark)');
    const look = () => setTheme(token('--ink-3') + token('--rule'));
    look();
    const watch = new MutationObserver(look);
    if (root) watch.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
    night.addEventListener('change', look);
    return () => {
      watch.disconnect();
      night.removeEventListener('change', look);
    };
  }, []);
  return theme;
}

type Drawn = { engine: ChartEngine; manager: DrawingManager; book: DrawingBook };

export function OwnChart({
  symbol,
  assetClass = 'equity',
  days = 2600,
  live = null,
  fill = false,
  title,
  link = null,
  hidden = false,
  settings: held,
  onSettings,
}: {
  symbol: string;
  /** `live`: nothing stored here, every candle comes from the live venue. */
  assetClass?: string;
  days?: number;
  /** The live feed's name for this symbol, `NSE:RELIANCE`. */
  live?: string | null;
  /** Fill the box it is in, with the controls packed tighter. */
  fill?: boolean;
  /** Shown in place of the symbol, for a panel that lets you change it. */
  title?: ReactNode;
  /** Charts with the same link share the crosshair. */
  link?: string | null;
  /** Behind another tab: prices are kept but not drawn. */
  hidden?: boolean;
  settings?: ChartSettings;
  onSettings?: (next: ChartSettings) => void;
}) {
  const venue = live ? live.split(':')[0] : '';
  const [own, setOwn] = useState<ChartSettings>({ frame: 'D', studies: [], log: false });
  useEffect(() => {
    if (!held) setOwn(remembered());
    // Read once: after that this chart is the one changing them.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const settings = held ?? own;
  const change = (part: Partial<ChartSettings>) => {
    const next = { ...settings, ...part };
    if (onSettings) onSettings(next);
    else {
      setOwn(next);
      remember(next);
    }
  };

  // Minute bars exist only for NSE stocks, and where a live venue serves them.
  // Options have no daily candles: Dhan's minute endpoint is what we read.
  const hasMinutes = assetClass === 'equity' || Boolean(live);
  const hasDaily = venue !== 'OPT';
  const frame: Frame = isIntraday(settings.frame) ? (hasMinutes ? settings.frame : 'D') : hasDaily ? settings.frame : '5';
  const minutes = isIntraday(frame) ? Number(frame) : null;
  const { bars: base, daily, note, official, askAgain } = useCandles({ symbol, assetClass, days, live, frame });

  // --- what is on the chart, outside React ----------------------------------------
  const chartId = `${assetClass}|${symbol}|${live}|${frame}`;
  const box = useRef<HTMLDivElement | null>(null);
  const holder = useRef<HTMLDivElement | null>(null);
  const [drawn, setDrawn] = useState<Drawn | null>(null);
  const engine = useRef<ChartEngine | null>(null);
  const rows = useRef<LiveBar[]>([]);
  const rowsOf = useRef('');
  const theme = useTheme();
  const priceNode = useRef<HTMLElement | null>(null);
  const quoteNode = useRef<HTMLElement | null>(null);
  const lastTick = useRef<LiveTick | null>(null);
  const received = useRef<{ at: number; delay: number } | null>(null);
  const [book, setBook] = useState<BookState>({ count: 0, undo: false, redo: false });
  const [hover, setHover] = useState<number | null>(null);
  const [, readoutIsOld] = useState(0);
  const pending = useRef({ owed: 0, readout: 0, official: 0 });

  const follower = useRef<Parameters<typeof joinCrosshair>[0]>({ link, point: () => undefined });
  follower.current.link = link;
  useEffect(() => {
    follower.current.point = (key) => {
      setHover(engine.current?.pointAt(key) ?? null);
    };
    return joinCrosshair(follower.current);
  }, []);

  const unseen = useRef(hidden);
  unseen.current = hidden;
  /** One turn at drawing. True while indicators are still behind. */
  const draw = useCallback(() => {
    const p = pending.current;
    const round = (rows.current.length && engine.current?.move(rows.current)) || 0;
    p.owed = Math.min(p.owed, round) - 1;
    if (lastTick.current) showPrice(priceNode.current, quoteNode.current, lastTick.current, venue);
    return p.owed > 0;
  }, [venue]);
  /** Draw the newest prices as soon as this chart's turn comes. */
  const redraw = useCallback(() => {
    if (unseen.current) return;
    const p = pending.current;
    p.owed = Infinity; // a new price: every indicator is behind again
    takeTurn(holder.current?.ownerDocument.defaultView ?? window, draw);
    if (!p.readout)
      p.readout = window.setTimeout(() => {
        p.readout = 0;
        readoutIsOld((n) => n + 1);
      }, 250);
  }, [draw]);
  useEffect(() => () => leaveTurns(draw), [draw]);

  const ready = base.length > 0;
  const studies = useRef(settings.studies);
  studies.current = settings.studies;
  const log = useRef(settings.log);
  log.current = settings.log;
  const baseNow = useRef(base);
  baseNow.current = base;
  const placeNewest = useRef<() => void>(() => undefined);

  // One chart per symbol and candle size. Everything else changes it in place.
  useEffect(() => {
    const node = holder.current;
    if (!node || !ready) return undefined;
    let gone = false;
    let made: Drawn | null = null;
    const p = pending.current;
    Promise.all([import('lightweight-charts'), import('lightweight-charts-drawing'), import('@/lib/chartEngine')])
      .then(([lwc, draw, { ChartEngine: Engine }]) => {
        if (gone) return;
        // Only the colours changed: keep the candles drawn since.
        if (rowsOf.current !== chartId) rows.current = baseNow.current;
        rowsOf.current = chartId;
        const closes = rows.current[rows.current.length - 1].close;
        const next = new Engine(node, lwc, draw, {
          colors: {
            up: token('--up', '#16a34a'),
            down: token('--down', '#dc2626'),
            grid: token('--rule', '#e2e8f0'),
            edge: token('--rule-2', '#cbd5e1'),
            accent: token('--accent', '#2563eb'),
            amber: token('--caveat', '#d97706'),
            ink: token('--ink-3', '#64748b'),
            violet: '#8b5cf6',
            teal: '#0d9488',
          },
          digits: digitsFor(closes, venue),
          intraday: minutes !== null,
          visible: fill ? 120 : minutes !== null ? 200 : frame === 'D' ? 252 : 150,
          log: log.current,
          onHover: (index) => {
            setHover(index);
            if (index === null) return pointCrosshair(follower.current, null);
            const { key } = rows.current[index];
            // A day points at its last candle, not at midnight before it.
            const end = Math.min(rows.current[index + 1]?.key ?? Infinity, key + spanOf(frame)) - 1;
            pointCrosshair(follower.current, minutes === null ? end : key);
          },
        });
        next.setStudies(studies.current);
        next.show(rows.current);
        const drawings = new DrawingBook(next.drawings, live ?? `${assetClass}:${symbol}`, `${assetClass}.${symbol}`, rows.current[0].key, setBook);
        next.include(drawings.earliest());
        engine.current = next;
        made = { engine: next, manager: next.drawings, book: drawings };
        setDrawn(made);
        placeNewest.current();
      })
      .catch((problem) => console.error('chart failed to start', problem));
    return () => {
      gone = true;
      window.clearTimeout(p.readout);
      window.clearTimeout(p.official);
      pending.current = { owed: 0, readout: 0, official: 0 };
      made?.book.close();
      made?.engine.destroy();
      engine.current = null;
      setDrawn(null);
      setHover(null);
    };
    // `chartId` stands for everything that says which candles these are.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chartId, ready, theme]);

  // More candles for the same chart: the archive first, then the venue's.
  useEffect(() => {
    // Not `drawn`: when the symbol changes too, that one is already gone.
    if (!drawn || drawn.engine !== engine.current || !base.length) return;
    rows.current = mergeOfficial(rows.current, base);
    drawn.engine.show(rows.current);
    drawn.book.startsAt(rows.current[0].key);
    readoutIsOld((n) => n + 1);
  }, [drawn, base]);
  useEffect(() => engine.current?.setStudies(settings.studies), [drawn, settings.studies]);
  useEffect(() => engine.current?.setLog(settings.log), [drawn, settings.log]);
  const picks = settings.strategies ?? [];
  const { strategies, idle, problem: silent } = useStrategies(fill ? live : null, picks, hidden);
  useEffect(() => engine.current?.setStrategies(strategies), [drawn, strategies]);

  // --- live prices -------------------------------------------------------------
  /** Take the venue's own candles for the last few periods. */
  const correct = useCallback(async () => {
    const at = engine.current;
    const from = rows.current[Math.max(0, rows.current.length - 5)];
    if (!at || !from) return;
    const fresh = await official(from.key);
    if (engine.current !== at || !fresh.length) return; // the chart moved on meanwhile
    rows.current = mergeOfficial(rows.current, fresh);
    at.show(rows.current);
  }, [official]);

  /** One price into the week or month it falls in. */
  const intoPeriod = (tick: LiveTick, day: number) => {
    const today = applyTick(undefined, tick, day, 0, true);
    if (!today || (frame !== 'W' && frame !== 'M')) return;
    const rolled = rollUp([...daily.slice(-31).filter((d) => d.time < isoDay(day)), { ...today, time: isoDay(day) }], frame);
    const { time, ...bar } = rolled[rolled.length - 1];
    const next: LiveBar = { ...bar, key: dayKey(time) };
    const last = rows.current[rows.current.length - 1];
    // Delta sends no day figures, so keep the range already on the candle.
    if (last?.key === next.key) {
      next.open = last.open;
      next.high = Math.max(next.high, last.high);
      next.low = Math.min(next.low, last.low);
      next.volume = Math.max(next.volume, last.volume);
    }
    rows.current = [...rows.current.filter((b) => b.key < next.key), next];
  };

  /** One price onto the last candle, or into a new one. */
  const place = (tick: LiveTick, traded: number) => {
    const period = candleKey(tick.t, minutes, venue);
    if (!engine.current || period === null) return;
    if (frame === 'W' || frame === 'M') {
      intoPeriod(tick, period);
      return;
    }
    const last = rows.current[rows.current.length - 1];
    const next = applyTick(last, tick, period, traded, frame === 'D');
    if (!next) return;
    const opens = !last || next.key > last.key;
    rows.current = opens ? [...rows.current, next] : [...rows.current.slice(0, -1), next];
    if (opens && minutes !== null) {
      window.clearTimeout(pending.current.official);
      pending.current.official = window.setTimeout(() => void correct().catch(() => undefined), OFFICIAL_AFTER_MS);
    }
  };
  const onTicks = (ticks: LiveTick[]) => {
    const now = Date.now();
    for (const tick of ticks) {
      const traded = tradedSince(lastTick.current, tick);
      // A price remembered from before this page opened says nothing about delay.
      received.current = lastTick.current ? { at: now, delay: now - tick.r } : { at: tick.r, delay: 0 };
      lastTick.current = tick;
      place(tick, traded);
    }
    redraw();
  };
  // A quiet market may not trade again for a while: a new chart starts from the
  // price we have. Its volume is already counted.
  placeNewest.current = () => {
    if (!lastTick.current) return;
    place(lastTick.current, 0);
    redraw();
  };
  useEffect(() => {
    if (!hidden) redraw();
  }, [hidden, redraw]);
  const { status, lineUp } = useLive(live, onTicks, () => {
    askAgain();
    void correct().catch(() => undefined);
  });
  useEffect(() => {
    lastTick.current = null;
    received.current = null;
    if (priceNode.current) priceNode.current.textContent = '';
    const quote = quoteNode.current;
    if (quote) for (const node of quote.childElementCount ? quote.querySelectorAll('b') : [quote]) node.textContent = '';
  }, [live]);

  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!live) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, [live]);
  const terms = useTerms(fill ? live : null); // orders are on the Trade page only
  const fresh = freshness(status, received.current?.at ?? null, now, lineUp);

  // --- the readout: the bar under the cursor, or the last one ---
  const bars = drawn ? rows.current : [];
  const index = hover !== null && hover < bars.length ? hover : bars.length - 1;
  const bar: LiveBar | undefined = bars[index];
  const move = bar && index > 0 ? bar.close / bars[index - 1].close - 1 : null;
  const digits = digitsFor(bars[bars.length - 1]?.close ?? 100, venue);
  const strips = settings.studies.filter(({ kind }) => STUDIES[kind].strip).length;
  // Fills the window; the same while loading, so the page does not jump.
  const height = fill ? undefined : `max(${380 + 120 * strips}px, 100vh - 330px)`;

  const frames = FRAMES.map(([value, label]) => {
    const blocked = isIntraday(value) ? !hasMinutes : !hasDaily;
    const why = hasMinutes ? 'Options are charted up to 4 hours a candle' : 'Minute bars are held for NSE stocks only';
    return { value, label, blocked, title: blocked ? why : `${label} candles` };
  });
  const view = (
    <>
      <div className="mkttoggle" role="group" aria-label="Range">
        {RANGES.filter(([label]) => minutes !== null || (label !== '1D' && label !== '5D')).map(([label, span]) => (
          <button key={label} type="button" onClick={() => drawn?.engine.zoom(span)}>
            {label}
          </button>
        ))}
      </div>
      <div className="mkttoggle">
        <button type="button" className={settings.log ? 'on' : ''} onClick={() => change({ log: !settings.log })} title="Logarithmic price scale">
          Log
        </button>
        <button type="button" onClick={() => drawn?.engine.reset()} title="Back to the latest candles">
          Reset
        </button>
      </div>
    </>
  );
  const badge = live && (
    <span
      className="tlive"
      data-tone={fresh.tone}
      title={
        fresh.tone === 'live' && received.current
          ? `The newest price took ${Math.max(0, Math.round(received.current.delay))} ms from the workbench server to this page`
          : fresh.text
      }
    >
      {fresh.text}
    </span>
  );
  const menu = <StudyMenu studies={settings.studies} intraday={minutes !== null} onChange={(next) => change({ studies: next })} />;

  return (
    <div className={fill ? 'tchart tfill' : 'ownchart tchart'}>
      <div className="ownhead">
        {title ?? <b>{symbol}</b>}
        {live && <b className="tlast" ref={priceNode} />}
        {badge}
        {live && !terms?.ok && <span className="tquote" ref={quoteNode} />}
        {fill ? (
          <span className="tfillset">
            <select className="tframe" aria-label="Candle timeframe" value={frame} onChange={(event) => change({ frame: event.target.value as Frame })}>
              {frames.map(({ value, label, blocked }) => (
                <option key={value} value={value} disabled={blocked}>
                  {label}
                </option>
              ))}
            </select>
            {menu}
            {live && <StrategyMenu symbol={live} picked={picks} onChange={(next) => change({ strategies: next })} />}
          </span>
        ) : (
          <span className="tfine">{note ? (minutes === null ? `${bars.length} bars · ${note}` : note) : 'loading…'}</span>
        )}
      </div>

      {!fill && (
        <div className="tchart-tools">
          <div className="mkttoggle" role="group" aria-label="Candle timeframe">
            {frames.map(({ value, label, blocked, title: hint }) => (
              <button key={value} type="button" className={frame === value ? 'on' : ''} disabled={blocked} title={hint} onClick={() => change({ frame: value })}>
                {label}
              </button>
            ))}
          </div>
          {view}
          {menu}
        </div>
      )}

      <div
        className="tchart-row"
        style={{ height }}
        tabIndex={-1}
        onKeyDown={(event) => {
          if (!drawn || (event.target as HTMLElement).tagName === 'INPUT') return;
          const { manager } = drawn;
          if (event.key === 'Escape') {
            manager.setTool(null);
            manager.select([]);
          } else if (event.key === 'Delete' || event.key === 'Backspace') {
            for (const id of manager.selection()) if (!manager.get(id)?.locked) manager.remove(id);
          } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
            event.preventDefault();
            if (event.shiftKey) drawn.book.redo();
            else drawn.book.undo();
          }
        }}
      >
        {drawn && <DrawRail manager={drawn.manager} book={drawn.book} state={book} />}
        <div className="tchart-body" ref={box} data-tone={live ? fresh.tone : undefined}>
          <div className="tchart-holder" ref={holder} />
          {bar && (
            <div className="tchart-legend">
              <div>
                <span>{stampLabel(bar.key)}</span>
                <span>O <b>{fmt(bar.open, digits)}</b></span>
                <span>H <b>{fmt(bar.high, digits)}</b></span>
                <span>L <b>{fmt(bar.low, digits)}</b></span>
                <span>C <b>{fmt(bar.close, digits)}</b></span>
                {move !== null && <span className={move >= 0 ? 'tup' : 'tdn'}>{fmtMove(move)}</span>}
                {bar.volume > 0 && <span>Vol <b>{fmtVolume(bar.volume)}</b></span>}
              </div>
              {drawn?.engine.readings(index).map(({ study, values }) =>
                study.kind === 'volume' ? null : (
                  <div key={study.id}>
                    <span>{studyName(study)}</span>
                    {values.map(({ value, tone }, i) => (
                      <b key={i} data-tone={tone}>
                        {study.kind === 'obv' ? fmtVolume(value) : fmt(value, digits)}
                      </b>
                    ))}
                  </div>
                ),
              )}
              <StrategyLines strategies={strategies} idle={idle} problem={silent} venue={venue} />
              {live && terms?.ok && (
                <span className="tnow" ref={quoteNode}>
                  {(['sell', 'buy'] as const).map((side) => {
                    const draft = paperState().draft;
                    const mine = draft?.key === live ? draft : null;
                    const quantity = (mine?.lots || lotsOf(live)) * terms.lot;
                    return (
                      <button
                        key={side}
                        type="button"
                        data-side={side}
                        disabled={fresh.tone !== 'live'}
                        title={`Paper ${side} ${sizeOf(live, quantity, terms.lot)} now`}
                        onClick={() => void placeOrder({ key: live, side, quantity, kind: 'now', product: mine?.product ?? productOf(terms) })}
                      >
                        {side === 'buy' ? 'Buy' : 'Sell'} <b />
                      </button>
                    );
                  })}
                </span>
              )}
            </div>
          )}
          {drawn && live && terms?.ok && (
            <TradeLayer
              engine={drawn.engine}
              manager={drawn.manager}
              symbol={live}
              terms={terms}
              lastTick={lastTick}
              body={box}
              live={fresh.tone === 'live'}
            />
          )}
          {drawn && <SelectedDrawing manager={drawn.manager} />}
          {drawn && <DrawingText manager={drawn.manager} book={drawn.book} />}
          {!ready && <div className="tempty tchart-wait">{note || 'loading…'}</div>}
        </div>
      </div>
      {fill && <div className="tfill-foot">{view}</div>}
    </div>
  );
}
