/**
 * The hand-traded book, as the page sees it: paper (ADR-249), or a Delta
 * account, demo or real (ADR-265), or an Indian broker's (ADR-281). One is shown at
 * a time, and the page always opens on paper.
 *
 * The server owns it. The page holds one copy, fetched again whenever the live
 * stream says the book changed, and shared by every chart, the ticket and the
 * positions list. An order that opens something on a Delta account is reviewed
 * by the server first and sent by a second press.
 */

import { api } from './api';
import { onOrders } from './liveStream';
import { isShares } from './whose.ts';

/** Whose money an order uses. */
export type Broker = 'dhan' | 'zerodha' | 'angel';
/** `demo` and `real` are Delta's two accounts. */
export type Money = 'paper' | 'demo' | 'real' | Broker;
export type Side = 'buy' | 'sell';
export type Kind = 'now' | 'limit' | 'stop';
export type Role = 'entry' | 'close' | 'stop' | 'target' | 'liquidation';
export type Product = 'intraday' | 'delivery' | 'carry';

export type PaperOrder = {
  id: string;
  key: string;
  side: Side;
  quantity: number;
  filled: number;
  average: number;
  kind: Kind;
  role: Role;
  product: Product;
  /** The limit, or a stop's trigger. */
  price: number;
  stop: number | null;
  target: number | null;
  at: string;
  state: string;
  reason: string;
  lot: number;
  tick: number;
  leverage: number;
};
/** One symbol can be held twice at a broker: for the day, and for delivery. */
export const idOf = (p: { key: string; product: Product }) => `${p.key}|${p.product}`;
export type PaperPosition = {
  key: string;
  quantity: number;
  average: number;
  product: Product;
  /** Rupees for one unit moving by one. */
  worth: number;
  lot: number;
  tick: number;
  mark: number;
  expired: boolean;
  /** Rupees set aside for it. */
  margin: number;
  /** Delta's fair price at which it closes this; null for shares and options. */
  liquidation: number | null;
  /** Rupees of funding received (or paid, below zero) since it opened. */
  funding: number;
  /** When it was opened; null when the exchange does not say. */
  opened: string | null;
  /** Priced by its own exchange: the demo one is not the live chart's. */
  own?: boolean;
  /** At a broker, the part bought or sold today: only that counts in today's result. */
  today?: { quantity: number; average: number } | null;
  /** Why the stop that was asked for is not at the broker. */
  no_stop?: string | null;
};
/** A real or demo account's state, beside its book. */
export type Account = {
  name: Money;
  /** New orders can be opened. */
  on: boolean;
  until: string | null;
  /** What is still needed before real money can be switched on. */
  missing: string[];
  problem: string;
  /** The broker has answered at least once. */
  read: boolean;
  /** Orders whose fate the broker has not told yet. */
  unsure: number;
  /** Held there, but not a share or fund traded here. */
  others?: string[];
};
/** What an order would mean, worked out by the server on the first press. */
export type Review = {
  pass: string;
  asked: { key: string; side: Side; quantity: number; kind: Kind; price: number; stop: number | null; target: number | null; leverage: number; product: Product };
  reduces: boolean;
  value: number;
  margin: number;
  fee: number;
  /** Charges for getting in and out, when the two differ. */
  both?: number;
  /** Null: a share sold first can rise without end. */
  worst: number | null;
  liquidation: number | null;
  lot: number;
  tick: number;
};
/** Yours to set, in rupees at full value; null is no limit. */
export type Limits = { loss: number | null; order: number | null; position: number | null; orders: number | null };
export type PaperBook = {
  ok: true;
  version: number;
  positions: PaperPosition[];
  orders: PaperOrder[];
  done: PaperOrder[];
  /** Today's rupees, without what open positions have made since they opened. */
  settled: number;
  limits: Limits;
  stopped: boolean;
  killed: string;
  /** The paper Delta wallet, in rupees. `margin` counts waiting orders too. */
  wallet: { money: number; margin: number; free: number };
  notes: { id: string; at: string; text: string; tone: string }[];
  account?: Account;
};
export type Terms =
  | { ok: true; key: string; tick: number; lot: number; multiplier: number; rate: number; products: Product[]; leverages: number[]; maintenance: number }
  | { ok: false; error: string };
export type Listed = Extract<Terms, { ok: true }>;

/** What the ticket is filled in with. Drawn on the chart, and dragged there. */
export type Draft = {
  key: string;
  side: Side;
  kind: Kind;
  product: Product;
  /** In lots: shares, option lots or Delta contracts. */
  lots: number;
  leverage: number;
  price: number | null;
  stop: number | null;
  target: number | null;
};

export type Said = { id: string; text: string; tone: string };
type State = { money: Money; book: PaperBook | null; problem: string; draft: Draft | null; said: Said[]; review: Review | null };

let state: State = { money: 'paper', book: null, problem: '', draft: null, said: [], review: null };
const watchers = new Set<() => void>();
const heard = new Set<string>();
let first = true;

function set(part: Partial<State>) {
  state = { ...state, ...part };
  watchers.forEach((run) => run());
}

export const paperState = () => state;

let asked = 0;
let shown = 0;
/** Replies can overtake each other: an older one never replaces a newer. */
async function take(ask: Promise<PaperBook>): Promise<PaperBook> {
  asked += 1;
  const mine = asked;
  const { money } = state;
  const book = await ask;
  if (mine >= shown && money === state.money) {
    shown = mine;
    const news = book.notes.filter(({ id }) => !heard.has(id));
    news.forEach(({ id }) => heard.add(id));
    set({ book, problem: '' });
    // What happened before this page opened is in the list, not in a pop-up.
    if (!first) news.forEach(({ text, tone }) => say(text, tone));
    first = false;
  }
  return book;
}

let asking: Money | null = null;
let again = false;
/** News that comes while the book is on its way is newer than the reply, and `api`
 *  joins equal requests, so the book is then asked for once more. */
export function refresh() {
  const { money } = state;
  if (asking === money) {
    again = true;
    return;
  }
  asking = money;
  again = false;
  take(api.paperBook(money))
    .catch(() => money === state.money && set({ problem: 'The order book is not answering' }))
    .finally(() => {
      if (asking !== money) return; // another book is shown now
      asking = null;
      if (again) refresh();
    });
}

/** Show another book, and trade in it from now on. */
export function pickMoney(money: Money) {
  if (money === state.money) return;
  answer(false);
  first = true;
  set({ money, book: null, problem: '', draft: null });
  refresh();
}

let stop: (() => void) | null = null;
export function watchPaper(run: () => void): () => void {
  watchers.add(run);
  if (!stop) {
    stop = onOrders(refresh);
    refresh();
  }
  return () => {
    watchers.delete(run);
    if (!watchers.size) {
      stop?.();
      stop = null;
    }
  };
}

/** A line at the foot of the page for a few seconds. */
export function say(text: string, tone = '') {
  const id = crypto.randomUUID();
  set({ said: [...state.said.slice(-3), { id, text, tone }] });
  setTimeout(() => set({ said: state.said.filter((one) => one.id !== id) }), tone === 'bad' ? 8000 : 5000);
}

/** Do something to the book. False, and the reason on the page, if refused. */
export async function act(what: 'order' | 'move' | 'protect' | 'cancel' | 'close' | 'close-all' | 'settle' | 'limits' | 'on' | 'off', body: object): Promise<boolean> {
  try {
    await take(api.paperAct(state.money, what, body));
    return true;
  } catch (problem) {
    say(problem instanceof Error ? problem.message : 'The order was not taken', 'bad');
    refresh();
    return false;
  }
}

let settle: ((yes: boolean) => void) | null = null;
/** The second press, or a change of mind. */
export function answer(yes: boolean) {
  settle?.(yes);
  settle = null;
  if (state.review) set({ review: null });
}

/** One press, one order: the ticket makes a request sent twice count once. Off
 *  paper, an order that opens something waits for `answer`. */
export async function place(order: { key: string; side: Side; quantity: number; kind: Kind; product: Product; leverage: number; price?: number; stop?: number; target?: number }): Promise<boolean> {
  const ticket = crypto.randomUUID();
  const { money } = state;
  if (money === 'paper') return act('order', { ticket, ...order });
  const { product, ...rest } = order;
  const asked = isShares(money) ? { ...rest, product } : rest;
  let review: Review;
  try {
    review = await api.paperAct<Review>(money, 'review', asked);
  } catch (problem) {
    say(problem instanceof Error ? problem.message : 'The order was not taken', 'bad');
    return false;
  }
  if (money !== state.money) return false;
  if (!review.reduces) {
    answer(false); // only the newest question stands
    const yes = await new Promise<boolean>((resolve) => {
      settle = resolve;
      set({ review });
    });
    if (!yes || money !== state.money) return false;
  }
  return act('order', { ticket, token: review.pass });
}

export const setDraft = (draft: Draft | null) => set({ draft });
export const editDraft = (part: Partial<Draft>) => {
  if (state.draft) set({ draft: { ...state.draft, ...part } });
};

// --- terms, asked for once a symbol ---------------------------------------------------

const terms = new Map<string, Promise<Terms>>();
export function termsOf(money: Money, key: string): Promise<Terms> {
  const name = `${money} ${key}`;
  let held = terms.get(name);
  if (!held) {
    held = api.paperTerms(money, key).catch((): Terms => ({ ok: false, error: 'The workbench server is not answering' }));
    terms.set(name, held);
    void held.then((answer) => {
      // A refusal may pass (the exchange did not answer): ask again next time.
      if (!answer.ok) terms.delete(name);
    });
  }
  return held;
}

// --- the size last used on each symbol --------------------------------------------------

const SIZES = 'eulerlab.trade.sizes';
const LEVERAGES = 'eulerlab.trade.leverages';
const PRODUCT = 'eulerlab.trade.product';
function numbers(name: string): Record<string, number> {
  try {
    return JSON.parse(window.localStorage.getItem(name) ?? '{}') as Record<string, number>;
  } catch {
    return {};
  }
}
function keepNumber(name: string, key: string, value: number) {
  try {
    window.localStorage.setItem(name, JSON.stringify({ ...numbers(name), [key]: value }));
  } catch {
    /* not remembered */
  }
}
export const lotsOf = (key: string) => {
  const kept = numbers(SIZES)[key];
  return Number.isInteger(kept) && kept > 0 ? kept : 1;
};
export const keepLots = (key: string, lots: number) => keepNumber(SIZES, key, lots);
/** The leverage last used on a coin; none is borrowed until you choose to. */
export function leverageOf({ key, leverages }: Listed): number {
  const kept = numbers(LEVERAGES)[key];
  return Number.isInteger(kept) && kept >= 1 && kept <= Math.max(1, ...leverages) ? kept : 1;
}
export const keepLeverage = (key: string, leverage: number) => keepNumber(LEVERAGES, key, leverage);
export function productOf({ products }: Listed): Product {
  try {
    const kept = window.localStorage.getItem(PRODUCT);
    return products.find((one) => one === kept) ?? products[0];
  } catch {
    return products[0];
  }
}
export function keepProduct(product: Product) {
  try {
    window.localStorage.setItem(PRODUCT, product);
  } catch {
    /* not remembered */
  }
}
