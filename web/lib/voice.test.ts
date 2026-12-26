import assert from 'node:assert/strict';
import test from 'node:test';

import { hear, hush, PAUSE, pickVoice, pieces, placeOf, readAloud, sayable } from './voice.ts';
import type { Recognizer } from './voice.ts';

test('an answer is said, not spelled', () => {
  assert.equal(sayable('**Nifty** fell −0.96% to ₹25,280.40.'), 'Nifty fell minus 0.96% to 25,280.40 rupees.');
  assert.equal(sayable('FII sold ₹2,535 Cr\n- See [the note](https://x.in/a)\n- High-beta names, 9-15'), 'FII sold 2,535 crore rupees. See the note. High-beta names, 9-15');
  assert.equal(sayable('| Name | Move |\n|---|---|\n| TCS | -1.2% |').includes('---'), false);
  assert.equal(sayable('On 2026-12-24 it held.'), 'On 2026-12-24 it held.');
  assert.equal(sayable('Nifty 25\u202f280.4, \u20110.96\u00a0%'), 'Nifty 25280.4, minus 0.96%', 'as Groq writes them');
});

test('Hindi is said in Hindi, and read in sentences', () => {
  assert.equal(sayable('आपकी बुक्स में -₹4,527 हैं।'), 'आपकी बुक्स में माइनस 4,527 रुपये हैं।');
  assert.equal(sayable('FII ने ₹2,535 करोड़ बेचे\nऔर ₹3 लाख'), 'FII ने 2,535 करोड़ रुपये बेचे। और 3 लाख रुपये');
  assert.deepEqual(pieces('निफ्टी 25,280.40 पर बंद हुआ। आज छुट्टी है।'), ['निफ्टी 25,280.40 पर बंद हुआ।', 'आज छुट्टी है।']);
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
  assert.equal(pickVoice([...voices, { name: 'Rishi (Enhanced)', lang: 'en-IN', localService: true }])?.name, 'Rishi (Enhanced)', 'the fuller voice of the two');
  assert.equal(pickVoice(voices.slice(0, 2))?.name, 'Alex');
  assert.equal(pickVoice(voices.slice(0, 1)), undefined);
  assert.equal(pickVoice(voices, 'निफ्टी गिरा')?.name, 'Lekha', 'Hindi script needs a Hindi voice');
  assert.equal(pickVoice(voices, 'Nifty aaj gira')?.name, 'Rishi', 'Hindi in English letters does not');
  assert.equal(pickVoice(voices.slice(0, 3), 'निफ्टी गिरा'), undefined);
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
  assert.deepEqual(await placeOf(kind({ 'en-IN': 'available', 'hi-IN': 'downloadable' }), 'hi'), { where: 'download', lang: 'hi-IN' });
  assert.deepEqual(await placeOf(kind({ 'en-IN': 'available' }), 'hi'), { where: 'away', lang: 'hi-IN' }, 'never an English ear for Hindi');
});

test('a breath does not end a question, and a pause does', (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let ear: { onresult: (e: unknown) => void; continuous?: boolean } | undefined;
  let stops = 0;
  class Fake {
    constructor() {
      ear = this as unknown as typeof ear;
    }
    start() {}
    stop() {
      stops += 1;
    }
  }
  hear(Fake as unknown as Recognizer, { where: 'here', lang: 'hi-IN' }, () => {}, () => {});
  assert.equal(ear?.continuous, true);
  ear?.onresult({ results: [{ 0: { transcript: 'I want a stock that' } }] });
  t.mock.timers.tick(PAUSE - 1);
  ear?.onresult({ results: [{ 0: { transcript: 'I want a stock that pays' } }] });
  t.mock.timers.tick(PAUSE - 1);
  assert.equal(stops, 0);
  t.mock.timers.tick(1);
  assert.equal(stops, 1);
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

test('every piece of an answer is heard to its end, and the browser reads what the Mac cannot', async () => {
  const played: string[] = [];
  const spoken: { text: string; onend?: () => void }[] = [];
  let mac = 2;
  let stopAt = '';
  const kept = { fetch: globalThis.fetch, make: URL.createObjectURL, drop: URL.revokeObjectURL };
  URL.createObjectURL = () => 'blob:x';
  URL.revokeObjectURL = () => undefined;
  const fake = {
    window: {
      speechSynthesis: { getVoices: () => [{ name: 'Lekha', lang: 'hi-IN', localService: true }], speak: (w: { text: string }) => spoken.push(w), cancel: () => undefined },
    },
    SpeechSynthesisUtterance: class {
      text: string;
      constructor(text: string) {
        this.text = text;
      }
    },
    fetch: async (_: string, { body }: { body: string }) => {
      mac -= 1;
      return { status: mac >= 0 ? 200 : 204, blob: async () => (JSON.parse(body) as { text: string }).text };
    },
    Audio: class {
      onended?: () => void;
      onpause?: () => void;
      async play() {
        const now = String(played.length);
        played.push(now);
        if (now === stopAt) hush();
        else setTimeout(() => this.onended?.(), 1);
      }
      pause() {
        this.onpause?.();
      }
    },
  };
  Object.assign(globalThis, fake);
  try {
    assert.equal(await readAloud('निफ्टी गिरा। बैंक भी गिरे। आज छुट्टी है।'), true);
    assert.equal(played.length, 2, 'the Mac made two sounds');
    assert.deepEqual(spoken.map((w) => w.text), ['आज छुट्टी है।'], 'and the browser read the third');
    spoken[0].onend?.();

    [mac, stopAt] = [9, '2'];
    await readAloud('एक। दो। तीन।');
    assert.equal(played.length, 3, 'nothing more is heard after a stop');
    assert.equal(spoken.length, 1);

    fake.window.speechSynthesis.getVoices = () => [];
    [mac, stopAt] = [0, ''];
    assert.equal(await readAloud('एक।'), false, 'no voice at all is said, not passed over');
  } finally {
    globalThis.fetch = kept.fetch;
    [URL.createObjectURL, URL.revokeObjectURL] = [kept.make, kept.drop];
    Reflect.deleteProperty(globalThis, 'window');
  }
});
