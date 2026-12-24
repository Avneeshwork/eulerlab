/**
 * The office (ADR-243): the first view of the AI page.
 *
 * One drawn floor with everyone in it (`OfficeScene.tsx`), from the records the agents
 * already keep; a phone gets the same staff as a list. Folders cross the floor when work
 * really changes hands. Click anyone to talk with them, see their work or step in; the
 * replay walks through a past day the same way.
 *
 * It is drawn from one answer (`/api/agents/office`), live or for a past moment, so the
 * picture and the records cannot disagree.
 */

'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowRight, Folder, OctagonX, Pause, Play, Radio, RotateCcw } from 'lucide-react';

import { agentsApi } from '@/lib/api';
import type { Handoff, OfficeControl, OfficeView as View } from '@/lib/api';
import { clock, dayBounds, newFolders, nextMark, place, plural, rupees } from '@/lib/office';
import { useOffice } from '@/lib/useOffice';
import { DeskPanel } from './DeskPanel';
import { OfficeDesk } from './OfficeDesk';
import { GatePanel, YourPanel } from './OfficePanels';
import { OfficeScene } from './OfficeScene';
import { Reason } from './Reason';
import './office.css';

/** How long a replay rests on each event. */
const STEP_MS = 900;
/** Folders in the air at once. More than this at one moment is a blur, and the list has them all. */
const IN_FLIGHT = 6;

/** One folder walking from desk to desk. It removes itself when it lands. */
function Flight({ folder, floor, onLand }: { folder: Handoff; floor: HTMLElement; onLand: (id: string) => void }) {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const from = floor.querySelector(`[data-desk="${folder.from}"] .of-art, [data-place="${folder.from}"]`);
    const to = floor.querySelector(`[data-desk="${folder.to}"] .of-art, [data-place="${folder.to}"]`);
    // On a phone the floor is not drawn, so there is nowhere to walk.
    const drawn = floor.getBoundingClientRect().width > 0;
    const el = ref.current;
    if (!from || !to || !el || !drawn || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      onLand(folder.id);
      return undefined;
    }
    const base = floor.getBoundingClientRect();
    const spot = (box: DOMRect) => `translate(${box.left + box.width / 2 - base.left - 12}px, ${box.top + box.height / 2 - base.top - 12}px)`;
    const walk = el.animate(
      [
        { transform: `${spot(from.getBoundingClientRect())} scale(0.6)`, opacity: 0 },
        { opacity: 1, offset: 0.12 },
        { opacity: 1, offset: 0.9 },
        { transform: `${spot(to.getBoundingClientRect())} scale(1)`, opacity: 0 },
      ],
      { duration: 1800, easing: 'cubic-bezier(0.45, 0, 0.3, 1)', fill: 'both' },
    );
    walk.onfinish = () => onLand(folder.id);
    return () => walk.cancel();
  }, [folder, floor, onLand]);
  return (
    <span ref={ref} className="of-flight" aria-hidden="true">
      <Folder size={22} />
    </span>
  );
}

/** The folders that appeared since the last frame of the same day. */
function useFlights(view: View | null) {
  const seen = useRef<{ day: string; ids: Set<string>; at: string } | null>(null);
  const [flying, setFlying] = useState<Handoff[]>([]);
  useEffect(() => {
    if (!view) return;
    const last = seen.current;
    // A new day, or a jump back, is a new picture: nothing walks.
    const known = last && last.day === view.day && last.at <= view.at ? last.ids : null;
    const fresh = newFolders(known, view.handoffs);
    seen.current = { day: view.day, at: view.at, ids: new Set(view.handoffs.map((h) => h.id)) };
    if (fresh.length > 0) setFlying((now) => [...now, ...fresh].slice(-IN_FLIGHT));
  }, [view]);
  const land = useCallback((id: string) => setFlying((now) => now.filter((f) => f.id !== id)), []);
  return { flying, land };
}

function Folders({
  view,
  titles,
  open,
  onRead,
  onDesk,
}: {
  view: View;
  titles: Map<string, string>;
  open: string;
  onRead: (id: string) => void;
  onDesk: (name: string) => void;
}) {
  const rows = [...view.handoffs].reverse();
  return (
    <section className="tpanel of-folders">
      <h3>
        Folders moved {view.replay ? 'that day' : 'today'} <span className="ai-count">{rows.length}</span>
      </h3>
      {rows.length === 0 && <p className="tfine">No work has changed hands yet.</p>}
      <ol>
        {rows.map((h) => (
          <li key={h.id} id={`folder-${h.id}`} data-open={open === h.id}>
            <button type="button" aria-expanded={open === h.id} onClick={() => onRead(open === h.id ? '' : h.id)}>
              <time dateTime={h.at}>{clock(h.at)}</time>
              <span className="of-route">
                {place(h.from, titles)} <ArrowRight size={12} /> {place(h.to, titles)}
                <em>{h.what}</em>
              </span>
              <b>{h.title}</b>
            </button>
            {open === h.id && (
              <div className="of-read">
                <p>{h.note || 'No note was written with this folder.'}</p>
                <span className="of-row">
                  {[h.from, h.to]
                    .filter((name, i, all) => titles.has(name) && all.indexOf(name) === i)
                    .map((name) => (
                      <button key={name} type="button" className="tbtn sm" onClick={() => onDesk(name)}>
                        Open {place(name, titles)}
                      </button>
                    ))}
                </span>
              </div>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Live, or a past day under a slider. */
function Clock({ view, at, setAt }: { view: View; at: string; setAt: (at: string) => void }) {
  const [playing, setPlaying] = useState(false);
  const [start, end] = dayBounds(view.day);
  const now = at ? new Date(at).getTime() : end;
  const next = at ? nextMark(view.marks, at) : '';
  // Step once the last moment has been drawn, so a slow answer is never skipped.
  useEffect(() => {
    if (!playing || !at) return undefined;
    if (!next) {
      setPlaying(false);
      return undefined;
    }
    const timer = window.setTimeout(() => setAt(next), STEP_MS);
    return () => window.clearTimeout(timer);
  }, [playing, at, next, setAt, view]);

  if (!at) {
    return (
      <button type="button" className="tbtn sm" onClick={() => setAt(new Date(Math.min(Date.now(), end)).toISOString())}>
        <RotateCcw size={14} /> Replay a day
      </button>
    );
  }
  return (
    <div className="of-replay">
      <input
        type="date"
        aria-label="Day to replay"
        value={view.day}
        max={new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10)}
        onChange={(e) => {
          if (!e.target.value) return;
          setPlaying(false);
          setAt(new Date(dayBounds(e.target.value)[1]).toISOString());
        }}
      />
      <button
        type="button"
        className="tbtn sm go"
        onClick={() => {
          // Playing from the last event starts the day again.
          if (!playing && !next) setAt(new Date(start).toISOString());
          setPlaying(!playing);
        }}
      >
        {playing ? <Pause size={14} /> : <Play size={14} />} {playing ? 'Pause' : 'Play'}
      </button>
      <span className="of-slider">
        <input
          type="range"
          aria-label="Time of day"
          aria-valuetext={clock(at)}
          min={start}
          max={end}
          step={60_000}
          value={now}
          onChange={(e) => {
            setPlaying(false);
            setAt(new Date(Number(e.target.value)).toISOString());
          }}
        />
        <span className="of-marks" aria-hidden="true">
          {view.marks.map((m, i) => (
            <i key={`${m}-${i}`} style={{ left: `${((new Date(m).getTime() - start) / (end - start)) * 100}%` }} />
          ))}
        </span>
      </span>
      <b className="of-time">{clock(at)}</b>
      <button
        type="button"
        className="tbtn sm"
        onClick={() => {
          setPlaying(false);
          setAt('');
        }}
      >
        <Radio size={14} /> Back to live
      </button>
    </div>
  );
}

export function OfficeView({ onDecisions, onTasks }: { onDecisions: () => void; onTasks: () => void }) {
  const [at, setAt] = useState('');
  const { view, lineUp, error, read } = useOffice(at);
  const { flying, land } = useFlights(view);
  const [desk, setDesk] = useState('');
  const [answer, setAnswer] = useState<{ desk: string; text: string } | null>(null);
  const [folder, setFolder] = useState('');
  const [stopping, setStopping] = useState(false);
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null);
  const [floor, setFloor] = useState<HTMLDivElement | null>(null);
  const titles = useMemo(
    () => new Map((view?.rooms ?? []).flatMap((r) => r.desks.map((d) => [d.name, d.title] as const))),
    [view],
  );

  const act = useCallback(
    async (what: OfficeControl): Promise<boolean> => {
      try {
        const r = await agentsApi.control(what);
        setSaid({ ok: r.ok, text: (r.ok ? r.said : r.error) ?? '' });
        read();
        return r.ok;
      } catch (e) {
        setSaid({ ok: false, text: String(e) });
        return false;
      }
    },
    [read],
  );
  const openDesk = (name: string) => {
    setSaid(null);
    if (name !== desk) setAnswer(null);
    setDesk(name);
  };
  const closeDesk = useCallback(() => {
    setDesk('');
    setAnswer(null);
  }, []);

  if (!view) {
    return (
      <section className="tsection">
        {error ? (
          <p className="tnote bad">The office could not be read: {error}</p>
        ) : (
          <p className="tempty">Opening the office…</p>
        )}
      </section>
    );
  }
  return (
    <section className="tsection of" data-replay={view.replay}>
      <header className="of-bar">
        <span className="of-now">
          <span className="tdot" data-tone={view.working ? 'brand' : undefined} data-live={view.working > 0 && !view.replay} />
          <b>{view.working ? `${view.working} at work` : 'Nobody at work'}</b>
          <span>
            {plural(view.runs, 'run')}, {plural(view.requests, 'model request')}, {rupees(view.inr)} {view.replay ? 'that day' : 'today'}
          </span>
        </span>
        <Clock view={view} at={at} setAt={setAt} />
        {!view.replay &&
          (view.stopped ? (
            <button type="button" className="tbtn sm ok" onClick={() => void act({ action: 'start_all' })}>
              <Play size={14} /> Open the office again
            </button>
          ) : (
            <button type="button" className="tbtn sm danger" onClick={() => setStopping(true)}>
              <OctagonX size={14} /> Stop all staff
            </button>
          ))}
      </header>

      {stopping && !view.stopped && !view.replay && (
        <div className="tpanel">
          <Reason
            ask="Why are you stopping everyone?"
            go="Stop all staff"
            danger
            onCancel={() => setStopping(false)}
            onGo={(reason) => void act({ action: 'stop_all', reason }).then((ok) => ok && setStopping(false))}
          >
            <p className="tfine">
              Every agent stops after its current step and none starts. Open paper books keep their own loss limits. Real
              money has its own kill switch on the Live &amp; Risk page.
            </p>
          </Reason>
        </div>
      )}
      {!lineUp && !at && <p className="tnote">The live line is down. The office is read every few seconds instead.</p>}
      {error && <p className="tnote bad">The office could not be read just now: {error}</p>}
      {said && !desk && (
        <p className={said.ok ? 'tnote of-said' : 'tnote bad'} role="status">
          {said.text}
        </p>
      )}
      {view.stopped && <p className="tnote bad">All staff are stopped: {view.stopped}</p>}
      {view.halted && <p className="tnote bad">The money guardian has halted the office: {view.halted}</p>}
      {view.nothing_ran && !view.stopped && !view.halted && (
        <p className="tnote">
          Nothing has run {view.replay ? 'that day' : 'today'}, though work was due. If the office should be open, turn the
          schedules on (docs/RUNBOOKS/agents-back-on.md).
        </p>
      )}

      <div className="of-floor" ref={setFloor}>
        <OfficeScene view={view} open={desk} said={answer} onOpen={openDesk} />
        {!view.replay && (
          <div className="of-hint">
            <p>Click anyone to talk with them, see their work or step in.</p>
            <button type="button" className="tbtn sm" onClick={() => openDesk('ceo')}>
              Tell everyone something
            </button>
          </div>
        )}
        {floor && flying.map((f) => <Flight key={f.id} folder={f} floor={floor} onLand={land} />)}
      </div>
      <div className="of-list">
        <section className="of-room">
          <h3>Your office</h3>
          <button type="button" className="tbtn" onClick={() => openDesk('ceo')}>
            {plural(view.you.decisions, 'decision')} and {plural(view.you.stuck, 'stuck task')} for you
          </button>
        </section>
        {view.rooms
          .filter((room) => room.desks.length > 0)
          .map((room) => (
            <section key={room.id} className="of-room">
              <h3>{room.title}</h3>
              {room.desks.map((d) => (
                <OfficeDesk key={d.name} desk={d} open={desk === d.name} onOpen={openDesk} />
              ))}
            </section>
          ))}
      </div>
      <Folders view={view} titles={titles} open={folder} onRead={setFolder} onDesk={openDesk} />

      {desk === 'ceo' && (
        <YourPanel view={view} said={said} act={act} onClose={closeDesk} onDecisions={onDecisions} onTasks={onTasks} />
      )}
      {desk === 'gate' && <GatePanel view={view} onClose={closeDesk} />}
      {titles.has(desk) && (
        <DeskPanel
          key={desk}
          name={desk}
          at={at}
          view={view}
          titles={titles}
          said={said}
          act={act}
          onAnswer={(text) => setAnswer({ desk, text })}
          onClose={closeDesk}
          onDecisions={onDecisions}
          onChanged={read}
        />
      )}
    </section>
  );
}
