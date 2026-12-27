/**
 * What every style of film shares (ADR-257): where things go in a Short and in a long video,
 * and everything written over the picture: the banner, the title, the captions.
 */

import { captionAt, captions, chapters, clamp, pop, smooth } from '@/lib/film';
import type { Caption, Reel } from '@/lib/film';
import { voiceOf } from '@/lib/speech';

export const FONT = '-apple-system, "SF Pro Display", Inter, "Segoe UI", sans-serif';
const BANNER = 'ONLY FOR EDUCATIONAL PURPOSE';
const GOLD = '#ffb52e';

/** A style of film: one picture for any frame number, in any order. */
export interface Picture {
  readonly frames: number;
  draw(frame: number): void;
  dispose(): void;
}

/** Places in pixels. `title` and `caption` start with their middle, then letter size and width. */
export type Sheet = {
  w: number; h: number; banner: number; title: [y: number, size: number, width: number, lines: number];
  caption: [y: number, size: number, width: number]; room: number; foot: number;
};
const SHORT: Sheet = { w: 1080, h: 1920, banner: 104, title: [218, 82, 940, 3], caption: [1620, 62, 1000], room: 29, foot: 1862 };
const LONG: Sheet = { w: 1920, h: 1080, banner: 60, title: [142, 66, 1700, 1], caption: [940, 54, 1640], room: 54, foot: 1040 };
export const sheetOf = (reel: Reel): Sheet => (reel.wide ? LONG : SHORT);

/** The colours of the words. `edge` draws round the letters, for words over a busy picture; `rim` does the same for the title. */
export type Look = { rim?: number; ink: string; shadow: string; edge: string; tile: string; tileInk: string; small: string };

/** Words broken into lines that fit `width` pixels. */
export function wrap(g: CanvasRenderingContext2D, text: string, width: number): string[] {
  const lines: string[] = [];
  let line = '';
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (line && g.measureText(next).width > width) {
      lines.push(line);
      line = word;
    } else line = next;
  }
  return line ? [...lines, line] : lines;
}

export class Words {
  private readonly lines: Caption[][];
  private readonly starts: { name: string; at: number }[];

  constructor(
    private readonly g: CanvasRenderingContext2D,
    private readonly reel: Reel,
    private readonly at: Sheet,
    private readonly look: Look,
  ) {
    this.lines = reel.shots.map((shot) => captions(shot.say, at.room));
    this.starts = reel.wide ? chapters(reel) : [];
  }

  /** `into` is the frame of the shot; `done` how much of the film has played; `line` colours its progress. */
  draw(index: number, into: number, long: number, done: number, line: string): void {
    const { g, reel, at, look } = this;
    const shot = reel.shots[index];
    const t = into / reel.fps;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillStyle = GOLD;
    g.fillRect(0, 0, at.w, at.banner);
    g.fillStyle = '#14182a';
    g.font = `800 ${at.banner * 0.385 + (reel.wide ? 7 : 0)}px ${FONT}`;
    g.fillText(BANNER, at.w / 2, at.banner / 2 + 2);
    g.fillStyle = 'rgba(8,6,30,0.45)';
    g.fillRect(0, at.banner, at.w, 8);
    g.fillStyle = line;
    g.fillRect(0, at.banner, at.w * done, 8);

    const opens = reel.wide && shot.chapter && shot.chapter !== reel.shots[index - 1]?.chapter;
    // A chapter's first shot carries its name, whatever the shot is called.
    const title = (opens && shot.chapter) || shot.title || (index === 0 && shot.scene !== 'nametag' ? reel.title : '');
    if (title) this.title(title, t, 1 - smooth(t, long - 0.2, long));

    const said = voiceOf(shot, reel.fps, reel.lead).part(into);
    const now = captionAt(this.lines[index], said);
    if (now && reel.captions) this.caption(now.caption.words, now.word, (said - now.caption.from) * long);

    const part = this.starts.findIndex((c) => c.name === shot.chapter);
    if (part >= 0) {
      g.font = `500 28px ${FONT}`;
      g.fillStyle = look.small;
      g.textAlign = 'left';
      g.fillText(`${part}  ${shot.chapter}`, 48, at.foot);
    }
  }

  private title(title: string, t: number, gone: number): void {
    const { g, at, look } = this;
    const [top, largest, room, most] = at.title;
    let size = largest;
    let lines: string[] = [];
    for (; size > 36; size -= 6) {
      g.font = `800 ${size}px ${FONT}`;
      lines = wrap(g, title, room);
      if (lines.length <= most && lines.every((line) => g.measureText(line).width <= room)) break;
    }
    g.save();
    g.fillStyle = look.ink;
    if (look.shadow) {
      g.shadowColor = look.shadow;
      g.shadowBlur = 22;
    }
    g.textAlign = 'left';
    let nth = 0;
    lines.forEach((line, i) => {
      let x = (at.w - g.measureText(line).width) / 2;
      for (const word of line.split(' ')) {
        // Each word springs up on its own, one just after the other.
        const wide = g.measureText(word).width;
        const up = pop(t, 0.12 + nth * 0.07, 0.4);
        g.save();
        g.globalAlpha = clamp(up) * gone;
        g.translate(x + wide / 2, top + i * size * 1.14 + (1 - up) * 46);
        g.scale(0.7 + 0.3 * up, 0.7 + 0.3 * up);
        if (look.rim) {
          g.lineJoin = 'round';
          g.lineWidth = look.rim;
          g.strokeStyle = look.edge;
          g.strokeText(word, -wide / 2, 0);
        }
        g.fillText(word, -wide / 2, 0);
        g.restore();
        x += g.measureText(`${word} `).width;
        nth += 1;
      }
    });
    g.restore();
  }

  private caption(words: string[], spoken: number, age: number): void {
    const { g, look } = this;
    const [middle, size, room] = this.at.caption;
    g.font = `800 ${size}px ${FONT}`;
    const space = g.measureText(' ').width;
    const rows: { word: string; i: number; w: number }[][] = [[]];
    let wide = 0;
    words.forEach((word, i) => {
      const w = g.measureText(word).width;
      if (wide && wide + space + w > room) {
        rows.push([]);
        wide = 0;
      }
      rows[rows.length - 1].push({ word, i, w });
      wide += (wide ? space : 0) + w;
    });
    // A new caption springs up; the word being said sits on a tile.
    const spring = 0.86 + 0.14 * pop(age, 0, 0.28);
    g.save();
    g.translate(this.at.w / 2, middle);
    g.scale(spring, spring);
    g.textAlign = 'left';
    g.lineJoin = 'round';
    g.lineWidth = 14;
    g.strokeStyle = look.edge || 'transparent';
    rows.forEach((row, r) => {
      let x = -(row.reduce((n, { w }) => n + w, 0) + space * (row.length - 1)) / 2;
      const y = (r - (rows.length - 1) / 2) * size * 1.3;
      for (const { word, i, w } of row) {
        if (i === spoken) {
          g.fillStyle = look.tile;
          g.beginPath();
          g.roundRect(x - size * 0.16, y - size * 0.62, w + size * 0.32, size * 1.2, size * 0.24);
          g.fill();
        } else if (look.edge) g.strokeText(word, x, y);
        g.fillStyle = i === spoken ? look.tileInk : look.ink;
        g.fillText(word, x, y);
        x += w + space;
      }
    });
    g.restore();
  }
}
