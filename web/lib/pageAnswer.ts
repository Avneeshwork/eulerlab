/**
 * An answer from what the page already says, for when nothing else could answer (ADR-251).
 * A sentence counts only when it holds at least two of the question's words and most of
 * them. One shared word was enough until 2026-12-25, so "is the market closed today" was
 * answered with the page's note on the trend (ADR-260). Nothing is better than that.
 */

const COMMON = new Set('what which when where does that this with from have been were your much many most there about should would could they them than then into only after more tell show'.split(' '));

/** Words that carry meaning, cut to five letters so "strategies" meets "strategy". */
const words = (text: string): Set<string> =>
  new Set((text.toLowerCase().match(/[a-z]{4,}/g) ?? []).filter((w) => !COMMON.has(w)).map((w) => w.slice(0, 5)));

export function fromThePage(question: string, said: { line: string; tips?: string[]; facts?: string } | undefined, most = 2): string {
  if (!said) return '';
  const asked = words(question);
  const lines = [...new Set([said.line, ...(said.tips ?? []), ...(said.facts ?? '').split('\n')])].filter(Boolean);
  return lines
    .map((line, i) => ({ line, i, shared: [...words(line)].filter((w) => asked.has(w)).length }))
    .filter((x) => x.shared >= 2 && x.shared >= asked.size * 0.6)
    .sort((a, b) => b.shared - a.shared || a.i - b.i)
    .slice(0, most)
    .map((x) => x.line)
    .join('\n');
}
