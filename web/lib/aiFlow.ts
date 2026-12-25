/**
 * Pure helpers for the AI tab (ADR-151): which view an old link opens, which
 * results a filter shows, and what ran today. Kept apart from the component so
 * `npm test` can pin them.
 */

export type AiView = 'office' | 'results' | 'content';
export type ResultFilter = 'research' | 'verdicts' | 'checks' | 'brief' | 'all';

/**
 * The office has had ten, five and now three pages; links and bookmarks still name the
 * old ones (`#agents/inbox`, the market brief's `#agents/brief`). Each old name opens the
 * page that now holds it: what an agent card, the org chart or the schedule showed is on
 * the desks of the floor.
 */
export function openView(name: string): { view: AiView; filter?: ResultFilter } {
  switch (name) {
    case 'overview':
    case 'inbox':
    case 'results':
    case 'research-results':
    case 'log':
      return { view: 'results' };
    case 'content':
      return { view: 'content' };
    case 'brief':
      return { view: 'results', filter: 'brief' };
    default:
      return { view: 'office' };
  }
}

type Filterable = { kind: string; pipeline: boolean };

export function filterResults<T extends Filterable>(results: T[], filter: ResultFilter): T[] {
  switch (filter) {
    case 'research':
      return results.filter((r) => r.pipeline);
    case 'verdicts':
      return results.filter((r) => r.kind === 'verdict' || r.kind === 'paper');
    case 'checks':
      return results.filter((r) => !r.pipeline && r.kind !== 'brief');
    case 'brief':
      return results.filter((r) => r.kind === 'brief');
    default:
      return results;
  }
}

/** The IST calendar day of an ISO time, `YYYY-MM-DD`; empty for a bad time. */
export function istDay(at: string): string {
  const t = new Date(at).getTime();
  if (!at || Number.isNaN(t)) return '';
  return new Date(t + 330 * 60_000).toISOString().slice(0, 10);
}

/** "12 s ago", "4 min ago", "3 h ago", "2 d ago". */
export function ago(at: string, now: number): string {
  const t = new Date(at).getTime();
  if (!at || Number.isNaN(t)) return '';
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}
