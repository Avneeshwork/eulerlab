/**
 * The corner of the room behind a page's desk (ADR-251), drawn flat: a window with the
 * hour's own sky, a clock that is right, a lamp that turns the lights off (the theme),
 * a screen with the page's own line, and one thing that belongs to that desk.
 *
 * Everything in it can be pressed, and nothing in it is made up: the line on the screen
 * is the page's data, and the hands type only while that agent has a run open.
 */

'use client';

import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';

import type { DeskState } from '@/lib/api';
import type { Prop } from '@/lib/rooms';
import { Person } from './OfficePerson';

const IST = 330 * 60_000;

/** One thing in the room you can press. */
function Thing({ label, className, onPress, children }: { label: string; className: string; onPress: () => void; children: ReactNode }) {
  const [hit, setHit] = useState(0);
  const press = () => {
    setHit((n) => n + 1);
    onPress();
  };
  return (
    <g
      role="button"
      tabIndex={0}
      aria-label={label}
      className={`rs-thing ${className}`}
      onClick={press}
      onKeyDown={(e: KeyboardEvent) => {
        if (e.key !== 'Enter' && e.key !== ' ') return;
        e.preventDefault();
        press();
      }}
    >
      <title>{label}</title>
      <g key={hit} className={hit ? 'rs-hit' : undefined}>
        {children}
      </g>
    </g>
  );
}

const DRAWN: Record<Prop, ReactNode> = {
  cat: (
    <g className="rs-cat">
      <path className="f-dark" d="M8 34 q-2 -20 15 -21 q17 -1 19 12 l0 9z" />
      <path className="f-dark rs-tail" d="M40 32 q14 1 12 -11 q-1 -4 -4 -2 q1 8 -8 8z" />
      <path className="f-dark" d="M4 13 l1 -10 l6 5 h7 l6 -5 l1 10 q0 11 -10.500 11 t-10.500 -11z" />
      <path className="rs-shut" d="M8.500 14 q2 2 4 0 M17 14 q2 2 4 0" />
      <g className="rs-awake">
        <circle cx="10.500" cy="13.500" r="1.900" />
        <circle cx="19" cy="13.500" r="1.900" />
      </g>
      <path className="f-pink" d="M13.500 17.500 h2.500 l-1.250 1.600z" />
    </g>
  ),
  cards: (
    <g>
      {[-14, 0, 14].map((turn, i) => (
        <g key={turn} transform={`translate(${14 + i * 9} 34) rotate(${turn})`}>
          <rect className="f-paper" x="-9" y="-30" width="18" height="28" rx="2.500" />
          <path className={i === 1 ? 's-up' : 's-brand'} d={i === 1 ? 'M-5 -10 l3 -5 l3 2 l4 -9' : 'M-5 -11 l3 -3 l3 1 l4 -6'} />
          <path className="s-faint" d="M-5 -25 h7" />
        </g>
      ))}
    </g>
  ),
  flask: (
    <g>
      <path className="f-glass" d="M15 2 h12 M17.500 2 v10 l-10 18 q-2 4 2.500 4 h22 q4.500 0 2.500 -4 l-10 -18 v-10" />
      <path className="f-brand" d="M12.500 23 h17 l4.200 7.600 q1 2 -1.500 2 h-22.400 q-2.500 0 -1.500 -2z" />
      <g className="rs-bubbles">
        <circle cx="17" cy="28" r="1.800" />
        <circle cx="23" cy="26" r="1.300" />
        <circle cx="26" cy="29" r="1.600" />
      </g>
    </g>
  ),
  blocks: (
    <g>
      <rect className="f-brand" x="2" y="20" width="14" height="14" rx="2" />
      <rect className="f-up" x="18" y="20" width="14" height="14" rx="2" />
      <rect className="f-caveat rs-top" x="10" y="5" width="14" height="14" rx="2" />
      <path className="s-white" d="M6 27 h6 M25 24 v6 M22 27 h6 M14 12 l6 0" />
    </g>
  ),
  books: (
    <g>
      <rect className="f-brand" x="2" y="26" width="38" height="8" rx="1.500" />
      <rect className="f-caveat" x="5" y="18" width="33" height="8" rx="1.500" />
      <rect className="f-up rs-top" x="3" y="10" width="35" height="8" rx="1.500" />
      <path className="s-white" d="M8 30 h9 M11 22 h7 M9 14 h10" />
    </g>
  ),
  rack: (
    <g>
      <rect className="f-dark" x="6" y="-8" width="30" height="42" rx="3" />
      {[0, 1, 2, 3].map((i) => (
        <g key={i}>
          <rect className="f-mid" x="9" y={-5 + i * 9.500} width="24" height="7" rx="1.500" />
          <circle className="rs-light" cx="13" cy={-1.500 + i * 9.500} r="1.500" style={{ animationDelay: `${i * 0.7}s` }} />
          <path className="s-faint" d={`M18 ${-1.500 + i * 9.500} h12`} />
        </g>
      ))}
    </g>
  ),
  safe: (
    <g>
      <rect className="f-dark" x="1" y="-2" width="40" height="36" rx="4" />
      <rect className="f-mid" x="5" y="2" width="32" height="28" rx="2.500" />
      <g className="rs-dial">
        <circle className="f-paper" cx="21" cy="16" r="8" />
        <path className="s-dark" d="M21 16 v-6 M21 16 l5 3 M21 16 l-5 3" />
      </g>
    </g>
  ),
  gauge: (
    <g>
      <path className="f-paper" d="M2 34 a19 19 0 0 1 38 0z" />
      <path className="s-up" d="M7 32 a14 14 0 0 1 7 -11" />
      <path className="s-caveat" d="M16 20 a14 14 0 0 1 10 0" />
      <path className="s-down" d="M28 21 a14 14 0 0 1 7 11" />
      <path className="s-dark rs-needle" d="M21 33 v-10" />
    </g>
  ),
  board: (
    <g>
      <rect className="f-paper" x="2" y="-4" width="38" height="30" rx="2.500" />
      <path className="s-dark" d="M10 34 l4 -8 M32 34 l-4 -8" />
      <path className="s-up" d="M7 6 l2 2 l4 -4 M7 15 l2 2 l4 -4" />
      <path className="s-faint" d="M18 6 h16 M18 15 h12" />
    </g>
  ),
  lamp: null,
  jar: (
    <g>
      <path className="f-glass" d="M8 4 h26 v3 q4 2 4 7 v16 q0 4 -4 4 h-26 q-4 0 -4 -4 v-16 q0 -5 4 -7z" />
      <g className="f-coin">
        <circle cx="14" cy="29" r="4" />
        <circle cx="23" cy="30" r="4" />
        <circle cx="31" cy="28" r="4" />
        <circle cx="18" cy="23" r="4" />
        <circle className="rs-top" cx="27" cy="22" r="4" />
      </g>
    </g>
  ),
};

const PROP_NAME: Record<Prop, string> = {
  cat: 'The office cat',
  cards: 'Stock cards',
  flask: 'An experiment',
  blocks: 'Building blocks',
  books: 'Papers on the desk',
  rack: 'The data store',
  safe: 'The safe',
  gauge: 'The market gauge',
  board: 'The to-do board',
  lamp: 'Lamp',
  jar: 'The savings jar',
};

function line(values: number[]): string {
  const low = Math.min(...values);
  const span = Math.max(...values) - low || 1;
  return values
    .map((v, i) => `${i ? 'L' : 'M'}${((i / (values.length - 1)) * 58).toFixed(1)} ${(26 - ((v - low) / span) * 24).toFixed(1)}`)
    .join('');
}

export function RoomScene({
  agent,
  state,
  prop,
  spark,
  talking,
  now,
  dark,
  onPerson,
  onTime,
  onLamp,
}: {
  agent: string;
  state: DeskState;
  prop: Prop;
  spark?: number[];
  talking: boolean;
  /** 0 until the browser has the clock. */
  now: number;
  dark: boolean;
  onPerson: () => void;
  onTime: () => void;
  onLamp: () => void;
}) {
  const svg = useRef<SVGSVGElement>(null);
  // The eyes follow the pointer: one transform, at most once a frame.
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    let frame = 0;
    const move = (e: PointerEvent) => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const box = svg.current?.getBoundingClientRect();
        if (!box) return;
        const dx = e.clientX - (box.left + box.width * 0.5);
        const dy = e.clientY - (box.top + box.height * 0.42);
        const far = Math.hypot(dx, dy) || 1;
        svg.current?.style.setProperty('--look-x', `${((dx / far) * 1.7).toFixed(2)}px`);
        svg.current?.style.setProperty('--look-y', `${((dy / far) * 1.2).toFixed(2)}px`);
      });
    };
    window.addEventListener('pointermove', move, { passive: true });
    return () => {
      window.removeEventListener('pointermove', move);
      cancelAnimationFrame(frame);
    };
  }, []);

  const ist = new Date((now || Date.UTC(2026, 0, 1, 6)) + IST);
  const hour = ist.getUTCHours() + ist.getUTCMinutes() / 60;
  const sky = hour < 5.5 || hour >= 19.5 ? 'night' : hour < 7.5 || hour >= 17.5 ? 'dusk' : 'day';
  // The sun crosses the window from six to six, the moon through the night.
  const across = sky === 'night' ? ((hour + 4.5) % 24) / 10 : (hour - 5.5) / 14;
  const lamp = dark || sky === 'night';

  return (
    <svg ref={svg} className="rs" viewBox="0 0 330 164" data-sky={sky} data-lamp={lamp} aria-label="The desk on this page" role="group">
      <Thing label="What time is it for the market?" className="rs-window" onPress={onTime}>
        <rect className="rs-sky" x="16" y="16" width="78" height="66" rx="5" />
        <circle className="rs-sun" cx={24 + Math.min(1, Math.max(0, across)) * 62} cy={52 - Math.sin(Math.min(1, Math.max(0, across)) * Math.PI) * 24} r="7" />
        {sky === 'night' && <path className="rs-stars" d="M30 30 h.01 M52 24 h.01 M80 36 h.01 M66 46 h.01 M38 50 h.01" />}
        <path className="rs-city" d="M16 82 v-20 h9 v-9 h11 v14 h7 v-22 h10 v17 h9 v-8 h12 v13 h8 v-18 h7 v28 q0 5 -5 5 h-63 q-5 0 -5 -5z" />
        <path className="rs-frame" d="M16 21 q0 -5 5 -5 h68 q5 0 5 5 v56 q0 5 -5 5 h-68 q-5 0 -5 -5z M55 16 v66 M16 49 h78" />
      </Thing>
      <Thing label="Market hours" className="rs-clock" onPress={onTime}>
        <circle className="f-paper" cx="121" cy="32" r="13" />
        <circle className="rs-rim" cx="121" cy="32" r="13" />
        <path className="s-dark" d="M121 32 v-6.500" transform={`rotate(${(hour % 12) * 30} 121 32)`} />
        <path className="s-brand" d="M121 32 v-9.500" transform={`rotate(${ist.getUTCMinutes() * 6} 121 32)`} />
      </Thing>

      <path className="rs-glow" d="M283 70 L236 134 H326 L307 70z" />
      <Thing label="Say something else" className="rs-person" onPress={onPerson}>
        <path className="rs-chair" d="M140 134 v-42 q0 -14 14 -14 h26 q14 0 14 14 v42z" />
        <g transform="translate(167 128) scale(1.5)">
          <Person name={agent} state={state} talking={talking} />
        </g>
      </Thing>

      <path className="rs-desk" d="M20 130 h298 q4 0 4 4 v4 h-306 v-4 q0 -4 4 -4z" />
      <path className="rs-legs" d="M34 138 h12 v26 h-12z M292 138 h12 v26 h-12z" />
      <path className="rs-front" d="M46 138 h246 v14 h-246z" />

      <g transform="translate(58 82)">
        <path className="rs-stand" d="M31 38 h12 l3 10 h-18z" />
        <rect className="rs-screen" width="74" height="40" rx="4" />
        {spark && spark.length > 1 ? (
          <path className={spark[spark.length - 1] >= spark[0] ? 'rs-line up' : 'rs-line down'} pathLength={1} d={line(spark)} transform="translate(8 6)" />
        ) : (
          <path className="rs-idle" d="M9 11 h26 M9 19 h40 M9 27 h32" />
        )}
      </g>

      <Thing label={PROP_NAME[prop]} className="rs-prop" onPress={onPerson}>
        <g transform="translate(212 96)">{DRAWN[prop]}</g>
      </Thing>
      <Thing label={dark ? 'Turn the lights on' : 'Turn the lights off'} className="rs-lamp" onPress={onLamp}>
        <rect className="rs-touch" x="272" y="40" width="46" height="92" />
        <path className="s-dark" d="M295 130 v-62" />
        <path className="f-dark" d="M284 130 q0 -5 11 -5 t11 5z" />
        <path className="rs-shade" d="M283 70 l5 -20 h14 l5 20z" />
      </Thing>
    </svg>
  );
}
