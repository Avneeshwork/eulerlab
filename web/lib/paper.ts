/**
 * The hand-traded paper book, as the page sees it (ADR-249).
 *
 * The server owns it. The page holds one copy, fetched again whenever the live
 * stream says the book changed, and shared by every chart, the ticket and the
 * positions list. Nothing here can reach a real broker.
 */

import { api } from './api';
import { onOrders } from './liveStream';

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
type State = { book: PaperBook | null; problem: string; draft: Draft | null; said: Said[] };

let state: State = { book: null, problem: '', draft: null, said: [] };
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
  const book = await ask;
  if (mine >= shown) {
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

export function refresh() {
  take(api.paperBook()).catch(() => set({ problem: 'The paper order book is not answering' }));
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
export async function act(what: 'order' | 'move' | 'protect' | 'cancel' | 'close' | 'close-all' | 'settle' | 'limits', body: object): Promise<boolean> {
  try {
    await take(api.paperAct(what, body));
    return true;
  } catch (problem) {
    say(problem instanceof Error ? problem.message : 'The order was not taken', 'bad');
    refresh();
    return false;
  }
}

/** One press, one order: the ticket makes a request sent twice count once. */
export const place = (order: { key: string; side: Side; quantity: number; kind: Kind; product: Product; leverage: number; price?: number; stop?: number; target?: number }) =>
  act('order', { ticket: crypto.randomUUID(), ...order });

export const setDraft = (draft: Draft | null) => set({ draft });
export const editDraft = (part: Partial<Draft>) => {
  if (state.draft) set({ draft: { ...state.draft, ...part } });
};

// --- terms, asked for once a symbol ---------------------------------------------------

const terms = new Map<string, Promise<Terms>>();
export function termsOf(key: string): Promise<Terms> {
  let held = terms.get(key);
  if (!held) {
    held = api.paperTerms(key).catch((): Terms => ({ ok: false, error: 'The workbench server is not answering' }));
    terms.set(key, held);
    void held.then((answer) => {
      // A refusal may pass (the exchange did not answer): ask again next time.
      if (!answer.ok) terms.delete(key);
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
