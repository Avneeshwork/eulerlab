/**
 * The drawn films (ADR-257): one idea to a screen, acted out by one hero, who walks the
 * price line, throws the dice and turns the gears. `skins.ts` says who plays the hero and
 * where. The seconds match `film/sound.py`, as the 3D objects' do.
 */

import { dice as seeded } from '@/lib/dice';
import { candles, clamp, mix, plainReel, pop, shotAt, smooth, total } from '@/lib/film';
import type { PlainReel, PlainScene, PlainShot, Reel, Style } from '@/lib/film';
import { chatter, voiceOf } from '@/lib/speech';

import { bones, handOf, headOf, hero, stand } from './hero';
import type { Hero, Life, Spot } from './hero';
import { FONT, Words, sheetOf, wrap } from './over';
import type { Picture } from './over';
import { Backdrop } from './places';
import { C, SKINS, wear } from './skins';
import type { Skin } from './skins';

const solid = (style: Style): style is '3d' | 'creator' => style === '3d' || style === 'creator';

/** The ground every scene stands on. The middle of the stage is 0, 0 and y goes down. */
const G = 300;
const TINT: Record<PlainScene, string> = {
  presenter: '#e3ecff', chart: '#e3ecff', bars: '#fff1d2', coins: '#fff1d2', dice: '#ddf5ea', scales: '#e3ecff', board: '#ddf5ea', calendar: '#ffe5e3', search: '#e3ecff', warning: '#ffe5e3', gears: '#fff1d2', crowd: '#ddf5ea',
};

/** One moment of a shot. `k` spreads things out sideways where the picture is wide. */
type Now = { g: CanvasRenderingContext2D; shot: PlainShot; t: number; long: number; time: number; life: Life; k: number };
/** `who` is the hero at that moment; `back` is drawn behind them and `front` before them. */
type Act = { who: (n: Now) => Hero; back: (n: Now, h: Hero) => void; front?: (n: Now, h: Hero) => void };

function shape(g: CanvasRenderingContext2D, fill: string | null, path: () => void, width = 7, stroke = fill ? C.ink : C.line): void {
  g.lineWidth = width;
  g.lineCap = 'round';
  g.lineJoin = 'round';
  g.strokeStyle = stroke;
  g.beginPath();
  path();
  if (fill) {
    g.save();
    if (C.shade && width) {
      g.shadowColor = C.shade;
      g.shadowBlur = 16;
      g.shadowOffsetY = 7;
    }
    g.fillStyle = fill;
    g.fill();
    g.restore();
  }
  if (width) g.stroke();
}
function at(g: CanvasRenderingContext2D, x: number, y: number, size: number, turn: number, draw: () => void): void {
  if (size <= 0.001) return;
  g.save();
  g.translate(x, y);
  g.rotate(turn);
  g.scale(size, size);
  draw();
  g.restore();
}
/** Words in the middle of a place, made smaller until they fit it. */
function words(g: CanvasRenderingContext2D, text: string, x: number, y: number, width: number, size = 42, color = C.ink, most = 2): void {
  let lines: string[] = [];
  let letter = size;
  for (; letter > 18; letter -= 2) {
    g.font = `700 ${letter}px ${FONT}`;
    lines = wrap(g, text, width);
    if (lines.length <= most && lines.every((line) => g.measureText(line).width <= width)) break;
  }
  g.fillStyle = color;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  lines.forEach((line, i) => {
    const row = y + (i - (lines.length - 1) / 2) * letter * 1.14;
    if (color === C.text && C.halo) {
      g.lineWidth = 9;
      g.lineJoin = 'round';
      g.strokeStyle = C.halo;
      g.strokeText(line, x, row);
    }
    g.fillText(line, x, row);
  });
}
/** The line things stand on, where there is no painted floor. */
function ground(g: CanvasRenderingContext2D): void {
  if (C.cast !== 'dot') return;
  shape(g, null, () => {
    g.moveTo(-2000, G);
    g.lineTo(2000, G);
  });
}
function coin(g: CanvasRenderingContext2D, x: number, y: number, r: number, turn = 0): void {
  at(g, x, y, 1, 0, () => {
    shape(g, C.gold, () => g.ellipse(0, 0, r * Math.max(Math.abs(Math.cos(turn)), 0.16), r, 0, 0, Math.PI * 2), 6);
    if (Math.abs(Math.cos(turn)) > 0.5) shape(g, null, () => g.ellipse(0, 0, r * 0.6 * Math.abs(Math.cos(turn)), r * 0.6, 0, 0, Math.PI * 2), 4, C.ink);
  });
}
const pace = (n: Now, count: number, most: number, spare: number) => Math.min(most, (n.long - spare) / Math.max(count, 1));

const presenter: Act = {

  who: (n) => {
    const h: Hero = { x: -90, y: G, size: 1.75, lean: Math.sin(n.time * 1.1) * 0.04 };
    if (n.shot.gesture === 'cheer') h.hop = n.t > 0.7 && n.t < 2.1 ? Math.abs(Math.sin((n.t - 0.7) * 4.5)) * 26 : 0;
    const thing: Spot = [235, -190];
    // They show you what popped up, then talk with both hands.
    h.right = [thing[0], thing[1] + 90];
    h.holdRight = smooth(n.t, 0.6, 0.85) * (1 - smooth(n.t, 1.7, 2.1));
    h.look = Math.sin(n.time * 1.2) > 0.3 ? thing : undefined;
    return h;
  },
  back: (n) => {
    const { g, t, time } = n;
    ground(g);
    const asks = /\?/.test(n.shot.title + n.shot.say) || n.shot.gesture === 'shrug';
    const size = pop(t, 0.7, 0.5) * (1 + Math.sin(time * 3) * 0.025);
    at(g, 235, -190, size, Math.sin(time * 1.7) * 0.06, () => {
      if (asks) {
        shape(g, null, () => {
          g.arc(0, -40, 62, Math.PI * 0.95, Math.PI * 2.35);
          g.quadraticCurveTo(2, 28, 0, 62);
        }, 46, C.ink);
        shape(g, null, () => {
          g.arc(0, -40, 62, Math.PI * 0.95, Math.PI * 2.35);
          g.quadraticCurveTo(2, 28, 0, 62);
        }, 32, C.gold);
        shape(g, C.gold, () => g.arc(0, 118, 21, 0, Math.PI * 2));
        return;
      }
      for (let i = 0; i < 8; i += 1) {
        const a = -Math.PI / 2 + ((i - 3.5) / 8) * Math.PI * 1.55;
        const r = 122 + Math.sin(time * 5 + i) * 5;
        shape(g, null, () => {
          g.moveTo(Math.cos(a) * r, Math.sin(a) * r - 10);
          g.lineTo(Math.cos(a) * (r + 30), Math.sin(a) * (r + 30) - 10);
        }, 8, C.gold);
      }
      shape(g, C.gold, () => {
        g.arc(0, -10, 88, Math.PI * 0.72, Math.PI * 2.28);
        g.quadraticCurveTo(38, 74, 36, 96);
        g.lineTo(-36, 96);
        g.quadraticCurveTo(-38, 74, -51.6, 61);
      });
      shape(g, C.white, () => g.roundRect(-34, 96, 68, 44, 12));
      shape(g, null, () => {
        g.moveTo(-26, 0);
        g.lineTo(-10, 24);
        g.lineTo(10, 0);
        g.lineTo(26, 24);
      }, 6, C.ink);
    });
  },
};

/** The made-up price line, left to right across the stage. */
function road(n: Now): Spot[] {
  const rows = candles(n.shot.shape, 15, seeded(1 + n.shot.say.length * 17));
  return rows.map(([, , , close], i) => [(i / 14 - 0.5) * 800 * n.k, 200 - close * 380]);
}
function along(points: Spot[], u: number): { here: Spot; slope: number; past: number } {
  const x = clamp(u) * (points.length - 1);
  const i = Math.min(Math.floor(x), points.length - 2);
  const [a, b] = [points[i], points[i + 1]];
  return { here: [mix(a[0], b[0], x - i), mix(a[1], b[1], x - i)], slope: Math.atan2(b[1] - a[1], b[0] - a[0]), past: i };
}
const walked = (n: Now) => smooth(n.t, 0.45, Math.max(1.6, n.long - 1));
const chart: Act = {
  who: (n) => {
    const u = walked(n);
    const { here, slope } = along(road(n), u);
    const moving = u > 0.001 && u < 0.999;
    const h: Hero = { x: here[0], y: here[1] - 3, size: 0.72, lean: moving ? 0.12 - slope * 0.18 : 0, mood: !moving ? undefined : slope > 0.5 ? 'worried' : slope < -0.5 ? 'happy' : undefined };
    if (moving) h.stride = u * 14 * n.k * 2.6;
    // Arms out for balance on the way, like on a tightrope; free to talk once there.
    h.left = [h.x - 90, h.y - 118 - slope * 50];
    h.right = [h.x + 90, h.y - 118 + slope * 50];
    h.holdLeft = h.holdRight = smooth(n.t, 0.45, 0.7) * (1 - smooth(u, 0.94, 1));
    h.look = [h.x + 200, h.y - 150 + slope * 200];
    return h;
  },
  back: (n) => {
    const { g } = n;
    const points = road(n);
    const { here, past } = along(points, walked(n));
    const left = points[0][0] - 40;
    const right = points[14][0] + 40;
    const line = () => {
      g.moveTo(...points[0]);
      points.slice(1, past + 1).forEach((p) => g.lineTo(...p));
      g.lineTo(...here);
    };
    if (C.panel) {
      for (const x of [left + 60, right - 60]) shape(g, C.mute, () => g.rect(x - 11, G + 40, 22, 120));
      shape(g, C.panel, () => g.roundRect(left - 44, -400, right - left + 88, G + 476, 18), 9);
    }
    for (let i = 0; i < 4; i += 1) {
      shape(g, null, () => {
        g.moveTo(left, 170 - i * 125);
        g.lineTo(mix(left, right, smooth(n.t, 0.05 * i, 0.5 + 0.05 * i)), 170 - i * 125);
      }, 3, C.soft);
    }
    shape(g, C.wash, () => {
      line();
      g.lineTo(here[0], G);
      g.lineTo(points[0][0], G);
      g.closePath();
    }, 0);
    shape(g, null, () => {
      g.moveTo(left, -260);
      g.lineTo(left, G);
      g.lineTo(right, G);
    }, 7, C.ink);
    shape(g, null, line, 11, C.blue);
    words(g, 'Made-up prices', right - 120, G + 38, 240, 28, C.mute, 1);
  },
};

const TALL = [500, 350, 235, 150];
const barAt = (n: Now, i: number): Spot => {
  const count = n.shot.labels.length;
  return [(i - (count - 1) / 2) * (860 / count) * Math.min(n.k, 1.2), (count === 2 ? [500, 205] : TALL)[i] * (n.k > 1 && C.cast !== 'dot' ? 0.84 : 1) * Math.max(0, pop(n.t, 0.35 + i * 0.35, 0.7))];
};
const bars: Act = {
  who: (n) => {
    const [x, tall] = barAt(n, 0);
    const h: Hero = { x, y: G - tall - 4, size: 0.72, lean: Math.sin(n.time * 5) * 0.09 * (1 - smooth(n.t, 0.6, 1.8)) };
    const [ox, ot] = barAt(n, 1);
    const wobble = 1 - smooth(n.t, 1.2, 1.6);
    h.left = [h.x - 90, h.y - 130 - Math.sin(n.time * 6) * 20];
    h.holdLeft = wobble;
    // Balance first, then point down at the shorter one, then talk.
    h.right = [mix(ox, h.x + 90, wobble), mix(G - ot, h.y - 130, wobble)];
    h.holdRight = 1 - smooth(n.t, 3, 3.4);
    h.gripRight = wobble > 0.5 ? 'open' : 'point';
    h.look = n.t > 1.2 ? [ox, G - ot] : undefined;
    return h;
  },
  back: (n) => {
    const { g } = n;
    const count = n.shot.labels.length;
    const wide = Math.min(230, 560 / count) * Math.min(n.k, 1.2);
    n.shot.labels.forEach((name, i) => {
      const [x, tall] = barAt(n, i);
      if (tall > 1) shape(g, [C.blue, C.gold, C.green, C.red][i], () => g.roundRect(x - wide / 2, G - tall, wide, tall, [16, 16, 0, 0]));
      g.save();
      g.globalAlpha *= smooth(n.t, 0.6 + i * 0.35, 1 + i * 0.35);
      words(g, name, x, G + 58, (820 / count) * Math.min(n.k, 1.2), 42, C.text);
      g.restore();
    });
    ground(g);
  },
};

const coins: Act = {
  who: (n) => {
    const h: Hero = { x: -330 * n.k, y: G, size: 1.05, mood: n.t > 1.2 ? 'worried' : undefined };
    h.right = [-60, 60];
    // Reaching after the coins, then a hand to the head.
    h.holdRight = 1 - smooth(n.t, 3.2, 3.6);
    h.left = [h.x - 34, h.y - 212];
    h.holdLeft = smooth(n.t, 1.9, 2.2) * (1 - smooth(n.t, 3.4, 3.8));
    h.look = [120, -40];
    h.lean = 0.08 + Math.sin(n.time * 1.4) * 0.03;
    return h;
  },
  back: (n) => {
    const { g, t } = n;
    const takers = Math.max(n.shot.labels.length, 3);
    const each = pace(n, takers, 1.1, 1.4);
    ground(g);
    const stack = 12;
    const spot = (i: number): Spot => [270 * n.k, -230 + i * (420 / takers) + (4 - takers) * 20];
    for (let i = 0; i < takers; i += 1) {
      const [x, y] = spot(i);
      const got = t - (1 + i * each + 0.62);
      at(g, x, y, pop(t, 0.75 + i * each, 0.35) * (1 + (got > 0 ? Math.exp(-got * 6) * Math.sin(got * 22) * 0.12 : 0)), 0, () => {
        shape(g, C.white, () => g.roundRect(-165, -46, 330, 92, 26));
        words(g, n.shot.labels[i] ?? '', 0, 0, 290, 42, C.red, 1);
      });
    }
    for (let i = 0; i < stack; i += 1) {
      const from = stack - 1 - i;
      const who = Math.floor(from / 3);
      const gone = who < takers && who < 3 ? clamp((t - 1 - who * each - (from % 3) * 0.09) / 0.6) : 0;
      if (gone >= 1) continue;
      const [tx, ty] = spot(who);
      const y = G - 24 - i * 27 - (1 - smooth(t, i * 0.03, 0.35 + i * 0.03)) * 500;
      if (gone > 0) coin(g, mix(-60, tx - 150, gone), mix(y, ty, gone) - Math.sin(gone * Math.PI) * 90, 34, gone * 9);
      else shape(g, C.gold, () => g.roundRect(-60 - 74, y - 13, 148, 26, 13), 6);
    }
  },
};

const SPOTS: Spot[][] = [
  [[0, 0]], [[-1, -1], [1, 1]], [[-1, -1], [0, 0], [1, 1]], [[-1, -1], [1, -1], [-1, 1], [1, 1]],
  [[-1, -1], [1, -1], [0, 0], [-1, 1], [1, 1]], [[-1, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [1, 1]],
];
const EVERY = 3.1;
const dice: Act = {
  who: (n) => {
    const into = n.t % EVERY;
    const swing = smooth(into, 0, 0.35) * (1 - smooth(into, 0.9, 1.5));
    const h: Hero = { x: -320 * n.k, y: G, size: 1.05, lean: mix(-0.08, 0.2, swing) };
    h.right = [h.x + mix(20, 130, swing), h.y - mix(120, 250, Math.sin(swing * 2.4))];
    h.holdRight = 1 - smooth(into, 1.3, 1.7) * (1 - smooth(into, EVERY - 0.35, EVERY));
    h.gripRight = into < 0.22 || into > EVERY - 0.35 ? 'fist' : 'open';
    h.look = [100, G - 100];
    return h;
  },
  back: (n) => {
    const { g } = n;
    ground(g);
    [0, 1].forEach((i) => {
      const late = Math.max(0, n.t - i * 0.14);
      const round = Math.floor(late / EVERY);
      const u = clamp((late % EVERY) / 1.5);
      const left = (1 - u) ** 2;
      const hop = Math.abs(Math.cos(u * Math.PI * 2.5)) * left;
      const face = (round * 2 + i * 3 + 2 + Math.floor(left * 9)) % 6;
      const x = mix(i * 260 * n.k + 10, -230 * n.k, left);
      at(g, x + 40, G - 88 - hop * 330, pop(n.t, 0, 0.3), left * 9, () => {
        shape(g, C.white, () => g.roundRect(-84, -84, 168, 168, 34), 8);
        for (const [px, py] of SPOTS[face]) shape(g, face === 0 ? C.red : C.ink, () => g.arc(px * 42, py * 42, face === 0 ? 24 : 15, 0, Math.PI * 2), 0);
      });
    });
  },
};

const scales: Act = {
  who: (n) => {
    const h: Hero = { x: -400 * n.k, y: G, size: 0.95 };
    const first = n.t < 1;
    h.right = [h.x + 120, h.y - (first ? 230 : 170)];
    h.holdRight = smooth(n.t, 0.2, 0.4) * (1 - smooth(n.t, 1.7, 2.1));
    h.gripRight = 'point';
    h.look = [first ? -150 : 330, 0];
    return h;
  },
  back: (n) => {
    const { g, t } = n;
    ground(g);
    const middle = 95 * n.k;
    const reach = 235 * Math.min(n.k, 1.3);
    const drop = Math.max(0, t - 0.9);
    const tilt = t < 0.9 ? 0 : 0.2 * (1 - Math.exp(-drop * 1.5) * Math.cos(drop * 4.2));
    shape(g, C.white, () => g.roundRect(middle - 90, G - 30, 180, 30, [14, 14, 0, 0]));
    shape(g, null, () => {
      g.moveTo(middle, G - 30);
      g.lineTo(middle, -190);
    }, 12);
    // The first label hangs from the lighter side's own weight: left is heavier, so it sinks.
    [-1, 1].forEach((s, i) => {
      const x = middle + s * reach * Math.cos(tilt);
      const y = -190 - s * reach * Math.sin(tilt);
      shape(g, null, () => {
        g.moveTo(x, y);
        g.lineTo(x - 88, y + 175);
        g.moveTo(x, y);
        g.lineTo(x + 88, y + 175);
      }, 5);
      const land = smooth(t, i ? 0.85 : 0.3, i ? 1.15 : 0.6);
      const size = i ? 74 : 112;
      if (land > 0) shape(g, i ? C.gold : C.blue, () => g.roundRect(x - size / 2, y + 172 - size - (1 - land) * 260, size, size, 16));
      shape(g, C.white, () => {
        g.moveTo(x - 108, y + 175);
        g.lineTo(x + 108, y + 175);
        g.quadraticCurveTo(x, y + 250, x - 108, y + 175);
      });
      g.save();
      g.globalAlpha *= smooth(t, 0.7 + i * 0.5, 1.1 + i * 0.5);
      words(g, n.shot.labels[i] ?? '', x, y + 275, 230 * Math.min(n.k, 1.3), 38, C.text);
      g.restore();
    });
    shape(g, null, () => {
      g.moveTo(middle - reach * Math.cos(tilt), -190 + reach * Math.sin(tilt));
      g.lineTo(middle + reach * Math.cos(tilt), -190 - reach * Math.sin(tilt));
    }, 12);
    shape(g, C.gold, () => g.arc(middle, -190, 20, 0, Math.PI * 2));
  },
};

const rowOf = (n: Now, i: number) => -170 + ((i + 0.5) * 400) / Math.max(n.shot.labels.length, 1);
const board: Act = {
  who: (n) => {
    const count = n.shot.labels.length;
    const row = clamp(Math.floor((n.t - 0.3) / pace(n, count, 1.2, 1.2)), 0, count - 1);
    const h: Hero = { x: -365 * n.k, y: G, size: 1 };
    h.right = [-190 * n.k, mix(rowOf(n, Math.max(row - 1, 0)), rowOf(n, row), smooth((n.t - 0.3) % pace(n, count, 1.2, 1.2), 0, 0.3)) + 40];
    h.gripRight = 'fist';
    h.look = [200, rowOf(n, row)];
    return h;
  },
  back: (n) => {
    const { g, t } = n;
    const each = pace(n, n.shot.labels.length, 1.2, 1.2);
    const x = 110 * n.k;
    ground(g);
    at(g, x, 0, pop(t, 0, 0.45), 0, () => {
      shape(g, null, () => {
        g.moveTo(-190, 240);
        g.lineTo(-230, G);
        g.moveTo(190, 240);
        g.lineTo(230, G);
      }, 11);
      shape(g, C.white, () => g.roundRect(-300, -215, 600, 465, 22), 8);
      n.shot.labels.forEach((text, i) => {
        const when = 0.4 + i * each;
        const y = rowOf(n, i);
        shape(g, C.paper, () => g.roundRect(-265, y - 34, 68, 68, 16), 6);
        const u = smooth(t, when + 0.2, when + 0.45);
        if (u > 0) {
          shape(g, null, () => {
            g.moveTo(-251, y);
            g.lineTo(mix(-251, -234, clamp(u * 2.5)), y + 18 * clamp(u * 2.5));
            if (u > 0.4) g.lineTo(mix(-234, -198, (u - 0.4) / 0.6), mix(y + 18, y - 28, (u - 0.4) / 0.6));
          }, 13, C.green);
        }
        g.save();
        g.globalAlpha *= smooth(t, when, when + 0.3);
        words(g, text, 48, y, 440, 44);
        g.restore();
      });
    });
  },
  front: (n, h) => {
    // A stick makes up for short arms.
    const hand = handOf(h, h.right!);
    const tip: Spot = [(110 * n.k - 312) , h.right![1] - 40];
    if (n.t > 0.4) shape(n.g, null, () => {
      n.g.moveTo(...hand);
      n.g.lineTo(...tip);
    }, 7);
  },
};

const turning = (n: Now) => Math.max(0.5, (n.long - 1.2) / 6);
const calendar: Act = {
  who: (n) => {
    const into = Math.max(0, n.t - 0.7) % turning(n);
    const pull = n.t > 0.7 ? smooth(into, 0, 0.2) * (1 - smooth(into, 0.3, 0.5)) : 0;
    const h: Hero = { x: -290 * n.k, y: G, size: 1.1, lean: mix(0.12, -0.14, pull) };
    h.right = [mix(-60, h.x + 70, pull), mix(0, 90, pull)];
    h.gripRight = pull > 0.1 ? 'fist' : 'pinch';
    // Between pages the hand is free to talk.
    h.holdRight = Math.max(pull, n.t < 0.7 ? smooth(n.t, 0.3, 0.6) : smooth(into, turning(n) - 0.35, turning(n)), 1 - smooth(into, 0.5, 0.9));
    h.look = [120, 0];
    return h;
  },
  back: (n) => {
    const { g, t } = n;
    const each = turning(n);
    const x = 130 * n.k;
    ground(g);
    const sheet = (day: number) => {
      shape(g, C.white, () => g.roundRect(-200, -130, 400, 380, 18), 8);
      words(g, String(day), 0, 66, 380, 230, C.ink, 1);
    };
    const turned = Math.max(0, Math.floor((t - 0.7) / each) + 1);
    at(g, x, 20, pop(t, 0, 0.45), 0, () => {
      shape(g, C.soft, () => g.roundRect(-188, -114, 400, 380, 18), 8);
      sheet(turned + 1);
      shape(g, C.red, () => g.roundRect(-200, -210, 400, 104, [18, 18, 0, 0]), 8);
      for (const ring of [-110, 110]) shape(g, C.white, () => g.roundRect(ring - 11, -240, 22, 70, 11), 6);
    });
    const u = turned ? clamp((t - 0.7 - (turned - 1) * each) / 0.6) : 1;
    if (u < 1) {
      g.save();
      g.globalAlpha *= 1 - smooth(u, 0.6, 1);
      at(g, x - u * 330 * n.k, 20 + u * u * 260 - Math.sin(u * Math.PI) * 90, 1 - u * 0.45, -u * 1.3, () => sheet(turned));
      g.restore();
    }
  },
};

/** The glass reads down the page and comes to rest on the one bar that matters. */
const lensAt = ({ t, k }: Now): Spot => {
  const rest = smooth(t, 2.2, 3.2) * (0.97 + Math.sin(t * 2) * 0.03);
  return [mix(110 * k - 60 + Math.sin(t * 1.9) * 120, 110 * k + 60, rest), mix(-90 + Math.sin(t * 2.6) * 110, 150, rest)];
};
const search: Act = {
  who: (n) => {
    const h: Hero = { x: -340 * n.k, y: G, size: 1.05, lean: 0.12 + Math.sin(n.time * 1.05) * 0.05 };
    h.right = lensAt(n);
    h.gripRight = 'fist';
    h.look = h.right;
    return h;
  },
  back: (n, h) => {
    const { g, t, k } = n;
    ground(g);
    const page = () => {
      shape(g, C.white, () => g.roundRect(-215, -270, 430, 560, 20), 8);
      shape(g, C.blue, () => g.roundRect(-170, -225, 210, 30, 15), 0);
      for (let i = 0; i < 6; i += 1) shape(g, C.soft, () => g.roundRect(-170, -165 + i * 38, 250 + ((i * 47) % 90), 16, 8), 0);
      [90, 150, 70, 185, 120].forEach((tall, i) => shape(g, i === 3 ? C.gold : C.soft, () => g.roundRect(-160 + i * 66, 255 - tall, 44, tall, [8, 8, 0, 0]), i === 3 ? 6 : 0));
    };
    const x = 110 * k;
    at(g, x, 5, pop(t, 0, 0.45), 0, page);
    const size = pop(t, 0.5, 0.45);
    const lens = lensAt(n);
    if (size <= 0.01) return;
    // The handle runs from the glass to the hero's hand, so it is they who move it.
    const hand = handOf(h, h.right!);
    shape(g, null, () => {
      g.moveTo(...hand);
      g.lineTo(...lens);
    }, 16);
    at(g, ...lens, size, 0, () => {
      g.save();
      g.beginPath();
      g.arc(0, 0, 105, 0, Math.PI * 2);
      g.fillStyle = C.paper;
      g.fill();
      g.clip();
      g.scale(1.55, 1.55);
      g.translate(x - lens[0], 5 - lens[1]);
      page();
      g.restore();
      shape(g, C.wash, () => g.arc(0, 0, 105, 0, Math.PI * 2), 14);
    });
  },
};

const warning: Act = {
  who: (n) => {
    const u = smooth(n.t, 0.5, 1.7);
    const stop = smooth(n.t, 1.6, 1.85);
    const h: Hero = { x: mix(-430, -105, u) * n.k, y: G, size: 1.05, mood: stop ? 'surprised' : undefined };
    if (u > 0 && u < 1) h.stride = u * 13;
    const wobble = stop * Math.exp(-Math.max(0, n.t - 1.8) * 1.3) * Math.sin((n.t - 1.8) * 11);
    h.lean = mix(0.1, -0.16, stop) + wobble * 0.14;
    if (stop > 0) {
      h.left = [h.x - 120, h.y - 230 + wobble * 60];
      h.right = [h.x + 100, h.y - 230 - wobble * 60];
      h.holdLeft = h.holdRight = stop * (1 - smooth(n.t, 3, 3.5));
      if (n.t > 3.2) h.mood = 'worried';
      h.look = [120 * n.k, G + 60];
    }
    return h;
  },
  back: (n) => {
    const { g, t } = n;
    const [a, b] = [20 * n.k, 300 * n.k];
    const deep = G + (n.k > 1 ? 85 : 130);
    shape(g, C.pit, () => {
      g.moveTo(a, G);
      g.lineTo(a + 25, deep);
      g.lineTo(b - 25, deep);
      g.lineTo(b, G);
    }, 0);
    shape(g, null, () => {
      if (C.cast === 'dot') g.moveTo(-2000, G);
      g.lineTo(a, G);
      g.lineTo(a + 25, deep);
      g.lineTo(b - 25, deep);
      g.lineTo(b, G);
      if (C.cast === 'dot') g.lineTo(2000, G);
    });
    const kick = clamp((t - 1.7) / 0.7);
    if (kick > 0 && kick < 1) coin(g, mix(-40, 120, kick) * n.k, G - 20 - Math.sin(kick * 2.4) * 70 + kick * kick * 150, 22, kick * 7);
    at(g, (a + b) / 2, -110, pop(t, 0.3, 0.45), Math.sin(t * 16) * 0.08 * Math.exp(-Math.max(0, t - 0.4) * 2.2), () => {
      shape(g, C.gold, () => {
        g.moveTo(0, -165);
        g.lineTo(175, 130);
        g.lineTo(-175, 130);
        g.closePath();
      }, 26);
      shape(g, null, () => {
        g.moveTo(0, -70);
        g.lineTo(0, 30);
      }, 30, C.ink);
      shape(g, C.ink, () => g.arc(0, 86, 18, 0, Math.PI * 2), 0);
    });
  },
};

const BIG: Spot = [-10, 40];
const spin = (n: Now) => n.t * 1.5;
const pinOf = (n: Now): Spot => [BIG[0] * n.k + Math.cos(spin(n)) * 78, BIG[1] + Math.sin(spin(n)) * 78];
const gears: Act = {
  who: (n) => {
    const h: Hero = { x: -370 * n.k, y: G, size: 1.05 };
    const [x, y] = pinOf(n);
    h.right = [h.x + 78 + (x - BIG[0] * n.k) * 0.32, h.y - 172 + (y - BIG[1]) * 0.3];
    h.gripRight = 'fist';
    h.lean = 0.1 + Math.cos(spin(n)) * 0.09;
    h.look = [100, 0];
    return h;
  },
  back: (n) => {
    const { g, t, k } = n;
    ground(g);
    const gear = (x: number, y: number, teeth: number, turn: number, color: string, when: number) => {
      const r = teeth * 10.5;
      at(g, x, y, pop(t, when, 0.5), turn, () => {
        shape(g, color, () => {
          for (let i = 0; i < teeth; i += 1) {
            for (const [part, far] of [[-0.34, r - 14], [-0.17, r + 14], [0.17, r + 14], [0.34, r - 14]]) {
              const a = ((i + part) / teeth) * Math.PI * 2;
              g.lineTo(Math.cos(a) * far, Math.sin(a) * far);
            }
          }
          g.closePath();
        });
        shape(g, C.paper, () => g.arc(0, 0, r * 0.28, 0, Math.PI * 2));
      });
    };
    /** Where the next gear sits, and how far it has turned for its teeth to meet this one's. */
    const meet = (x: number, y: number, teeth: number, turn: number, next: number, way: number): [number, number, number] => {
      const far = (teeth + next) * 10.5;
      return [x + Math.cos(way) * far, y + Math.sin(way) * far, way + Math.PI + Math.PI / next - ((turn - way) * teeth) / next];
    };
    const a: [number, number, number] = [BIG[0] * k, BIG[1], spin(n)];
    const b = meet(...a.slice(0, 2) as Spot, 16, a[2], 11, -0.62);
    const c = meet(b[0], b[1], 11, b[2], 9, 1.35);
    gear(b[0], b[1], 11, b[2], C.gold, 0.2);
    gear(c[0], c[1], 9, c[2], C.green, 0.38);
    gear(a[0], a[1], 16, a[2], C.blue, 0);
  },
  front: (n, h) => {
    const { g } = n;
    const [x, y] = pinOf(n);
    if (n.t < 0.5) return;
    shape(g, null, () => {
      g.moveTo(...handOf(h, h.right!));
      g.lineTo(x, y);
    }, 13);
    shape(g, C.white, () => g.arc(x, y, 14, 0, Math.PI * 2), 6);
  },
};

const PEOPLE = [[-405, 'green'], [-285, 'gold'], [180, 'red'], [295, 'gold'], [410, 'green']] as const;
const crowd: Act = {
  who: (n) => {
    const h: Hero = { x: -165 * n.k, y: G, size: 0.78 };
    h.right = [h.x + 110, h.y - 170 - Math.sin(n.t * 3.4) * 14];
    h.look = [190 * n.k, 60];
    return h;
  },
  back: (n) => {
    const { g, t, k, time } = n;
    ground(g);
    PEOPLE.forEach(([x, color], i) => {
      const up = pop(t, 0.1 + i * 0.1, 0.4);
      const side = x < 0 ? 1 : -1;
      const who: Hero = { x: x * k, y: G, size: 0.7, color: C[color], lean: Math.sin(time * 1.5 + i) * 0.05, look: [0, 60] };
      who.hop = Math.max(0, Math.sin(time * 3.2 + i * 1.9)) * 9;
      const near = Math.abs(x) < 200;
      if (near) who.left = [who.x - 110, who.y - 160];
      else if (side > 0) who.right = [who.x + 60, who.y - 190 - Math.sin(time * 4 + i) * 24];
      else who.left = [who.x - 60, who.y - 190 - Math.sin(time * 4 + i) * 24];
      if (up > 0.02) hero(g, C.cast === 'dot' ? who : stand(who, time + i * 2.1), { time: time + i * 7.3, ...chatter(time, i) }, up);
    });
    // Money goes one way over the gap, and a share of something comes back the other.
    const u = (t * 0.75) % 1;
    const go = smooth(u, 0.05, 0.75);
    if (t > 0.6) {
      coin(g, mix(-85, 100, go) * k, 70 - Math.sin(go * Math.PI) * 130, 28, go * 7);
      at(g, mix(100, -85, go) * k, 110 - Math.sin(go * Math.PI) * 40, 1, Math.sin(go * 5) * 0.2, () => shape(g, C.white, () => g.roundRect(-24, -31, 48, 62, 8), 6));
    }
    n.shot.labels.slice(0, 2).forEach((text, i, some) => {
      const x = some.length === 1 ? 0 : (i ? 300 : -290) * k;
      at(g, x, -110, pop(t, 0.5 + i * 0.3, 0.4), 0, () => {
        shape(g, C.white, () => g.roundRect(-165, -46, 330, 92, 26));
        words(g, text, 0, 0, 290, 42, i ? C.red : C.green, 1);
      });
    });
  },
};

const ACTS: Record<PlainScene, Act> = { presenter, chart, bars, coins, dice, scales, board, calendar, search, warning, gears, crowd };

/** How far a close view of the hero may be, and what it looks at. */
type Camera = { at: Spot; zoom: number };
/**
 * The camera of a painted film. The trader's cuts: wide, close on the face, wide again. The
 * professor's glides: it opens on the face and draws back to show the idea, and the last
 * shot ends close again. Scenes that keep adding things to read stay wide.
 */
function camera(n: Now, who: Hero, last: boolean): Camera {
  const wide: Camera = { at: [0, 0], zoom: 1 + 0.05 * (n.t / n.long) };
  const [x, y] = headOf(who);
  const talk = n.shot.scene === 'presenter';
  if (C.cast === 'professor') {
    if (!talk) return { at: [mix(-26, 26, smooth(n.t, 0, n.long)), 0], zoom: 1.05 };
    const u = Math.max(1 - smooth(n.t, 0.35, 1.5), last ? smooth(n.t, n.long * 0.6, n.long * 0.6 + 1.4) : 0);
    return { at: [x * 0.85 * u, (y + 80) * u], zoom: wide.zoom + 0.42 * u };
  }
  if (['board', 'calendar', 'bars'].includes(n.shot.scene)) return wide;
  // A face that fills a third of the picture, whatever size the scene made them.
  const close = clamp(170 / (bones().head * who.size), 1.2, 2.5);
  const face = (from: number, zoom: number): Camera => ({ at: [x, y + 95 / zoom], zoom: zoom * (1 + 0.07 * Math.exp(-(n.t - from) * 9) + 0.02 * (n.t - from)) });
  if (talk) {
    const each = Math.min(2.1, n.long / 2);
    const turn = Math.floor(n.t / each);
    if (turn % 3 === 0) return wide;
    return face(turn * each, turn % 3 === 1 ? close : 1.18);
  }
  const [from, to] = [n.long * 0.66, n.long * 0.86];
  return n.long > 4.2 && n.t >= from && n.t < to ? face(from, close * 0.85) : wide;
}

/**
 * What passes over the picture between two shots; `u` goes from -1, nothing yet, through 0,
 * all covered, to 1, all gone. The trader's screens change behind a run of candles, the
 * professor's as a lecture-hall board slides past.
 */
function change(g: CanvasRenderingContext2D, w: number, h: number, u: number): void {
  if (Math.abs(u) >= 1) return;
  if (C.cast === 'professor') {
    const x = -u * w * 1.12;
    g.fillStyle = '#6b4327';
    g.fillRect(x - w * 0.06, 0, w * 1.12, h);
    g.fillStyle = '#1f3b36';
    g.fillRect(x, 0, w, h);
    g.strokeStyle = 'rgba(240,245,235,0.55)';
    g.lineWidth = 7;
    g.lineJoin = 'round';
    g.beginPath();
    [0.62, 0.5, 0.56, 0.4, 0.47, 0.3, 0.36, 0.2].forEach((v, i) => g.lineTo(x + w * (0.1 + i * 0.114), h * (0.2 + v * 0.7)));
    g.stroke();
    return;
  }
  const count = w > h ? 13 : 8;
  const wide = w / count;
  for (let i = 0; i < count; i += 1) {
    // One after another, from the left: up from the floor, then off through the top.
    const v = clamp((1 - Math.abs(u)) * 1.7 - (u < 0 ? i : count - 1 - i) * (0.7 / count));
    const tall = h * 1.04 * v;
    const top = u < 0 ? h - tall : 0;
    g.fillStyle = [C.green, C.green, C.red, C.green, C.red][i % 5];
    g.fillRect(i * wide - 1, top, wide + 2, tall);
    g.fillStyle = 'rgba(255,255,255,0.14)';
    g.fillRect(i * wide, top, wide * 0.22, tall);
    g.fillStyle = C.ink;
    g.fillRect((i + 0.5) * wide - 4, u < 0 ? top - 70 * v : tall, 8, 70 * v);
  }
}

export class DrawnFilm implements Picture {
  private readonly g: CanvasRenderingContext2D;
  private readonly words: Words;
  private readonly at: ReturnType<typeof sheetOf>;
  private readonly skin: Skin;
  private readonly backdrop: Backdrop;
  private readonly reel: PlainReel;
  readonly frames: number;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    asked: Reel,
    size = 1,
  ) {
    const reel = plainReel(asked);
    this.reel = reel;
    this.at = sheetOf(reel);
    this.skin = SKINS[solid(reel.style) ? 'flat' : reel.style];
    this.backdrop = new Backdrop(this.at.w, this.at.h, reel.wide ? 535 : 930, size);
    canvas.width = Math.round(this.at.w * size);
    canvas.height = Math.round(this.at.h * size);
    this.g = canvas.getContext('2d', { alpha: false })!;
    this.words = new Words(this.g, reel, this.at, this.skin.look);
    this.frames = total(reel);
  }

  private now(index: number, into: number, time: number): Now {
    const { reel } = this;
    const shot = reel.shots[index];
    const life = { time, ...voiceOf(shot, reel.fps, reel.lead).at(into) };
    return { g: this.g, shot, t: into / reel.fps, long: shot.frames / reel.fps, time, life, k: this.reel.wide ? 1.5 : 1 };
  }

  draw(frame: number): void {
    const { g, reel, at: sheet } = this;
    const { index, into } = shotAt(reel, frame);
    const shot = reel.shots[index];
    const t = into / reel.fps;
    const time = frame / reel.fps;
    wear(this.skin);
    const n = this.now(index, into, time);
    if (this.skin.places) {
      this.stage(n, index);
      this.words.draw(index, into, n.long, (frame + 1) / this.frames, C.gold);
      return;
    }
    const last = index === reel.shots.length - 1;
    const leave = last ? 0 : smooth(t, n.long - 0.28, n.long);
    const scale = this.canvas.width / sheet.w;
    g.setTransform(scale, 0, 0, scale, 0, 0);
    g.globalAlpha = 1;
    g.fillStyle = C.paper;
    g.fillRect(0, 0, sheet.w, sheet.h);

    g.save();
    g.translate(sheet.w / 2, reel.wide ? 535 : 930);
    const size = reel.wide ? 0.86 : 1;
    // Closer very slowly, so a still drawing is never quite still.
    const near = size * (1 + 0.025 * (t / n.long));
    g.scale(near, near);
    shape(g, TINT[shot.scene], () => g.arc(0, 0, (reel.wide ? 405 : 500) * (0.6 + 0.4 * pop(t, 0, 0.6)), 0, Math.PI * 2), 0);

    const act = ACTS[shot.scene];
    const who = act.who(n);
    g.save();
    g.globalAlpha = 1 - leave;
    act.back(n, who);
    g.restore();

    // The dot leaves the last scene, travels here on a line, and grows its body where it lands.
    const land = index === 0 ? 1 : smooth(t, 0, 0.55);
    const grown = pop(t, index === 0 ? 0.15 : 0.45, 0.4) * (1 - leave);
    if (land < 1) {
      const before = reel.shots[index - 1];
      const old = this.now(index - 1, before.frames, time);
      const from = headOf(ACTS[before.scene].who(old));
      const to = headOf(who);
      const spot = (u: number): Spot => [mix(from[0], to[0], u), mix(from[1], to[1], u) - Math.sin(u * Math.PI) * 170];
      const tail = Math.max(0, land - 0.45);
      shape(g, null, () => {
        g.moveTo(...spot(tail));
        for (let i = 1; i <= 14; i += 1) g.lineTo(...spot(mix(tail, land, i / 14)));
      }, 6, C.blue);
      const [x, y] = spot(land);
      const small = mix(ACTS[before.scene].who(old).size, who.size, land);
      shape(g, C.blue, () => g.arc(x, y, bones().head * small, 0, Math.PI * 2));
    } else {
      hero(g, who, n.life, Math.max(0, grown));
      if (act.front && leave === 0) act.front(n, who);
    }
    g.restore();
    this.words.draw(index, into, n.long, (frame + 1) / this.frames, C.blue);
  }

  /** A shot in a painted place: the backdrop, the act in front of it, then the light. */
  private stage(n: Now, index: number): void {
    const { g, reel, at: sheet, backdrop } = this;
    const scale = this.canvas.width / sheet.w;
    const last = index === reel.shots.length - 1;
    const act = ACTS[n.shot.scene];
    const who = stand(act.who(n), n.time);
    const { at: look, zoom } = camera(n, who, last);
    const some = this.skin.places![n.shot.scene];
    const place = some[index % some.length];
    g.setTransform(scale, 0, 0, scale, 0, 0);
    g.globalAlpha = 1;
    g.save();
    g.translate(sheet.w / 2, reel.wide ? 535 : 930);
    g.save();
    // What is far away moves less than what is near.
    const far = 1 + (zoom - 1) * 0.7;
    g.scale(far, far);
    g.translate(-look[0] * 0.55, -look[1] * 0.55);
    backdrop.draw(g, place, n.time);
    g.restore();
    const size = (reel.wide ? 0.86 : 1) * zoom;
    g.scale(size, size);
    g.translate(-look[0], -look[1]);
    act.back(n, who);
    hero(g, who, n.life);
    act.front?.(n, who);
    g.restore();
    backdrop.light(g, place, n.time);
    if (index && n.t < 0.26) change(g, sheet.w, sheet.h, n.t / 0.26);
    else if (!last && n.t > n.long - 0.22) change(g, sheet.w, sheet.h, (n.long - n.t) / -0.22);
  }

  dispose(): void {
    this.backdrop.dispose();
    this.canvas.width = 1;
  }
}

/** The film in the style its reel asks for. The 3D library is fetched only for the 3D ones. */
export async function filmOf(canvas: HTMLCanvasElement, reel: Reel, size = 1): Promise<Picture> {
  if (!solid(reel.style)) return new DrawnFilm(canvas, reel, size);
  const { Film } = await import('./film');
  return new Film(canvas, reel, size);
}
