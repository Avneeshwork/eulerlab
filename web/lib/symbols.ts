/** What a chart symbol is called, and where its candles come from. */

/** Drawn from the live venue alone; we store no bars for these names. */
export const INDICES = ['NIFTY 50', 'NIFTY BANK', 'SENSEX', 'INDIA VIX', 'NIFTY 500', 'NIFTY MIDCAP 150', 'NIFTY SMALLCAP 250'].map((name) => `NSE:${name}`);
export const COINS = ['BTCUSD', 'ETHUSD', 'SOLUSD', 'XRPUSD', 'BNBUSD', 'DOGEUSD'].map((coin) => `DELTA:${coin}`);

/** Whether we hold our own bars for a charted symbol, and under what name.
 *
 *  The embed's symbol and ours are not the same string: it wants
 *  `NSE:RELIANCE` and `BINANCE:BTCUSDT`, while the panel wants `RELIANCE` and
 *  the crypto archive wants `BTCUSDT`. Keeping that translation in one place
 *  beats scattering it through the render.
 *
 *  Returns null for anything not landed — US listings, sovereign yields, the
 *  dollar index — so those show the embed alone rather than an empty panel
 *  claiming we hold data we do not.
 */
export function ownOf(charted: string): { symbol: string; assetClass: string; live?: string } | null {
  const [venue, rest] = charted.includes(':') ? charted.split(':') : ['', charted];
  if (venue === 'OPT') return { symbol: charted.split(':').slice(1).join(' '), assetClass: 'live', live: charted };
  if (venue === 'DELTA' || INDICES.includes(charted)) return { symbol: rest, assetClass: 'live', live: charted };
  if (venue === 'NSE') return { symbol: rest, assetClass: 'equity', live: charted };
  if (venue === 'BINANCE') return { symbol: rest, assetClass: 'crypto' };
  if (venue === 'FX' || venue === 'FX_IDC') return { symbol: rest, assetClass: 'fx' };
  return null;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Short enough for a tab: `NIFTY 29 Dec 26000 CE`. */
export function symbolName(key: string): string {
  const [venue, name, expiry, strike, right] = key.split(':');
  if (venue !== 'OPT') return name ?? key;
  const [, month, day] = expiry.split('-').map(Number);
  return `${name} ${day} ${MONTHS[month - 1]} ${strike} ${right}`;
}

const OPEN = 'eulerlab.trade.open';

/** Open the Live charts page on a symbol, from anywhere. */
export function openTrade(symbol: string): void {
  try {
    window.sessionStorage.setItem(OPEN, symbol);
  } catch {
    /* it opens on the last layout instead */
  }
  window.location.hash = 'trade';
}

/** The symbol another page asked for, once. */
export function askedSymbol(): string {
  try {
    const symbol = window.sessionStorage.getItem(OPEN) ?? '';
    window.sessionStorage.removeItem(OPEN);
    return ownOf(symbol) ? symbol : '';
  } catch {
    return '';
  }
}
