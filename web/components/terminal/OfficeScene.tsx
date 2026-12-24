/**
 * The office in 3D (ADR-246): every room under one roof, everyone at their desk. Turn it,
 * come closer, look from above, or walk around inside. This file holds the words over the
 * picture and the buttons; `office3d/` holds the picture, loaded only when it is needed.
 *
 * What moves is always real: a screen with lines and typing hands mean a run is open, a
 * raised hand means something waits for you, and somebody walks only to carry a folder
 * that the records say changed hands. The clock and the daylight show the moment you are
 * looking at, live or replayed.
 */

'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { Footprints, House, Maximize, Minus, Plus, RotateCcw, RotateCw, Square } from 'lucide-react';

import type { DeskState, OfficeView } from '@/lib/api';
import { ROOMS, deskAt } from '@/lib/floorPlan';
import { newFolders, plural, STATES } from '@/lib/office';
import type { Mode, Stage } from './office3d/stage';

/** How much of the page an open panel covers (`.of-panel` in office.css). */
const PANEL = 460;

const SIGN: Record<DeskState, ReactNode> = {
  working: <path d="M4 8h.01M8 8h.01M12 8h.01" />,
  waiting: <path d="M8 3.5v5M8 12v.01" />,
  problem: <path d="M4.8 4.8l6.4 6.4M11.2 4.8l-6.4 6.4" />,
  paused: <path d="M5.8 4.5v7M10.2 4.5v7" />,
  done: <path d="M4 8.4l2.8 2.8L12 5.4" />,
  late: <path d="M8 4v4.3l2.8 1.8" />,
  idle: <path d="M5 8h6" />,
  off: <path d="M5 8h6" />,
};

function Name({ id, title, tone, word, line, sign, label, open, stage, onOpen, place }: {
  id: string;
  title: string;
  tone: string;
  word: string;
  line?: string;
  sign: DeskState;
  label: string;
  open: boolean;
  stage: Stage | null;
  onOpen: (id: string) => void;
  place?: boolean;
}) {
  const el = useCallback((node: HTMLButtonElement | null) => stage?.label(id, node), [stage, id]);
  return (
    <button
      ref={el}
      type="button"
      className="o3-name"
      data-tone={tone}
      data-state={sign}
      aria-label={label}
      aria-pressed={open}
      {...(place ? { 'data-place': id } : { 'data-desk': id })}
      onClick={() => onOpen(id)}
      onPointerEnter={() => stage?.point(id)}
      onPointerLeave={() => stage?.point('')}
      onFocus={() => stage?.point(id)}
      onBlur={() => stage?.point('')}
    >
      <svg viewBox="0 0 16 16" aria-hidden="true">
        {SIGN[sign]}
      </svg>
      <span>
        <b>{title}</b>
        <em>{word}</em>
        {line && <i>{line}</i>}
      </span>
    </button>
  );
}

function Fixed({ id, stage, className, children }: { id: string; stage: Stage | null; className: string; children: ReactNode }) {
  const el = useCallback((node: HTMLDivElement | null) => stage?.label(id, node), [stage, id]);
  return (
    <div ref={el} className={className}>
      {children}
    </div>
  );
}

export function OfficeScene({
  view,
  open,
  said,
  onOpen,
  onFlat,
  children,
}: {
  view: OfficeView;
  open: string;
  /** The last thing a desk answered you, shown over its head. */
  said: { desk: string; text: string } | null;
  onOpen: (id: string) => void;
  /** The browser cannot draw 3D: the list of staff takes over. */
  onFlat: () => void;
  children?: ReactNode;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [stage, setStage] = useState<Stage | null>(null);
  const [mode, setMode] = useState<Mode>('orbit');
  const calls = useRef({ onOpen, onFlat });
  calls.current = { onOpen, onFlat };

  useEffect(() => {
    let made: Stage | null = null;
    let gone = false;
    import('./office3d/stage')
      .then(({ Stage: Make }) => {
        if (gone || !host.current) return;
        made = new Make(host.current, { onPick: (id) => calls.current.onOpen(id), onHover: () => undefined, onMode: setMode });
        setStage(made);
      })
      .catch(() => !gone && calls.current.onFlat());
    return () => {
      gone = true;
      made?.dispose();
      setStage(null);
    };
  }, []);

  // The theme can change while the page is open; the colours are read again then.
  const [theme, setTheme] = useState(0);
  useEffect(() => {
    const again = () => setTheme((n) => n + 1);
    const system = window.matchMedia('(prefers-color-scheme: dark)');
    const root = host.current?.closest('.terminal');
    const watch = new MutationObserver(again);
    if (root) watch.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
    system.addEventListener('change', again);
    return () => {
      watch.disconnect();
      system.removeEventListener('change', again);
    };
  }, []);

  const seen = useRef<{ day: string; at: string; ids: Set<string> } | null>(null);
  useEffect(() => {
    if (!stage) return;
    stage.update(view);
    const last = seen.current;
    // A new day, or a jump back, is a new picture: nobody walks.
    const same = last !== null && last.day === view.day && last.at <= view.at;
    if (!same) stage.settle();
    stage.carry(newFolders(same ? last.ids : null, view.handoffs));
    seen.current = { day: view.day, at: view.at, ids: new Set(view.handoffs.map((h) => h.id)) };
  }, [stage, view, theme]);

  useEffect(() => {
    if (!stage || !host.current) return;
    const covered = host.current.getBoundingClientRect().right - (window.innerWidth - PANEL);
    stage.focus(open, window.innerWidth > 1000 ? Math.max(0, covered) : 0);
    stage.measure();
  }, [stage, open, said]);

  const waiting = view.you.decisions + view.you.stuck + view.you.yours.length;
  const walking = mode === 'walk';
  const name = { stage, onOpen };
  return (
    <div
      ref={host}
      className="o3"
      data-mode={mode}
      data-ready={stage !== null}
      role="group"
      aria-label="The office"
      tabIndex={walking ? 0 : -1}
      onKeyDown={(e) => {
        if (e.key === 'Escape' && walking && !open) stage?.leave();
        else if (!e.metaKey && !e.ctrlKey && !e.altKey && stage?.key(e.key, true)) e.preventDefault();
      }}
      onKeyUp={(e) => stage?.key(e.key, false)}
      onBlur={() => stage?.release()}
      onPointerDown={() => walking && host.current?.focus({ preventScroll: true })}
    >
      {!stage && <p className="o3-wait">Opening the office…</p>}
      <div className="o3-names" key={stage ? 'on' : 'off'}>
        <Name
          {...name}
          id="ceo"
          place
          title="You"
          tone={waiting ? 'caveat' : 'up'}
          sign={waiting ? 'waiting' : 'done'}
          word={waiting ? `${waiting} things for you` : 'Nothing waiting'}
          label={`You: ${view.you.decisions} decisions and ${view.you.stuck} stuck tasks`}
          open={open === 'ceo'}
        />
        {view.rooms.map((room) => {
          const area = ROOMS[room.id];
          const n = room.desks.length + room.open.length;
          return [
            ...room.desks.map((d) => {
              const { word, tone } = STATES[d.state];
              const line = d.state === 'working' ? d.line : [d.notes > 0 && 'Note left', d.today && 'Rule for today'].filter(Boolean).join(', ');
              return <Name key={d.name} {...name} id={d.name} title={d.title} tone={tone} sign={d.state} word={word} line={line} label={`${d.title}: ${word}. ${d.line}`} open={open === d.name} />;
            }),
            ...(area ? room.open : []).map((title, k) => (
              <Fixed key={title} stage={stage} id={`open:${deskAt(area, room.desks.length + k, n).join(',')}`} className="o3-empty">
                <b>{title}</b>
                <em>Open seat</em>
              </Fixed>
            )),
          ];
        })}
        <Name
          {...name}
          id="gate"
          place
          title="The gate"
          tone="none"
          sign="off"
          word={view.gate.length ? plural(view.gate.length, 'verdict') : 'Fixed rules, locked'}
          label="The gate"
          open={open === 'gate'}
        />
        {said && (
          <Fixed key={`said:${said.desk}`} stage={stage} id={`said:${said.desk}`} className="o3-said">
            <span>{said.text}</span>
          </Fixed>
        )}
      </div>

      {stage && (
        <div className="o3-tools" role="toolbar" aria-label="How you look at the office">
          <button type="button" aria-label="Whole office" onClick={() => stage.overview()}>
            <House size={15} /> <b>Whole office</b>
          </button>
          <button type="button" aria-label="From above" onClick={() => stage.above()}>
            <Square size={15} /> <b>From above</b>
          </button>
          <button
            type="button"
            aria-label={walking ? 'Stop walking' : 'Walk inside'}
            aria-pressed={walking}
            onClick={() => {
              if (walking) stage.leave();
              else {
                stage.enter();
                host.current?.focus({ preventScroll: true });
              }
            }}
          >
            <Footprints size={15} /> <b>{walking ? 'Stop walking' : 'Walk inside'}</b>
          </button>
          <span />
          <button type="button" aria-label="Turn left" title="Turn left" onClick={() => stage.turn(walking ? 0.5 : -0.55)}>
            <RotateCcw size={15} />
          </button>
          <button type="button" aria-label="Turn right" title="Turn right" onClick={() => stage.turn(walking ? -0.5 : 0.55)}>
            <RotateCw size={15} />
          </button>
          {!walking && (
            <>
              <button type="button" aria-label="Closer" title="Closer" onClick={() => stage.zoom(0.7)}>
                <Plus size={15} />
              </button>
              <button type="button" aria-label="Farther" title="Farther" onClick={() => stage.zoom(1.4)}>
                <Minus size={15} />
              </button>
            </>
          )}
          <button
            type="button"
            aria-label="Full screen"
            title="Full screen"
            onClick={() => {
              const all = host.current?.closest('.of');
              if (document.fullscreenElement) void document.exitFullscreen();
              else void all?.requestFullscreen?.().catch(() => undefined);
            }}
          >
            <Maximize size={15} />
          </button>
        </div>
      )}
      <div className="o3-hint">
        <p hidden={open !== '' && !walking}>
          {walking
            ? 'Walk with the arrow keys or W A S D, or click the floor. Drag to look around. Click anyone to go and talk. Esc to stop.'
            : 'Drag to turn, pinch to zoom, right-drag to move. Click anyone to talk with them, see their work or step in.'}
        </p>
        {children}
      </div>
    </div>
  );
}
