/** Whose money an order uses, and what to call it. Kept apart so it can be tested. */

import type { Broker, Money } from './paper';

export const BROKERS: Broker[] = ['dhan', 'zerodha', 'angel'];
export const WHOSE: Record<Money, string> = { paper: 'Paper', demo: 'Demo', real: 'Real money', dhan: 'Dhan', zerodha: 'Zerodha', angel: 'Angel One' };

/** An Indian broker's account: shares and funds, with real money. */
export const isShares = (money: Money): money is Broker => (BROKERS as Money[]).includes(money);
export const isReal = (money: Money) => money === 'real' || isShares(money);
/** The colour it wears: every real account is red. */
export const toneOf = (money: Money) => (isReal(money) ? 'real' : money);
/** Who holds the orders. */
export const whoOf = (money: Money) => (money === 'paper' ? 'The workbench' : isShares(money) ? WHOSE[money] : 'Delta');

/** The accounts a symbol can be traded in, and the one in use even if it cannot. */
export function choicesFor(symbol: string | null, now: Money): Money[] {
  const venue = symbol?.split(':')[0];
  const all: Money[] = ['paper', ...(venue === 'NSE' ? BROKERS : venue === 'DELTA' ? (['demo', 'real'] as const) : [])];
  return all.includes(now) ? all : [...all, now];
}
