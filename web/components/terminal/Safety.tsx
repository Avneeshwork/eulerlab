'use client';

/** Every control that can stop trading: how it stands now, and what it does to
 *  new orders and to what is already open. */

import type { ReactNode } from 'react';
import { TwoPress } from '@/components/terminal/ui';
import { api } from '@/lib/api';
import { act, refresh, say, type Money, type PaperBook } from '@/lib/paper';
import { rupees } from '@/lib/paperMath';
import { isReal, isShares, whoOf } from '@/lib/whose';

type Row = { name: string; now: string; tone?: 'up' | 'down'; opens: string; held: string; button?: ReactNode };

async function kill() {
  try {
    const done = await api.kill('operator pressed the kill switch on the Trade page');
    say(done.closing ? `Kill switch on. Gap fade bot: ${done.closing}` : 'Kill switch on. No new orders', 'bad');
  } catch (problem) {
    say(problem instanceof Error ? problem.message : 'The kill switch did not answer. Run make delta-stop, or make broker-stop', 'bad');
  }
  refresh();
}

function rowsOf(book: PaperBook, money: Money, onLimits: () => void): Row[] {
  const { limits, killed, stopped, account } = book;
  const real = isReal(money);
  const shares = isShares(money);
  const noKey = money === 'real' && account?.missing.some((one) => one.startsWith('Delta_Stop'));
  const rows: Row[] = [];
  if (real && account)
    rows.push({
      name: 'Real money switch',
      now: account.on ? 'On until midnight' : 'Off',
      tone: account.on ? 'down' : undefined,
      opens: 'Off: none can be sent',
      held: 'Stay open. You can still close them',
      button: account.on && <button type="button" onClick={() => void act('off', {})}>Switch off</button>,
    });
  rows.push({
    name: 'Daily loss limit',
    now: stopped ? 'Reached today' : limits.loss === null ? 'Not set' : `Stops at −${rupees(limits.loss)}`,
    tone: stopped ? 'down' : undefined,
    opens: 'None until tomorrow. Waiting ones are cancelled',
    held: 'Stay open, with their stops',
    button: <button type="button" onClick={onLimits}>{limits.loss === null ? 'Set' : 'Change'}</button>,
  });
  if (money !== 'demo')
    rows.push({
      name: 'Kill switch',
      now: killed ? 'On' : 'Ready',
      tone: killed ? 'down' : 'up',
      opens: 'None, paper or real. Waiting ones are cancelled',
      held: 'Yours stay open, with their stops. The Gap fade bot sells its own. Paper bots go on',
      button: killed ? (
        <span className="tfine" title="docs/RUNBOOKS/kill-switch-tripped.md. It needs the reset token in Terminal, so no button here can undo a stop">Cleared only in Terminal</span>
      ) : (
        <TwoPress className="" sure="Press again. Only Terminal undoes it" onSure={() => void kill()}>Stop trading</TwoPress>
      ),
    });
  rows.push({
    name: shares ? 'Close today’s trades' : 'Close everything',
    now: `${book.positions.length} open, ${book.orders.length} waiting`,
    opens: 'Waiting ones are cancelled. You can send new ones after',
    held: money === 'paper' ? 'All your paper positions close' : shares ? 'Same-day trades close. Delivery shares are never sold' : 'All close at the market price',
    button: (book.positions.length > 0 || book.orders.length > 0) && <TwoPress className="" sure="Press again to close" onSure={() => void act('close-all', {})}>{shares ? 'Close them' : 'Close everything'}</TwoPress>,
  });
  if (money !== 'paper')
    rows.push({
      name: 'Emergency stop',
      now: noKey ? 'Its own key is missing' : 'In Terminal',
      tone: noKey ? 'down' : undefined,
      opens: real ? 'All cancelled, and the kill switch goes on' : 'All cancelled',
      held: shares ? 'Same-day trades close, even if this page is stuck. Delivery shares are never sold' : 'Everything in the account closes, even if this page is stuck',
      button: <code>{shares ? `make broker-stop BROKER=${money}` : `make delta-stop${real ? '' : ' ACCOUNT=demo'}`}</code>,
    });
  rows.push({
    name: 'Stops and targets',
    now: 'Only the ones you set',
    opens: '',
    held: money === 'paper' ? 'Work only while the workbench runs' : shares ? `${whoOf(money)} holds the stop. The target works only while the workbench runs. Both end when the market closes` : 'Delta holds them, so they work with this Mac off',
  });
  return rows;
}

export function Safety({ book, money, onLimits }: { book: PaperBook; money: Money; onLimits: () => void }) {
  return (
    <table className="tsafety">
      <thead>
        <tr><th>Control</th><th>Now</th><th>New orders, once it acts</th><th>Open positions, once it acts</th><th /></tr>
      </thead>
      <tbody>
        {rowsOf(book, money, onLimits).map((row) => (
          <tr key={row.name}>
            <td><b>{row.name}</b></td>
            <td data-way={row.tone}>{row.now}</td>
            <td>{row.opens}</td>
            <td>{row.held}</td>
            <td>{row.button}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
