'use client';

/**
 * Settings: everything you look after rather than look at (ADR-252). How the screen
 * looks, which model answers you, the data this machine holds and the broker logins.
 * The data half is `InstrumentsTab`, which had its own place in the bar before.
 */

import { useEffect, useState } from 'react';
import { ArrowRight, Moon, Sun, SunMoon } from 'lucide-react';

import { api, assistantStatus } from '@/lib/api';
import type { AssistantStatus } from '@/lib/api';
import { MODEL_PICK, readPref, writePref } from '@/lib/prefs';
import { ROOMS_NAV } from '@/lib/rooms';
import { DataQuality } from './DataQuality';
import { FyersLogin } from './FyersLogin';
import { InstrumentsTab } from './InstrumentsTab';
import { KiteLogin } from './KiteLogin';
import { Info } from './ui';
import './settings.css';

export type Theme = 'system' | 'light' | 'dark';

const THEMES = [
  ['system', 'Automatic', SunMoon],
  ['light', 'Light', Sun],
  ['dark', 'Dark', Moon],
] as const;

function Models() {
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [pick, setPick] = useState('');
  useEffect(() => {
    setPick(readPref(MODEL_PICK));
    assistantStatus('', '')
      .then(setStatus)
      .catch(() => setFailed(true));
  }, []);
  if (failed) return <p className="tfine">The model list could not be read. Is the server running?</p>;
  if (!status) return <p className="tfine">Checking the models…</p>;
  const first = status.choices.find((c) => c.is_default);
  const options = [{ name: '', model: 'Best one free now', host: first ? `starts with ${first.model}` : '', ready: true, blocked: '', reason: '' }, ...status.choices];
  return (
    <div className="set-models" role="radiogroup" aria-label="Model that answers you">
      {options.map((c) => (
        <button
          key={c.name || 'auto'}
          type="button"
          role="radio"
          aria-checked={pick === c.name}
          disabled={!c.ready}
          title={c.reason || undefined}
          onClick={() => {
            setPick(c.name);
            writePref(MODEL_PICK, c.name);
          }}
        >
          <i aria-hidden="true" />
          <span>
            <b>{c.model}</b>
            <em>{c.ready ? c.host : c.blocked || 'Not ready'}</em>
          </span>
        </button>
      ))}
    </div>
  );
}

function Safety() {
  const [mode, setMode] = useState<Awaited<ReturnType<typeof api.mode>> | null>(null);
  useEffect(() => {
    api.mode().then(setMode).catch(() => undefined);
  }, []);
  return (
    <dl className="set-facts">
      <div>
        <dt>Trading</dt>
        <dd>{mode ? (mode.mode === 'paper' ? 'Paper only' : mode.mode) : '…'}</dd>
      </div>
      <div>
        <dt>Kill switch</dt>
        <dd data-tone={mode?.kill_switch_tripped ? 'down' : 'up'}>{mode ? (mode.kill_switch_tripped ? 'Tripped' : 'Ready, not tripped') : '…'}</dd>
      </div>
      <a href="#live/risk">
        Limits and headroom <ArrowRight size={14} aria-hidden="true" />
      </a>
    </dl>
  );
}

function General({ theme, onTheme }: { theme: Theme; onTheme: (next: Theme) => void }) {
  const [start, setStart] = useState('dashboard');
  useEffect(() => setStart(readPref('start') || 'dashboard'), []);
  return (
    <div className="set-grid">
      <section className="tpanel set-card">
        <h3>Look</h3>
        <div className="set-themes" role="radiogroup" aria-label="Theme">
          {THEMES.map(([value, label, Icon]) => (
            <button key={value} type="button" role="radio" aria-checked={theme === value} data-look={value} onClick={() => onTheme(value)}>
              <span className="set-swatch" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span>
                <Icon size={14} aria-hidden="true" /> {label}
              </span>
            </button>
          ))}
        </div>
        <label className="set-row">
          Open EulerLab on
          <select
            value={start}
            onChange={(event) => {
              setStart(event.target.value);
              writePref('start', event.target.value);
            }}
          >
            {ROOMS_NAV.filter((room) => room.id !== 'settings').map((room) => (
              <option key={room.id} value={room.pages[0].hash}>
                {room.label}
              </option>
            ))}
          </select>
        </label>
      </section>
      <section className="tpanel set-card">
        <h3>
          Who answers your questions
          <Info>
            The assistant and the people at the desks use this model. &quot;Best one free now&quot; moves to the next model when one has used up its free
            allowance.
          </Info>
        </h3>
        <Models />
      </section>
      <section className="tpanel set-card">
        <h3>Safety</h3>
        <Safety />
      </section>
    </div>
  );
}

export function SettingsTab({ view, theme, onTheme }: { view: string; theme: Theme; onTheme: (next: Theme) => void }) {
  if (view === 'data') return <InstrumentsTab />;
  if (view === 'quality')
    return (
      <section className="tpanel set-card">
        <h3>Data quality</h3>
        <DataQuality />
      </section>
    );
  if (view === 'logins')
    return (
      <div className="set-grid">
        <KiteLogin onLogin={() => undefined} />
        <FyersLogin />
      </div>
    );
  return <General theme={theme} onTheme={onTheme} />;
}
