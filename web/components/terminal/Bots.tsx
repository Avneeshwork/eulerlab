'use client';

/** The trading bots' profit and loss, at the foot of the Trade page: the one bot
 *  that uses real money first, then the paper ones. Live & Risk has each in full. */

import { useCallback, useState } from 'react';
import { api, type Deployment, type RealBot } from '@/lib/api';
import { bookTotals, groupOf, lastDay } from '@/lib/books';
import { rupeeMove, rupees } from '@/lib/paperMath';
import { plainTitle } from '@/lib/strategyDesk';
import { usePoll } from '@/lib/usePoll';

const EVERY = { busyMs: 15_000, idleMs: 15_000 };
const day = (at: string) => new Date(at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' });
const way = (value: number) => (value > 0 ? 'up' : value < 0 ? 'down' : undefined);
const share = (made: number, put: number) => (put ? ` (${made < 0 ? '−' : '+'}${Math.abs((made / put) * 100).toFixed(1)}%)` : '');

function Real({ bot }: { bot: RealBot }) {
  const [session, seen] = Object.entries(bot.days).sort(([a], [b]) => (a < b ? 1 : -1)).find(([, one]) => one.watch) ?? [];
  const watch = seen?.watch;
  const open = watch?.rows.filter((row) => !row.closed).length ?? 0;
  const armed = bot.deploy.status === 'armed';
  return (
    <tr>
      <td><b>Gap fade</b> <span className="tpaper" data-money="real">Real money</span></td>
      <td>{armed ? `Set to trade on ${day(bot.deploy.for_session ?? '')}` : open ? `Holding ${open}` : 'Off'}</td>
      <td>{bot.deploy.settings ? rupees(bot.deploy.settings.capital) : ''}</td>
      <td data-way={watch && way(watch.net)}>{watch && session ? `${rupeeMove(watch.net)} on ${day(session)}` : 'No trades yet'}</td>
      <td />
    </tr>
  );
}

export function Bots() {
  const [real, setReal] = useState<RealBot | null>(null);
  const [books, setBooks] = useState<Deployment[] | null>(null);
  const [problem, setProblem] = useState('');
  const read = useCallback(() => {
    Promise.all([api.realBot().then(setReal), api.deployments().then((answer) => setBooks(answer.deployments))])
      .then(() => setProblem(''))
      .catch(() => setProblem('The bots could not be read'));
  }, []);
  usePoll(read, EVERY, false);
  if (!books || !real) return <p>{problem || 'Reading the bots'}</p>;
  const put = (b: Deployment) => b.state.invested ?? b.state.capital ?? b.capital;
  const made = (b: Deployment) => (b.state.equity ?? put(b)) - put(b);
  const trading = books.filter((b) => groupOf(b) === 'trading').sort((a, b) => made(b) - made(a));
  const sum = bookTotals(books);
  return (
    <>
      <p className="tstrip-sum">
        {sum.trading ? <>Paper bots together: <b data-way={way(sum.made)}>{rupeeMove(sum.made)}{share(sum.made, sum.put)}</b>, from {sum.trading} that trade.</> : 'No paper bot has traded yet.'}
        {sum.waiting > 0 && ` ${sum.waiting} waiting for a first trade.`}
        {sum.stuck > 0 && ` ${sum.stuck} stopped on an error.`} <a href="#live">Open Live &amp; Risk</a>
        {problem && ` ${problem}`}
      </p>
      <table className="tstrip-bots">
        <thead>
          <tr><th>Bot</th><th>State</th><th>Money in</th><th>Last day</th><th>Since it started</th></tr>
        </thead>
        <tbody>
          <Real bot={real} />
          {trading.map((b) => {
            const last = lastDay(b.state);
            return (
              <tr key={b.id}>
                <td className="tstrip-bot" title={plainTitle(b.title ?? b.strategy_id)}>{plainTitle(b.title ?? b.strategy_id)}</td>
                <td>{b.reducing_now ? 'Only selling' : `Checked to ${day(b.state.traded_through ?? '')}`}</td>
                <td>{rupees(put(b))}</td>
                <td data-way={last ? way(last.made) : undefined}>{last ? `${rupeeMove(last.made)} on ${day(last.day)}` : ''}</td>
                <td data-way={way(made(b))}>{rupeeMove(made(b))}{share(made(b), put(b))}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </>
  );
}
