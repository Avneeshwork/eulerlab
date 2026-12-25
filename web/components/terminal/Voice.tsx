/**
 * The microphone beside every box where a desk is asked something, and the buttons that
 * read its answers aloud (ADR-258). What the browser can and cannot keep on this computer
 * is in `lib/voice.ts`; this shows it, and asks before any sound leaves.
 */

'use client';

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Mic, Square, Volume2, VolumeX } from 'lucide-react';

import { placePopover } from '@/lib/placePopover';
import { readPref, writePref } from '@/lib/prefs';
import { hear, hush, install, isHindi, placeOf, readAloud, recognizer, setAloud, setTongue, spoke, tongue, useAloud, useReading, useTongue } from '@/lib/voice';
import type { Place } from '@/lib/voice';
import './voice.css';

/** They were told where the sound goes, and said yes. Kept in this browser. */
const AWAY = 'voice.away';
/** They chose the language pack. Chrome wants `install` called again, though it holds the pack. */
const PACK = 'voice.pack';
/** One pack a language. */
const packOf = (lang: string) => (lang.startsWith('hi') ? `${PACK}.hi` : PACK);
const noVoice = (text: string) => `This computer has no ${isHindi(text) ? 'Hindi' : 'English'} voice of its own. On a Mac, add one in System Settings, Accessibility, Spoken Content.`;

function maker(): string {
  const agent = navigator.userAgent;
  if (/Edg\//.test(agent)) return 'Microsoft';
  if (/Chrome\//.test(agent)) return 'Google';
  return /Safari\//.test(agent) ? 'Apple' : 'the company that makes this browser';
}

/** A card over the page, beside the microphone: the desk cuts off what leaves its edges. */
function Card({ by, role, children }: { by: HTMLElement | null; role: string; children: ReactNode }) {
  const card = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const put = () => {
      if (!by || !card.current) return;
      const { width, height } = card.current.getBoundingClientRect();
      const { top, left } = placePopover(by.getBoundingClientRect(), { width, height }, { width: document.documentElement.clientWidth, height: window.innerHeight });
      Object.assign(card.current.style, { top: `${top}px`, left: `${left}px` });
    };
    put();
    window.addEventListener('scroll', put, true);
    window.addEventListener('resize', put);
    return () => {
      window.removeEventListener('scroll', put, true);
      window.removeEventListener('resize', put);
    };
  });
  const over = by?.closest('.terminal');
  if (!over) return null;
  return createPortal(
    <div ref={card} className="vo-card" role={role}>
      {children}
    </div>,
    over,
  );
}

type Step = 'idle' | 'opening' | 'away' | 'download' | 'fetching' | 'listening';

export function MicButton({
  onWords,
  onSaid,
  disabled,
}: {
  /** Everything heard so far, as it is spoken: it goes into the box. */
  onWords: (words: string) => void;
  /** Once, when they stop speaking. Left out where the words are for them to look over first. */
  onSaid?: (words: string) => void;
  disabled?: boolean;
}) {
  const [step, setStep] = useState<Step>('idle');
  const [note, setNote] = useState('');
  const place = useRef<Place>({ where: 'none', lang: '' });
  const ear = useRef<ReturnType<typeof hear> | null>(null);
  const to = useRef({ onWords, onSaid });
  to.current = { onWords, onSaid };
  const gone = useRef(false);
  /** Moves on with every press, so an answer that comes after they gave up starts nothing. */
  const turn = useRef(0);
  const button = useRef<HTMLButtonElement>(null);
  const speaks = useTongue();
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      ear.current?.cancel();
    };
  }, []);

  const start = () => {
    const kind = recognizer();
    if (!kind || gone.current) return;
    hush(); // or it would hear the answer being read
    setNote('');
    try {
      ear.current = hear(
        kind,
        place.current,
        (words) => to.current.onWords(words),
        (words, problem) => {
          setStep('idle');
          setNote(problem);
          if (!words || !to.current.onSaid) return;
          spoke();
          to.current.onSaid(words);
        },
      );
      setStep('listening');
    } catch (error) {
      setStep('idle');
      setNote(`The browser would not listen (${error instanceof Error ? error.message : String(error)}).`);
    }
  };

  const press = async () => {
    if (step === 'listening') return ear.current?.stop();
    const mine = ++turn.current;
    if (step !== 'idle') return setStep('idle');
    if (note) return setNote('');
    setStep('opening');
    place.current = await placeOf(recognizer(), tongue());
    if (gone.current || mine !== turn.current) return undefined;
    const { where } = place.current;
    if (where === 'here' || (where === 'away' && readPref(AWAY) === 'yes')) return start();
    if (where === 'download' && readPref(packOf(place.current.lang)) === 'yes') return download();
    setStep(where === 'none' ? 'idle' : where);
    if (where === 'none') setNote('This browser cannot turn speech into words. Chrome and Safari can.');
    return undefined;
  };

  const download = async () => {
    const mine = ++turn.current;
    setStep('fetching');
    const kind = recognizer();
    const done = kind ? await install(kind, place.current.lang) : false;
    if (gone.current || mine !== turn.current) return;
    if (done) {
      writePref(packOf(place.current.lang), 'yes');
      place.current = { ...place.current, where: 'here' };
      start();
    } else {
      place.current = { ...place.current, where: 'away' };
      setStep('away');
    }
  };

  const label = step === 'listening' ? 'Stop listening' : speaks === 'hi' ? 'Speak in Hindi' : 'Speak in English';
  const other = speaks === 'hi' ? 'You speak Hindi. Press to speak English' : 'You speak English. Press to speak Hindi';
  return (
    <span className="vo" data-step={step}>
      <button ref={button} type="button" className="vo-mic" aria-label={label} title={label} aria-pressed={step === 'listening'} disabled={disabled} onClick={() => void press()}>
        {step === 'listening' ? <Square size={12} fill="currentColor" /> : <Mic size={15} />}
      </button>
      <button type="button" className="vo-tongue" aria-label={other} title={other} disabled={disabled || step !== 'idle'} onClick={() => setTongue(speaks === 'hi' ? 'en' : 'hi')}>
        {speaks === 'hi' ? 'हिं' : 'EN'}
      </button>
      {step === 'listening' && (
        <Card by={button.current} role="status">
          {speaks === 'hi' ? 'Listening for Hindi.' : 'Listening.'} {onSaid ? 'It is asked when you stop.' : 'Press again when you are done.'}
        </Card>
      )}
      {(step === 'away' || step === 'download' || step === 'fetching') && (
        <Card by={button.current} role="dialog">
          {step === 'away' && (
            <>
              <b>Your voice would leave this computer</b>
              <span>
                This browser cannot turn speech into words here. It may send the sound of what you say to {maker()}, only while you speak. Typing sends no sound.
              </span>
            </>
          )}
          {step === 'download' && (
            <>
              <b>Keep your voice on this computer</b>
              <span>This browser can turn speech into words here, after it downloads one {speaks === 'hi' ? 'Hindi' : 'English'} language pack.</span>
            </>
          )}
          {step === 'fetching' && <span>Getting the language pack ready. The first time can take a minute.</span>}
          <span className="vo-row">
            {step !== 'fetching' && (
              <button
                type="button"
                className="tbtn sm go"
                onClick={() => {
                  if (step === 'download') return void download();
                  writePref(AWAY, 'yes');
                  return start();
                }}
              >
                {step === 'download' ? 'Download and speak' : 'Speak anyway'}
              </button>
            )}
            <button type="button" className="tbtn sm" onClick={() => void press()}>
              Not now
            </button>
          </span>
        </Card>
      )}
      {note && (
        <Card by={button.current} role="alert">
          {note}
        </Card>
      )}
    </span>
  );
}

/** Reads one answer, or stops it. */
export function ReadButton({ text }: { text: string }) {
  const reading = useReading() === text;
  const [none, setNone] = useState(false);
  return (
    <button type="button" className="vo-read" onClick={() => (reading ? hush() : setNone(!readAloud(text)))}>
      {reading ? <Square size={11} fill="currentColor" /> : <Volume2 size={13} />}
      {none ? noVoice(text) : reading ? 'Stop reading' : 'Read aloud'}
    </button>
  );
}

/** Whether every answer is read aloud, on every desk. */
export function AloudButton() {
  const aloud = useAloud();
  const label = aloud ? 'Answers are read aloud. Turn that off' : 'Read every answer aloud';
  return (
    <button type="button" className="vo-aloud" aria-label={label} title={label} aria-pressed={aloud} onClick={() => setAloud(!aloud)}>
      {aloud ? <Volume2 size={15} /> : <VolumeX size={15} />}
    </button>
  );
}
