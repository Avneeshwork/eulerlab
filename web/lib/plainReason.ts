/**
 * Why something failed, in one line a person can read.
 *
 * A paper book's reason is whatever the run raised: sometimes a sentence,
 * sometimes a whole Python traceback, which filled the card (2026-12-24). This
 * takes the last error in it and drops the machinery around the message. The
 * full text is still shown when the row is opened.
 */
export function plainReason(text: string): string {
  const raw = text.replace(/\s+/g, ' ').trim();
  if (!raw) return '';
  // The last "SomethingError: message" is the one that stopped the run.
  const errors = [...raw.matchAll(/\b[A-Z]\w*(?:Error|Exception)\b:\s*/g)];
  const last = errors.at(-1);
  const traced = raw.includes('Traceback (most recent call last)');
  const before = last && !traced ? raw.slice(0, last.index).replace(/[:\s]+$/, '') : '';
  let message = last ? raw.slice(last.index + last[0].length) : raw;

  const missing = message.match(/\[Errno 2\][^']*'([^']+)'/);
  if (missing) message = `a file is missing (${missing[1].split('/').slice(-2).join('/')})`;
  const card = message.match(/no card at (\S+?)['"]?$/);
  if (card) message = `its strategy file is missing (${card[1]})`;
  message = message.replace(/^['"]|['"]$/g, '');

  const whole = before ? `${before}: ${message}` : message;
  return whole.charAt(0).toUpperCase() + whole.slice(1);
}
