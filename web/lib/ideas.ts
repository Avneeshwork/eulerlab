/** The Ideas page's words and order, apart from its screen (ADR-263). */

import type { IdeaModel, Screener, ScreenerStock, StockIdea } from './api';
import type { Say } from './desk';

/** At most this many stocks side by side in one question. */
export const COMPARE = 4;

export type SortKey = 'rating' | 'day' | 'weight' | 'since' | 'month' | 'year' | 'pe';

const pct = (v: number | null | undefined, digits = 0): string =>
  v === null || v === undefined ? 'unknown' : `${v >= 0 ? '+' : '−'}${Math.abs(v * 100).toFixed(digits)}%`;

/** Where a stock stands in its holding, for a model that holds for a set time. */
export function dayOf(idea: StockIdea): string {
  if (idea.day === undefined) return '';
  return idea.day === 0 ? 'New: buys at the next open' : `Day ${idea.day} of ${idea.days}`;
}

const valueOf = (idea: StockIdea, stock: ScreenerStock | undefined, key: SortKey): number | null | undefined => {
  if (key === 'month') return stock?.change_1m;
  if (key === 'year') return stock?.momentum_12_1;
  if (key === 'pe') return stock?.pe;
  return idea[key];
};

/** Sorted by one column. What is not known goes last either way; ties keep the model's own order. */
export function sorted(ideas: StockIdea[], stocks: Record<string, ScreenerStock>, key: SortKey, down: boolean): StockIdea[] {
  const of = (i: StockIdea) => valueOf(i, stocks[i.symbol], key);
  return [...ideas].sort((a, b) => {
    const x = of(a);
    const y = of(b);
    if (x === null || x === undefined) return y === null || y === undefined ? 0 : 1;
    if (y === null || y === undefined) return -1;
    return down ? y - x : x - y;
  });
}

/** The question the Compare button asks. */
export function comparison(symbols: string[]): string {
  return `Compare ${symbols.slice(0, -1).join(', ')} and ${symbols[symbols.length - 1]}`;
}

const line = (idea: StockIdea, stock: ScreenerStock | undefined): string =>
  [
    `${idea.symbol}: ${idea.rating ?? 'not'} rated`,
    ...idea.reasons.slice(0, 3).map((r) => r.value),
    dayOf(idea),
    stock ? `month ${pct(stock.change_1m)}, P/E ${stock.pe ?? 'unknown'}` : '',
    stock?.results_on ? `results ${stock.results_on}` : '',
  ]
    .filter(Boolean)
    .join('; ');

/** What whoever sits on this page says, and what a question about it carries. */
export function sayIdeas(page: Screener, model: IdeaModel): Say {
  const [test] = model.evidence.filter((e) => !e.error);
  const both = page.models.length > 1 ? Object.keys(page.stocks).filter((s) => page.models.every((m) => m.ideas.some((i) => i.symbol === s))) : [];
  const top = sorted(model.ideas, page.stocks, 'rating', true);
  const which = model.kind === 'long' ? 'long-term' : 'swing';
  const fresh = model.ideas.filter((i) => i.day === 0).map((i) => i.symbol);
  const lead = top.length
    ? `${top
        .slice(0, 3)
        .map((i) => i.symbol)
        .join(', ')} ${top.length === 1 ? 'is' : 'are'} rated highest on the ${which} list, from prices of ${page.as_of}.`
    : `The ${which} model holds nothing today.`;
  return {
    line: model.kind === 'swing' ? `${lead} ${fresh.length ? `New to buy at the next open: ${fresh.join(', ')}.` : 'It has nothing new to buy at the next open.'}` : lead,
    notes: [
      { label: 'On the list', value: String(model.ideas.length) },
      ...(test
        ? [
            { label: 'Years up', value: `${test.years_up} of ${test.years?.length}`, title: test.label },
            { label: 'Worst fall', value: pct(test.max_drawdown), tone: 'down' as const, title: test.label },
          ]
        : []),
      { label: 'On both lists', value: String(both.length) },
    ],
    tips: [model.rating, ...model.weak],
    facts: [`${model.title}, the ${which} list. ${model.what}`, `Rating: ${model.rating}`, ...top.map((i) => line(i, page.stocks[i.symbol]))].join('\n'),
  };
}
