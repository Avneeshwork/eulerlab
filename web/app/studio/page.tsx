'use client';

/**
 * Where a film is drawn frame by frame (ADR-257). `film/render.py` opens this in a hidden
 * browser with the address of its own small server after the `#`; opened by hand it does nothing.
 */

import { useEffect, useRef, useState } from 'react';

import type { Reel } from '@/lib/film';

const HERE = /^http:\/\/127\.0\.0\.1:\d+\/[\w-]{20,}$/;

/**
 * The picture as plain bytes. Not a Blob: Chrome keeps every Blob in a store with a limit until
 * it next tidies up, and a detailed film ran out after about 1,390 frames (2026-12-27).
 */
function jpeg(canvas: HTMLCanvasElement): Uint8Array {
  const text = atob(canvas.toDataURL('image/jpeg', 0.94).split(',')[1]);
  const bytes = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i += 1) bytes[i] = text.charCodeAt(i);
  return bytes;
}

async function make(canvas: HTMLCanvasElement, desk: string, say: (text: string) => void): Promise<void> {
  const [{ filmOf }, reel] = await Promise.all([
    import('@/components/studio/flat'),
    fetch(`${desk}/reel`).then((r) => r.json() as Promise<Reel>),
  ]);
  const film = await filmOf(canvas, reel);
  const pics = reel.pictures || 1;
  const total = film.frames * pics;
  let sent: Promise<void> = Promise.resolve();
  for (let i = 0; i < total; i += 1) {
    film.draw(i / pics);
    const picture = jpeg(canvas);
    await sent;
    sent = fetch(`${desk}/frame/${i}`, { method: 'POST', body: picture }).then((r) => {
      if (!r.ok) throw new Error(`frame ${i} was refused`);
    });
    if (i % 60 === 0) say(`${i} of ${total}`);
  }
  await sent;
  say('Done');
}

export default function Studio() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const started = useRef(false);
  const [state, setState] = useState('');
  useEffect(() => {
    const desk = window.location.hash.slice(1);
    if (started.current || !canvas.current) return;
    started.current = true;
    if (!HERE.test(desk)) {
      setState('Films are made from AI, Content. There is nothing to do here.');
      return;
    }
    make(canvas.current, desk, setState).catch((e: unknown) => {
      setState(String(e));
      void fetch(`${desk}/error`, { method: 'POST', body: String(e) }).catch(() => undefined);
    });
  }, []);
  return (
    <main>
      <canvas ref={canvas} style={{ height: '90vh' }} />
      <p>{state}</p>
    </main>
  );
}
