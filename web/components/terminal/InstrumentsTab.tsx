'use client';

/**
 * Every instrument that has data, across every asset class that has any.
 *
 * This used to show equities and nothing else, which quietly meant 20 landed
 * crypto pairs and 14,280 mutual fund schemes existed on disk and could not be
 * seen or selected. An asset class with data and no way to reach it is the same
 * defect as one offered without data, pointing the other way.
 */

import { Info } from '@/components/terminal/ui';
import { Fragment, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { PAPER_GROUP } from '@/lib/books';
import { useSay } from '@/lib/desk';
import { ASSET_CLASSES, assetClassLabel } from '@/lib/assetClasses';
import type { DataCoverage, InstrumentList } from '@/lib/api';
import { Square } from 'lucide-react';

// Labels come from `lib/assetClasses`, the single source three components used
// to each keep a private copy of.


export function InstrumentsTab() {
  const [query, setQuery] = useState('');
  const [assetClass, setAssetClass] = useState('');
  const [batch, setBatch] = useState('');
  const [list, setList] = useState<InstrumentList | null>(null);
  // A finished feed or sync bumps this rather than re-reading the list itself.
  // The two pollers used to call `api.instruments` directly, which captured the
  // filters as they stood when the poller was created — start a refresh on "all
  // classes", switch to FX while it runs, and the list came back unfiltered
  // under a highlighted FX pill.
  const [reloadAt, setReloadAt] = useState(0);

  const [sync, setSync] = useState<{ state: string; note: string }>({
    state: 'idle',
    note: '',
  });
  const [syncLog, setSyncLog] = useState('');
  const polling = useRef<number | null>(null);

  // Stop polling when the tab unmounts, or a closed page keeps asking the API
  // about a job nobody is watching.
  useEffect(
    () => () => {
      if (polling.current) window.clearInterval(polling.current);
    },
    [],
  );

  type FeedStep = { name: string; ok: boolean; detail: string };
  // The source list comes from the code that fetches them. Written by hand it
  // promised FX while the step list did not include it — the same drift as the
  // three copies of the asset-class list.
  const [plan, setPlan] = useState<{
    sources: string[];
    excluded: string[];
  } | null>(null);
  useEffect(() => {
    api
      .feedPlan()
      .then((p) => setPlan(p.ok ? { sources: p.sources, excluded: p.excluded } : null))
      .catch(() => undefined);
  }, []);

  const [steps, setSteps] = useState<FeedStep[]>([]);

  // What is held and what is missing, per dataset. Re-read after every run so
  // "did the click work?" is answered by the table, not by trusting the log.
  const [coverage, setCoverage] = useState<DataCoverage | null>(null);
  useEffect(() => {
    api
      .coverage()
      .then(setCoverage)
      .catch(() => setCoverage(null));
  }, [reloadAt]);
  const busy = coverage?.busy ?? null;
  // Leaving the page does not end a run: coming back finds it, with its Stop button.
  const runningJob = coverage?.job ?? '';
  useEffect(() => {
    if (!runningJob || feedJob) return;
    setSync({ state: 'running', note: 'updating…' });
    watchFeed(runningJob, '');
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when a run is found
  }, [runningJob]);
  // Paper books have their own page and follow new prices by themselves (ADR-258).
  const dataRows = (coverage?.rows ?? []).filter((r) => r.group !== PAPER_GROUP);
  const groups = Array.from(new Set(dataRows.map((r) => r.group)));
  const [rack, setRack] = useState('');
  const late = dataRows.filter((r) => r.status === 'behind' || r.status === 'stale');
  const gone = dataRows.filter((r) => r.status === 'missing');
  const fresh = dataRows.filter((r) => r.status === 'ok');
  useSay(
    'settings',
    coverage?.ok
      ? {
          line: `${fresh.length} of ${dataRows.length} datasets are up to date. ${
            late.length + gone.length === 0 ? 'Nothing needs you.' : `${[late.length && `${late.length} behind`, gone.length && `${gone.length} not on this machine`].filter(Boolean).join(', ')}. "Update all data" fetches what is missing.`
          }`,
          tone: late.length ? 'warn' : undefined,
          notes: [
            { label: 'Up to date', value: String(fresh.length), tone: 'up' as const },
            { label: 'Behind', value: String(late.length), tone: late.length ? ('warn' as const) : undefined },
            { label: 'Not held', value: String(gone.length) },
          ],
          tips: [...late, ...gone].slice(0, 6).map((r) => `${r.name}: ${r.status === 'missing' ? 'not on this machine' : `last day ${r.last || 'unknown'}, should reach ${r.expected || 'today'}`}.${r.detail ? ` It feeds ${r.detail}.`.replace('It feeds no ', 'Without it: no ') : ''}`),
          facts: dataRows.map((r) => `${r.name}: ${r.status}, last ${r.last || 'none'}, expected ${r.expected || 'none'}`).join('\n'),
        }
      : null
  );

  /**
   * Fetch every source, then mirror.
   *
   * Polls the same job machinery the mirror uses, and shows the per-source
   * outcome rather than one verdict: a run where five sources updated and two
   * failed is not a success and is not a failure, and collapsing it to either
   * word loses the only part the operator can act on.
   */
  // Which dataset or group a running update was started for, so its row shows
  // the progress rather than the whole page reading "Working…".
  const [target, setTarget] = useState<{
    label: string;
    steps: string[];
  } | null>(null);

  async function startFeed(only: string[] = [], label = '') {
    setSteps([]);
    setPrunePlan(null);
    setTarget(only.length ? { label, steps: only } : null);
    setSync({
      state: 'running',
      note: only.length ? `updating ${label}…` : 'starting…',
    });
    // One dataset skips the mirror: it relists the bucket and takes minutes.
    // Mirror to cloud uploads it afterwards; Update all data mirrors itself.
    const started = await api
      .refreshFeed(only, only.length === 0)
      .catch((e) => ({ ok: false, error: String(e) }));
    if (!started.ok || !('job' in started) || !started.job) {
      setSync({ state: 'failed', note: started.error ?? 'could not start' });
      return;
    }
    watchFeed(started.job, only.length ? label : '');
  }

  /** Stop the running fetch. The server ends it at the next safe point. */
  const [feedJob, setFeedJob] = useState('');
  const [stopping, setStopping] = useState(false);
  async function stopFeed() {
    setStopping(true);
    const answer = await api.stopFeed().catch((e) => ({ ok: false, error: String(e) }));
    if (!answer.ok) {
      setStopping(false);
      setSync((prev) => ({ ...prev, note: answer.error ?? 'could not be stopped' }));
    }
  }

  function watchFeed(id: string, label: string) {
    setFeedJob(id);
    setStopping(false);
    if (polling.current) window.clearInterval(polling.current);
    polling.current = window.setInterval(async () => {
      const job = await api.job(id).catch(() => null);
      if (!job) return;
      setStopping(Boolean(job.stopping));
      setSync((prev) => ({ state: 'running', note: job.message || prev.note }));
      if (job.status === 'done' || job.status === 'failed') {
        if (polling.current) window.clearInterval(polling.current);
        setFeedJob('');
        setStopping(false);
        const result = job.result as
          | {
              summary?: string;
              stopped?: boolean;
              uploaded?: number;
              steps?: FeedStep[];
              sync_error?: string;
              mirrored?: boolean;
            }
          | undefined;
        setSteps(result?.steps ?? []);
        setTarget(null);
        const uploaded = result?.stopped
          ? ''
          : result?.mirrored
          ? ` · ${result?.uploaded ?? 0} object${result?.uploaded === 1 ? '' : 's'} uploaded`
          : ' · on this machine only until Mirror to cloud';
        setSync({
          state: job.status,
          note:
            job.status === 'done'
              ? `${label ? `${label}: ` : ''}${result?.summary ?? 'finished'}${uploaded}${
                  result?.sync_error ? ` · mirror failed: ${result.sync_error}` : ''
                }`
              : job.error || 'failed',
        });
        if (job.status === 'done') setReloadAt(Date.now());
      }
    }, 3000);
  }

  /**
   * Delete local copies B2 already holds, in two clicks. The first is a dry run
   * that says how many files and how much disk; only the confirm deletes.
   */
  const [prunePlan, setPrunePlan] = useState<{
    files: number;
    gb: number;
  } | null>(null);

  async function startPrune(dryRun: boolean) {
    setSteps([]);
    setSync({
      state: 'running',
      note: dryRun ? 'checking what B2 holds…' : 'deleting…',
    });
    const started = await api.pruneData(dryRun).catch((e) => ({ ok: false, error: String(e) }));
    if (!started.ok || !('job' in started) || !started.job) {
      setSync({ state: 'failed', note: started.error ?? 'could not start' });
      return;
    }
    const id = started.job;
    polling.current = window.setInterval(async () => {
      const job = await api.job(id).catch(() => null);
      if (!job) return;
      if (job.status === 'done' || job.status === 'failed') {
        if (polling.current) window.clearInterval(polling.current);
        const result = job.result as { files?: number; gb?: number } | undefined;
        setSync({
          state: job.status,
          note: job.message || job.error || job.status,
        });
        if (job.status === 'done' && dryRun && (result?.files ?? 0) > 0) {
          setPrunePlan({ files: result?.files ?? 0, gb: result?.gb ?? 0 });
        } else {
          setPrunePlan(null);
        }
        if (job.status === 'done' && !dryRun) setReloadAt(Date.now());
      } else {
        setSync({ state: 'running', note: job.message || 'working…' });
      }
    }, 2000);
  }

  async function startSync() {
    setSyncLog('');
    setSync({ state: 'running', note: 'starting…' });
    const started = await api.syncData().catch((e) => ({ ok: false, error: String(e) }));
    if (!started.ok || !('job' in started) || !started.job) {
      setSync({ state: 'failed', note: started.error ?? 'could not start' });
      return;
    }
    const id = started.job;
    polling.current = window.setInterval(async () => {
      const job = await api.job(id).catch(() => null);
      if (!job) return;
      if (job.status === 'done' || job.status === 'failed') {
        if (polling.current) window.clearInterval(polling.current);
        const result = job.result as { uploaded?: number; log?: string } | undefined;
        const uploaded = result?.uploaded;
        if (job.status === 'failed') {
          setSyncLog(result?.log ?? 'The sync did not return a captured log.');
        }
        setSync({
          state: job.status,
          note:
            job.status === 'done'
              ? `${uploaded ?? 0} object${uploaded === 1 ? '' : 's'} uploaded in ${job.elapsed}s`
              : job.error || 'failed',
        });
        // A finished sync changes what is landed, so the list is re-read
        // rather than left showing the counts from before it ran.
        if (job.status === 'done') setReloadAt(Date.now());
      } else {
        setSync({ state: 'running', note: job.message || 'syncing…' });
      }
    }, 2000);
  }

  useEffect(() => {
    const timer = setTimeout(() => {
      api
        .instruments(query, assetClass === 'equity' ? batch : '', assetClass, 120)
        .then(setList)
        .catch(() => setList(null));
    }, query ? 180 : 0);
    return () => clearTimeout(timer);
  }, [query, batch, assetClass, reloadAt]);

  const classes = list?.asset_classes ?? [];

  return (
    <>
      <section className="data-head">
        <h3>
          The data room
          <Info>
            Each light is one dataset: green is up to date, amber is behind, red is not on this machine.
            Press a rack to see its datasets and update them.
          </Info>
        </h3>
        <div className="tsyncbox">
          {/* Two buttons, because they do different things and the difference
              matters. "Update" fetches from every source and then mirrors;
              "Mirror only" uploads whatever is already on disk — which can
              push a stale landing zone to the cloud and report success. The
              fetch is the one an operator almost always wants, so it leads. */}
          <button
            className="tbtn"
            type="button"
            onClick={() => startFeed()}
            disabled={sync.state === 'running' || !!busy}
          >
            {sync.state === 'running' ? 'Working…' : 'Update all data'}
          </button>
          {feedJob && (
            <button className="tbtn danger" type="button" onClick={stopFeed} disabled={stopping} title="Ends the download after the file it is on. What has landed is kept.">
              <Square size={12} fill="currentColor" aria-hidden="true" /> {stopping ? 'Stopping…' : 'Stop'}
            </button>
          )}
          <button
            className="tbtn ghost-line"
            type="button"
            onClick={startSync}
            disabled={sync.state === 'running' || !!busy}
            title="Upload to B2 every landed file the cloud does not hold yet. Fetches nothing."
          >
            Mirror to cloud
          </button>
          {prunePlan ? (
            <button
              className="tbtn danger"
              type="button"
              onClick={() => startPrune(false)}
              disabled={sync.state === 'running' || !!busy}
            >
              {`Delete ${prunePlan.files.toLocaleString()} files (${prunePlan.gb.toFixed(2)} GB)`}
            </button>
          ) : (
            <button
              className="tbtn ghost-line"
              type="button"
              onClick={() => startPrune(true)}
              disabled={sync.state === 'running' || !!busy}
              title="Delete local copies that B2 holds at the same size. Asks before deleting."
            >
              Delete local copies
            </button>
          )}
          {prunePlan && (
            <button
              className="tbtn ghost-line"
              type="button"
              onClick={() => {
                setPrunePlan(null);
                setSync({ state: 'idle', note: '' });
              }}
            >
              Cancel
            </button>
          )}
          <div className="tfine" data-state={sync.state}>
            {busy && sync.state !== 'running' ? (
              <>
                <span className="ui-chip warn">Another data run is going</span>
                <Info>
                  {busy.what ?? 'make daily'}, since {busy.since ?? '?'}. It was not started from this page, so it cannot be stopped here.
                </Info>
              </>
            ) : sync.state === 'idle' ? (
              <Info align="right">
                {plan
                  ? `Update downloads only what is missing from ${plan.sources.length} sources, rebuilds every table, then uploads what the cloud lacks. Stop ends it after the file it is on and keeps what landed. Mirror only uploads. Delete removes local files B2 already holds, after asking.`
                  : 'Downloads only what is missing, rebuilds every table, then uploads what the cloud lacks.'}
              </Info>
            ) : stopping ? (
              `Stopping after the file it is on. ${sync.note}`
            ) : (
              sync.note
            )}
          </div>
          {syncLog && (
            <pre className="tsync-log" aria-label="Cloud mirror log">
              {syncLog}
            </pre>
          )}
          {steps.length > 0 && (
            <ul className="feedsteps">
              {steps.map((step) => (
                <li key={step.name} data-ok={step.ok}>
                  <span>{step.name}</span>
                  <span className="tfine">{step.detail}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>


      <div className="racks" role="group" aria-label="Datasets by source">
        {groups.map((name) => {
          const rows = dataRows.filter((r) => r.group === name);
          const bad = rows.filter((r) => r.status !== 'ok' && r.status !== 'info').length;
          return (
            <button key={name} type="button" className="rack" aria-pressed={rack === name} onClick={() => setRack(rack === name ? '' : name)}>
              <span className="rack-unit" aria-hidden="true">
                {rows.map((r) => (
                  <i key={r.name} data-status={r.status} title={`${r.name}: ${r.status}`} />
                ))}
              </span>
              <b>{name}</b>
              <span className="tfine">{bad ? `${rows.length - bad} of ${rows.length} ready` : 'all up to date'}</span>
            </button>
          );
        })}
        {!coverage && <div className="tempty is-wait">Counting what is held…</div>}
      </div>

      {coverage?.ok && rack && (
        <section className="tpanel coverage">
          <div className="tscroll">
            <table className="ttable cov-table">
              <thead>
                <tr>
                  <th>Dataset</th>
                  <th>Last day</th>
                  <th>Should reach</th>
                  <th>Status</th>
                  <th className="r" aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {dataRows.filter((r) => r.group === rack).map((row, i) => {
                  const first = i === 0;
                  const groupRows = dataRows.filter((r) => r.group === row.group);
                  const groupSteps = Array.from(new Set(groupRows.flatMap((r) => r.steps)));
                  const working =
                    sync.state === 'running' &&
                    !!target &&
                    row.steps.length > 0 &&
                    row.steps.every((step) => target.steps.includes(step));
                  const idle = sync.state !== 'running' && !busy;
                  return (
                    <Fragment key={`${row.group}-${row.name}`}>
                      {first && (
                        <tr className="coverage-group">
                          <td colSpan={4}>{row.group}</td>
                          <td className="r">
                            {groupSteps.length > 0 && (
                              <button
                                className="tbtn ghost-line small"
                                type="button"
                                disabled={!idle}
                                onClick={() => startFeed(groupSteps, row.group)}
                              >
                                Update group
                              </button>
                            )}
                          </td>
                        </tr>
                      )}
                      <tr data-working={working || undefined}>
                        <td>
                          <b>{row.name}</b>
                          {row.detail && <div className="tfine">{row.detail}</div>}
                        </td>
                        <td>{row.last || <span className="tdim">—</span>}</td>
                        <td>{row.expected || <span className="tdim">—</span>}</td>
                        <td>
                          <span
                            className="cov-status"
                            data-status={working ? 'working' : row.status}
                          >
                            {working
                              ? 'updating…'
                              : row.status === 'ok'
                                ? 'up to date'
                                : row.status === 'behind' || row.status === 'stale'
                                  ? `${row.behind || ''} behind`.trim()
                                  : row.status}
                          </span>
                        </td>
                        <td className="r">
                          {row.steps.length > 0 ? (
                            <button
                              className="tbtn ghost-line small"
                              type="button"
                              disabled={!idle}
                              title={`Runs: ${row.steps.join(' → ')}`}
                              onClick={() => startFeed(row.steps, row.name)}
                            >
                              Update
                            </button>
                          ) : (
                            row.status !== 'ok' &&
                            row.status !== 'info' && <span className="tfine">{row.fix}</span>
                          )}
                        </td>
                      </tr>
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div className="ttools">
        <input
          className="tsearch"
          placeholder="Search by symbol, fund name, AMC or ISIN…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Search instruments"
        />
        <button
          className="tchip"
          type="button"
          aria-pressed={assetClass === ''}
          onClick={() => {
            setAssetClass('');
            setBatch('');
          }}
        >
          All classes
        </button>
        {classes.map((name) => (
          <button
            key={name}
            className="tchip"
            type="button"
            aria-pressed={assetClass === name}
            onClick={() => {
              setAssetClass(assetClass === name ? '' : name);
              setBatch('');
            }}
          >
            {assetClassLabel(name)}
          </button>
        ))}
      </div>

      {assetClass === 'equity' && (
        <div className="ttools">
          <button
            className="tchip"
            type="button"
            aria-pressed={batch === ''}
            onClick={() => setBatch('')}
          >
            All liquid
          </button>
          {(list?.batches ?? []).map((name) => (
            <button
              key={name}
              className="tchip"
              type="button"
              aria-pressed={batch === name}
              onClick={() => setBatch(batch === name ? '' : name)}
            >
              {name}
            </button>
          ))}
        </div>
      )}

      {list && !list.ok && <div className="tnote bad">{list.error}</div>}

      <div className="tpanel">
        <div className="tscroll" style={{ maxHeight: '58vh' }}>
          <table className="ttable">
            <thead>
              <tr>
                <th>Instrument</th>
                <th>Class</th>
                <th className="r">Rank</th>
                <th className="r">Daily</th>
                <th className="r">Minute</th>
              </tr>
            </thead>
            <tbody>
              {list?.instruments.map((instrument) => (
                <tr key={`${instrument.asset_class}-${instrument.symbol}`}>
                  <td>
                    {instrument.asset_class === 'equity' ? (
                      <a
                        className="tsym"
                        href={`/terminal/company/${encodeURIComponent(instrument.symbol)}`}
                      >
                        <b>{instrument.name || instrument.symbol}</b>
                      </a>
                    ) : (
                      <b>{instrument.name || instrument.symbol}</b>
                    )}
                    {(instrument.name || instrument.detail) && (
                      <div className="tfine">
                        {instrument.name ? instrument.symbol : ''}
                        {instrument.name && instrument.detail ? ' · ' : ''}
                        {instrument.detail}
                      </div>
                    )}
                  </td>
                  <td>
                    <span className="ttag">{instrument.asset_class}</span>
                  </td>
                  <td className="r">{instrument.rank || <span className="tdim">—</span>}</td>
                  <td className="r">
                    {instrument.has_daily ? '✓' : <span className="tdim">—</span>}
                  </td>
                  <td className="r">
                    {instrument.has_minute ? '✓' : <span className="tdim">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {list && list.instruments.length === 0 && (
          <div className="tempty">Nothing matches that search.</div>
        )}
      </div>

    </>
  );
}
