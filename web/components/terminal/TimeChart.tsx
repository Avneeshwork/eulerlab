'use client';

/**
 * A line on real time, large enough to read and work with (ADR-252).
 *
 * Point at it for the reading and its date, drag across it to look closer, double-click
 * to go back. The arrow keys step through the readings. A second line, if given, has its
 * own scale on the left, because the two rarely share a unit. Months and days are placed
 * by the calendar, so a daily and a monthly series line up.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import { heldAt, nearest, niceTicks, timeTicks, type TimePoint } from '@/lib/timeChart';
import './timechart.css';

export type TimeSeries = {
  name: string;
  points: TimePoint[];
  show: (value: number) => string;
  /** It holds until it is changed, as a policy rate does: drawn as steps, not slopes. */
  held?: boolean;
};

const PAD = { top: 14, bottom: 28, side: 12 };

export function TimeChart({
  main,
  other,
  from,
  band,
  height = 340,
  onZoom,
}: {
  main: TimeSeries;
  other?: TimeSeries;
  /** Show readings from this moment on; 0 for all. */
  from: number;
  band?: { low: number; high: number; label: string };
  height?: number;
  /** True while a dragged stretch is shown instead of the chosen range. */
  onZoom?: (zoomed: boolean) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(900);
  const [zoom, setZoom] = useState<[number, number] | null>(null);
  const [drag, setDrag] = useState<[number, number] | null>(null);
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === 'undefined') return undefined;
    const seen = new ResizeObserver(([entry]) => setWidth(Math.max(260, entry.contentRect.width)));
    seen.observe(el);
    return () => seen.disconnect();
  }, []);
  // Another series or another range starts from its own whole picture.
  useEffect(() => {
    setZoom(null);
    setAt(null);
  }, [main.name, from]);
  const zoomed = zoom !== null;
  useEffect(() => onZoom?.(zoomed), [zoomed, onZoom]);

  const view = useMemo(() => {
    const cut = (points: TimePoint[]) => points.filter((p) => (zoom ? p.at >= zoom[0] && p.at <= zoom[1] : p.at >= from));
    const a = cut(main.points);
    let b = other ? cut(other.points) : [];
    // What was already in force at the left edge, and still is at the right one.
    if (other?.held && a.length) {
      const edges = [zoom?.[0] ?? a[0].at, zoom?.[1] ?? a[a.length - 1].at];
      const [first, last] = edges.map((edge) => heldAt(other.points, edge) && { ...heldAt(other.points, edge)!, at: edge });
      b = [...(first ? [first] : []), ...b.filter((p) => p.at > edges[0] && p.at < edges[1]), ...(last ? [last] : [])];
    }
    const scale = (points: TimePoint[], also: number[] = []) => {
      const all = [...points.map((p) => p.value), ...also];
      return niceTicks(Math.min(...all), Math.max(...all));
    };
    // The target band is drawn in full only when the line has been near it.
    const near = band ? [band.low, band.high] : [];
    return { a, b, ticks: a.length ? scale(a, near) : [0, 1], left: b.length ? scale(b) : null };
  }, [main, other, from, zoom, band]);

  const { a, b, ticks, left } = view;
  if (a.length < 2) return <div ref={box} className="ec-empty">Too few readings to draw. Choose a longer range.</div>;

  const l = left ? 64 : PAD.side;
  const r = 64;
  const [t0, t1] = zoom ?? [a[0].at, a[a.length - 1].at];
  const x = (time: number) => l + ((time - t0) / (t1 - t0 || 1)) * (width - l - r);
  const when = (px: number) => t0 + ((Math.min(width - r, Math.max(l, px)) - l) / (width - l - r)) * (t1 - t0);
  const scaleY = (marks: number[]) => (value: number) =>
    PAD.top + (1 - (value - marks[0]) / (marks[marks.length - 1] - marks[0])) * (height - PAD.top - PAD.bottom);
  const y = scaleY(ticks);
  const yLeft = left && scaleY(left);
  const path = (points: TimePoint[], to: (value: number) => number, held?: boolean) =>
    points.map((p, i) => `${i ? (held ? `H${x(p.at).toFixed(1)}L` : 'L') : 'M'}${x(p.at).toFixed(1)},${to(p.value).toFixed(1)}`).join('');
  const floor = height - PAD.bottom;
  // A series that never rises above zero (a drawdown) hangs from it.
  const rest = Math.max(...a.map((p) => p.value)) <= 0 ? y(0) : floor;
  const line = path(a, y, main.held);

  const here = at === null ? a.length - 1 : Math.min(at, a.length - 1);
  const now = a[here];
  const before = main.points[main.points.indexOf(now) - 1];
  const second = other && heldAt(other.points, now.at);
  const pointer = (event: { clientX: number }) => event.clientX - (box.current?.getBoundingClientRect().left ?? 0);
  const move = now.value - (before?.value ?? now.value);

  return (
    <div className="tc">
      <div className="tc-read" aria-live="polite">
        <span>
          <i data-line="main" />
          {main.name} <b>{main.show(now.value)}</b>
        </span>
        <span className="tc-date">{now.label}</span>
        {before && (
          <span className="tc-date">
            {move === 0 ? 'same as' : move > 0 ? '↑ from' : '↓ from'} {main.show(before.value)}
          </span>
        )}
        {second && other && (
          <span>
            <i data-line="other" />
            {other.name} <b>{other.show(second.value)}</b> <span className="tc-date">{second.label}</span>
          </span>
        )}
      </div>
      <div
        ref={box}
        className="tc-plot"
        style={{ height }}
        tabIndex={0}
        role="img"
        aria-label={`${main.name}, ${now.label}: ${main.show(now.value)}. Left and right arrows step through the readings.`}
        onPointerMove={(event) => {
          setAt(nearest(a, when(pointer(event))));
          if (drag) setDrag([drag[0], pointer(event)]);
        }}
        onPointerDown={(event) => {
          if (event.pointerType === 'mouse') setDrag([pointer(event), pointer(event)]);
          setAt(nearest(a, when(pointer(event))));
        }}
        onPointerUp={() => {
          if (drag && Math.abs(drag[1] - drag[0]) > 12) {
            const [one, two] = [when(Math.min(...drag)), when(Math.max(...drag))];
            if (a.filter((p) => p.at >= one && p.at <= two).length > 1) setZoom([one, two]);
          }
          setDrag(null);
        }}
        onPointerLeave={() => {
          setAt(null);
          setDrag(null);
        }}
        onDoubleClick={() => setZoom(null)}
        onKeyDown={(event) => {
          const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
          if (step) {
            event.preventDefault();
            setAt(Math.max(0, Math.min(a.length - 1, here + step)));
          }
          if (event.key === 'Escape') setZoom(null);
        }}
      >
        <svg width={width} height={height} aria-hidden="true">
          {ticks.map((value) => (
            <g key={value}>
              <line className={value === 0 ? 'tc-zero' : 'tc-grid'} x1={l} x2={width - r} y1={y(value)} y2={y(value)} />
              <text className="tc-tick" x={width - r + 8} y={y(value) + 4}>
                {main.show(value)}
              </text>
            </g>
          ))}
          {left && yLeft && other &&
            left.map((value) => (
              <text key={value} className="tc-tick" data-line="other" x={l - 8} y={yLeft(value) + 4} textAnchor="end">
                {other.show(value)}
              </text>
            ))}
          {timeTicks(t0, t1, Math.max(3, Math.floor(width / 110))).map((tick) => (
            <text key={tick.at} className="tc-tick" x={x(tick.at)} y={height - 8} textAnchor="middle">
              {tick.label}
            </text>
          ))}
          {band && (
            <>
              <rect className="tc-band" x={l} width={width - l - r} y={y(band.high)} height={y(band.low) - y(band.high)} />
              <text className="tc-band-word" x={l + 8} y={y(band.low) - 8}>
                {band.label}
              </text>
            </>
          )}
          <path className="tc-area" d={`${line}L${x(a[a.length - 1].at)},${rest}L${x(a[0].at)},${rest}Z`} />
          {yLeft && b.length > 1 && <path className="tc-line" data-line="other" d={path(b, yLeft, other?.held)} />}
          <path className="tc-line" d={line} />
          {drag && Math.abs(drag[1] - drag[0]) > 4 && (
            <rect className="tc-drag" x={Math.min(...drag)} width={Math.abs(drag[1] - drag[0])} y={PAD.top} height={floor - PAD.top} />
          )}
          {at !== null && <line className="tc-cross" x1={x(now.at)} x2={x(now.at)} y1={PAD.top} y2={floor} />}
          {second && yLeft && (other?.held || second.at >= t0) && <circle className="tc-dot" data-line="other" cx={x(now.at)} cy={yLeft(second.value)} r={4} />}
          <circle className="tc-dot" cx={x(now.at)} cy={y(now.value)} r={4.5} />
        </svg>
      </div>
    </div>
  );
}
