/**
 * One member of staff, drawn (ADR-245). The pose is the desk's state: hands at the
 * keyboard only while a run is moving, a raised hand when something waits for you.
 */

import type { DeskState } from '@/lib/api';
import { look } from '@/lib/floorPlan';
import './person.css';

const HAIR = [
  <path key="0" d="M-10 -45 q-1 -13 10 -13 t10 13 q-3 -7 -10 -7 t-10 7z" />,
  <path key="1" d="M-11 -34 q-3 -24 11 -24 t11 24 q-3 0 -3 -6 q0 -10 -8 -10 t-8 10 q0 6 -3 6z" />,
  <path key="2" d="M-10 -44 q1 -15 13 -13 q9 2 7 13 q-5 -8 -20 0z" />,
  <path key="3" d="M-10 -45 q0 -13 10 -13 t10 13 q-4 -7 -10 -7 t-10 7z M-4 -59 a4.4 4.4 0 1 1 8 0z" />,
  <path key="4" d="M-10 -46 l1 -9 l5 2 l3 -5 l4 4 l5 -3 l2 11 q-5 -5 -20 0z" />,
  <path key="5" d="M-10 -44 q-2 -14 10 -14 t10 14 q-1 -4 -4 -6 h-12 q-3 2 -4 6z M9 -46 q6 6 2 14 q-3 -6 -2 -14z" />,
];

export function Person({ name, state, talking = false }: { name: string; state: DeskState | 'you'; talking?: boolean }) {
  const { hair, skin, shirt } = look(name);
  const typing = state === 'working';
  const hand = state === 'waiting' || state === 'problem';
  const eyes = typing ? -2.2 : 0;
  return (
    <g className="op" data-state={state} data-talking={talking} data-skin={skin} data-shirt={shirt}>
      {hand && <path className="op-arm" d="M11 -22 Q22 -28 19 -47" />}
      {hand && <circle className="op-hand" cx="19" cy="-49" r="3.6" />}
      <path className="op-body" d="M-15 4 q-1 -34 15 -34 t15 34z" />
      <path className="op-collar" d="M-5 -30 q5 6 10 0" />
      <circle className="op-head" cx="0" cy="-42" r="10" />
      <g className="op-hair">{HAIR[hair]}</g>
      {state === 'off' || state === 'paused' ? (
        <path className="op-line" d="M-5 -41 h3.4 M1.8 -41 h3.4" />
      ) : (
        <g className="op-eyes">
          <circle cx={-3.4 + eyes} cy="-41.5" r="1.25" />
          <circle cx={3.4 + eyes} cy="-41.5" r="1.25" />
        </g>
      )}
      <path className="op-line op-mouth" d={state === 'problem' ? 'M-2.8 -35.4 q2.8 -2.6 5.6 0' : 'M-2.8 -37 q2.8 2.6 5.6 0'} />
      {typing && (
        <g className="op-typing">
          <path className="op-arm" d="M-12 -20 Q-20 -12 -21 -3" />
          <path className="op-arm" d="M-3 -19 Q-9 -10 -12 -1" />
        </g>
      )}
    </g>
  );
}

/** The person alone, for a list row and the head of their panel. */
export function Portrait({ name, state }: { name: string; state: DeskState | 'you' }) {
  return (
    <svg className="op-portrait" viewBox="-24 -68 48 70" aria-hidden="true">
      <Person name={name} state={state} />
    </svg>
  );
}
