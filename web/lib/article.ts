/** An article's Markdown as blocks to draw, and as HTML to paste elsewhere (ADR-291). Pure. */

export type Inline = { kind: 'text' | 'bold' | 'italic' | 'mark' | 'code'; text: string } | { kind: 'link'; text: string; url: string };
export type Block =
  | { kind: 'title' | 'heading' | 'small' | 'text' | 'stand' | 'date'; text: Inline[] }
  | { kind: 'bullets'; items: Inline[][] }
  | { kind: 'numbers'; items: Inline[][] }
  | { kind: 'quote'; items: Inline[][] }
  | { kind: 'code'; lines: string[] }
  | { kind: 'table'; rows: Inline[][][] };

const PIECE = /`([^`\n]+)`|\*\*([^*]+)\*\*|\*([^*\n]+)\*|\[([^\]]+)\]\((https:\/\/[^\s]+?)\)(?=[.,;\s]|$)|\[(\d{1,2})\]/g;

/** Code, bold, italics, https links and source numbers. Anything else stays as the text it is. */
export function inline(text: string): Inline[] {
  const out: Inline[] = [];
  let at = 0;
  for (const m of text.matchAll(PIECE)) {
    // A source number sits against its word.
    const before = m[6] === undefined ? text.slice(at, m.index) : text.slice(at, m.index).trimEnd();
    if (before) out.push({ kind: 'text', text: before });
    if (m[1] !== undefined) out.push({ kind: 'code', text: m[1] });
    else if (m[2] !== undefined) out.push({ kind: 'bold', text: m[2] });
    else if (m[3] !== undefined) out.push({ kind: 'italic', text: m[3] });
    else if (m[5] !== undefined) out.push({ kind: 'link', text: m[4], url: m[5] });
    else out.push({ kind: 'mark', text: m[6] });
    at = m.index + m[0].length;
  }
  if (at < text.length) out.push({ kind: 'text', text: text.slice(at) });
  return out;
}

const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split('|').map((c) => inline(c.trim()));

export function blocks(text: string): Block[] {
  const out: Block[] = [];
  const lines = text.replace(/\r/g, '').split('\n');
  const run = (from: number, fits: RegExp) => {
    let to = from;
    while (to < lines.length && fits.test(lines[to])) to += 1;
    return lines.slice(from, to);
  };
  for (let i = 0; i < lines.length; ) {
    const line = lines[i];
    const list = /^\s*[-*•] /.test(line) ? /^\s*[-*•] / : /^\s*\d+\. /.test(line) ? /^\s*\d+\. / : null;
    const head = /^(#{1,4}) +(.*)/.exec(line);
    if (/^```/.test(line)) {
      // Kept to the letter: formulas and changed lines are not prose.
      const end = lines.findIndex((l, k) => k > i && /^```\s*$/.test(l));
      out.push({ kind: 'code', lines: lines.slice(i + 1, end < 0 ? lines.length : end) });
      i = end < 0 ? lines.length : end + 1;
    } else if (!line.trim() || /^-{3,}\s*$/.test(line)) i += 1;
    else if (head) {
      out.push({ kind: head[1].length === 1 ? 'title' : head[1].length === 2 ? 'heading' : 'small', text: inline(head[2]) });
      i += 1;
    } else if (/^\s*\|/.test(line)) {
      const found = run(i, /^\s*\|/);
      out.push({ kind: 'table', rows: found.filter((r) => !/^[\s|:-]+$/.test(r)).map(cells) });
      i += found.length;
    } else if (/^>/.test(line)) {
      const found = run(i, /^>/);
      out.push({ kind: 'quote', items: found.map((q) => q.replace(/^>\s?/, '')).filter((q) => q.trim()).map(inline) });
      i += found.length;
    } else if (list) {
      const found = run(i, list);
      out.push({ kind: list.source.includes('\\d') ? 'numbers' : 'bullets', items: found.map((q) => inline(q.replace(list, ''))) });
      i += found.length;
    } else {
      const found = run(i, /^(?!\s*$|#{1,4} |\s*\||>|```|\s*[-*•] |\s*\d+\. )/);
      const said = found.join(' ').trim();
      const kind = i > 0 && out.length === 1 && /^\*[^*]+\*$/.test(said) ? 'stand' : /^\d{1,2} \w+ \d{4} · \d+ min read$/.test(said) ? 'date' : 'text';
      out.push({ kind, text: inline(kind === 'stand' ? said.slice(1, -1) : said) });
      i += Math.max(1, found.length);
    }
  }
  return out;
}

const safe = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const said = (parts: Inline[]) =>
  parts
    .map((p) => {
      const text = safe(p.text);
      if (p.kind === 'link') return `<a href="${safe(p.url)}">${text}</a>`;
      return p.kind === 'bold' ? `<strong>${text}</strong>` : p.kind === 'italic' ? `<em>${text}</em>` : p.kind === 'code' ? `<code>${text}</code>` : p.kind === 'mark' ? `<sup>[${text}]</sup>` : text;
    })
    .join('');

/** What Copy puts on the clipboard, so headings, tables and links survive the paste. */
export function html(text: string): string {
  return blocks(text)
    .map((b) => {
      if (b.kind === 'table') {
        const row = (r: Inline[][], tag: string) => `<tr>${r.map((c) => `<${tag}>${said(c)}</${tag}>`).join('')}</tr>`;
        return `<table>${b.rows.map((r, i) => row(r, i ? 'td' : 'th')).join('')}</table>`;
      }
      if (b.kind === 'code') return `<pre>${safe(b.lines.join('\n'))}</pre>`;
      if (b.kind === 'quote') return `<blockquote>${b.items.map((q) => `<p>${said(q)}</p>`).join('')}</blockquote>`;
      if (b.kind === 'bullets' || b.kind === 'numbers') {
        const tag = b.kind === 'bullets' ? 'ul' : 'ol';
        return `<${tag}>${b.items.map((q) => `<li>${said(q)}</li>`).join('')}</${tag}>`;
      }
      const tag = { title: 'h1', heading: 'h2', small: 'h3', stand: 'p', date: 'p', text: 'p' }[b.kind];
      return `<${tag}>${b.kind === 'stand' ? `<em>${said(b.text)}</em>` : said(b.text)}</${tag}>`;
    })
    .join('\n');
}
