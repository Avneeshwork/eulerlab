/** The paper books, added up the same way wherever they are named (ADR-251). */

import type { Say } from './desk';

/** What `/api/data/coverage` calls the books' rows (`ingest/coverage._paper_rows`). */
export const PAPER_GROUP = 'Paper trading';

/** How many books are behind the day they should reach, and the day the rest reach. A book
 *  that stopped on an error is not behind: updating it again would not help. */
export function booksDue(rows: { group: string; status: string; last: string; expected: string }[]): { behind: number; through: string } {
  const books = rows.filter((r) => r.group === PAPER_GROUP);
  const days = books.filter((r) => r.status === 'ok' && r.last).map((r) => r.last).sort();
  return { behind: books.filter((r) => r.status === 'behind' || r.status === 'stale').length, through: days[days.length - 1] ?? '' };
}

type Book = {
  status: string;
  capital: number;
  state: { status?: string; capital?: number; invested?: number; equity?: number; total_return?: number; traded_through?: string | null; reason?: string };
};

/** `trading` has a price history; `waiting` has not traded yet; `stuck` stopped on an error; `ended` is over. */
export type BookGroup = 'trading' | 'waiting' | 'stuck' | 'ended';

export function groupOf(book: Book): BookGroup {
  if (book.status !== 'active') return 'ended';
  if (book.state?.status === 'error') return 'stuck';
  return book.state?.equity === undefined || !book.state.traded_through ? 'waiting' : 'trading';
}

/** Whether a book has run and booked nothing. Its return of 0% is not a result (ADR-271). */
export function noTrades(state: { fills_total?: number }): boolean {
  return state.fills_total === 0;
}

/** The backtest's figures beside a paper book. The Sharpe at realistic fills has no yearly
 *  return of its own, so none is shown with it: the stored one is from another test, at ideal
 *  prices, and −0.56 once stood beside +11.6% a year. */
export function backtestFigures(sharpe: number | null, annual: number | null | undefined, realistic: boolean): string {
  if (sharpe === null) return ' report';
  if (realistic) return `: Sharpe ${sharpe.toFixed(2)} at realistic fills`;
  return `: Sharpe ${sharpe.toFixed(2)}${annual === null || annual === undefined ? '' : ` · ${pct(annual)}/yr`}`;
}

/** What the books that trade have made together, on the money put into them. */
export function bookTotals(books: Book[]): { trading: number; waiting: number; stuck: number; ended: number; put: number; made: number; back: number } {
  const count = { trading: 0, waiting: 0, stuck: 0, ended: 0 };
  let put = 0;
  let made = 0;
  for (const book of books) {
    const group = groupOf(book);
    count[group] += 1;
    if (group !== 'trading') continue;
    // Money added later is not profit: 70,000 of it once read as a gain here.
    const capital = book.state.invested ?? book.state.capital ?? book.capital;
    put += capital;
    made += (book.state.equity ?? capital) - capital;
  }
  return { ...count, put, made, back: put ? made / put : 0 };
}

/** What a book made on its last traded day, in rupees, without money put in or taken out. */
export function lastDay(state: { curve?: [string, number][]; flows?: { amount: number; applied_day?: string }[] }): { day: string; made: number } | null {
  const [before, last] = (state.curve ?? []).slice(-2);
  if (!last) return null;
  const moved = (state.flows ?? []).filter((flow) => flow.applied_day === last[0]).reduce((sum, flow) => sum + flow.amount, 0);
  return { day: last[0], made: last[1] - before[1] - moved };
}

const rupees = (value: number) => `${value < 0 ? '−' : ''}₹${Math.abs(Math.round(value)).toLocaleString('en-IN')}`;
const pct = (value: number) => `${value < 0 ? '−' : '+'}${Math.abs(value * 100).toFixed(1)}%`;

/** What the risk desk says about the paper books. `name` turns a strategy id into its name. */
export function sayBooks(books: (Book & { strategy_id: string })[], name: (id: string) => string): Say {
  const sum = bookTotals(books);
  const ranked = books
    .filter((b) => groupOf(b) === 'trading' && b.state.total_return !== undefined)
    .sort((a, b) => (b.state.total_return ?? 0) - (a.state.total_return ?? 0));
  const [best, worst] = [ranked[0], ranked[ranked.length - 1]];
  const one = (b: (typeof ranked)[number]) => `${name(b.strategy_id)} at ${pct(b.state.total_return ?? 0)}`;
  const line =
    sum.trading === 0
      ? `No paper book has traded yet. ${sum.waiting} are waiting for their first trade.`
      : `Your ${sum.trading} paper books are ${sum.made < 0 ? 'down' : 'up'} ${rupees(Math.abs(sum.made))} (${pct(sum.back)}) together. The best is ${one(best)}.`;
  return {
    line,
    tone: sum.stuck ? 'warn' : undefined,
    notes: [
      ...(sum.trading ? [{ label: 'Made on paper', value: pct(sum.back), tone: sum.back >= 0 ? ('up' as const) : ('down' as const), title: rupees(sum.made) }] : []),
      { label: 'Trading', value: String(sum.trading) },
      { label: 'Waiting', value: String(sum.waiting) },
      { label: 'Stuck', value: String(sum.stuck), tone: sum.stuck ? 'warn' : undefined },
    ],
    tips: [
      ...(worst && worst !== best ? [`The weakest is ${one(worst)}.`] : []),
      ...(sum.stuck ? [`${sum.stuck} stopped on an error. Press "stuck" below to see why.`] : []),
      ...(sum.ended ? [`${sum.ended} are over: stopped by you, or halted because something no longer matched.`] : []),
    ],
    facts: ranked.map(one).join('\n'),
  };
}
