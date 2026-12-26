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

import { canRecord, record } from '@/lib/ear';
import { placePopover } from '@/lib/placePopover';
import { readPref, writePref } from '@/lib/prefs';
import { hear, hush, install, isHindi, placeOf, readAloud, recognizer, setAloud, setTongue, spoke, tongue, useAloud, useReading, useTongue } from '@/lib/voice';
import type { Place } from '@/lib/voice';
import './voice.css';

/** They were told where the sound goes, and said yes. Kept in this browser. */
const AWAY = 'voice.away';
/** They were told that Groq writes down what they say, and said yes. */
const WRITTEN = 'voice.written';
/** The workbench could not write speech down, or they chose the browser's ear, on this visit. */
let browserEar = false;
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

type Step = 'idle' | 'opening' | 'ask' | 'writing' | 'away' | 'download' | 'fetching' | 'listening';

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
  const [own, setOwn] = useState(browserEar);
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

  /** Hear them in any language: recorded here, written down by the workbench. */
  const listen = async () => {
    const mine = ++turn.current;
    hush();
    setNote('');
    setStep('opening');
    const mic = await record(
      () => mine === turn.current && setStep('writing'),
      ({ words, problem, off }) => {
        if (gone.current || mine !== turn.current) return;
        setStep('idle');
        if (off) {
          browserEar = true;
          setOwn(true);
        }
        setNote(off ? `${problem} Until this page is reloaded the browser listens instead: choose the language beside the microphone.` : problem);
        if (!words) return;
        to.current.onWords(words);
        if (!to.current.onSaid) return;
        spoke();
        to.current.onSaid(words);
      },
    );
    if (gone.current || mine !== turn.current) return mic.cancel();
    ear.current = mic;
    setStep((now) => (now === 'opening' ? 'listening' : now));
    return undefined;
  };
  const useBrowser = () => {
    browserEar = true;
    setOwn(true);
    setStep('idle');
  };

  const press = async () => {
    if (step === 'listening') return ear.current?.stop();
    const mine = ++turn.current;
    if (step !== 'idle') {
      ear.current?.cancel();
      return setStep('idle');
    }
    if (note) return setNote('');
    if (!browserEar && canRecord()) return readPref(WRITTEN) === 'yes' ? listen() : setStep('ask');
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

  const label = step === 'listening' ? 'Stop listening' : !own ? 'Speak in English or Hindi' : speaks === 'hi' ? 'Speak in Hindi' : 'Speak in English';
  const other = speaks === 'hi' ? 'You speak Hindi. Press to speak English' : 'You speak English. Press to speak Hindi';
  return (
    <span className="vo" data-step={step}>
      <button ref={button} type="button" className="vo-mic" aria-label={label} title={label} aria-pressed={step === 'listening'} disabled={disabled} onClick={() => void press()}>
        {step === 'listening' ? <Square size={12} fill="currentColor" /> : <Mic size={15} />}
      </button>
      {own && (
        <button type="button" className="vo-tongue" aria-label={other} title={other} disabled={disabled || step !== 'idle'} onClick={() => setTongue(speaks === 'hi' ? 'en' : 'hi')}>
          {speaks === 'hi' ? 'हिं' : 'EN'}
        </button>
      )}
      {step === 'listening' && (
        <Card by={button.current} role="status">
          {own && speaks === 'hi' ? 'Listening for Hindi.' : 'Listening.'} {onSaid ? 'It is asked when you stop.' : 'Press again when you are done.'}
        </Card>
      )}
      {step === 'writing' && (
        <Card by={button.current} role="status">
          Writing down what you said…
        </Card>
      )}
      {step === 'ask' && (
        <Card by={button.current} role="dialog">
          <b>Speak English, Hindi or both</b>
          <span>What you say is sent to Groq to be written down. Your Groq account is set to keep nothing, and the sound is not saved here.</span>
          <span className="vo-row">
            <button
              type="button"
              className="tbtn sm go"
              onClick={() => {
                writePref(WRITTEN, 'yes');
                void listen();
              }}
            >
              Speak
            </button>
            <button type="button" className="tbtn sm" onClick={useBrowser}>
              Use the browser instead
            </button>
            <button type="button" className="tbtn sm" onClick={() => setStep('idle')}>
              Not now
            </button>
          </span>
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
    <button type="button" className="vo-read" onClick={() => (reading ? hush() : void readAloud(text).then((read) => setNone(!read)))}>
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
