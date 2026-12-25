/**
 * The chart itself: candles, indicators and drawings on one lightweight-charts
 * instance. No React and no fetching; `OwnChart` hands it candles.
 *
 * Two rules keep it quick with prices arriving many times a second (ADR-241,
 * ADR-244). The library redoes every point of a line when its last point moves,
 * so (1) only the newest `WINDOW` candles are on the chart until you scroll
 * back, and (2) the candles move on every frame while the indicators take
 * turns, one a frame.
 */

import type { AutoscaleInfo, HistogramData, IChartApi, IPriceLine, ISeriesApi, ISeriesMarkersPluginApi, LineData, MouseEventParams, SeriesType, Time, UTCTimestamp } from 'lightweight-charts';
import type { DrawingManager } from 'lightweight-charts-drawing';
import { indexAt, stampLabel } from './chartBars.ts';
import type { LiveBar } from './live.ts';
import { levelsOf, marksOf, type Strategy } from './marks.ts';
import { STUDIES, toneOf, type Plot, type Study, type Tone } from './studies.ts';

type Lwc = typeof import('lightweight-charts');
type Draw = typeof import('lightweight-charts-drawing');

const WINDOW = 1500;
const MORE = 2000;
/** Candles left of the view at which more are put on the chart. */
const NEAR = 60;
/** The price scale widens this far, as a share of the candles' range, to keep
 *  an order in view. Past that the candles would be squashed flat. */
const STRETCH = 0.75;

type Drawn = { study: Study; series: ISeriesApi<SeriesType>[]; plots: Plot[]; painted: number };
export type EngineOptions = {
  colors: Record<Tone | 'grid' | 'edge', string>;
  digits: number;
  intraday: boolean;
  /** Candles in view when a chart opens or is reset. */
  visible: number;
  log: boolean;
  /** The candle under this chart's own cursor, null when it leaves. */
  onHover: (index: number | null) => void;
};

/** The library works out quantity and profit for an account of 1,000 that
 *  nobody has. Real sizes are on the order lines; show prices only here. */
const planLabel: import('lightweight-charts-drawing').LabelFormatter = (label) => {
  if (label.id === 'position-target' || label.id === 'position-stop')
    return `${label.id === 'position-target' ? 'Target' : 'Stop'} ${label.distance.toFixed(label.digits)} (${label.percent.toFixed(2)}%)`;
  if (label.id === 'position-middle') return `Reward to risk ${label.ratio.toFixed(2)}`;
  return undefined;
};

const at = (bar: LiveBar) => bar.key as UTCTimestamp;

export class ChartEngine {
  readonly chart: IChartApi;
  readonly drawings: DrawingManager;
  private candles: ISeriesApi<'Candlestick'>;
  private bars: LiveBar[] = [];
  /** Index of the first candle on the chart; earlier ones wait off it. */
  private first = 0;
  private painted = 0;
  private drawn: Drawn[] = [];
  private turn = 0;
  private growing = false;
  /** This chart's own mouse is on it. */
  private pointed = false;
  private gone = false;
  private wanted: number[] = [];
  private strategies: Strategy[] = [];
  private marks: ISeriesMarkersPluginApi<Time> | null = null;
  private levels: IPriceLine[] = [];

  constructor(
    private node: HTMLElement,
    private lwc: Lwc,
    draw: Draw,
    private options: EngineOptions,
  ) {
    const { colors, digits } = options;
    this.chart = lwc.createChart(node, {
      layout: {
        background: { type: lwc.ColorType.Solid, color: 'transparent' },
        textColor: colors.ink,
        attributionLogo: false,
        panes: { separatorColor: colors.edge },
      },
      grid: { vertLines: { color: colors.grid }, horzLines: { color: colors.grid } },
      crosshair: { mode: lwc.CrosshairMode.Normal },
      // Keys are IST written as UTC: read them back as UTC.
      localization: { timeFormatter: (time: Time) => stampLabel(time as number) },
      rightPriceScale: { borderColor: colors.edge },
      timeScale: { borderColor: colors.edge, rightOffset: 6, timeVisible: options.intraday, secondsVisible: false },
      autoSize: true,
    });
    this.candles = this.chart.addSeries(lwc.CandlestickSeries, {
      upColor: colors.up,
      downColor: colors.down,
      borderUpColor: colors.up,
      borderDownColor: colors.down,
      wickUpColor: colors.up,
      wickDownColor: colors.down,
      priceFormat: { type: 'price', precision: digits, minMove: 10 ** -digits },
      autoscaleInfoProvider: (own: () => AutoscaleInfo | null) => {
        const info = own();
        if (!info?.priceRange || !this.wanted.length) return info;
        const { minValue, maxValue } = info.priceRange;
        const room = (maxValue - minValue) * STRETCH;
        const near = this.wanted.filter((price) => price > minValue - room && price < maxValue + room);
        return { ...info, priceRange: { minValue: Math.min(minValue, ...near), maxValue: Math.max(maxValue, ...near) } };
      },
    });
    this.drawings = new draw.DrawingManager(this.chart, this.candles, {
      magnet: 'off',
      clampToPane: true,
      // Handled by the chart's own box, so it works in a separate window too.
      keyboard: false,
      formatLabel: planLabel,
      bars: () => this.bars.slice(this.first).map((bar) => ({ ...bar, time: at(bar) })),
      timeInfo: () => ({ timeZone: 'UTC', intraday: options.intraday }),
    });
    this.setLog(options.log);
    this.chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (range && range.from < NEAR && this.first > 0) this.grow();
    });
    this.chart.subscribeCrosshairMove((param: MouseEventParams<Time>) => {
      // Set by a linked chart, not by this chart's own mouse.
      if (param.point ? !param.sourceEvent : !this.pointed) return;
      this.pointed = Boolean(param.point);
      const index = param.logical === undefined || !param.point ? null : Math.round(param.logical) + this.first;
      options.onHover(index !== null && index >= 0 && index < this.bars.length ? index : null);
    });
  }

  destroy() {
    this.gone = true;
    this.drawings.destroy();
    this.chart.remove();
  }

  setLog(log: boolean) {
    const { Logarithmic, Normal } = this.lwc.PriceScaleMode;
    this.chart.priceScale('right').applyOptions({ mode: log ? Logarithmic : Normal });
  }

  /** Put these candles on the chart. The view stays on the candles it was on. */
  show(bars: LiveBar[]) {
    if (!bars.length) return;
    const scale = this.chart.timeScale();
    const range = this.bars.length ? scale.getVisibleLogicalRange() : null;
    const count = this.bars.length - this.first;
    const latest = !range || range.to >= count - 1;
    const left = range ? this.bars[Math.min(this.bars.length - 1, Math.max(0, Math.round(range.from) + this.first))] : null;
    const old = this.bars;
    this.bars = bars;
    this.first = Math.max(0, Math.min(bars.length - WINDOW, old.length ? indexAt(bars, old[this.first].key) : Infinity));
    this.paintAll();
    if (!range) this.reset();
    else {
      const from = latest
        ? range.from + (bars.length - this.first) - count
        : indexAt(bars, (left as LiveBar).key) - this.first + (range.from - Math.round(range.from));
      scale.setVisibleLogicalRange({ from, to: from + range.to - range.from });
    }
  }

  /** The newest candles moved. Returns how many more frames the indicators need. */
  move(bars: LiveBar[]): number {
    if (!this.bars.length) {
      this.show(bars);
      return 0;
    }
    this.bars = bars;
    for (let i = this.since(this.painted); i < bars.length; i += 1) this.candles.update(this.candle(bars[i]));
    this.painted = bars[bars.length - 1].key;
    if (!this.drawn.length) return 0;
    this.turn = (this.turn + 1) % this.drawn.length;
    const next = this.drawn[this.turn];
    const from = this.since(next.painted);
    this.compute(next);
    next.series.forEach((series, n) => {
      for (let i = from; i < bars.length; i += 1) {
        const point = this.point(next.plots[n], i);
        if (point) series.update(point);
      }
    });
    return this.drawn.length - 1;
  }

  setStudies(studies: Study[]) {
    for (const { series } of this.drawn) for (const one of series) this.chart.removeSeries(one);
    let strip = 0;
    this.drawn = studies
      .filter(({ kind }) => this.options.intraday || !STUDIES[kind].intradayOnly)
      .map((study) => {
        const def = STUDIES[study.kind];
        const pane = def.strip ? (strip += 1) : 0;
        // The shape of the plots does not depend on the candles.
        const plots = def.compute([], study.values);
        const series = plots.map((plot) => this.series(plot, study, pane));
        for (const price of def.guides ?? [])
          series[0].createPriceLine({ price, color: this.options.colors.edge, lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: '' });
        return { study, series, plots, painted: 0 };
      });
    // The price pane keeps most of the height; each indicator pane gets a strip.
    this.chart.panes().forEach((pane, i) => pane.setStretchFactor(i ? 1 : Math.max(3, strip * 1.5)));
    if (this.bars.length) for (const one of this.drawn) this.paint(one);
  }

  /** Draw what these strategies did and are doing (ADR-253). */
  setStrategies(strategies: Strategy[]) {
    if (this.gone) return;
    this.strategies = strategies;
    for (const line of this.levels) this.candles.removePriceLine(line);
    this.levels = levelsOf(strategies).map(({ price, tone, label, dashed }) =>
      this.candles.createPriceLine({ price, title: label, color: this.options.colors[tone], lineWidth: 1, lineStyle: dashed ? 2 : 0, axisLabelVisible: true }),
    );
    this.paintMarks();
  }

  /** What each indicator reads at a candle, in the order they were added. */
  readings(index: number): { study: Study; values: { value: number; tone: Tone }[] }[] {
    return this.drawn.map(({ study, plots }) => ({
      study,
      values: plots.flatMap(({ values, rising, tone }) => {
        const value = values[index];
        return value === null || value === undefined ? [] : [{ value, tone: rising ? (rising[index] ? 'up' : 'down') : tone }];
      }),
    }));
  }

  /** Show the last `span` seconds; null for everything. */
  zoom(span: number | null) {
    if (!this.bars.length) return;
    const last = this.bars.length - 1;
    const from = span === null ? 0 : Math.min(indexAt(this.bars, this.bars[last].key - span) + 1, last - 1);
    if (from < this.first) {
      this.first = Math.max(0, from - NEAR * 2);
      this.paintAll();
    }
    this.chart.timeScale().setVisibleLogicalRange({ from: from - this.first, to: last - this.first + 5 });
  }

  /** Have the candles back to this time on the chart, for a line drawn there. */
  include(key: number) {
    const i = Math.max(0, indexAt(this.bars, key));
    if (Number.isFinite(key) && i < this.first) this.extend(this.first - i);
  }

  /** Back to the newest candles. */
  reset() {
    const count = this.bars.length - this.first;
    this.chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, count - this.options.visible), to: count + 4 });
  }

  /** A linked chart's cursor is at this time; null when it has left. Returns
   *  the candle it falls in, if this chart has one drawn. */
  pointAt(key: number | null): number | null {
    const i = key === null ? -1 : indexAt(this.bars, key);
    if (i < this.first) {
      this.chart.clearCrosshairPosition();
      return null;
    }
    this.chart.setCrosshairPosition(this.bars[i].close, at(this.bars[i]), this.candles);
    return i;
  }

  // --- prices and heights, for the order lines (ADR-249) ---

  /** Runs each time the price pane is redrawn. */
  onRender(run: () => void): () => void {
    const primitive = { updateAllViews: run };
    this.candles.attachPrimitive(primitive);
    return () => {
      if (!this.gone) this.candles.detachPrimitive(primitive);
    };
  }
  yOf = (price: number): number | null => (this.gone ? null : this.candles.priceToCoordinate(price));
  priceAt = (y: number): number | null => (this.gone ? null : this.candles.coordinateToPrice(y));
  /** The price pane without its axis; null once the chart is gone. */
  pane = () =>
    this.gone
      ? null
      : { height: this.chart.panes()[0].getHeight(), width: this.chart.timeScale().width(), axis: this.chart.priceScale('right').width() };
  /** Keep these prices on the chart, where they are near enough. */
  wantInView(prices: number[]) {
    if (this.gone) return;
    this.wanted = prices;
    this.candles.applyOptions({}); // the scale is worked out again on the next draw
  }

  // --- inside -------------------------------------------------------------------

  private grow() {
    if (this.growing) return;
    this.growing = true;
    const view = this.node.ownerDocument.defaultView ?? window;
    view.requestAnimationFrame(() => {
      this.growing = false;
      if (!this.gone) this.extend(Math.min(MORE, this.first));
    });
  }

  /** Put this many earlier candles on the chart, leaving the view where it is. */
  private extend(added: number) {
    const scale = this.chart.timeScale();
    const range = scale.getVisibleLogicalRange();
    this.first -= added;
    this.paintAll();
    if (range) scale.setVisibleLogicalRange({ from: range.from + added, to: range.to + added });
  }

  /** Index of the first candle not yet shown in full, given the last one drawn. */
  private since(painted: number) {
    let i = this.bars.length - 1;
    while (i > this.first && this.bars[i - 1].key >= painted) i -= 1;
    return i;
  }

  private candle = (bar: LiveBar) => ({ time: at(bar), open: bar.open, high: bar.high, low: bar.low, close: bar.close });

  private point({ shape, values, rising, tone }: Plot, i: number): LineData | HistogramData | null {
    const value = values[i];
    if (value === null || value === undefined) return null;
    const color = this.options.colors[rising ? (rising[i] ? 'up' : 'down') : tone] + (shape === 'bars' ? '66' : '');
    return { time: at(this.bars[i]), value, color };
  }

  private compute(one: Drawn) {
    one.plots = STUDIES[one.study.kind]
      .compute(this.bars, one.study.values)
      .map((plot) => ({ ...plot, tone: toneOf(one.study, plot) }));
    one.painted = this.bars[this.bars.length - 1].key;
  }

  private paint(one: Drawn) {
    this.compute(one);
    one.series.forEach((series, n) => {
      const points = [];
      for (let i = this.first; i < this.bars.length; i += 1) {
        const point = this.point(one.plots[n], i);
        if (point) points.push(point);
      }
      series.setData(points);
    });
  }

  private paintMarks() {
    if (!this.strategies.length && !this.marks) return;
    this.marks ??= this.lwc.createSeriesMarkers(this.candles, []);
    this.marks.setMarkers(
      marksOf(this.strategies, this.bars, this.options.intraday)
        // The library would move an earlier one to the first candle it has.
        .filter(({ index }) => index >= this.first)
        .map(({ index, below, shape, tone, faint, text }) => ({
          time: at(this.bars[index]),
          position: below ? 'belowBar' : 'aboveBar',
          shape: shape === 'dot' ? 'circle' : below ? 'arrowUp' : 'arrowDown',
          color: this.options.colors[tone] + (faint ? 'b3' : ''),
          text,
        })),
    );
  }

  private paintAll() {
    this.candles.setData(this.bars.slice(this.first).map(this.candle));
    this.painted = this.bars[this.bars.length - 1].key;
    for (const one of this.drawn) this.paint(one);
    this.paintMarks();
    this.drawings.redraw();
  }

  private series(plot: Plot, study: Study, pane: number): ISeriesApi<SeriesType> {
    const quiet = { priceLineVisible: false, lastValueVisible: false } as const;
    const digits = this.options.digits;
    if (study.kind === 'volume') {
      const volume = this.chart.addSeries(this.lwc.HistogramSeries, { ...quiet, priceScaleId: 'volume', priceFormat: { type: 'volume' } });
      volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      return volume;
    }
    if (plot.shape === 'bars') return this.chart.addSeries(this.lwc.HistogramSeries, quiet, pane);
    return this.chart.addSeries(
      this.lwc.LineSeries,
      {
        ...quiet,
        color: this.options.colors[plot.tone],
        lineWidth: 1,
        crosshairMarkerVisible: false,
        priceFormat: study.kind === 'obv' ? { type: 'volume' } : { type: 'price', precision: digits, minMove: 10 ** -digits },
      },
      pane,
    );
  }
}
