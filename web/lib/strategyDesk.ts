/** What the strategy library adds up to, for its drawers and for whoever sits there (ADR-251). */

import type { Fleet, FleetStrategy, StrategyVerdict } from './api';
import { headlineSharpe } from './api.ts';
import type { Say } from './desk';

export function verdictOf(s: FleetStrategy): StrategyVerdict {
  return s.table?.verdict ?? (headlineSharpe(s) === null ? 'not_run' : s.clears_bar ? 'beats_bar' : 'positive');
}

/** Put away from the default list: archived by the operator, or killed by the gate
 *  (ADR-205). A KILL card is dead (CLAUDE.md); it stays in the archived view. So does one
 *  with no stored report, except your own from the builder: you want to see it to run it. */
export function isAway(s: FleetStrategy): boolean {
  if (s.archived || (s.gate_verdict ?? '').toUpperCase() === 'KILL') return true;
  return s.kind !== 'builder' && !s.table?.period?.[0];
}

export const plainTitle = (title: string): string => title.replace(/^H-\d+\s*·\s*/, '');

export function drawersOf(strategies: FleetStrategy[]): Record<StrategyVerdict, number> {
  const count: Record<StrategyVerdict, number> = { beats_bar: 0, positive: 0, loses: 0, not_run: 0 };
  for (const s of strategies) count[verdictOf(s)] += 1;
  return count;
}

const pct = (value: number) => `${value > 0 ? '+' : ''}${(value * 100).toFixed(0)}%`;

export function sayLibrary(fleet: Fleet): Say {
  const shown = fleet.strategies.filter((s) => !isAway(s));
  const count = drawersOf(shown);
  const ranked = shown
    .filter((s) => headlineSharpe(s) !== null)
    .sort((a, b) => (headlineSharpe(b) ?? 0) - (headlineSharpe(a) ?? 0));
  const best = ranked[0];
  const run = shown.length - count.not_run;
  const line =
    run === 0
      ? `${shown.length} strategies on the shelf and none has been backtested yet. Pick one and press Backtest.`
      : count.beats_bar === 0
        ? `${run} of ${shown.length} strategies have been backtested. None beats what luck alone would give, so none has earned real money.`
        : `${count.beats_bar} of ${run} backtested strategies ${count.beats_bar === 1 ? 'does' : 'do'} better than luck would. ${count.positive} made money but could be luck, and ${count.loses} lost.`;
  const describe = (s: FleetStrategy) =>
    `${plainTitle(s.title)}: Sharpe ${headlineSharpe(s)?.toFixed(2)}, total ${s.result.total_return === undefined ? 'n/a' : pct(s.result.total_return)}, worst fall ${s.result.max_drawdown === undefined ? 'n/a' : pct(s.result.max_drawdown)}`;
  return {
    line,
    notes: [
      { label: 'Beat luck', value: String(count.beats_bar), tone: count.beats_bar ? 'up' : undefined },
      { label: 'Luck bar', value: fleet.bar.toFixed(2), title: fleet.bar_note },
      { label: 'Backtested', value: `${run}/${shown.length}` },
      ...(best ? [{ label: 'Best Sharpe', value: (headlineSharpe(best) ?? 0).toFixed(2), title: plainTitle(best.title) }] : []),
    ],
    spark: best?.result.curve,
    tips: ranked.slice(0, 4).map((s, i) => `${i === 0 ? 'The best one here is' : 'Then'} ${describe(s)}.`),
    facts: [`The luck bar is a Sharpe of ${fleet.bar.toFixed(2)}.`, ...ranked.slice(0, 15).map(describe)].join('\n'),
  };
}
