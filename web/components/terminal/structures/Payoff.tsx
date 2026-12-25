'use client';

/** Profit against the level of the index or share: a solid line at expiry, a dashed one now. */

import { useId, useState } from 'react';
import { rupeeMove } from '@/lib/paperMath';
import { halves, short, steps, type Look } from '@/lib/structures';

const W = 372;
const H = 190;
const LEFT = 42;
const RIGHT = 8;
const TOP = 16;
const BOTTOM = 20;
const level = (value: number) => value.toLocaleString('en-IN', { maximumFractionDigits: 0 });

export function Payoff({ look, today }: { look: Look; today: string }) {
  const [at, setAt] = useState<number | null>(null);
  const clip = useId();
  const { curve } = look;
  const from = curve[0][0];
  const to = curve[curve.length - 1][0];
  const all = curve.flatMap(([, end, now]) => [end, now]);
  const low = Math.min(0, ...all);
  const high = Math.max(0, ...all);
  const room = (high - low || 1) * 0.06;
  const x = (value: number) => LEFT + ((value - from) / (to - from || 1)) * (W - LEFT - RIGHT);
  const y = (value: number) => TOP + ((high + room - value) / (high - low + 2 * room || 1)) * (H - TOP - BOTTOM);
  const line = (points: [number, number][]) => points.map(([a, b], i) => `${i ? 'L' : 'M'}${x(a).toFixed(1)},${y(b).toFixed(1)}`).join('');
  const area = (points: [number, number][]) => `${line(points)}L${x(to).toFixed(1)},${y(0).toFixed(1)}L${x(from).toFixed(1)},${y(0).toFixed(1)}Z`;
  const end = curve.map(([a, b]): [number, number] => [a, b]);
  const { above, below } = halves(end);
  const near = at === null ? null : curve.reduce((best, one) => (Math.abs(one[0] - at) < Math.abs(best[0] - at) ? one : best));

  return (
    <figure className="so-payoff">
      <figcaption>
        <span><i /> At expiry</span>
        <span><i data-now /> {today}</span>
        <output>
          {near ? (
            <>
              At {level(near[0])}: <b data-way={near[1] >= 0 ? 'up' : 'down'}>{rupeeMove(near[1])}</b> at expiry, <b data-way={near[2] >= 0 ? 'up' : 'down'}>{rupeeMove(near[2])}</b> now
            </>
          ) : null}
        </output>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Profit and loss from ${level(from)} to ${level(to)}`}
        onPointerMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          const across = ((event.clientX - box.left) / box.width) * W;
          setAt(from + ((across - LEFT) / (W - LEFT - RIGHT)) * (to - from));
        }}
        onPointerLeave={() => setAt(null)}
      >
        <defs><clipPath id={clip}><rect x={LEFT} y={0} width={W - LEFT - RIGHT} height={H - BOTTOM} /></clipPath></defs>
        {steps(low - room, high + room, 5).map((value) => (
          <g key={value} className={value === 0 ? 'so-zero' : 'so-grid'}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(value)} y2={y(value)} />
            <text x={LEFT - 5} y={y(value) + 3} textAnchor="end">{short(value)}</text>
          </g>
        ))}
        {steps(from, to, 4).map((value) => (
          <text key={value} x={x(value)} y={H - 6} textAnchor="middle">{level(value)}</text>
        ))}
        <g clipPath={`url(#${clip})`}>
          <path d={area(above)} className="so-gain" />
          <path d={area(below)} className="so-loss" />
          <line className="so-level" x1={x(look.level)} x2={x(look.level)} y1={TOP} y2={H - BOTTOM} />
          <path d={line(curve.map(([a, , b]) => [a, b]))} className="so-now" />
          <path d={line(end)} className="so-end" />
        </g>
        <text className="so-here" x={Math.min(Math.max(x(look.level), LEFT + 30), W - 34)} y={10} textAnchor="middle">{level(look.level)} now</text>
        {look.breakevens.filter((one) => one > from && one < to).map((one) => (
          <circle key={one} cx={x(one)} cy={y(0)} r={4} className="so-even"><title>Break-even at {level(one)}</title></circle>
        ))}
        {near && (
          <g className="so-hover">
            <line x1={x(near[0])} x2={x(near[0])} y1={TOP} y2={H - BOTTOM} />
            <circle cx={x(near[0])} cy={y(near[1])} r={4} />
            <circle cx={x(near[0])} cy={y(near[2])} r={4} data-now />
          </g>
        )}
      </svg>
    </figure>
  );
}
