/** Sums and words for paper orders, kept apart so they can be tested. */

/** Decimals a price step needs: 0.05 shows two, 0.0001 four. */
export function digitsOf(tick: number): number {
  let digits = 0;
  while (digits < 8 && Math.abs(tick * 10 ** digits - Math.round(tick * 10 ** digits)) > 1e-9) digits += 1;
  return digits;
}

/** The nearest price the exchange accepts. */
export const onTick = (price: number, tick: number) => Number((Math.max(1, Math.round(price / tick)) * tick).toFixed(digitsOf(tick)));

/** Rupees made (or lost) by `quantity` (negative when sold) from one price to another. */
export const gain = (quantity: number, from: number, to: number, worth: number) => quantity * (to - from) * worth;

export function rupees(value: number): string {
  const size = Math.abs(value);
  const text = size.toLocaleString('en-IN', size < 1000 ? { minimumFractionDigits: 2, maximumFractionDigits: 2 } : { maximumFractionDigits: 0 });
  return `${value < 0 ? '−' : ''}₹${text}`;
}
/** With a sign even when positive. */
export const rupeeMove = (value: number) => (value > 0 ? '+' : '') + rupees(value);

/** `2 lots`, `10 shares`, `5 contracts`. */
export function sizeOf(key: string, quantity: number, lot: number): string {
  const count = Math.abs(quantity) / lot;
  const word = key.startsWith('OPT:') ? 'lot' : key.startsWith('DELTA:') ? 'contract' : 'share';
  return `${count.toLocaleString('en-IN')} ${word}${count === 1 ? '' : 's'}`;
}

/** The order a click at a price means: buying above the market, or selling
 *  below it, is a stop order; the other two are limits. */
export const kindAt = (side: 'buy' | 'sell', price: number, market: number): 'limit' | 'stop' =>
  (side === 'buy' ? price > market : price < market) ? 'stop' : 'limit';
