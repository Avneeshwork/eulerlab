/**
 * An answer from what the page already says, for when no model can be reached (ADR-251).
 * The page's own sentences that share the most words with the question, or nothing: an
 * agent's record of its last run is a poor answer to "how many beat the bar?" when the
 * number is on the screen.
 */

const COMMON = new Set('what which when where does that this with from have been were your much many most there about should would could they them than then into only after more tell show'.split(' '));

/** Words that carry meaning, cut to five letters so "strategies" meets "strategy". */
const words = (text: string): Set<string> =>
  new Set((text.toLowerCase().match(/[a-z]{4,}/g) ?? []).filter((w) => !COMMON.has(w)).map((w) => w.slice(0, 5)));

export function fromThePage(question: string, said: { line: string; tips?: string[]; facts?: string } | undefined, most = 3): string {
  if (!said) return '';
  const asked = words(question);
  const lines = [...new Set([said.line, ...(said.tips ?? []), ...(said.facts ?? '').split('\n')])].filter(Boolean);
  return lines
    .map((line, i) => ({ line, i, shared: [...words(line)].filter((w) => asked.has(w)).length }))
    .filter((x) => x.shared > 0)
    .sort((a, b) => b.shared - a.shared || a.i - b.i)
    .slice(0, most)
    .map((x) => x.line)
    .join('\n');
}
