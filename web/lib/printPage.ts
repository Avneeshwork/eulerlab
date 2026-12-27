/** Markdown to the browser's print window, whose "Save as PDF" makes the file (ADR-295).
 *  Printed from a page of its own, so no menu, button or dark background reaches the paper. */

import { html } from './article';

const STYLE = `
  @page { margin: 18mm 16mm; }
  body { margin: 0; color: #111; background: #fff; font: 11pt/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; overflow-wrap: anywhere; }
  h1 { margin: 0 0 6pt; font-size: 21pt; line-height: 1.2; }
  h2 { margin: 20pt 0 6pt; font-size: 14pt; }
  h3 { margin: 12pt 0 4pt; font-size: 11.5pt; }
  h1, h2, h3 { break-after: avoid; }
  p, ul, ol { margin: 0 0 8pt; }
  ul, ol { padding-left: 18pt; }
  li { margin-bottom: 3pt; }
  table { width: 100%; margin: 0 0 10pt; border-collapse: collapse; font-size: 10pt; }
  th, td { padding: 5pt 8pt 5pt 0; border-bottom: 0.5pt solid #bbb; text-align: left; vertical-align: top; overflow-wrap: break-word; }
  tr { break-inside: avoid; }
  thead { display: table-header-group; }
  blockquote { margin: 0 0 10pt; padding: 8pt 12pt; border: 0.5pt solid #bbb; border-radius: 4pt; }
  blockquote p { margin: 0; }
  code, pre { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 9pt; }
  pre { margin: 0 0 10pt; padding: 8pt 10pt; border: 0.5pt solid #bbb; border-radius: 4pt; white-space: pre-wrap; }
  a { color: #111; }
`;

export function printPage(title: string, markdown: string): void {
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0';
  document.body.append(frame);
  const page = frame.contentDocument;
  const view = frame.contentWindow;
  if (!page || !view) return frame.remove();
  // The print window offers the page's title as the file's name.
  const held = document.title;
  page.title = title;
  const style = page.createElement('style');
  style.textContent = STYLE;
  page.head.append(style);
  page.body.innerHTML = html(markdown); // every piece of text is escaped by `html`
  view.addEventListener('afterprint', () => {
    document.title = held;
    frame.remove();
  });
  document.title = title;
  view.focus();
  view.print();
}
