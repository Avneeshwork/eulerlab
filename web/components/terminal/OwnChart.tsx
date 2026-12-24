'use client';

/**
 * A trading chart drawn from **this platform's own bars**.
 *
 * The TradingView embed refuses NSE listings in its free form (NIFTYBEES said
 * "only available on TradingView" on the operator's Mac, 2026-11-01), so this
 * is the main chart for anything we hold. It renders `/api/history`, the same
 * rows a backtest reads, so a chart and a result cannot disagree.
 * `lightweight-charts` (MIT) is the engine; the data is ours.
 *
 * What it adds over plain candles, as the operator asked ("horizontal vertical
 * lines, interactable, some features of TradingView"):
 * - a crosshair readout of the bar under the cursor: open, high, low, close,
 *   change and volume;
 * - candle timeframes: 1, 5, 15 and 30 minutes, 1 and 4 hours from the
 *   minute archive (`/api/history/intraday`), and day, week and month from
 *   daily bars (`lib/bars.ts`, tested);
 * - range buttons, a log scale and a reset;
 * - drawings: horizontal, vertical and trend lines, erased by clicking near
 *   one, kept per symbol in this browser;
 * - indicators computed from the same bars (`lib/indicators.ts`, tested):
 *   volume, SMA 20/50/200, EMA 20, Bollinger 20/2, RSI 14 and MACD 12/26/9
 *   in panes below;
 * - with `live` set, the last candle moves with the venue's live price
 *   (ADR-241). Prices are drawn straight onto the chart once a frame; React
 *   sees them four times a second, for the readout and the drawings.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  IChartApi,
  ISeriesApi,
  Logical,
  LogicalRange,
  MouseEventParams,
  SeriesType,
  Time,
  UTCTimestamp,
} from 'lightweight-charts';
import { api } from '@/lib/api';
import type { Bar } from '@/lib/api';
import { rollUp } from '@/lib/bars';
import { bollinger, ema, macd, rsi, sma, type Series } from '@/lib/indicators';
import { applyTick, candleKey, freshness, mergeOfficial, tradedSince, type LiveBar, type LiveTick } from '@/lib/live';
import { useLive } from '@/lib/useLive';
import { token } from '@/lib/tokens';

type Tool = 'cursor' | 'hline' | 'vline' | 'trend' | 'erase';

/** A drawing's times are bar keys (seconds, see `ChartBar.key`). Drawings
 *  saved before timeframes existed hold ISO dates; `toKey` reads both, so a
 *  line drawn on the daily chart lands on the right candle of any other. */
type Stamp = number | string;
type Drawing =
  | { kind: 'hline'; price: number }
  | { kind: 'vline'; time: Stamp }
  | { kind: 'trend'; t1: Stamp; p1: number; t2: Stamp; p2: number };

const toKey = (stamp: Stamp): number =>
  typeof stamp === 'number' ? stamp : Date.parse(`${stamp}T00:00:00Z`) / 1000;

/** A key as the axis prints it: the date, with the time when it has one. */
const stampLabel = (stamp: Stamp): string => {
  const iso = new Date(toKey(stamp) * 1000).toISOString();
  return iso.slice(11, 16) === '00:00' ? iso.slice(0, 10) : iso.slice(0, 16).replace('T', ' ');
};

/** One candle as the chart draws it, whatever its timeframe. `key` is seconds:
 *  UTC midnight for a daily date, IST wall-clock written as UTC for intraday. */
type ChartBar = {
  key: number;
  time: Time;
  label: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

const isoDay = (key: number) => new Date(key * 1000).toISOString().slice(0, 10);

/** A candle from the live feed or the venue, in the chart's own shape. */
const toChartBar = (bar: LiveBar, daily: boolean): ChartBar => ({
  ...bar,
  time: (daily ? isoDay(bar.key) : bar.key) as Time,
  label: daily ? isoDay(bar.key) : stampLabel(bar.key),
});

/** Candles an indicator's newest value is worked out from on each live price.
 *  Enough for SMA 200, and for the averages that never quite forget. */
const TAIL = 1500;
const DAILY = 1440;
/** Wait after a candle closes before asking the venue for its own version. */
const OFFICIAL_AFTER_MS = 5000;

type Frame = '1' | '5' | '15' | '30' | '60' | '240' | 'D' | 'W' | 'M';

const FRAMES: [Frame, string][] = [
  ['1', '1m'],
  ['5', '5m'],
  ['15', '15m'],
  ['30', '30m'],
  ['60', '1h'],
  ['240', '4h'],
  // Not 1D/1W/1M: those read the same as the 1D and 1M ranges beside them.
  ['D', 'D'],
  ['W', 'W'],
  ['M', 'M'],
];

/** Calendar days of minutes fetched per intraday frame: enough for a few
 *  hundred candles without pulling the whole archive for a 1-minute chart. */
const INTRADAY_DAYS: Record<string, number> = { '1': 5, '5': 30, '15': 60, '30': 120, '60': 250, '240': 400 };

const isIntraday = (frame: Frame) => /^\d+$/.test(frame);

type Indicator = 'volume' | 'sma20' | 'sma50' | 'sma200' | 'ema20' | 'bollinger' | 'rsi' | 'macd';

const INDICATORS: [Indicator, string][] = [
  ['volume', 'Volume'],
  ['sma20', 'SMA 20'],
  ['sma50', 'SMA 50'],
  ['sma200', 'SMA 200'],
  ['ema20', 'EMA 20'],
  ['bollinger', 'Bollinger 20, 2'],
  ['rsi', 'RSI 14'],
  ['macd', 'MACD 12, 26, 9'],
];

const DAY = 86_400;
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

const TOOLS: [Tool, string, string][] = [
  ['cursor', 'Cursor', 'Move and zoom'],
  ['hline', '— Horizontal', 'Click a price'],
  ['vline', '| Vertical', 'Click a day'],
  ['trend', '/ Trend', 'Click two points'],
  ['erase', 'Erase', 'Click near a line to remove it'],
];

/** Read and write a symbol's drawings. Browser storage can be missing or
 *  blocked; the chart works without it, it just forgets. */
function storageKey(assetClass: string, symbol: string) {
  return `eulerlab.drawings.${assetClass}.${symbol}`;
}
function loadDrawings(key: string): Drawing[] {
  try {
    const raw = window.localStorage.getItem(key);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? (parsed as Drawing[]) : [];
  } catch {
    return [];
  }
}
function saveDrawings(key: string, drawings: Drawing[]) {
  try {
    window.localStorage.setItem(key, JSON.stringify(drawings));
  } catch {
    /* storage blocked: drawings last for this view only */
  }
}
function loadFrame(): Frame {
  try {
    const raw = window.localStorage.getItem('eulerlab.chart.frame');
    return FRAMES.some(([value]) => value === raw) ? (raw as Frame) : 'D';
  } catch {
    return 'D';
  }
}
function loadIndicators(): Indicator[] {
  try {
    const raw = window.localStorage.getItem('eulerlab.chart.indicators');
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return Array.isArray(parsed) ? (parsed as Indicator[]) : ['volume', 'sma50'];
  } catch {
    return ['volume', 'sma50'];
  }
}

const fmt = (value: number, digits = 2) =>
  value.toLocaleString('en-IN', { minimumFractionDigits: digits, maximumFractionDigits: digits });
/** Cheap coins move in the fourth decimal; two would draw them flat. */
const digitsFor = (price: number, venue: string) => (venue !== 'DELTA' || price >= 100 ? 2 : price >= 1 ? 4 : 5);
/** The header's price, written straight to the page on every redraw, so it is
 *  never behind the candle. Up or down is against the day's previous close. */
function showPrice(price: HTMLElement | null, quote: HTMLElement | null, tick: LiveTick, venue: string) {
  const digits = digitsFor(tick.p, venue);
  if (price) {
    const change = tick.c ? tick.p / tick.c - 1 : null;
    price.textContent = fmt(tick.p, digits) + (change === null ? '' : ` ${change >= 0 ? '+' : '−'}${Math.abs(change * 100).toFixed(2)}%`);
    price.dataset.way = change === null ? '' : change >= 0 ? 'up' : 'down';
  }
  if (quote) quote.textContent = tick.b?.[0] && tick.a?.[0] ? `Bid ${fmt(tick.b[0][0], digits)} · Ask ${fmt(tick.a[0][0], digits)}` : '';
}
const fmtVolume = (value: number) =>
  value >= 1e7 ? `${(value / 1e7).toFixed(2)} Cr` : value >= 1e5 ? `${(value / 1e5).toFixed(2)} L` : value.toFixed(0);

export function OwnChart({
  symbol,
  assetClass = 'equity',
  days = 2600,
  live = null,
}: {
  symbol: string;
  /** `live`: nothing stored here, every candle comes from the live venue. */
  assetClass?: string;
  days?: number;
  /** The live feed's name for this symbol, `NSE:RELIANCE`. */
  live?: string | null;
}) {
  const venue = live ? live.split(':')[0] : '';
  const holder = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const mainRef = useRef<ISeriesApi<SeriesType> | null>(null);
  const [note, setNote] = useState('');
  const [daily, setDaily] = useState<Bar[]>([]);
  const [intraday, setIntraday] = useState<ChartBar[]>([]);
  const [frame, setFrame] = useState<Frame>('D');
  const [tool, setTool] = useState<Tool>('cursor');
  const [log, setLog] = useState(false);
  const [shown, setShown] = useState<Indicator[]>(['volume', 'sma50']);
  const [menu, setMenu] = useState(false);
  const [hover, setHover] = useState<number | null>(null);
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [anchor, setAnchorState] = useState<{ time: number; price: number } | null>(null);
  // Mirrored in a ref so a quick second click sees the first point before
  // React has re-rendered and re-attached the click handler.
  const anchorRef = useRef<{ time: number; price: number } | null>(null);
  const setAnchor = (next: { time: number; price: number } | null) => {
    anchorRef.current = next;
    setAnchorState(next);
  };
  const [preview, setPreview] = useState<{ time: number; price: number } | null>(null);
  const [tick, setTick] = useState(0);
  const key = storageKey(assetClass, symbol);

  useEffect(() => {
    setShown(loadIndicators());
    setFrame(loadFrame());
  }, []);
  // Minute bars exist only for NSE stocks, and where a live venue serves them.
  // Options have no daily candles: Dhan's minute endpoint is what we read.
  const hasMinutes = assetClass === 'equity' || Boolean(live);
  const hasDaily = venue !== 'OPT';
  const frameUsed: Frame = isIntraday(frame) ? (hasMinutes ? frame : 'D') : hasDaily ? frame : '5';
  const minutes = isIntraday(frameUsed) ? Number(frameUsed) : null;
  const intradayFrame = minutes !== null;
  const frameDaily = frameUsed === 'D';
  const chooseFrame = (next: Frame) => {
    setFrame(next);
    setAnchor(null);
    setPreview(null);
    try {
      window.localStorage.setItem('eulerlab.chart.frame', next);
    } catch {
      /* not remembered */
    }
  };
  useEffect(() => {
    setDrawings(loadDrawings(key));
    setAnchor(null);
  }, [key]);

  // Daily bars: fetched once per symbol; day, week and month all come from them.
  const [dailyNote, setDailyNote] = useState('');
  useEffect(() => {
    let current = true;
    setDailyNote('');
    if (assetClass === 'live') {
      setDaily([]);
      return undefined;
    }
    api
      // Split-adjusted, as a backtest reads them. Raw NIFTYBEES fell 90% on
      // its 2019 unit split (A-043) and the monthly chart showed it as a crash.
      .history(symbol, assetClass, days, assetClass === 'equity')
      .then((result) => {
        if (!current) return;
        if (!result.ok) {
          setDaily([]);
          // Named, not blank. "We hold nothing for this symbol" and "the
          // request failed" are different answers and the panel says which.
          setDailyNote(result.error ?? 'no bars');
          return;
        }
        setDaily(result.bars);
        setDailyNote(`${result.source}${result.adjusted ? ', split-adjusted' : ''} · to ${result.last}`);
      })
      .catch((problem) => current && setDailyNote(String(problem)));
    return () => {
      current = false;
    };
  }, [symbol, assetClass, days]);

  // Days our archive does not have yet, from the live venue. Asked for once a
  // symbol, and again when the stream reconnects.
  const [opened, setOpened] = useState(0);
  const answered = assetClass === 'live' || dailyNote !== ''; // our archive has replied
  const dailyLast = daily.length ? daily[daily.length - 1].time : '';
  useEffect(() => {
    if (!live || !hasDaily || intradayFrame || !answered) return undefined;
    let current = true;
    api
      .liveRecent(live, DAILY, dailyLast ? toKey(dailyLast) : 0)
      .then((result) => {
        if (!current) return;
        if (!result.ok) {
          setDailyNote((note) => note || (result.error ?? 'no daily candles'));
          return;
        }
        const fresh = (result.bars as Bar[]).filter((bar) => bar.time > dailyLast);
        if (fresh.length) setDaily((held) => [...held.filter((bar) => bar.time < fresh[0].time), ...fresh]);
        if (!dailyLast) setDailyNote('from the live venue');
      })
      .catch(() => undefined); // the live badge already says when the server is away
    return () => {
      current = false;
    };
    // `opened` asks again after a reconnect.
  }, [live, hasDaily, intradayFrame, answered, dailyLast, opened]);

  // Intraday bars: our archive first, then the live venue for what is missing
  // up to now. Fetched per symbol and candle size.
  const official = useCallback(
    async (since: number): Promise<ChartBar[]> => {
      if (!live || minutes === null) return [];
      // `since` is a display key; the server takes real seconds.
      const result = await api.liveRecent(live, minutes, since ? since - 19_800 : 0);
      if (!result.ok) throw new Error(result.error ?? 'no recent candles');
      return result.bars.map((bar) => toChartBar({ ...bar, key: Number(bar.time) }, false));
    },
    [live, minutes],
  );
  useEffect(() => {
    if (minutes === null) return undefined;
    let current = true;
    setIntraday([]);
    setNote('loading minute bars…');
    const load = async () => {
      let held: ChartBar[] = [];
      let said = '';
      if (assetClass === 'equity') {
        // An archive that cannot be read must not stop the live chart.
        const result = await api
          .historyIntraday(symbol, minutes, INTRADAY_DAYS[String(minutes)] ?? 30)
          .catch((problem: unknown) => ({ ok: false as const, error: String(problem), bars: [], source: '', last: '' }));
        if (!current) return;
        if (result.ok) {
          held = result.bars.map((bar) => toChartBar({ ...bar, key: bar.time }, false));
          said = `${result.source} · to ${result.last} IST`;
          setIntraday(held);
          setNote(said);
        } else said = result.error ?? 'no minute bars';
      }
      if (live) {
        // From the start of the archive's last day: that day may be half there.
        const last = held.length ? Math.floor(held[held.length - 1].key / DAY) * DAY : 0;
        const fresh = await official(last);
        if (!current) return;
        held = mergeOfficial(held, fresh);
        if (fresh.length) said = held.length > fresh.length ? `${said}, then the live venue` : 'from the live venue';
        setIntraday(held);
      }
      setNote(said || 'no minute bars');
    };
    load().catch((problem) => current && setNote(problem instanceof Error ? problem.message : String(problem)));
    return () => {
      current = false;
    };
  }, [symbol, minutes, assetClass, live, official]);

  const base: ChartBar[] = useMemo(() => {
    if (minutes !== null) return intraday;
    const rows = frameUsed === 'W' || frameUsed === 'M' ? rollUp(daily, frameUsed) : daily;
    return rows.map((bar) => ({ ...bar, key: toKey(bar.time), time: bar.time as Time, label: bar.time }));
  }, [minutes, intraday, daily, frameUsed]);

  // --- live prices -------------------------------------------------------------
  // `drawn` is what the chart shows: `base`, then every price since. It lives
  // outside React; `view` is the copy React works from.
  const drawn = useRef<ChartBar[]>([]);
  const drawnBase = useRef<ChartBar[] | null>(null);
  const priceNode = useRef<HTMLElement | null>(null);
  const quoteNode = useRef<HTMLElement | null>(null);
  // What was on screen before a rebuild for an indicator or the log scale.
  const kept = useRef<{ base: ChartBar[]; range: LogicalRange } | null>(null);
  const hasDrawings = useRef(false);
  hasDrawings.current = drawings.length > 0;
  // Draws the candles, and returns how many frames the indicators still need.
  const paint = useRef<((bars: ChartBar[], whole: boolean) => number) | null>(null);
  const owed = useRef(0);
  const [view, setView] = useState<{ base: ChartBar[]; bars: ChartBar[] } | null>(null);
  const bars = view && view.base === base ? view.bars : base;
  const lastTick = useRef<LiveTick | null>(null);
  const received = useRef<{ at: number; delay: number } | null>(null);
  const frameAsked = useRef(0);
  const viewTimer = useRef(0);
  const officialTimer = useRef(0);

  const redraw = useCallback((whole: boolean) => {
    const frame = () => {
      frameAsked.current = 0;
      const round = paint.current?.(drawn.current, false) ?? 0;
      owed.current = Math.min(owed.current, round) - 1;
      if (owed.current > 0) frameAsked.current = window.requestAnimationFrame(frame);
      const tick = lastTick.current;
      if (tick) showPrice(priceNode.current, quoteNode.current, tick, venue);
    };
    if (whole) paint.current?.(drawn.current, true);
    else {
      owed.current = Infinity; // a new price: every indicator is behind again
      if (!frameAsked.current) frameAsked.current = window.requestAnimationFrame(frame);
    }
    if (!viewTimer.current)
      viewTimer.current = window.setTimeout(() => {
        viewTimer.current = 0;
        if (drawnBase.current) setView({ base: drawnBase.current, bars: drawn.current });
      }, 250);
  }, [venue]);

  /** Take the venue's own candles for the last few periods. */
  const correct = useCallback(async () => {
    const at = drawnBase.current;
    const from = drawn.current[Math.max(0, drawn.current.length - 5)];
    if (!from || minutes === null) return;
    const fresh = await official(from.key);
    if (drawnBase.current !== at || !fresh.length) return; // the chart moved on meanwhile
    drawn.current = mergeOfficial(drawn.current, fresh);
    redraw(true);
  }, [official, minutes, redraw]);

  const onTicks = (ticks: LiveTick[]) => {
    const now = Date.now();
    for (const tick of ticks) {
      const traded = tradedSince(lastTick.current, tick);
      // A price remembered from before this page opened says nothing about delay.
      if (lastTick.current) received.current = { at: now, delay: now - tick.r };
      else received.current = { at: tick.r, delay: received.current?.delay ?? 0 };
      lastTick.current = tick;
      if (drawnBase.current !== base) continue; // the chart is not built yet
      const period = candleKey(tick.t, minutes, venue);
      if (period === null) continue;
      const bars = drawn.current;
      const last = bars[bars.length - 1];
      if (frameUsed === 'W' || frameUsed === 'M') {
        const day = applyTick(undefined, tick, period, 0, true);
        const rolled = day && rollUp([...daily.slice(-31).filter((d) => d.time < isoDay(period)), { ...day, time: isoDay(period) }], frameUsed);
        const bar = rolled?.[rolled.length - 1];
        // Delta sends no day figures, so keep the range already on the candle.
        if (bar && last?.key === toKey(bar.time)) {
          bar.high = Math.max(bar.high, last.high);
          bar.low = Math.min(bar.low, last.low);
          bar.open = last.open;
          bar.volume = Math.max(bar.volume, last.volume);
        }
        if (bar) drawn.current = [...bars.filter((b) => b.key < toKey(bar.time)), { ...bar, key: toKey(bar.time), time: bar.time as Time, label: bar.time }];
        continue;
      }
      const next = applyTick(last, tick, period, traded, frameDaily);
      if (!next) continue;
      const bar = toChartBar(next, frameDaily);
      const opens = !last || bar.key > last.key;
      drawn.current = opens ? [...bars, bar] : [...bars.slice(0, -1), bar];
      if (opens && !frameDaily) {
        window.clearTimeout(officialTimer.current);
        officialTimer.current = window.setTimeout(() => void correct().catch(() => undefined), OFFICIAL_AFTER_MS);
      }
    }
    redraw(false);
  };
  const onOpen = () => {
    setOpened((n) => n + 1);
    if (drawn.current.length) void correct().catch(() => undefined);
  };
  const { status, lineUp } = useLive(live, onTicks, onOpen);
  useEffect(() => {
    lastTick.current = null;
    received.current = null;
    for (const node of [priceNode.current, quoteNode.current]) if (node) node.textContent = '';
  }, [live]);
  useEffect(
    () => () => {
      window.cancelAnimationFrame(frameAsked.current);
      window.clearTimeout(viewTimer.current);
      window.clearTimeout(officialTimer.current);
      frameAsked.current = 0;
      viewTimer.current = 0;
    },
    [base],
  );
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (!live) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(timer);
  }, [live]);
  const fresh = freshness(status, received.current?.at ?? null, now, lineUp);

  const shownNote = minutes === null ? dailyNote && `${bars.length} bars · ${dailyNote}` : note;

  /** The candle a time falls in: the last bar at or before it. Null when the
   *  time is outside what is loaded, so a line from 2021 is not pinned to the
   *  first candle of a five-day minute chart. */
  const keys = useMemo(() => bars.map((bar) => bar.key), [bars]);
  const barIndex = useCallback(
    (stamp: Stamp): number | null => {
      const k = toKey(stamp);
      const n = keys.length;
      if (!n || k < keys[0]) return null;
      const step = n > 1 ? keys[n - 1] - keys[n - 2] : DAY;
      if (k > keys[n - 1] + step) return null;
      let lo = 0;
      let hi = n - 1;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (keys[mid] <= k) lo = mid;
        else hi = mid - 1;
      }
      return lo;
    },
    [keys],
  );

  const setIndicators = (next: Indicator[]) => {
    setShown(next);
    try {
      window.localStorage.setItem('eulerlab.chart.indicators', JSON.stringify(next));
    } catch {
      /* not remembered */
    }
  };

  // --- the chart itself: rebuilt when the bars or the indicator set change ---
  useEffect(() => {
    const node = holder.current;
    if (!node || !base.length) return;
    let disposed = false;
    // A new set of candles starts afresh. A changed indicator does not: the
    // live prices already drawn are kept.
    if (drawnBase.current !== base) drawn.current = base;

    import('lightweight-charts')
      .then(
        ({
          createChart,
          CandlestickSeries,
          HistogramSeries,
          LineSeries,
          ColorType,
          CrosshairMode,
          PriceScaleMode,
        }) => {
          if (disposed || !holder.current) return;
          const up = token('--up', '#16a34a');
          const down = token('--down', '#dc2626');
          const grid = token('--rule', '#e2e8f0');
          const edge = token('--rule-2', '#cbd5e1');
          const accent = token('--accent', '#2563eb');
          const amber = token('--amber', '#d97706');
          const ink = token('--ink-3', '#64748b');

          const chart = createChart(holder.current, {
            layout: {
              background: { type: ColorType.Solid, color: 'transparent' },
              textColor: ink,
              attributionLogo: false,
              panes: { separatorColor: edge },
            },
            grid: { vertLines: { color: grid }, horzLines: { color: grid } },
            crosshair: { mode: CrosshairMode.Normal },
            localization: {
              // Intraday keys are IST written as UTC: read them back as UTC.
              timeFormatter: (time: Time) =>
                typeof time === 'number'
                  ? new Date(time * 1000).toISOString().slice(0, 16).replace('T', ' ')
                  : String(time),
            },
            rightPriceScale: {
              borderColor: edge,
              mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
            },
            timeScale: { borderColor: edge, rightOffset: 6, timeVisible: intradayFrame, secondsVisible: false },
            autoSize: true,
          });
          chartRef.current = chart;
          const first = drawn.current;
          const digits = digitsFor(first[first.length - 1].close, venue);

          // Each line on the chart, with how to work out its points from the
          // candles, so a live price can move them all without a rebuild.
          type Point = { time: Time; value?: number } | null;
          type Plot = { series: ISeriesApi<SeriesType>; points: (rows: ChartBar[]) => Point[] };
          const plots: Plot[] = [];
          const closesOf = (rows: ChartBar[]) => rows.map((bar) => bar.close);

          const candles = chart.addSeries(CandlestickSeries, {
            upColor: up,
            downColor: down,
            borderUpColor: up,
            borderDownColor: down,
            wickUpColor: up,
            wickDownColor: down,
            priceFormat: { type: 'price', precision: digits, minMove: 10 ** -digits },
          });
          plots.push({
            series: candles,
            points: (rows) =>
              rows.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })),
          });
          mainRef.current = candles;

          const line = (values: (closes: number[]) => Series, color: string, pane = 0, width: 1 | 2 = 2) => {
            const series = chart.addSeries(
              LineSeries,
              {
                color,
                lineWidth: width,
                priceLineVisible: false,
                lastValueVisible: false,
                crosshairMarkerVisible: false,
              },
              pane,
            );
            plots.push({
              series,
              points: (rows) =>
                values(closesOf(rows)).map((value, i) => (value === null ? null : { time: rows[i].time, value })),
            });
            return series;
          };

          if (shown.includes('volume')) {
            const volume = chart.addSeries(HistogramSeries, {
              priceScaleId: 'volume',
              priceFormat: { type: 'volume' },
              lastValueVisible: false,
              priceLineVisible: false,
            });
            volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
            plots.push({
              series: volume,
              points: (rows) =>
                rows.map((bar, i) => ({
                  time: bar.time,
                  value: bar.volume,
                  color: (i === 0 || bar.close >= rows[i - 1].close ? up : down) + '66',
                })),
            });
          }
          if (shown.includes('sma20')) line((c) => sma(c, 20), accent, 0, 1);
          if (shown.includes('sma50')) line((c) => sma(c, 50), amber, 0, 1);
          if (shown.includes('sma200')) line((c) => sma(c, 200), ink, 0, 1);
          if (shown.includes('ema20')) line((c) => ema(c, 20), up, 0, 1);
          if (shown.includes('bollinger')) {
            line((c) => bollinger(c, 20, 2).upper, ink, 0, 1);
            line((c) => bollinger(c, 20, 2).middle, ink, 0, 1);
            line((c) => bollinger(c, 20, 2).lower, ink, 0, 1);
          }
          let pane = 1;
          if (shown.includes('rsi')) {
            const series = line((c) => rsi(c, 14), accent, pane);
            series.createPriceLine({ price: 70, color: down, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: '' });
            series.createPriceLine({ price: 30, color: up, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: '' });
            pane += 1;
          }
          if (shown.includes('macd')) {
            const histogram = chart.addSeries(
              HistogramSeries,
              { priceLineVisible: false, lastValueVisible: false },
              pane,
            );
            plots.push({
              series: histogram,
              points: (rows) =>
                macd(closesOf(rows)).histogram.map((value, i) =>
                  value === null ? null : { time: rows[i].time, value, color: (value >= 0 ? up : down) + '99' },
                ),
            });
            line((c) => macd(c).macd, accent, pane, 1);
            line((c) => macd(c).signal, amber, pane, 1);
          }
          let scaleAt: number | null = null;
          const painted = plots.map(() => 0); // the newest candle each one shows
          let turn = 0;
          // The library redoes a line's every point when its last one moves. On
          // a one-minute chart with eight indicators that took the whole
          // processor (ADR-241), so the candles move on every frame and the
          // other lines take turns, one a frame.
          const extend = (i: number, rows: ChartBar[]) => {
            const { series, points } = plots[i];
            let from = rows.length - 1; // the first candle this one has not shown in full
            while (from > 0 && rows[from - 1].key >= painted[i]) from -= 1;
            const start = i ? Math.max(0, from - TAIL) : from;
            for (const point of points(rows.slice(start)).slice(from - start)) if (point) series.update(point);
            painted[i] = rows[rows.length - 1].key;
          };
          paint.current = (rows, whole) => {
            if (whole)
              plots.forEach(({ series, points }, i) => {
                series.setData(points(rows).filter((p) => p !== null));
                painted[i] = rows[rows.length - 1].key;
              });
            else {
              extend(0, rows);
              if (plots.length > 1) extend(1 + (turn++ % (plots.length - 1)), rows);
            }
            // A new high can rescale the axis; the drawings must move with it.
            const at = candles.priceToCoordinate(first[0].close);
            if (hasDrawings.current && at !== scaleAt) setTick((t) => t + 1);
            scaleAt = at;
            return plots.length - 1;
          };
          paint.current(first, true);
          drawnBase.current = base;
          if (lastTick.current) showPrice(priceNode.current, quoteNode.current, lastTick.current, venue);

          // The price pane keeps most of the height; each indicator pane gets a strip.
          chart.panes().forEach((p, i) => p.setStretchFactor(i === 0 ? 380 : 120));

          chart.timeScale().subscribeVisibleLogicalRangeChange(() => setTick((t) => t + 1));
          chart.subscribeCrosshairMove((param: MouseEventParams<Time>) => {
            const at = param.logical;
            setHover(at === undefined || at === null ? null : Math.round(at));
          });
          const visible = Math.min(first.length, intradayFrame ? 200 : frameDaily ? 252 : 150);
          chart
            .timeScale()
            .setVisibleLogicalRange(
              kept.current?.base === base ? kept.current.range : { from: first.length - visible, to: first.length + 4 },
            );
          setTick((t) => t + 1);
        },
      )
      .catch((problem) => setNote(String(problem)));

    return () => {
      disposed = true;
      paint.current = null;
      const range = chartRef.current?.timeScale().getVisibleLogicalRange();
      if (range) kept.current = { base, range };
      chartRef.current?.remove();
      chartRef.current = null;
      mainRef.current = null;
    };
  }, [base, shown, log, intradayFrame, frameDaily, venue]);

  // --- clicks: what a drawing tool does with them ---
  // Read from the DOM, not `chart.subscribeClick`: the library swallows a
  // second click that lands within half a second of the first (it is waiting
  // to see whether it is a double click), which lost the second point of
  // nearly every trend line when this was first tried.
  const pointAt = useCallback(
    (event: MouseEvent): { time: number; price: number; x: number; y: number } | null => {
      const chart = chartRef.current;
      const series = mainRef.current;
      const node = holder.current;
      if (!chart || !series || !node || !bars.length) return null;
      const box = node.getBoundingClientRect();
      const px = event.clientX - box.left;
      const py = event.clientY - box.top;
      // Only the price pane takes drawings; the indicator panes have no price.
      const priceHeight = chart.panes()[0]?.getHeight() ?? 0;
      if (px < 0 || py < 0 || px > chart.timeScale().width() || py > priceHeight) return null;
      const logical = chart.timeScale().coordinateToLogical(px);
      const price = series.coordinateToPrice(py);
      if (logical === null || price === null) return null;
      const i = Math.max(0, Math.min(bars.length - 1, Math.round(logical)));
      return { time: bars[i].key, price, x: px, y: py };
    },
    [bars],
  );

  useEffect(() => {
    const node = holder.current;
    if (!node || tool === 'cursor') return;
    const onClick = (event: MouseEvent) => {
      const at = pointAt(event);
      if (!at) return;
      if (tool === 'hline') setDrawings((d) => [...d, { kind: 'hline', price: at.price }]);
      if (tool === 'vline') setDrawings((d) => [...d, { kind: 'vline', time: at.time }]);
      if (tool === 'trend') {
        const first = anchorRef.current;
        if (!first) setAnchor({ time: at.time, price: at.price });
        else {
          setDrawings((d) => [...d, { kind: 'trend', t1: first.time, p1: first.price, t2: at.time, p2: at.price }]);
          setAnchor(null);
          setPreview(null);
        }
      }
      if (tool === 'erase') {
        setDrawings((d) => {
          const hit = d.findIndex((drawing) => distance(drawing, at.x, at.y) < 8);
          return hit < 0 ? d : d.filter((_, i) => i !== hit);
        });
      }
    };
    const onMove = (event: MouseEvent) => {
      if (tool !== 'trend' || !anchorRef.current) return;
      const at = pointAt(event);
      if (at) setPreview({ time: at.time, price: at.price });
    };
    node.addEventListener('click', onClick);
    node.addEventListener('mousemove', onMove);
    return () => {
      node.removeEventListener('click', onClick);
      node.removeEventListener('mousemove', onMove);
    };
    // `distance` reads coordinates, which change with tick.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tool, anchor, pointAt, tick, bars]);
  useEffect(() => saveDrawings(key, drawings), [key, drawings]);

  // --- coordinates for the overlay ---
  const x = (time: Stamp): number | null => {
    const chart = chartRef.current;
    const i = barIndex(time);
    if (!chart || i === null) return null;
    return chart.timeScale().logicalToCoordinate(i as Logical);
  };
  const y = (price: number): number | null => mainRef.current?.priceToCoordinate(price) ?? null;

  function distance(drawing: Drawing, px: number, py: number): number {
    if (drawing.kind === 'hline') {
      const at = y(drawing.price);
      return at === null ? Infinity : Math.abs(at - py);
    }
    if (drawing.kind === 'vline') {
      const at = x(drawing.time);
      return at === null ? Infinity : Math.abs(at - px);
    }
    const ax = x(drawing.t1);
    const ay = y(drawing.p1);
    const bx = x(drawing.t2);
    const by = y(drawing.p2);
    if (ax === null || ay === null || bx === null || by === null) return Infinity;
    const length = Math.hypot(bx - ax, by - ay) || 1;
    const t = Math.max(0, Math.min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / length ** 2));
    return Math.hypot(px - (ax + t * (bx - ax)), py - (ay + t * (by - ay)));
  }

  const width = chartRef.current?.timeScale().width() ?? holder.current?.clientWidth ?? 0;
  const paneHeight = chartRef.current?.panes()[0]?.getHeight() ?? 380;
  const lineColor = token('--accent', '#2563eb');
  const shapes = [
    ...drawings,
    ...(anchor && preview
      ? [{ kind: 'trend', t1: anchor.time, p1: anchor.price, t2: preview.time, p2: preview.price } as Drawing]
      : []),
  ];

  // --- the readout: the bar under the cursor, or the last one ---
  const shownIndex = hover !== null && hover >= 0 && hover < bars.length ? hover : bars.length - 1;
  const bar = bars[shownIndex];
  const prev = shownIndex > 0 ? bars[shownIndex - 1] : undefined;
  // Fills the window; the same while loading, so the page does not jump.
  const strips = Number(shown.includes('rsi')) + Number(shown.includes('macd'));
  const height = `max(${380 + 120 * strips}px, 100vh - 330px)`;
  const digits = digitsFor(bars[bars.length - 1]?.close ?? 100, venue);
  const change = bar && prev ? bar.close / prev.close - 1 : null;

  const zoom = (span: number | null) => {
    const chart = chartRef.current;
    if (!chart || !bars.length) return;
    if (span === null) {
      chart.timeScale().fitContent();
      return;
    }
    const since = keys[keys.length - 1] - span;
    const from = Math.max(0, keys.findIndex((k) => k > since));
    chart.timeScale().setVisibleLogicalRange({ from: Math.min(from, bars.length - 2), to: bars.length + 4 });
  };
  const reset = () => {
    const chart = chartRef.current;
    if (!chart || !bars.length) return;
    const visible = Math.min(bars.length, intradayFrame ? 200 : frameDaily ? 252 : 150);
    chart.timeScale().setVisibleLogicalRange({ from: bars.length - visible, to: bars.length + 4 });
  };

  return (
    <div className="ownchart tchart">
      <div className="ownhead">
        <b>{symbol}</b>
        {live && <b className="tlast" ref={priceNode} />}
        {live && (
          <span
            className="tlive"
            data-tone={fresh.tone}
            title={
              fresh.tone === 'live' && received.current
                ? `The newest price took ${Math.max(0, received.current.delay)} ms from the workbench server to this page`
                : undefined
            }
          >
            {fresh.text}
          </span>
        )}
        {live && <span className="tquote" ref={quoteNode} />}
        <span className="tfine">{shownNote || 'loading…'}</span>
      </div>

      <div className="tchart-tools">
        <div className="mkttoggle" role="group" aria-label="Candle timeframe">
          {FRAMES.map(([value, label]) => {
            const blocked = isIntraday(value) ? !hasMinutes : !hasDaily;
            return (
              <button
                key={value}
                type="button"
                className={frameUsed === value ? 'on' : ''}
                disabled={blocked}
                title={
                  !blocked
                    ? `${label} candles`
                    : hasMinutes
                      ? 'Options are charted up to 4 hours a candle'
                      : 'Minute bars are held for NSE stocks only'
                }
                onClick={() => chooseFrame(value)}
              >
                {label}
              </button>
            );
          })}
        </div>
        <div className="mkttoggle" role="group" aria-label="Range">
          {RANGES.filter(([label]) => intradayFrame || (label !== '1D' && label !== '5D')).map(([label, span]) => (
            <button key={label} type="button" onClick={() => zoom(span)}>
              {label}
            </button>
          ))}
        </div>
        <div className="mkttoggle">
          <button type="button" className={log ? 'on' : ''} onClick={() => setLog(!log)} title="Logarithmic price scale">
            Log
          </button>
          <button type="button" onClick={reset} title="Back to the latest candles">
            Reset
          </button>
        </div>
        <div className="mkttoggle">
          {TOOLS.map(([value, label, hint]) => (
            <button
              key={value}
              type="button"
              title={hint}
              className={tool === value ? 'on' : ''}
              onClick={() => {
                setTool(value);
                setAnchor(null);
                setPreview(null);
              }}
            >
              {label}
            </button>
          ))}
          <button type="button" onClick={() => setDrawings([])} disabled={!drawings.length} title="Remove every line on this symbol">
            Clear
          </button>
        </div>
        <div className="tchart-menu">
          <button type="button" className="tbtn" onClick={() => setMenu(!menu)} aria-expanded={menu}>
            Indicators{shown.length ? ` · ${shown.length}` : ''}
          </button>
          {menu && (
            <div className="tchart-pop" role="menu">
              {INDICATORS.map(([value, label]) => (
                <label key={value}>
                  <input
                    type="checkbox"
                    checked={shown.includes(value)}
                    onChange={(event) =>
                      setIndicators(
                        event.target.checked ? [...shown, value] : shown.filter((v) => v !== value),
                      )
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          )}
        </div>
      </div>

      {bars.length > 0 ? (
        <div className="tchart-body" data-tool={tool} data-tone={live ? fresh.tone : undefined}>
          {bar && (
            <div className="tchart-legend">
              <span>{bar.label}</span>
              <span>O <b>{fmt(bar.open, digits)}</b></span>
              <span>H <b>{fmt(bar.high, digits)}</b></span>
              <span>L <b>{fmt(bar.low, digits)}</b></span>
              <span>C <b>{fmt(bar.close, digits)}</b></span>
              {change !== null && (
                <span className={change >= 0 ? 'tup' : 'tdn'}>
                  {change >= 0 ? '+' : '−'}
                  {Math.abs(change * 100).toFixed(2)}%
                </span>
              )}
              {bar.volume > 0 && <span>Vol <b>{fmtVolume(bar.volume)}</b></span>}
            </div>
          )}
          <div
            className="tchart-holder"
            ref={holder}
            style={{ height }}
          />
          <svg className="tchart-overlay" width={width} height={paneHeight} data-tick={tick}>
            {shapes.map((drawing, i) => {
              if (drawing.kind === 'hline') {
                const at = y(drawing.price);
                if (at === null) return null;
                return (
                  <g key={i}>
                    <line x1={0} x2={width} y1={at} y2={at} stroke={lineColor} strokeWidth={1.5} />
                    <text x={6} y={at - 4} className="tchart-label">
                      {fmt(drawing.price, digits)}
                    </text>
                  </g>
                );
              }
              if (drawing.kind === 'vline') {
                const at = x(drawing.time);
                if (at === null) return null;
                return (
                  <g key={i}>
                    <line x1={at} x2={at} y1={0} y2={paneHeight} stroke={lineColor} strokeWidth={1.5} />
                    <text x={at + 4} y={14} className="tchart-label">
                      {stampLabel(drawing.time)}
                    </text>
                  </g>
                );
              }
              const ax = x(drawing.t1);
              const ay = y(drawing.p1);
              const bx = x(drawing.t2);
              const by = y(drawing.p2);
              if (ax === null || ay === null || bx === null || by === null) return null;
              return <line key={i} x1={ax} y1={ay} x2={bx} y2={by} stroke={lineColor} strokeWidth={1.5} />;
            })}
          </svg>
          {tool === 'trend' && anchor && <div className="tchart-hint">Click the second point</div>}
        </div>
      ) : (
        <div className="tempty tchart-wait" style={{ height }}>
          {shownNote || 'loading…'}
        </div>
      )}
    </div>
  );
}
