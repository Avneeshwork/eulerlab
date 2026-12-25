'use client';

/**
 * The four brokers EulerLab talks to, each with its own mark (ADR-258): whether it is
 * connected, what stops without it, and the one thing to do about it.
 *
 * Zerodha and FYERS require the account holder to sign in on their own page each day, so
 * that cannot be one click: a button opens the page, and a box takes the address it sends
 * the browser to. Angel One signs in by itself; Dhan takes a token from `.env`.
 */

import { useCallback, useState } from 'react';
import type { ReactNode } from 'react';
import { ArrowUpRight, Check } from 'lucide-react';

import { angelLogin, brokerStatus, fyersLogin, fyersStatus, kiteLogin, kiteStatus } from '@/lib/api';
import type { BrokerState } from '@/lib/api';
import { usePoll } from '@/lib/usePoll';
import { Info } from './ui';
import './brokers.css';

/** Asked again quickly only while a login page is open, so the card turns green by itself. */
const RATES = { busyMs: 4_000, idleMs: 60_000 };

function clock(iso: string | undefined): string {
  const when = new Date(iso ?? '');
  return Number.isNaN(when.getTime()) ? '' : when.toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}

function Card({
  name,
  logo,
  gives,
  state,
  failed,
  words,
  info,
  children,
}: {
  name: string;
  logo: string;
  /** What works while it is connected. */
  gives: string;
  state: BrokerState | null;
  failed: string;
  words: { on: string; off: string };
  info: string;
  children?: ReactNode;
}) {
  const [tone, text] = failed ? ['down', 'Could not be read'] : !state ? [undefined, 'Checking…'] : state.fresh ? ['up', words.on] : state.configured ? ['warn', words.off] : ['off', 'Not set up'];
  return (
    <section className="tpanel bl-card" data-tone={tone} aria-label={name}>
      <header>
        <span className="bl-logo">
          {/* eslint-disable-next-line @next/next/no-img-element -- a 96 px mark needs no image server */}
          <img src={`/brokers/${logo}`} alt="" width={34} height={34} />
        </span>
        <div>
          <h3>
            {name}
            <Info>{info}</Info>
          </h3>
          <p>{gives}</p>
        </div>
        <span className="bl-state">
          {tone === 'up' && <Check size={13} aria-hidden="true" />}
          {text}
        </span>
      </header>
      {(failed || (state && !state.fresh && state.reason)) && <p className="bl-why">{failed || state?.reason}</p>}
      {children}
    </section>
  );
}

type Reply = { ok: true } | { ok: false; error: string };

/** A broker whose own page must be signed in to each day. */
function DailyLogin({ name, logo, gives, info, sample, read, login }: { name: string; logo: string; gives: string; info: string; sample: string; read: () => Promise<BrokerState>; login: (pasted: string) => Promise<Reply> }) {
  const [state, setState] = useState<BrokerState | null>(null);
  const [failed, setFailed] = useState('');
  const [opened, setOpened] = useState(false);
  const [pasted, setPasted] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const look = useCallback(() => {
    read()
      .then((next) => {
        // A new login link each time would put a second one under a page already open.
        setState((held) => (held && !next.fresh && held.login_url ? { ...next, login_url: held.login_url } : next));
        setFailed('');
      })
      .catch((e) => setFailed(e instanceof Error ? e.message : String(e)));
  }, [read]);
  usePoll(look, RATES, opened && !state?.fresh);

  async function submit() {
    if (!pasted.trim() || busy) return;
    setBusy(true);
    setError('');
    try {
      const reply = await login(pasted.trim());
      if (reply.ok) setPasted('');
      else {
        setError(reply.error);
        setState(null);
      }
      look();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    } finally {
      setBusy(false);
    }
  }

  const until = clock(state?.expires_at);
  return (
    <Card name={name} logo={logo} gives={gives} state={state} failed={failed} info={info} words={{ on: 'Logged in', off: 'Log in for today' }}>
      {state?.fresh && (
        <p className="bl-line">
          {state.user ? `As ${state.user}` : 'Today’s login is held'}
          {until && `, until ${until}`}
        </p>
      )}
      {state?.configured && !state.fresh && (
        <ol className="bl-steps">
          <li data-done={opened || undefined}>
            <span>Sign in on {name}&apos;s own page. It opens in a new tab.</span>
            <a className="tbtn sm" href={state.login_url} target="_blank" rel="noreferrer noopener" onClick={() => setOpened(true)}>
              Open {name} <ArrowUpRight size={14} aria-hidden="true" />
            </a>
          </li>
          <li>
            <label htmlFor={`bl-${logo}`}>Copy the address the browser ends on, and paste it here.</label>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                void submit();
              }}
            >
              <input id={`bl-${logo}`} className="tinput" value={pasted} placeholder={sample} autoComplete="off" spellCheck={false} onChange={(event) => setPasted(event.target.value)} />
              <button type="submit" className="tbtn sm go" disabled={busy || !pasted.trim()}>
                {busy ? 'Logging in…' : 'Log in'}
              </button>
            </form>
          </li>
        </ol>
      )}
      {error && <p className="tnote bad">{error}</p>}
    </Card>
  );
}

export function BrokerLogins() {
  const [held, setHeld] = useState<{ angel: BrokerState; dhan: BrokerState } | null>(null);
  const [failed, setFailed] = useState('');
  const [trying, setTrying] = useState(false);
  const [error, setError] = useState('');
  const look = useCallback(() => {
    brokerStatus()
      .then((next) => {
        setHeld(next);
        setFailed('');
      })
      .catch((e) => setFailed(e instanceof Error ? e.message : String(e)));
  }, []);
  usePoll(look, RATES, false);
  const signIn = () => {
    setTrying(true);
    setError('');
    angelLogin()
      .then((r) => !r.ok && setError(r.error))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => {
        setTrying(false);
        look();
      });
  };
  return (
    <div className="bl">
      <p className="tfine">Orders also need this computer&apos;s fixed internet address registered at the broker: docs/RUNBOOKS/share-real-money.md. Reading does not.</p>
      <DailyLogin
        name="Zerodha"
        logo="zerodha.svg"
        gives="Your orders and shares there, and minute prices"
        info="Zerodha ends every login at 6 AM. To skip the pasting, set your Kite app's redirect address to http://localhost:3000/api/kite/callback and this card turns green by itself."
        sample="https://…?request_token=…"
        read={kiteStatus}
        login={kiteLogin}
      />
      <DailyLogin
        name="FYERS"
        logo="fyers.png"
        gives="Prices of options that have expired"
        info="FYERS logins last a day. To skip the pasting, set your FYERS app's redirect address to http://localhost:3000/api/fyers/callback and this card turns green by itself."
        sample="https://…?auth_code=…&state=…"
        read={fyersStatus}
        login={fyersLogin}
      />
      <Card
        name="Angel One"
        logo="angelone.png"
        gives="Live prices and charts, and your orders and shares there"
        info="It signs in by itself from the PIN and code seed in .env, the first time a live price is needed each day."
        state={held?.angel ?? null}
        failed={failed}
        words={{ on: 'Signed in today', off: 'Signs in when needed' }}
      >
        {held?.angel.configured && !held.angel.fresh && (
          <p className="bl-line">
            Nothing to do: the first live chart of the day signs in.
            <button type="button" className="tbtn sm" disabled={trying} onClick={signIn}>
              {trying ? 'Signing in…' : 'Sign in now'}
            </button>
          </p>
        )}
        {error && <p className="tnote bad">{error}</p>}
      </Card>
      <Card
        name="Dhan"
        logo="dhan.png"
        gives="Live option chains, and your orders and shares there"
        info="Dhan gives the token on its own website. Paste it into the .env file as Dhan_token. It is not typed here, so it never passes through the browser."
        state={held?.dhan ?? null}
        failed={failed}
        words={{ on: 'Connected', off: 'Needs a new token' }}
      >
        {held?.dhan.fresh && <p className="bl-line">The token lasts until {clock(held.dhan.expires_at)}.</p>}
      </Card>
    </div>
  );
}
