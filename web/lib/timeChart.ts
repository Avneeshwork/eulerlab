/** The arithmetic of a chart drawn on real time (`TimeChart`): dates, ticks, the nearest reading. */

export type TimePoint = { at: number; value: number; label: string };

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** `2026-10` is the month, `2026-11-28` the day: "Oct 2026", "28 Nov 2026". */
export function periodLabel(period: string): string {
  const [y, m, d] = period.split('-');
  const month = MONTHS[Number(m) - 1] ?? m;
  return d ? `${Number(d)} ${month} ${y}` : `${month} ${y}`;
}

/** A month's reading sits at the month's end, which is when the month is over. */
export function toPoints(periods: string[], values: number[]): TimePoint[] {
  return periods
    .map((period, i) => {
      const [y, m, d] = period.split('-').map(Number);
      return { at: d ? Date.UTC(y, m - 1, d) : Date.UTC(y, m, 0), value: values[i], label: periodLabel(period) };
    })
    .filter((p) => Number.isFinite(p.at) && Number.isFinite(p.value))
    .sort((a, b) => a.at - b.at);
}

/** Round numbers that cover the range: 1, 2, 2.5 or 5 times a power of ten apart. */
export function niceTicks(lo: number, hi: number, want = 5): number[] {
  if (lo === hi) return niceTicks(lo - (Math.abs(lo) / 10 || 1), hi + (Math.abs(hi) / 10 || 1), want);
  const span = hi - lo;
  const rough = span / want;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? rough;
  const out: number[] = [];
  for (let n = Math.floor(lo / step); n * step < hi + step; n += 1) out.push(Number((n * step).toPrecision(12)));
  return out;
}

/** Dates to write under the chart: years when it is long, months when it is short. */
export function timeTicks(from: number, to: number, want = 7): { at: number; label: string }[] {
  const months = (to - from) / (30.44 * 86_400_000);
  const step = [1, 2, 3, 6, 12, 24, 36, 60].find((n) => months / n <= want) ?? 120;
  const start = new Date(from);
  const out: { at: number; label: string }[] = [];
  let index = Math.ceil((start.getUTCFullYear() * 12 + start.getUTCMonth()) / step) * step;
  for (; ; index += step) {
    const at = Date.UTC(Math.floor(index / 12), index % 12, 1);
    if (at > to) break;
    if (at >= from) out.push({ at, label: step >= 12 || index % 12 === 0 ? String(Math.floor(index / 12)) : MONTHS[index % 12] });
  }
  return out;
}

/** The reading closest to a moment; -1 when there is none. */
export function nearest(points: { at: number }[], at: number): number {
  let best = -1;
  for (let i = 0; i < points.length; i += 1) {
    if (best < 0 || Math.abs(points[i].at - at) < Math.abs(points[best].at - at)) best = i;
  }
  return best;
}

/** The newest reading at or before a moment: what was last said by then. */
export function heldAt<T extends { at: number }>(points: T[], at: number): T | undefined {
  let found: T | undefined;
  for (const point of points) {
    if (point.at > at) break;
    found = point;
  }
  return found;
}
