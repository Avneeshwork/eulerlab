'use client';

/** One page of Markdown, drawn the same wherever something long is read (ADR-291, ADR-295). */

import { blocks } from '@/lib/article';
import type { Inline } from '@/lib/article';

import './docPage.css';

const Words = ({ parts }: { parts: Inline[] }) =>
  parts.map((p, i) =>
    p.kind === 'link' ? (
      <a key={i} href={p.url} target="_blank" rel="noreferrer">
        {p.text}
      </a>
    ) : p.kind === 'bold' ? (
      <b key={i}>{p.text}</b>
    ) : p.kind === 'italic' ? (
      <em key={i}>{p.text}</em>
    ) : p.kind === 'code' ? (
      <code key={i}>{p.text}</code>
    ) : p.kind === 'mark' ? (
      <sup key={i}>{p.text}</sup>
    ) : (
      p.text
    ),
  );

/** Markdown as a page to read: an article, or an agent's request. */
export function DocPage({ text }: { text: string }) {
  return (
    <div className="ct-page">
      {blocks(text).map((b, i) => {
        if (b.kind === 'table') {
          const [head, ...rows] = b.rows;
          return (
            <div key={i} className="ct-table">
              <table>
                <thead>
                  <tr>{head.map((c, k) => <th key={k}><Words parts={c} /></th>)}</tr>
                </thead>
                <tbody>
                  {rows.map((r, k) => (
                    <tr key={k}>{r.map((c, n) => <td key={n}><Words parts={c} /></td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (b.kind === 'quote') return <blockquote key={i}>{b.items.map((q, k) => <p key={k}><Words parts={q} /></p>)}</blockquote>;
        if (b.kind === 'bullets' || b.kind === 'numbers') {
          const List = b.kind === 'bullets' ? 'ul' : 'ol';
          return <List key={i}>{b.items.map((q, k) => <li key={k}><Words parts={q} /></li>)}</List>;
        }
        if (b.kind === 'code') return <pre key={i}>{b.lines.map((l, k) => <span key={k} data-line={l[0] === '+' ? 'in' : l[0] === '-' ? 'out' : undefined}>{`${l}\n`}</span>)}</pre>;
        if (b.kind === 'title') return <h1 key={i}><Words parts={b.text} /></h1>;
        if (b.kind === 'heading') return <h2 key={i}><Words parts={b.text} /></h2>;
        if (b.kind === 'small') return <h4 key={i}><Words parts={b.text} /></h4>;
        return <p key={i} data-kind={b.kind}><Words parts={b.text} /></p>;
      })}
    </div>
  );
}
