'use client';

/**
 * The video of a script (ADR-257), flat or 3D: plan the shots, watch them, change what each shows,
 * say each line in your own voice, and save the video on this computer. Nothing is posted.
 */

import { Clapperboard, Mic, Pause, Play, Square, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import type { Picture } from '@/components/studio/over';
import { agentsApi, filmApi } from '@/lib/api';
import type { ContentDraft, FilmResponse } from '@/lib/api';
import { ALL_SCENES, GESTURES, OWN_SCENES, SCENES, SHAPES, STYLES, pasted, plainScene, shotAt, total } from '@/lib/film';
import type { Direction, Gesture, Reel, ReelShot, Scene, Shape, Style } from '@/lib/film';

import './film.css';

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
const startOf = (reel: Reel, shot: number) => reel.shots.slice(0, shot).reduce((n, s) => n + s.frames, 0);
const why = (e: unknown) => (e instanceof Error ? e.message : String(e));

function Preview({ draft, reel, shot, onShot }: { draft: string; reel: Reel; shot: number; onShot: (i: number) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const film = useRef<Picture | null>(null);
  const sound = useRef<HTMLAudioElement | null>(null);
  const at = useRef(0);
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState('');
  const frames = total(reel);

  const show = useCallback((n: number) => {
    at.current = n;
    setFrame(Math.floor(n));
    film.current?.draw(Math.floor(n));
  }, []);

  useEffect(() => {
    let live = true;
    setPlaying(false);
    import('@/components/studio/flat')
      .then(({ filmOf }) => (live && canvas.current ? filmOf(canvas.current, reel, 0.5) : null))
      .then((made) => {
        if (!live || !made) return made?.dispose();
        film.current = made;
        show(Math.min(at.current, total(reel) - 1));
      })
      .catch((e: unknown) => live && setError(`This browser cannot draw the video: ${why(e)}`));
    return () => {
      live = false;
      film.current?.dispose();
      film.current = null;
    };
  }, [reel, show]);

  // Picking a shot in the list shows it far enough in for its object to have arrived.
  useEffect(() => {
    if (!playing && shotAt(reel, Math.floor(at.current)).index !== shot) {
      show(startOf(reel, shot) + Math.floor(reel.shots[shot].frames * 0.6));
    }
  }, [shot, reel, playing, show]);

  useEffect(() => {
    if (!playing) return;
    let id = 0;
    let last = performance.now();
    let voiced = -1;
    const step = (now: number) => {
      const next = at.current + ((now - last) / 1000) * reel.fps;
      last = now;
      if (next >= frames) {
        show(0);
        onShot(0);
        setPlaying(false);
        return;
      }
      show(next);
      const { index, into } = shotAt(reel, Math.floor(next));
      const wait = into / reel.fps - reel.lead;
      if (index !== voiced && wait >= 0) {
        voiced = index;
        onShot(index);
        sound.current?.pause();
        if (reel.shots[index].take) {
          const voice = new Audio(filmApi.takeUrl(draft, index + 1, reel.shots[index].take));
          sound.current = voice;
          voice.currentTime = wait;
          voice.play().catch(() => undefined);
        }
      }
      id = requestAnimationFrame(step);
    };
    id = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(id);
      sound.current?.pause();
    };
  }, [playing, reel, frames, draft, show, onShot]);

  return (
    <div className="fm-preview">
      <canvas key={`${reel.style}-${reel.captions}`} data-wide={reel.wide} ref={canvas} aria-label="Preview of the video" />
      {error && <p className="tnote bad">{error}</p>}
      <div className="fm-bar">
        <button type="button" className="tbtn sm" aria-label={playing ? 'Pause' : 'Play'} onClick={() => setPlaying(!playing)}>
          {playing ? <Pause size={14} /> : <Play size={14} />}
        </button>
        <input
          type="range"
          aria-label="Place in the video"
          min={0}
          max={frames - 1}
          value={frame}
          onChange={(e) => {
            setPlaying(false);
            const n = Number(e.target.value);
            show(n);
            onShot(shotAt(reel, n).index);
          }}
        />
        <span className="tfine">
          {clock(frame / reel.fps)} / {clock(frames / reel.fps)}
        </span>
      </div>
    </div>
  );
}

/** Records one line at a time. The microphone is let go after every take. */
function Recorder({ draft, number, shot, onKept }: { draft: string; number: number; shot: ReelShot; onKept: () => void }) {
  const [state, setState] = useState<'ready' | 'on' | 'saving'>('ready');
  const [error, setError] = useState('');
  const recorder = useRef<MediaRecorder | null>(null);
  const gone = useRef(false);
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      if (recorder.current?.state === 'recording') recorder.current.stop();
    };
  }, []);

  const start = async () => {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true } });
      if (gone.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const parts: Blob[] = [];
      const tape = new MediaRecorder(stream);
      recorder.current = tape;
      tape.ondataavailable = (e) => parts.push(e.data);
      tape.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        if (gone.current) return;
        setState('saving');
        filmApi
          .record(draft, number, new Blob(parts, { type: tape.mimeType }))
          .then((r) => (r.ok ? onKept() : setError(r.error ?? 'It was not kept')))
          .catch((e: unknown) => setError(why(e)))
          .finally(() => setState('ready'));
      };
      tape.start();
      setState('on');
    } catch (e: unknown) {
      setError(`The microphone could not be used: ${why(e)}`);
    }
  };
  return (
    <div className="fm-voice">
      {state === 'on' ? (
        <button type="button" className="tbtn go" onClick={() => recorder.current?.stop()}>
          <Square size={14} /> Stop
        </button>
      ) : (
        <button type="button" className="tbtn" disabled={state === 'saving'} onClick={() => void start()}>
          <Mic size={14} /> {state === 'saving' ? 'Saving…' : shot.voiced ? 'Record it again' : 'Record this line'}
        </button>
      )}
      {shot.voiced && state === 'ready' && (
        <>
          <audio controls preload="none" src={filmApi.takeUrl(draft, number, shot.take)} />
          <button
            type="button"
            className="tbtn sm"
            aria-label="Remove this take"
            onClick={() =>
              void filmApi
                .removeTake(draft, number)
                .then(onKept)
                .catch((e: unknown) => setError(why(e)))
            }
          >
            <Trash2 size={14} />
          </button>
        </>
      )}
      {error && <p className="tnote bad">{error}</p>}
    </div>
  );
}

/** One of a few, all of them on show. */
export function Choice<T extends string>({ label, value, among, disabled, onPick }: { label: string; value: T; among: Record<T, string>; disabled?: boolean; onPick: (v: T) => void }) {
  return (
    <div className="fm-style" role="group" aria-label={label}>
      {(Object.entries(among) as [T, string][]).map(([id, name]) => (
        <button key={id} type="button" className="tbtn sm" aria-pressed={value === id} disabled={disabled} onClick={() => value !== id && onPick(id)}>
          {name}
        </button>
      ))}
    </div>
  );
}

function Pick<T extends string>({ label, value, among, onPick }: { label: string; value: T; among: Partial<Record<T, string>>; onPick: (v: T) => void }) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onPick(e.target.value as T)}>
        {(Object.entries(among) as [T, string][]).map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

const directionOf = ({ scene, gesture, shape, title, labels }: Direction): Direction => ({ scene, gesture, shape, title, labels });

function ShotForm({ shot, his, onSave }: { shot: ReelShot; /** The creator plays it, who has scenes of his own. */ his: boolean; onSave: (d: Direction) => Promise<void> }) {
  const [d, setD] = useState<Direction>(() => directionOf(shot));
  const [labels, setLabels] = useState(shot.labels.join(', '));
  const now = { ...d, labels: labels.split(',').map((l) => l.trim()).filter(Boolean) };
  const changed = JSON.stringify(now) !== JSON.stringify(directionOf(shot));
  return (
    <form
      className="fm-form"
      onSubmit={(e) => {
        e.preventDefault();
        void onSave(now);
      }}
    >
      <Pick<Scene> label="On screen" value={his ? d.scene : plainScene(d.scene)} among={his ? ALL_SCENES : SCENES} onPick={(scene) => setD({ ...d, scene })} />
      <Pick<Gesture> label="Host" value={d.gesture} among={GESTURES} onPick={(gesture) => setD({ ...d, gesture })} />
      {d.scene === 'chart' && <Pick<Shape> label="Prices" value={d.shape} among={SHAPES} onPick={(shape) => setD({ ...d, shape })} />}
      <label className="wide">
        Title
        <input value={d.title} maxLength={44} onChange={(e) => setD({ ...d, title: e.target.value })} />
      </label>
      {['bars', 'coins', 'scales', 'board', 'crowd', ...Object.keys(OWN_SCENES)].includes(d.scene) && (
        <label className="wide">
          Labels, with commas between
          <input value={labels} maxLength={110} onChange={(e) => setLabels(e.target.value)} />
        </label>
      )}
      {changed && (
        <button type="submit" className="tbtn sm">
          Save this shot
        </button>
      )}
    </form>
  );
}

export function FilmDesk({ draft, unsaved }: { draft: ContentDraft; unsaved: boolean }) {
  const [film, setFilm] = useState<FilmResponse | null>(null);
  const [error, setError] = useState('');
  const [planning, setPlanning] = useState(false);
  const [shot, setShot] = useState(0);
  const [style, setStyle] = useState<Style>(draft.style || 'flat');

  const read = useCallback(
    () =>
      filmApi
        .read(draft.id)
        .then((r) => {
          setFilm(r);
          return r;
        })
        .catch((e: unknown) => {
          setError(why(e));
          return null;
        }),
    [draft.id],
  );
  useEffect(() => {
    void read();
  }, [read, draft.text]);
  const running = film?.job?.running ?? false;
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => void read(), 1500);
    return () => clearInterval(id);
  }, [running, read]);

  // The preview is built from this, so it must stay the same object while nothing changed.
  const key = film?.reel ? JSON.stringify(film.reel) : '';
  const reel = useMemo(() => (key ? (JSON.parse(key) as Reel) : null), [key]);

  const act = async (work: () => Promise<{ ok: boolean; error?: string }>) => {
    setError('');
    try {
      const r = await work();
      if (!r.ok) setError(r.error ?? 'It did not work');
    } catch (e: unknown) {
      setError(why(e));
    }
    await read();
  };
  const plan = async () => {
    setPlanning(true);
    await act(async () => {
      const started = await agentsApi.run('content', { film: draft.id, ...(film?.reel ? {} : { style }) });
      if (!started.ok) return started;
      for (let i = 0; i < 240; i += 1) {
        await new Promise((r) => setTimeout(r, 1000));
        const now = await agentsApi.content();
        if (now.running) continue;
        return now.last?.status === 'ok' ? { ok: true } : { ok: false, error: now.last?.summary };
      }
      return { ok: false, error: 'It is still planning. Come back in a minute.' };
    });
    setShot(0);
    setPlanning(false);
  };

  if (!film) return error ? <p className="tnote bad">{error}</p> : null;
  const ready = reel && !film.stale && !film.refused;
  const at = reel ? Math.min(shot, reel.shots.length - 1) : 0;
  const now = reel?.shots[at];
  const voiced = reel?.shots.filter((s) => s.voiced).length ?? 0;
  const mac = reel?.shots.filter((s) => s.take && !s.voiced).length ?? 0;
  const parts = reel?.wide ? pasted(reel) : [];
  const newest = film.videos[film.videos.length - 1];
  return (
    <section className="fm" aria-label="Video">
      <header>
        <h4>
          <Clapperboard size={16} /> Video
        </h4>
        <p className="tfine">
          {film.refused
            ? `This cannot become a video: ${film.refused}.`
            : unsaved
              ? 'Save your edit first, then plan the shots.'
              : !reel
                ? 'Pick a style. The agent picks a scene for each line; you can change any of them, and say the lines yourself.'
                : film.stale
                  ? 'The script has changed since these shots were planned. Takes of lines you did not change are kept.'
                  : `${reel.shots.length} shots, ${voiced} in your voice. Only the written words are checked, not what you say.`}
        </p>
        {!film.refused && !unsaved && (
          <button type="button" className={reel && !film.stale ? 'tbtn sm' : 'tbtn go'} disabled={planning || running} onClick={() => void plan()}>
            {planning ? 'Planning the shots…' : reel ? 'Plan the shots again' : 'Make a video'}
          </button>
        )}
        {!film.refused && !unsaved && (
          <Choice<Style>
            label="Style of the video"
            value={ready ? reel.style : style}
            among={STYLES}
            disabled={running || planning}
            onPick={(id) => (ready ? void act(() => filmApi.style(draft.id, { style: id })) : setStyle(id))}
          />
        )}
        {ready && !film.refused && !unsaved && (
          <Choice<'on' | 'off'>
            label="Subtitles"
            value={reel.captions ? 'on' : 'off'}
            among={{ on: 'Subtitles', off: 'No subtitles' }}
            disabled={running || planning}
            onPick={(id) => void act(() => filmApi.style(draft.id, { captions: id === 'on' }))}
          />
        )}
      </header>
      {ready && now && (
        <div className="fm-body" data-wide={reel.wide}>
          <Preview draft={draft.id} reel={reel} shot={at} onShot={setShot} />
          <div className="fm-side">
            <ol className="fm-shots">
              {reel.shots.map((s, i) => (
                <li key={i}>
                  {reel.wide && s.chapter && s.chapter !== reel.shots[i - 1]?.chapter && <h5>{s.chapter}</h5>}
                  <button type="button" aria-current={i === at} onClick={() => setShot(i)}>
                    <b>{i + 1}</b>
                    <span>{ALL_SCENES[reel.style === 'creator' ? s.scene : plainScene(s.scene)]}</span>
                    <i data-voiced={s.voiced}>{s.voiced ? 'Your voice' : s.take ? 'Mac voice' : 'No voice yet'}</i>
                  </button>
                </li>
              ))}
            </ol>
            <blockquote>{now.say}</blockquote>
            <Recorder
              key={`voice-${at}`}
              draft={draft.id}
              number={at + 1}
              shot={now}
              onKept={() =>
                void read().then((r) => {
                  // On to the next line that still needs you, once this one has a take.
                  if (!r?.reel?.shots[at]?.voiced) return;
                  const next = r.reel.shots.findIndex((s, i) => i > at && !s.voiced);
                  if (next > 0) setShot(next);
                })
              }
            />
            <ShotForm
              his={reel.style === 'creator'}
              key={`${at}-${JSON.stringify(directionOf(now))}`}
              shot={now}
              onSave={(d) => act(() => filmApi.shots(draft.id, reel.shots.map((s, i) => (i === at ? d : directionOf(s)))))}
            />
          </div>
        </div>
      )}
      {ready && (
        <div className="fm-make">
          {running && film.job ? (
            <>
              <progress max={film.job.total || 1} value={film.job.done} />
              <span className="tfine">Making the video: {Math.round((100 * film.job.done) / (film.job.total || 1))}%</span>
              <button type="button" className="tbtn sm" onClick={() => void act(() => filmApi.stop(draft.id))}>
                Stop
              </button>
            </>
          ) : (
            <button type="button" className="tbtn go" disabled={film.busy || planning} onClick={() => void act(() => filmApi.make(draft.id))}>
              {film.busy ? 'Another video is being made' : mac ? 'Save a draft video' : voiced ? 'Save the video' : 'Save the video without a voice'}
            </button>
          )}
          {!running && <span className="tfine">Takes about {Math.max(1, Math.round(total(reel) / reel.fps / 60))} min on this Mac.</span>}
          {!running && mac > 0 && (
            <span className="tfine">
              {mac} {mac === 1 ? 'line is' : 'lines are'} in the Mac&apos;s voice. Apple allows that for your own use only, so record {mac === 1 ? 'it' : 'them'} before you publish.
            </span>
          )}
          {!running && film.job?.error && <span className="ct-bad">It was not made: {film.job.error}</span>}
        </div>
      )}
      {ready && parts.length > 0 && (
        <details className="fm-parts">
          <summary>Chapters for the YouTube description</summary>
          <pre>{parts.map((c) => `${clock(c.at)} ${c.name}`).join('\n')}</pre>
        </details>
      )}
      {error && <p className="tnote bad">{error}</p>}
      {newest && !running && (
        <details className="fm-done" open={film.job?.path === newest.path}>
          <summary>
            {newest.name}, {newest.mb} MB
          </summary>
          <video data-wide={reel?.wide} controls preload="metadata" src={filmApi.videoUrl(draft.id, newest.name)} />
          <p className="tfine">Saved as {newest.path}</p>
        </details>
      )}
    </section>
  );
}
