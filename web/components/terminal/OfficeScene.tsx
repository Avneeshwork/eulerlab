/**
 * The whole office in one picture (ADR-245): every room under one roof, everyone at
 * their desk, drawn in SVG from `lib/iso.ts` and the office view.
 *
 * People are always there; what moves is always real. A lit screen and typing hands mean
 * a run is open, a raised hand means something waits for you, and the wall clock and
 * windows show the moment you are looking at, live or replayed.
 */

'use client';

import type { ReactNode } from 'react';

import type { DeskState, OfficeDesk, OfficeView } from '@/lib/api';
import { DESK, FLOOR, ROOMS, UNIT, WALL, deskAt, iso, night, path } from '@/lib/iso';
import type { Area } from '@/lib/iso';
import { clock, plural, rupees, STATES } from '@/lib/office';
import { Person } from './OfficePerson';

const MARGIN = 26;
const LEFT = iso(0, FLOOR.y)[0] - MARGIN;
const TOP = -WALL * UNIT - MARGIN;
const WIDTH = iso(FLOOR.x, 0)[0] + MARGIN - LEFT;
const HEIGHT = iso(FLOOR.x, FLOOR.y)[1] + MARGIN + 14 - TOP;

/** A solid block: its top and the two sides you can see. `paint` names its colour. */
function Box({ x, y, z = 0, w, d, h, paint }: Area & { z?: number; h: number; paint: string }) {
  const t = z + h;
  return (
    <g className="is-box" data-paint={paint}>
      <path className="is-left" d={path(iso(x, y + d, t), iso(x + w, y + d, t), iso(x + w, y + d, z), iso(x, y + d, z))} />
      <path className="is-right" d={path(iso(x + w, y, t), iso(x + w, y + d, t), iso(x + w, y + d, z), iso(x + w, y, z))} />
      <path className="is-top" d={path(iso(x, y, t), iso(x + w, y, t), iso(x + w, y + d, t), iso(x, y + d, t))} />
    </g>
  );
}

/** Writing on a wall that runs along x. */
function Sign({ x, y, z, className, children }: { x: number; y: number; z: number; className: string; children: ReactNode }) {
  const [a, b] = iso(x, y, z);
  return (
    <text className={className} transform={`matrix(0.866 0.5 0 1 ${a.toFixed(1)} ${b.toFixed(1)})`}>
      {children}
    </text>
  );
}

function Plant({ x, y, tall = 1 }: { x: number; y: number; tall?: number }) {
  const [a, b] = iso(x + 0.25, y + 0.25, 0.4);
  return (
    <g>
      <Box x={x} y={y} w={0.5} d={0.5} h={0.4} paint="pot" />
      <g className="is-leaf" transform={`translate(${a} ${b}) scale(${tall})`}>
        <path d="M0 0 q-20 -10 -15 -31 q14 8 15 31z" />
        <path d="M0 0 q20 -10 15 -31 q-14 8 -15 31z" />
        <path d="M0 0 q-9 -22 0 -42 q9 20 0 42z" />
      </g>
    </g>
  );
}

/**
 * A room's floor, and the wall behind it with its name: high on the back wall, or on the
 * low wall just past the first of its `seats`, where nobody's head is in the way.
 */
function Room({ area, title, tint, seats = 1 }: { area: Area; title?: string; tint: string; seats?: number }) {
  const { x, y, w, d } = area;
  const back = y === 0;
  return (
    <g className="is-room" data-tint={tint}>
      <path className="is-rug" d={path(iso(x + 0.08, y + 0.08), iso(x + w - 0.08, y + 0.08), iso(x + w - 0.08, y + d - 0.08), iso(x + 0.08, y + d - 0.08))} />
      {!back && <path className="is-wall" d={path(iso(x, y, 0.95), iso(x + w, y, 0.95), iso(x + w, y), iso(x, y))} />}
      {title && (
        <Sign x={x + (back ? 0.3 : w / seats / 2 - 0.68)} y={y} z={back ? WALL - 0.5 : 0.42} className="is-name">
          {title}
        </Sign>
      )}
    </g>
  );
}

/** The glass between two rooms, along y. */
function Glass({ x, y, d }: { x: number; y: number; d: number }) {
  return <path className="is-glass" d={path(iso(x, y, 0.95), iso(x, y + d, 0.95), iso(x, y + d), iso(x, y))} />;
}

const BADGE: Partial<Record<DeskState, ReactNode>> = {
  working: <path className="is-dots" d="M-3.8 0 h.1 M0 0 h.1 M3.8 0 h.1" />,
  waiting: <path d="M0 -5 v5.5 M0 4.4 v.2" />,
  problem: <path d="M-3.4 -3.4 L3.4 3.4 M3.4 -3.4 L-3.4 3.4" />,
  paused: <path d="M-2.4 -3.6 v7.2 M2.4 -3.6 v7.2" />,
  done: <path d="M-4 0.4 L-1.2 3.2 L4 -3" />,
  late: <path d="M0 -4 V0.4 L3 2.4" />,
};

function Station({ x, y, state, papers, name, children }: { x: number; y: number; state: DeskState | 'you'; papers: number; name: string; children?: ReactNode }) {
  const [px, py] = iso(x + 0.8, y - 0.42, 0.52);
  const lit = state === 'working';
  const sx = x + 0.2;
  const badge = state === 'you' ? null : BADGE[state];
  return (
    <>
      <Box x={x + 0.42} y={y - 0.85} w={0.7} d={0.14} z={0.45} h={0.75} paint="chair" />
      <g className="of-art" transform={`translate(${px.toFixed(1)} ${py.toFixed(1)})`}>
        <Person name={name} state={state} />
        {badge && (
          <g className="is-badge" transform="translate(17 -62)">
            <circle r="8.5" />
            {badge}
          </g>
        )}
      </g>
      <Box x={x + 0.06} y={y + 0.08} w={0.1} d={DESK.d - 0.16} h={DESK.h - 0.07} paint="leg" />
      <Box x={x + DESK.w - 0.16} y={y + 0.08} w={0.1} d={DESK.d - 0.16} h={DESK.h - 0.07} paint="leg" />
      <Box x={x} y={y} z={DESK.h - 0.08} w={DESK.w} d={DESK.d} h={0.08} paint="wood" />
      <Box x={sx} y={y + 0.3} z={DESK.h} w={0.05} d={0.14} h={0.2} paint="metal" />
      <Box x={sx} y={y + 0.06} z={DESK.h + 0.16} w={0.06} d={0.62} h={0.46} paint="metal" />
      <path
        className="is-screen"
        data-lit={lit}
        d={path(iso(sx + 0.07, y + 0.1, DESK.h + 0.58), iso(sx + 0.07, y + 0.64, DESK.h + 0.58), iso(sx + 0.07, y + 0.64, DESK.h + 0.2), iso(sx + 0.07, y + 0.1, DESK.h + 0.2))}
      />
      {lit &&
        [0.5, 0.41, 0.32].map((z, i) => (
          <path
            key={z}
            className="is-code"
            d={`M${iso(sx + 0.075, y + 0.58, DESK.h + z).join(' ')}L${iso(sx + 0.075, y + [0.2, 0.32, 0.26][i], DESK.h + z).join(' ')}`}
          />
        ))}
      <Box x={x + 0.52} y={y + 0.4} z={DESK.h} w={0.42} d={0.18} h={0.02} paint="metal" />
      {papers > 0 && <Box x={x + 1.08} y={y + 0.2} z={DESK.h} w={0.3} d={0.4} h={0.04 + Math.min(papers, 12) * 0.028} paint="paper" />}
      {children}
    </>
  );
}

function Label({ id, x, y, title, tone, word, line, onOpen }: { id?: string; x: number; y: number; title: string; tone: string; word: string; line?: string; onOpen?: (id: string) => void }) {
  const [a, b] = iso(x + DESK.w / 2, y + DESK.d + 0.42);
  return (
    <foreignObject x={a - 72} y={b - 8} width="144" height="58" className="is-label">
      <div data-tone={tone} data-open-seat={!id} onClick={() => id && onOpen?.(id)}>
        <b>{title}</b>
        <span>
          <i />
          {word}
        </span>
        {line && <em>{line}</em>}
      </div>
    </foreignObject>
  );
}

function Clickable({ id, place, label, open, onOpen, children }: { id: string; place?: boolean; label: string; open: boolean; onOpen: (id: string) => void; children: ReactNode }) {
  return (
    <g
      role="button"
      tabIndex={0}
      className="is-hit"
      data-open={open}
      aria-label={label}
      {...(place ? { 'data-place': id } : { 'data-desk': id })}
      onClick={() => onOpen(id)}
      onKeyDown={(e) => {
        if (e.key !== 'Enter' && e.key !== ' ') return;
        e.preventDefault();
        onOpen(id);
      }}
    >
      {children}
    </g>
  );
}

function Spot({ x, y }: { x: number; y: number }) {
  const [a, b] = iso(x + DESK.w / 2, y + 0.1);
  return <ellipse className="is-spot" cx={a} cy={b} rx="66" ry="38" />;
}

/** What a desk just answered you, over its head. */
function Bubble({ x, y, text }: { x: number; y: number; text: string }) {
  const [a, b] = iso(x + 0.8, y - 0.42, 0.52);
  return (
    <foreignObject x={a - 96} y={b - 158} width="192" height="90" className="is-bubble">
      <div>
        <p>
          <span>{text}</span>
        </p>
      </div>
    </foreignObject>
  );
}

function Shell({ at }: { at: string }) {
  const time = clock(at);
  const [h, m] = time.split(':').map(Number);
  const hand = (turn: number, long: number) => `M0 0 L${(Math.sin(turn * 2 * Math.PI) * long).toFixed(1)} ${(-Math.cos(turn * 2 * Math.PI) * long).toFixed(1)}`;
  const [cx, cy] = iso(16.05, 0, 1.45);
  const windowsX = [0.5, 2.7, 5.7, 7.9, 10.1, 12.3];
  const windowsY = [0.6, 2.6, 5.9, 7.9, 11, 13];
  return (
    <g data-night={night(time)}>
      <path className="is-slab" d={path(iso(0, FLOOR.y), iso(FLOOR.x, FLOOR.y), iso(FLOOR.x, 0), iso(FLOOR.x, 0, -0.35), iso(FLOOR.x, FLOOR.y, -0.35), iso(0, FLOOR.y, -0.35))} />
      <path className="is-floor" d={path(iso(0, 0), iso(FLOOR.x, 0), iso(FLOOR.x, FLOOR.y), iso(0, FLOOR.y))} />
      <path className="is-back is-back-x" d={path(iso(0, 0, WALL), iso(FLOOR.x, 0, WALL), iso(FLOOR.x, 0), iso(0, 0))} />
      <path className="is-back is-back-y" d={path(iso(0, 0, WALL), iso(0, FLOOR.y, WALL), iso(0, FLOOR.y), iso(0, 0))} />
      {windowsX.map((x) => (
        <path key={x} className="is-window" d={path(iso(x, 0, 1.75), iso(x + 1.9, 0, 1.75), iso(x + 1.9, 0, 0.75), iso(x, 0, 0.75))} />
      ))}
      {windowsY.map((y) => (
        <path key={y} className="is-window" d={path(iso(0, y, 1.95), iso(0, y + 1.6, 1.95), iso(0, y + 1.6, 0.75), iso(0, y, 0.75))} />
      ))}
      <g transform={`matrix(0.866 0.5 0 1 ${cx} ${cy})`} className="is-clock">
        <circle r="17" />
        <path d={hand(((h % 12) + m / 60) / 12, 8)} />
        <path d={hand(m / 60, 12)} />
      </g>
    </g>
  );
}

/** The meeting room: the wall screen holds the day's real totals. */
function Meeting({ view }: { view: OfficeView }) {
  const { x, y } = ROOMS.meeting;
  return (
    <>
      <path className="is-board" d={path(iso(x + 1.5, 0, 1.75), iso(x + 5.9, 0, 1.75), iso(x + 5.9, 0, 0.5), iso(x + 1.5, 0, 0.5))} />
      <Sign x={x + 1.75} y={0} z={1.22} className="is-board-a">
        {view.working ? `${view.working} at work` : 'Nobody at work'}
      </Sign>
      <Sign x={x + 1.75} y={0} z={0.78} className="is-board-b">
        {`${plural(view.runs, 'run')} · ${plural(view.requests, 'request')} · ${rupees(view.inr)}`}
      </Sign>
      {[2.05, 3.15, 4.25].map((at) => (
        <Box key={at} x={x + at} y={y + 1.3} w={0.55} d={0.5} h={0.5} paint="chair" />
      ))}
      <Box x={x + 1.7} y={y + 1.95} z={0.66} w={3.5} d={1.1} h={0.09} paint="wood" />
      <Box x={x + 3.2} y={y + 2.3} w={0.5} d={0.4} h={0.66} paint="leg" />
      {[2.05, 3.15, 4.25].map((at) => (
        <Box key={at} x={x + at} y={y + 3.3} w={0.55} d={0.5} h={0.5} paint="chair" />
      ))}
      <Plant x={x + 6.4} y={y + 0.4} tall={1.15} />
    </>
  );
}

function Cafe() {
  const { x, y } = ROOMS.cafe;
  return (
    <>
      <Box x={x + 0.6} y={y + 0.25} w={2.6} d={0.7} h={0.95} paint="counter" />
      <Box x={x + 0.9} y={y + 0.38} z={0.95} w={0.55} d={0.42} h={0.5} paint="metal" />
      <Box x={x + 1.8} y={y + 0.45} z={0.95} w={0.16} d={0.16} h={0.16} paint="paper" />
      <Box x={x + 2.15} y={y + 0.45} z={0.95} w={0.16} d={0.16} h={0.16} paint="paper" />
      <Box x={x + 4} y={y + 0.9} w={2.3} d={0.3} h={0.85} paint="sofa" />
      <Box x={x + 4} y={y + 1.2} w={2.3} d={0.75} h={0.42} paint="sofa" />
      <Box x={x + 4.5} y={y + 2.5} w={1.3} d={0.7} h={0.36} paint="wood" />
      <Plant x={x + 6.3} y={y + 0.35} />
      <Plant x={x + 0.5} y={y + 3.2} tall={0.9} />
    </>
  );
}

function Gate() {
  const { x, y } = ROOMS.gate;
  const [cx, cy] = iso(x + 1.55, y + 1.65, 0.82);
  return (
    <>
      <Box x={x + 0.55} y={y + 0.5} w={2} d={1.15} h={1.7} paint="vault" />
      <g transform={`matrix(0.866 0.5 0 1 ${cx} ${cy})`} className="is-dial">
        <circle r="24" />
        <circle r="8" />
        <path d="M0 -8 V-18 M7 4 L15.6 9 M-7 4 L-15.6 9" />
      </g>
    </>
  );
}

export function OfficeScene({
  view,
  open,
  said,
  onOpen,
}: {
  view: OfficeView;
  open: string;
  /** The last thing a desk answered you, shown over its head. */
  said: { desk: string; text: string } | null;
  onOpen: (id: string) => void;
}) {
  const rooms = new Map(view.rooms.map((r) => [r.id, r]));
  // Drawn last, so no wall or neighbour hides a name or an answer.
  const labels: ReactNode[] = [];
  const bubbles: ReactNode[] = [];
  const size = (id: string) => Math.max((rooms.get(id)?.desks.length ?? 0) + (rooms.get(id)?.open.length ?? 0), 1);
  const seats = (id: string) => {
    const room = rooms.get(id);
    const area = ROOMS[id];
    if (!room || !area) return null;
    const n = size(id);
    const draw = (desk: OfficeDesk, i: number) => {
      const [x, y] = deskAt(area, i, n);
      const { word, tone } = STATES[desk.state];
      if (said?.desk === desk.name) bubbles.push(<Bubble key={desk.name} x={x} y={y} text={said.text} />);
      const line = desk.state === 'working' ? desk.line : [desk.notes > 0 && 'Note left', desk.today && 'Rule for today'].filter(Boolean).join(', ');
      labels.push(<Label key={desk.name} id={desk.name} x={x} y={y} title={desk.title} tone={tone} word={word} line={line} onOpen={onOpen} />);
      return (
        <Clickable key={desk.name} id={desk.name} label={`${desk.title}: ${word}. ${desk.line}`} open={open === desk.name} onOpen={onOpen}>
          <title>{desk.line}</title>
          <g data-tone={tone}>
            <Spot x={x} y={y} />
            <Station x={x} y={y} name={desk.name} state={desk.state} papers={desk.tasks} />
          </g>
        </Clickable>
      );
    };
    return (
      <>
        {room.desks.map(draw)}
        {room.open.map((title, k) => {
          const [x, y] = deskAt(area, room.desks.length + k, n);
          labels.push(<Label key={title} x={x} y={y} title={title} tone="none" word="Open seat" />);
          return (
            <g key={title} className="is-vacant">
              <Box x={x + 0.42} y={y - 0.6} w={0.7} d={0.14} z={0.2} h={0.9} paint="chair" />
              <Box x={x} y={y} z={DESK.h - 0.08} w={DESK.w} d={DESK.d} h={0.08} paint="wood" />
              <Box x={x + 0.06} y={y + 0.08} w={0.1} d={DESK.d - 0.16} h={DESK.h - 0.08} paint="leg" />
              <Box x={x + DESK.w - 0.16} y={y + 0.08} w={0.1} d={DESK.d - 0.16} h={DESK.h - 0.08} paint="leg" />
            </g>
          );
        })}
      </>
    );
  };
  const title = (id: string, other: string) => rooms.get(id)?.title ?? other;
  const [yx, yy] = [ROOMS.you.x + 2, ROOMS.you.y + 1.75];
  const waiting = view.you.decisions + view.you.stuck + view.you.yours.length;
  return (
    <svg className="is" viewBox={`${LEFT} ${TOP} ${WIDTH} ${HEIGHT}`} role="group" aria-label="The office">
      <Shell at={view.at} />

      <Room area={ROOMS.you} title="Your office" tint="brand" />
      <Room area={ROOMS.front} title={title('front', 'Front office')} tint="caveat" />
      <Room area={ROOMS.meeting} title="Meeting" tint="none" />
      <Clickable id="ceo" place label={`You: ${view.you.decisions} decisions and ${view.you.stuck} stuck tasks`} open={open === 'ceo'} onOpen={onOpen}>
        <Spot x={yx} y={yy} />
        <Station x={yx} y={yy} name="ceo" state="you" papers={waiting} />
      </Clickable>
      <Plant x={0.4} y={0.4} tall={1.15} />
      <Glass x={5.2} y={0} d={4.6} />
      {seats('front')}
      <Glass x={16.8} y={0} d={4.6} />
      <Meeting view={view} />

      <Room area={ROOMS.research} title={title('research', 'Research')} seats={size('research')} tint="brand" />
      <Room area={ROOMS.checking} title={title('checking', 'Checking')} seats={size('checking')} tint="up" />
      <Room area={ROOMS.gate} tint="none" />
      <Room area={ROOMS.risk} title={title('risk', 'Risk')} seats={size('risk')} tint="down" />
      {seats('research')}
      <Glass x={13.6} y={5.5} d={4.2} />
      {seats('checking')}
      <Glass x={17.2} y={5.5} d={4.2} />
      <Clickable id="gate" place label="The gate" open={open === 'gate'} onOpen={onOpen}>
        <Gate />
      </Clickable>
      <Glass x={20.4} y={5.5} d={4.2} />
      {seats('risk')}

      <Room area={ROOMS.operations} title={title('operations', 'Operations')} seats={size('operations')} tint="none" />
      <Room area={ROOMS.cafe} tint="caveat" />
      <Room area={ROOMS.portfolio} title={title('portfolio', 'Portfolio and execution')} seats={size('portfolio')} tint="up" />
      {seats('operations')}
      <Glass x={9.6} y={10.6} d={4.4} />
      <Cafe />
      <Glass x={16.6} y={10.6} d={4.4} />
      {seats('portfolio')}
      <Plant x={17} y={14.1} tall={0.9} />
      <Label id="ceo" x={yx} y={yy} title="You" tone={waiting ? 'caveat' : 'up'} word={waiting ? `${waiting} things for you` : 'Nothing waiting'} onOpen={onOpen} />
      <Label id="gate" x={ROOMS.gate.x + 0.8} y={ROOMS.gate.y + 1.35} title="The gate" tone="none" word={view.gate.length ? plural(view.gate.length, 'verdict') : 'Fixed rules, locked'} onOpen={onOpen} />
      {labels}
      {bubbles}
    </svg>
  );
}
