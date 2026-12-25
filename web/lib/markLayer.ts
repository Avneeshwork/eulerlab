/** Arrows on the candles (ADR-253). The library's own markers copy every candle
 *  and redraw every pane each time a price arrives, which cost ten frames a
 *  second with four busy charts. This draws only with the price pane, and only
 *  what is in view. */

import type { IChartApi, ISeriesApi, ISeriesPrimitive, Time } from 'lightweight-charts';
import { indexAt } from './chartBars.ts';
import type { LiveBar } from './live.ts';
import type { Mark } from './marks.ts';

/** Pixels: arrow width, and what each mark takes with and without its words. */
const [WIDTH, ARROW, WORDS, GAP] = [9, 13, 13, 4];

export type PlacedMark = Mark & { bar: LiveBar; color: string };
type View = NonNullable<ReturnType<NonNullable<ISeriesPrimitive<Time>['paneViews']>>>[number];
type Renderer = NonNullable<ReturnType<View['renderer']>>;

export class MarkLayer implements ISeriesPrimitive<Time> {
  /** Oldest first. */
  private marks: PlacedMark[] = [];
  private refresh: () => void = () => undefined;
  private views: View[];

  constructor(
    private chart: IChartApi,
    private series: ISeriesApi<'Candlestick'>,
    private bars: () => LiveBar[],
  ) {
    const renderer: Renderer = { draw: (target) => this.draw(target) };
    this.views = [{ renderer: () => (this.marks.length ? renderer : null) }];
  }

  attached({ requestUpdate }: { requestUpdate: () => void }) {
    this.refresh = requestUpdate;
  }
  paneViews = () => this.views;
  set(marks: PlacedMark[]) {
    this.marks = marks;
    this.refresh();
  }

  private draw(target: Parameters<Renderer['draw']>[0]) {
    const scale = this.chart.timeScale();
    const range = scale.getVisibleRange();
    if (!range) return;
    const [from, to] = [range.from as number, range.to as number];
    const bars = this.bars();
    const newest = bars[bars.length - 1];
    target.useMediaCoordinateSpace(({ context }) => {
      context.font = `11px ${getComputedStyle(this.chart.chartElement()).fontFamily}`;
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      /** How far this candle's marks reach already, above and below it. */
      const taken = new Map<string, number>();
      for (const mark of this.marks) {
        if (mark.bar.key < from || mark.bar.key > to) continue;
        // The newest candle is still moving; the others may have been corrected.
        const bar = mark.bar.key === newest?.key ? newest : bars[indexAt(bars, mark.bar.key)] ?? mark.bar;
        const x = scale.timeToCoordinate(mark.bar.key as unknown as Time);
        const edge = this.series.priceToCoordinate(mark.below ? bar.low : bar.high);
        if (x === null || edge === null) continue;
        const way = mark.below ? 1 : -1;
        const spot = `${mark.bar.key}${way}`;
        const start = taken.get(spot) ?? GAP;
        taken.set(spot, start + ARROW + (mark.text ? WORDS : 0));
        const tip = edge + way * start;
        context.fillStyle = mark.color;
        context.beginPath();
        if (mark.shape === 'dot') context.arc(x, tip + way * 5, 4, 0, 2 * Math.PI);
        else {
          context.moveTo(x, tip);
          context.lineTo(x + WIDTH / 2, tip + way * 5);
          context.lineTo(x + 1.5, tip + way * 5);
          context.lineTo(x + 1.5, tip + way * 10);
          context.lineTo(x - 1.5, tip + way * 10);
          context.lineTo(x - 1.5, tip + way * 5);
          context.lineTo(x - WIDTH / 2, tip + way * 5);
        }
        context.fill();
        if (mark.text) context.fillText(mark.text, x, tip + way * (ARROW + WORDS / 2 - 1));
      }
    });
  }
}
