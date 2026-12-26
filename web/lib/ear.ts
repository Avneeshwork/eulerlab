/**
 * Hearing a question in whatever language it is said (ADR-285). The sound is recorded here,
 * and the workbench has it written down (`/api/assistant/hear`). A browser's own ear
 * (`hear` in `voice.ts`) needs the language chosen first, and stays for when this cannot.
 */

import { PAUSE, WHY } from './voice.ts';

/** Nobody spoke for this long: stop, in milliseconds. */
export const NOBODY = 8_000;
/** A question ends here at the latest. */
export const LONGEST = 90_000;
const FAINTEST = 0.01;

/** Tells from loudness when a question has ended. `level` is 0 to 1, `at` in milliseconds. */
export function listener(began: number) {
  let floor = Infinity;
  let last = 0;
  return (level: number, at: number): 'go' | 'done' | 'nobody' => {
    // The quietest so far is the room itself. It creeps up, for a fan that starts later.
    floor = Math.min(level, floor * 1.002);
    if (level > Math.max(FAINTEST, floor * 3)) last = at;
    if (at - began > LONGEST) return last ? 'done' : 'nobody';
    if (last) return at - last > PAUSE ? 'done' : 'go';
    return at - began > NOBODY ? 'nobody' : 'go';
  };
}

export const canRecord = (): boolean =>
  typeof window !== 'undefined' && typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia);

export type Heard = { words: string; problem: string; off: boolean };

async function written(sound: Blob): Promise<Heard> {
  try {
    const response = await fetch('/api/assistant/hear', { method: 'POST', headers: { 'Content-Type': sound.type }, body: sound });
    const said = (await response.json()) as { ok?: boolean; words?: string; error?: string; off?: boolean };
    if (said.ok && said.words) return { words: said.words, problem: '', off: false };
    return { words: '', problem: said.error ?? `The workbench answered ${response.status}.`, off: said.off ?? true };
  } catch {
    return { words: '', problem: 'I could not reach the workbench. Check that it is running, then speak again.', off: false };
  }
}

/** Record one question. `onStop` is told when recording ends, `onEnd` what was said or why not. */
export async function record(onStop: () => void, onEnd: (heard: Heard) => void): Promise<{ stop: () => void; cancel: () => void }> {
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  } catch (error) {
    const none = error instanceof DOMException && error.name === 'NotFoundError';
    onEnd({ words: '', problem: WHY[none ? 'audio-capture' : 'not-allowed'], off: false });
    return { stop: () => undefined, cancel: () => undefined };
  }
  const kind = ['audio/webm;codecs=opus', 'audio/mp4'].find((k) => MediaRecorder.isTypeSupported(k));
  const tape = new MediaRecorder(stream, kind ? { mimeType: kind } : undefined);
  const sound: Blob[] = [];
  const room = new AudioContext();
  const meter = room.createAnalyser();
  room.createMediaStreamSource(stream).connect(meter);
  const wave = new Float32Array(meter.fftSize);
  const hears = listener(performance.now());
  let dropped = false;
  let nobody = false;
  const watch = setInterval(() => {
    meter.getFloatTimeDomainData(wave);
    const level = Math.sqrt(wave.reduce((sum, x) => sum + x * x, 0) / wave.length);
    const now = hears(level, performance.now());
    if (now === 'go') return;
    nobody = now === 'nobody';
    stop();
  }, 60);
  const stop = () => {
    if (tape.state !== 'inactive') tape.stop();
  };
  tape.ondataavailable = ({ data }) => sound.push(data);
  tape.onstop = () => {
    clearInterval(watch);
    stream.getTracks().forEach((track) => track.stop());
    void room.close();
    if (dropped) return;
    onStop();
    if (nobody) onEnd({ words: '', problem: WHY['no-speech'], off: false });
    else void written(new Blob(sound, { type: tape.mimeType })).then((heard) => dropped || onEnd(heard));
  };
  tape.start();
  return {
    stop,
    cancel: () => {
      dropped = true;
      stop();
    },
  };
}
