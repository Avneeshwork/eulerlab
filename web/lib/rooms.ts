/**
 * The six rooms of the workbench (ADR-251), and who sits in each. Settings is the drawer
 * at the end of the bar (ADR-252): the data, the logins, how the screen looks.
 *
 * The top bar shows the rooms; the room you are in shows its own pages beside it, so
 * every page is two clicks away and nothing hides behind a Tools page. Each page has one
 * member of staff at a desk: a real agent of `config/agents`, so what they say, whether
 * they are typing and what you ask them all come from that agent's records.
 *
 * Old links keep working: every page keeps the address it had.
 */

export type RoomId = 'today' | 'ideas' | 'strategies' | 'trade' | 'portfolio' | 'office' | 'settings';

/** One page of a room. `hash` is its address, `#live/performance`. */
export type RoomPage = { label: string; hash: string };

export type Room = { id: RoomId; label: string; pages: RoomPage[] };

export const ROOMS_NAV: Room[] = [
  { id: 'today', label: 'Today', pages: [{ label: 'Today', hash: 'dashboard' }] },
  {
    id: 'ideas',
    label: 'Ideas',
    pages: [
      { label: 'Stock picks', hash: 'screener' },
      { label: 'Monthly plan', hash: 'sip' },
    ],
  },
  {
    id: 'strategies',
    label: 'Strategies',
    pages: [
      { label: 'Library', hash: 'strategies' },
      { label: 'Build one', hash: 'builder' },
      { label: 'Papers', hash: 'research' },
    ],
  },
  {
    id: 'trade',
    label: 'Trade',
    pages: [
      { label: 'Live charts', hash: 'trade' },
      { label: 'Options', hash: 'options' },
      { label: 'Study charts', hash: 'charts' },
    ],
  },
  {
    id: 'portfolio',
    label: 'Portfolio',
    pages: [
      { label: 'Books', hash: 'live' },
      { label: 'Performance', hash: 'live/performance' },
      { label: 'Risk', hash: 'live/risk' },
      { label: 'Orders', hash: 'live/desk' },
    ],
  },
  {
    id: 'office',
    label: 'Office',
    pages: [
      { label: 'Floor', hash: 'agents' },
      { label: 'Results', hash: 'agents/results' },
      { label: 'Content', hash: 'agents/content' },
    ],
  },
  {
    id: 'settings',
    label: 'Settings',
    pages: [
      { label: 'General', hash: 'settings' },
      { label: 'Data', hash: 'settings/data' },
      { label: 'Data quality', hash: 'settings/quality' },
      { label: 'Broker logins', hash: 'settings/logins' },
    ],
  },
];

/** Pages reached from another page keep that page's place in the bar lit. */
const INSIDE: Record<string, string> = { report: 'strategies', deployment: 'live' };

/** Old addresses that opened a page which has moved. */
export const MOVED: Record<string, string> = { tools: 'settings/data', instruments: 'settings/data' };

/** Which room and which of its pages an address belongs to. */
export function whereIs(page: string, rest = ''): { room: Room; page: RoomPage } {
  const base = INSIDE[page] ?? page;
  const full = rest && !INSIDE[page] ? `${base}/${rest}` : base;
  for (const want of [full, base]) {
    for (const room of ROOMS_NAV) {
      const found = room.pages.find((p) => p.hash === want);
      if (found) return { room, page: found };
    }
  }
  return { room: ROOMS_NAV[0], page: ROOMS_NAV[0].pages[0] };
}

export type Prop = 'cat' | 'cards' | 'flask' | 'blocks' | 'books' | 'rack' | 'safe' | 'gauge' | 'board' | 'lamp' | 'jar';

export type Host = {
  /** What you call them. */
  name: string;
  /** Their job, under the name. */
  role: string;
  /** The agent they are (`config/agents/<agent>.yaml`): its state is theirs. */
  agent: string;
  /** What stands on the desk beside them. */
  prop: Prop;
  /** Said until the page has something to say. */
  hello: string;
  /** Questions worth asking here. */
  asks: string[];
};

export const HOSTS: Record<string, Host> = {
  dashboard: {
    name: 'Tara',
    role: 'market desk',
    agent: 'market_brief',
    prop: 'cat',
    hello: 'Reading the market for you.',
    asks: ['How is the market today?', 'What should I watch?', 'How are my paper books doing?'],
  },
  screener: {
    name: 'Kabir',
    role: 'stock research',
    agent: 'stock_research',
    prop: 'cards',
    hello: 'Pulling the latest lists.',
    asks: ['Which stocks are on both lists?', 'How is the rating worked out?', 'What are the weak points of these models?'],
  },
  sip: {
    name: 'Kabir',
    role: 'stock research',
    agent: 'stock_research',
    prop: 'jar',
    hello: 'Pick something to invest in every month and I will show what it would have become.',
    asks: ['What is XIRR?', 'Monthly or all at once?'],
  },
  strategies: {
    name: 'Ved',
    role: 'strategy lab',
    agent: 'lab',
    prop: 'flask',
    hello: 'Opening the library.',
    asks: ['Which strategies beat the luck bar?', 'What did the last backtests find?', 'What does Sharpe mean?'],
  },
  builder: {
    name: 'Ved',
    role: 'strategy lab',
    agent: 'lab',
    prop: 'blocks',
    hello: 'Say what to trade, when to buy and when to sell. I will read it back to you before we test it.',
    asks: ['What makes a rule overfit?', 'How big should a position be?'],
  },
  research: {
    name: 'Noor',
    role: 'library',
    agent: 'research',
    prop: 'books',
    hello: 'Fetching the shelves.',
    asks: ['Which papers have we tested?', 'Which paper idea worked best?', 'What have we learned about momentum?'],
  },
  settings: {
    name: 'Arjun',
    role: 'data room',
    agent: 'data',
    prop: 'rack',
    hello: 'Counting what we hold.',
    asks: ['Which datasets are behind?', 'Is the data good enough to backtest?'],
  },
  live: {
    name: 'Dev',
    role: 'risk desk',
    agent: 'operations',
    prop: 'safe',
    hello: 'Adding up the books.',
    asks: ['How are my paper books doing?', 'Which book is losing the most?', 'Is anything stuck?'],
  },
  agents: {
    name: 'Meera',
    role: 'front office',
    agent: 'watchdog',
    prop: 'board',
    hello: 'Collecting what everyone finished.',
    asks: ['What did the agents do today?', 'What needs my decision?', 'Is anything failing?'],
  },
  trade: {
    name: 'Zoya',
    role: 'dealing desk',
    agent: 'operations',
    prop: 'gauge',
    hello: 'Charts are up.',
    asks: ['How is the market today?', 'What is my open paper position?'],
  },
};
HOSTS.charts = HOSTS.trade;
HOSTS.options = {
  ...HOSTS.trade,
  asks: ['What is the option chain saying?', 'What does open interest tell me?', 'What is implied volatility?'],
};
HOSTS.report = {
  ...HOSTS.strategies,
  hello: 'Here is the full report.',
  asks: ['Is this result luck?', 'What does the drawdown mean?', 'What would break this strategy?'],
};
HOSTS.deployment = { ...HOSTS.live, hello: 'Here is this book, against its own backtest.' };

export const hostOf = (page: string): Host => HOSTS[page] ?? HOSTS.dashboard;

/** NSE's cash session from the clock alone. A holiday is not known here, so it says "hours". */
export function marketHours(now: number): { open: boolean; line: string } {
  const ist = new Date(now + 330 * 60_000);
  const day = ist.getUTCDay();
  const minute = ist.getUTCHours() * 60 + ist.getUTCMinutes();
  const [start, end] = [9 * 60 + 15, 15 * 60 + 30];
  const left = (m: number) => (m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`);
  if (day >= 1 && day <= 5) {
    if (minute < start) return { open: false, line: `Market hours start in ${left(start - minute)}` };
    if (minute < end) return { open: true, line: `Market hours, ${left(end - minute)} left` };
  }
  return { open: false, line: 'After market hours' };
}
