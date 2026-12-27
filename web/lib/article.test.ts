import { test } from 'node:test';
import assert from 'node:assert/strict';

import { blocks, html, inline } from './article.ts';

const TEXT = `# A rule that buys strength

*What it does, and where it fails.*

27 December 2026 · 6 min read

## In short

- First point.
- Second **bold** point.

A line that
wraps, with a source [1].

| Rule | Check |
|---|---|
| Trend | Weekly |

> **An example with made-up numbers.**
> Say a price goes from 100 to 110.

## References

1. Jegadeesh (1993). [Returns to buying (and selling)](https://doi.org/10.1/a_(b)). Accessed 27 December 2026.`;

test('an article is read as its parts, in order', () => {
  assert.deepEqual(
    blocks(TEXT).map((b) => b.kind),
    ['title', 'stand', 'date', 'heading', 'bullets', 'text', 'table', 'quote', 'heading', 'numbers'],
  );
  const table = blocks(TEXT)[6];
  assert.ok(table.kind === 'table' && table.rows.length === 2, 'the dashes under the head are not a row');
  assert.deepEqual(inline('a source [1].'), [{ kind: 'text', text: 'a source' }, { kind: 'mark', text: '1' }, { kind: 'text', text: '.' }]);
});

test('the copy keeps headings, tables and links, and lets no markup through', () => {
  const out = html(TEXT);
  assert.ok(out.includes('<h1>A rule that buys strength</h1>') && out.includes('<th>Rule</th>') && out.includes('<td>Weekly</td>'));
  assert.ok(out.includes('<a href="https://doi.org/10.1/a_(b)">Returns to buying (and selling)</a>'), out);
  assert.ok(out.includes('<sup>[1]</sup>'));
  const bad = html('<img src=x onerror=1> [x](javascript:alert(1)) [y](https://a.b/"onclick=1)');
  assert.ok(!bad.includes('<img') && !bad.includes('href="javascript') && !bad.includes('"onclick'), bad);
});

test('formulas and changed lines are kept to the letter', () => {
  const text = 'Rank by `mul(close, *x*)`.\n\n```\n- old | line\n+ **new** <b>\n```\n\nAfter.';
  const made = blocks(text);
  assert.deepEqual(made.map((b) => b.kind), ['text', 'code', 'text']);
  assert.deepEqual(made[1], { kind: 'code', lines: ['- old | line', '+ **new** <b>'] });
  assert.match(html(text), /<code>mul\(close, \*x\*\)<\/code>/);
  assert.match(html(text), /<pre>- old \| line\n\+ \*\*new\*\* &lt;b&gt;<\/pre>/);
});
