import assert from 'node:assert/strict';
import test from 'node:test';

import { hear, pickVoice, pieces, placeOf, sayable } from './voice.ts';
import type { Recognizer } from './voice.ts';

test('an answer is said, not spelled', () => {
  assert.equal(sayable('**Nifty** fell −0.96% to ₹25,280.40.'), 'Nifty fell minus 0.96% to 25,280.40 rupees.');
  assert.equal(sayable('FII sold ₹2,535 Cr\n- See [the note](https://x.in/a)\n- High-beta names, 9-15'), 'FII sold 2,535 crore rupees. See the note. High-beta names, 9-15');
  assert.equal(sayable('| Name | Move |\n|---|---|\n| TCS | -1.2% |').includes('---'), false);
  assert.equal(sayable('On 2026-12-24 it held.'), 'On 2026-12-24 it held.');
});

test('long answers are read in pieces, and none of the words is lost', () => {
  const text = `Nifty closed at 25,280.40 today. ${'It rose, then it fell, and it rose again '.repeat(12)}. Is that all? Yes`;
  const parts = pieces(text);
  assert.ok(parts.every((p) => p.length <= 220));
  assert.equal(parts[0], 'Nifty closed at 25,280.40 today.');
  assert.equal(parts.join(' ').replace(/\s+/g, ' '), text.replace(/\s+/g, ' ').trim());
});

test('only a voice on this computer reads, Indian English first', () => {
  const voices = [
    { name: 'Google UK', lang: 'en-GB', localService: false },
    { name: 'Alex', lang: 'en-US', localService: true },
    { name: 'Rishi', lang: 'en-IN', localService: true },
    { name: 'Lekha', lang: 'hi-IN', localService: true },
  ];
  assert.equal(pickVoice(voices)?.name, 'Rishi');
  assert.equal(pickVoice(voices.slice(0, 2))?.name, 'Alex');
  assert.equal(pickVoice(voices.slice(0, 1)), undefined);
});

const kind = (states: Record<string, string>): Recognizer => {
  class Fake {}
  return Object.assign(Fake, {
    available: async ({ langs, ...more }: { langs: string[]; quality?: string }) => (more.quality ? 'unavailable' : states[langs[0]] ?? 'unavailable'),
    install: async () => true,
  }) as unknown as Recognizer;
};

test('speech stays on this computer whenever the browser can keep it there', async () => {
  assert.deepEqual(await placeOf(kind({ 'en-IN': 'available' })), { where: 'here', lang: 'en-IN' });
  assert.deepEqual(await placeOf(kind({ 'en-US': 'available', 'en-IN': 'downloadable' })), { where: 'here', lang: 'en-US' });
  assert.deepEqual(await placeOf(kind({ 'en-IN': 'downloadable' })), { where: 'download', lang: 'en-IN' });
  assert.equal((await placeOf(kind({}))).where, 'away');
  assert.equal((await placeOf(class {} as unknown as Recognizer)).where, 'away', 'an older browser cannot say, so it is asked about');
  assert.equal((await placeOf(undefined)).where, 'none');
});

test('what was heard arrives as it is spoken, and once at the end', () => {
  type Ear = { onresult: (e: unknown) => void; onend: () => void; onerror: (e: unknown) => void; processLocally?: boolean };
  let ear: Ear | undefined;
  class Fake {
    constructor() {
      ear = this as unknown as Ear;
    }
    start() {}
    stop() {}
    abort() {}
  }
  const said: string[] = [];
  const ends: [string, string][] = [];
  const make = (where: 'here' | 'away') => hear(Fake as unknown as Recognizer, { where, lang: 'en-IN' }, (w) => said.push(w), (w, why) => ends.push([w, why]));
  make('here');
  assert.equal(ear?.processLocally, true);
  ear?.onresult({ results: [{ 0: { transcript: 'how is' } }] });
  ear?.onresult({ results: [{ 0: { transcript: 'how is' } }, { 0: { transcript: ' the market' } }] });
  ear?.onend();
  ear?.onend();
  assert.deepEqual(said, ['how is', 'how is the market']);
  assert.deepEqual(ends, [['how is the market', '']]);
  make('away');
  assert.equal(ear?.processLocally, undefined);
  ear?.onerror({ error: 'no-speech' });
  ear?.onend();
  assert.match(ends[1][1], /Nothing was heard/);
});
