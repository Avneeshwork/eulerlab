/**
 * Every indicator the chart offers: its settings, where it is drawn, and how
 * its values come from the candles. Built on `indicators.ts`; each result lines
 * up index for index with the bars, `null` where the window is not yet full.
 *
 * Definitions (tested in `studies.test.ts`):
 * - VWAP: sum(typical x volume) / sum(volume) from the day's first candle.
 * - ATR(n): Wilder's average of the true range; first value is the simple mean.
 * - ADX(n): Wilder's, from smoothed directional movement over smoothed range.
 * - Supertrend(n, m): hl2 -+ m x ATR(n), each band only ever tightening until a
 *   close crosses it.
 * - Stochastic(n, s, d): %K = SMA(s) of (close - low n) / (high n - low n);
 *   %D = SMA(d) of %K.
 * - OBV: volume added on an up close, taken off on a down close.
 * - Pivots: P = (H+L+C)/3 of the day before; R1 = 2P-L, S1 = 2P-H,
 *   R2 = P+(H-L), S2 = P-(H-L).
 */

import { bollinger, ema, macd, rsi, sma, type Series } from './indicators.ts';
import type { LiveBar } from './live.ts';

export type StudyKind =
  | 'volume' | 'sma' | 'ema' | 'bollinger' | 'vwap' | 'supertrend' | 'pivots'
  | 'rsi' | 'macd' | 'stochastic' | 'atr' | 'adx' | 'obv';

/** One indicator on one chart. `id` keeps two EMAs apart. */
export type Study = { id: string; kind: StudyKind; values: number[]; tone?: Tone };

export type Tone = 'accent' | 'amber' | 'ink' | 'up' | 'down' | 'violet' | 'teal';
/** Tones a single-line indicator can take. */
export const LINE_TONES: Tone[] = ['amber', 'accent', 'violet', 'teal', 'up', 'down', 'ink'];
export type Plot = {
  shape: 'line' | 'bars';
  tone: Tone;
  values: Series;
  /** Per value: which of up and down to draw it in. Overrides `tone`. */
  rising?: boolean[];
};

type Def = {
  label: string;
  settings: { label: string; value: number; min: number; step?: number }[];
  /** In a strip of its own under the prices, not over them. */
  strip: boolean;
  /** Fixed lines in the strip, RSI's 30 and 70. */
  guides?: number[];
  /** Means nothing without a day's worth of smaller candles. */
  intradayOnly?: boolean;
  compute: (bars: LiveBar[], values: number[]) => Plot[];
};

const DAY = 86_400;
const dayOf = (bar: LiveBar) => Math.floor(bar.key / DAY);
const closes = (bars: LiveBar[]) => bars.map((bar) => bar.close);
const line = (values: Series, tone: Tone): Plot => ({ shape: 'line', tone, values });

/** Wilder's smoothing of `values` from index `from`: a mean, then (prev*(n-1)+x)/n. */
function wilder(values: number[], n: number, from: number): Series {
  const out: Series = values.map(() => null);
  if (values.length < from + n) return out;
  let average = 0;
  for (let i = from; i < from + n; i += 1) average += values[i];
  average /= n;
  out[from + n - 1] = average;
  for (let i = from + n; i < values.length; i += 1) {
    average = (average * (n - 1) + values[i]) / n;
    out[i] = average;
  }
  return out;
}

const trueRange = (bars: LiveBar[]) =>
  bars.map((bar, i) =>
    i === 0
      ? bar.high - bar.low
      : Math.max(bar.high, bars[i - 1].close) - Math.min(bar.low, bars[i - 1].close),
  );

export const atr = (bars: LiveBar[], n: number): Series => wilder(trueRange(bars), n, 0);

export function vwap(bars: LiveBar[]): Series {
  let day = NaN;
  let value = 0;
  let volume = 0;
  return bars.map((bar) => {
    if (dayOf(bar) !== day) {
      day = dayOf(bar);
      value = 0;
      volume = 0;
    }
    value += ((bar.high + bar.low + bar.close) / 3) * bar.volume;
    volume += bar.volume;
    return volume > 0 ? value / volume : null;
  });
}

export function supertrend(bars: LiveBar[], n: number, width: number): { values: Series; rising: boolean[] } {
  const range = atr(bars, n);
  const values: Series = [];
  const rising: boolean[] = [];
  let upper = Infinity;
  let lower = -Infinity;
  let up = true;
  bars.forEach((bar, i) => {
    const r = range[i];
    if (r === null) {
      values.push(null);
      rising.push(true);
      return;
    }
    const middle = (bar.high + bar.low) / 2;
    const before = bars[i - 1]?.close ?? bar.close;
    // A band moves only towards the price, unless the last close broke it.
    upper = before > upper ? middle + width * r : Math.min(upper, middle + width * r);
    lower = before < lower ? middle - width * r : Math.max(lower, middle - width * r);
    if (bar.close > upper) up = true;
    else if (bar.close < lower) up = false;
    values.push(up ? lower : upper);
    rising.push(up);
  });
  return { values, rising };
}

export function stochastic(bars: LiveBar[], n: number, smooth: number, d: number): { k: Series; d: Series } {
  const raw = bars.map((bar, i) => {
    let high = -Infinity;
    let low = Infinity;
    for (let j = Math.max(0, i - n + 1); j <= i; j += 1) {
      high = Math.max(high, bars[j].high);
      low = Math.min(low, bars[j].low);
    }
    return high === low ? 50 : ((bar.close - low) / (high - low)) * 100;
  });
  const after = (values: Series, first: number): Series => values.map((v, i) => (i < first ? null : v));
  const k = after(sma(raw, smooth), n + smooth - 2);
  return { k, d: after(sma(k.map((v) => v ?? 0), d), n + smooth + d - 3) };
}

export function adx(bars: LiveBar[], n: number): { adx: Series; plus: Series; minus: Series } {
  const plus: number[] = [0];
  const minus: number[] = [0];
  for (let i = 1; i < bars.length; i += 1) {
    const rise = bars[i].high - bars[i - 1].high;
    const fall = bars[i - 1].low - bars[i].low;
    plus.push(rise > fall && rise > 0 ? rise : 0);
    minus.push(fall > rise && fall > 0 ? fall : 0);
  }
  const range = wilder(trueRange(bars), n, 1);
  const share = (moves: number[]) =>
    wilder(moves, n, 1).map((v, i) => (v === null ? null : range[i] ? (100 * v) / (range[i] as number) : 0));
  const p = share(plus);
  const m = share(minus);
  const spread = p.map((v, i) => {
    const sum = (v ?? 0) + (m[i] ?? 0);
    return sum ? (100 * Math.abs((v ?? 0) - (m[i] ?? 0))) / sum : 0;
  });
  return { adx: wilder(spread, n, n), plus: p, minus: m };
}

export function obv(bars: LiveBar[]): Series {
  let total = 0;
  return bars.map((bar, i) => {
    if (i) total += Math.sign(bar.close - bars[i - 1].close) * bar.volume;
    return total;
  });
}

/** P, R1, S1, R2, S2 for each candle, from the day before it. */
export function pivots(bars: LiveBar[]): Series[] {
  const out: Series[] = [[], [], [], [], []];
  let day = NaN;
  let today = { high: -Infinity, low: Infinity, close: 0 };
  let levels: (number | null)[] = [null, null, null, null, null];
  for (const bar of bars) {
    if (dayOf(bar) !== day) {
      if (!Number.isNaN(day)) {
        const p = (today.high + today.low + today.close) / 3;
        const range = today.high - today.low;
        levels = [p, 2 * p - today.low, 2 * p - today.high, p + range, p - range];
      }
      day = dayOf(bar);
      today = { high: -Infinity, low: Infinity, close: 0 };
    }
    today = { high: Math.max(today.high, bar.high), low: Math.min(today.low, bar.low), close: bar.close };
    levels.forEach((level, i) => out[i].push(level));
  }
  return out;
}

const period = (value: number) => ({ label: 'Length', value, min: 1 });

export const STUDIES: Record<StudyKind, Def> = {
  volume: {
    label: 'Volume', settings: [], strip: false,
    compute: (bars) => [{
      shape: 'bars', tone: 'ink', values: bars.map((bar) => bar.volume),
      rising: bars.map((bar, i) => i === 0 || bar.close >= bars[i - 1].close),
    }],
  },
  sma: { label: 'SMA', settings: [period(50)], strip: false, compute: (bars, [n]) => [line(sma(closes(bars), n), 'amber')] },
  ema: { label: 'EMA', settings: [period(20)], strip: false, compute: (bars, [n]) => [line(ema(closes(bars), n), 'accent')] },
  bollinger: {
    label: 'Bollinger', settings: [period(20), { label: 'Width', value: 2, min: 0.1, step: 0.1 }], strip: false,
    compute: (bars, [n, width]) => {
      const b = bollinger(closes(bars), n, width);
      return [line(b.upper, 'ink'), line(b.middle, 'ink'), line(b.lower, 'ink')];
    },
  },
  vwap: { label: 'VWAP', settings: [], strip: false, intradayOnly: true, compute: (bars) => [line(vwap(bars), 'accent')] },
  supertrend: {
    label: 'Supertrend', settings: [period(10), { label: 'Width', value: 3, min: 0.1, step: 0.1 }], strip: false,
    compute: (bars, [n, width]) => [{ shape: 'line', tone: 'up', ...supertrend(bars, n, width) }],
  },
  pivots: {
    label: 'Pivots', settings: [], strip: false, intradayOnly: true,
    compute: (bars) => pivots(bars).map((values, i) => line(values, (['ink', 'down', 'up', 'down', 'up'] as const)[i])),
  },
  rsi: { label: 'RSI', settings: [period(14)], strip: true, guides: [30, 70], compute: (bars, [n]) => [line(rsi(closes(bars), n), 'accent')] },
  macd: {
    label: 'MACD', settings: [{ ...period(12), label: 'Fast' }, { ...period(26), label: 'Slow' }, { ...period(9), label: 'Signal' }], strip: true,
    compute: (bars, [fast, slow, signal]) => {
      const m = macd(closes(bars), fast, slow, signal);
      return [
        { shape: 'bars', tone: 'ink', values: m.histogram, rising: m.histogram.map((v) => (v ?? 0) >= 0) },
        line(m.macd, 'accent'),
        line(m.signal, 'amber'),
      ];
    },
  },
  stochastic: {
    label: 'Stochastic', settings: [period(14), { ...period(3), label: 'Smooth' }, { ...period(3), label: 'Signal' }], strip: true, guides: [20, 80],
    compute: (bars, [n, smooth, d]) => {
      const s = stochastic(bars, n, smooth, d);
      return [line(s.k, 'accent'), line(s.d, 'amber')];
    },
  },
  atr: { label: 'ATR', settings: [period(14)], strip: true, compute: (bars, [n]) => [line(atr(bars, n), 'accent')] },
  adx: {
    label: 'ADX', settings: [period(14)], strip: true, guides: [25],
    compute: (bars, [n]) => {
      const a = adx(bars, n);
      return [line(a.adx, 'accent'), line(a.plus, 'up'), line(a.minus, 'down')];
    },
  },
  obv: { label: 'OBV', settings: [], strip: true, compute: (bars) => [line(obv(bars), 'accent')] },
};

/** Whether it is one plain line, so its colour can be chosen. */
export const oneLine = (kind: StudyKind) => {
  const plots = STUDIES[kind].compute([], STUDIES[kind].settings.map((s) => s.value));
  return plots.length === 1 && plots[0].shape === 'line' && !plots[0].rising;
};
const ownTone = (kind: StudyKind) => STUDIES[kind].compute([], STUDIES[kind].settings.map((s) => s.value))[0].tone;

/** What each of its lines is drawn in. */
export const toneOf = (study: Study, plot: Plot): Tone => (study.tone && oneLine(study.kind) ? study.tone : plot.tone);

let made = 0;
export function newStudy(kind: StudyKind, values = STUDIES[kind].settings.map((s) => s.value)): Study {
  made += 1;
  return { id: `${kind}-${Date.now().toString(36)}-${made}`, kind, values };
}

/** Add one, in a colour the lines over the prices do not already have. */
export function addStudy(studies: Study[], kind: StudyKind): Study[] {
  const study = newStudy(kind);
  const used = studies.filter((s) => oneLine(s.kind)).map((s) => s.tone ?? ownTone(s.kind));
  if (oneLine(kind) && !STUDIES[kind].strip && used.includes(ownTone(kind))) study.tone = LINE_TONES.find((tone) => !used.includes(tone));
  return [...studies, study];
}

export const studyName = (study: Study) => [STUDIES[study.kind].label, study.values.join(', ')].filter(Boolean).join(' ');

/** What a browser saved: this list, or the fixed names used before settings existed. */
export function readStudies(saved: unknown): Study[] {
  if (!Array.isArray(saved)) return [newStudy('volume'), newStudy('sma')];
  return saved.flatMap((item): Study[] => {
    if (typeof item === 'string') {
      const [, kind, n] = /^([a-z]+)(\d*)$/.exec(item) ?? [];
      return kind in STUDIES ? [newStudy(kind as StudyKind, n ? [Number(n)] : undefined)] : [];
    }
    const def = STUDIES[(item as Study | null)?.kind as StudyKind];
    if (!def || !Array.isArray(item.values)) return [];
    const values = def.settings.map((s, i) => (Number(item.values[i]) >= s.min ? Number(item.values[i]) : s.value));
    const tone = LINE_TONES.find((one) => one === item.tone);
    return [{ id: String(item.id), kind: item.kind, values, ...(tone && { tone }) }];
  });
}
