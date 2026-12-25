'use client';

/**
 * The terminal shell: six rooms, one page at a time (ADR-251).
 *
 * The top bar names the rooms (`lib/rooms.ts`); the room you are in shows its own pages
 * beside it. Every feature has exactly one home, and every page has somebody at a desk
 * (`RoomDesk`) who says what is on it and answers questions about it:
 *
 *   Today       the market, and what waits for you
 *   Ideas       stock picks, and the monthly plan calculator
 *   Strategies  the library and its reports, the builder, the papers
 *   Trade       live charts, options, study charts
 *   Portfolio   the books being forward tested, performance, risk, orders
 *   Office      the agents: their floor, their results, the drafts they wrote
 *   Settings    how it looks, which model answers, the data held, the broker logins
 *
 * Backtest settings (period, tier, instruments, capital) are asked in the Backtest
 * dialog. They used to be editable from the Library toolbar, the Run tab and the
 * dialog, and a run's real settings could only be known by checking all three. The
 * Strategy Builder is the one exception: it saves what it builds and backtests it
 * through the same batch endpoint, with its own window and tier beside the rules.
 *
 * The page is kept in the URL hash so a page can be bookmarked and the back
 * button works. Keys 1 to 7 open a room; Cmd or Ctrl K searches everything.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import Image from 'next/image';
import { Boxes, BriefcaseBusiness, Building2, CandlestickChart, Lightbulb, Search, Settings, Sunrise, type LucideIcon } from 'lucide-react';
import { CommandPalette } from '@/components/CommandPalette';
import AgentStrip from '@/components/terminal/AgentStrip';
import { ModeBadge } from '@/components/terminal/ModeBadge';
import { RoomDesk } from '@/components/terminal/RoomDesk';
import { Skeleton } from '@/components/terminal/Skeleton';
import { agentsApi, api } from '@/lib/api';
import type { AgentActivity, Fleet, FleetStrategy } from '@/lib/api';
import { openView } from '@/lib/aiFlow';
import { setHere } from '@/lib/desk';
import { readPref, writePref } from '@/lib/prefs';
import { HOSTS, MOVED, ROOMS_NAV, hostOf, whereIs } from '@/lib/rooms';
import type { RoomId } from '@/lib/rooms';
import logo from '../icon.svg';
import type { Theme } from '@/components/terminal/SettingsTab';

// Each page's code is fetched when the page is first opened, not with the
// shell. Imported statically, every tab was one 242 KB bundle that each page
// downloaded and parsed before it could paint (measured 2026-11-08).
const Loading = () => <Skeleton />;

// The rest of the main pages' code, fetched once the first page is up and the
// browser is idle, so a click on the bar opens a page without waiting for it.
const AHEAD: (() => Promise<unknown>)[] = [
  () => import('@/components/terminal/SnapshotTab'),
  () => import('@/components/terminal/Library'),
  () => import('@/components/terminal/ScreenerTab'),
  () => import('@/components/terminal/TradeTab'),
  () => import('@/components/terminal/ChartTab'),
  () => import('@/components/terminal/LiveTab'),
  () => import('@/components/terminal/OptionsTab'),
  () => import('@/components/terminal/RiskBook'),
  () => import('@/components/terminal/AgentsTab'),
];
const AgentsTab = dynamic(() => import('@/components/terminal/AgentsTab').then((m) => m.AgentsTab), { ssr: false, loading: Loading });
const ResearchLibrary = dynamic(() => import('@/components/terminal/ResearchLibrary').then((m) => m.ResearchLibrary), { ssr: false, loading: Loading });
const StrategyBuilder = dynamic(() => import('@/components/terminal/StrategyBuilder').then((m) => m.StrategyBuilder), { ssr: false, loading: Loading });
const OptionsTab = dynamic(() => import('@/components/terminal/OptionsTab').then((m) => m.OptionsTab), { ssr: false, loading: Loading });
const RiskBookView = dynamic(() => import('@/components/terminal/RiskBook').then((m) => m.RiskBookView), { ssr: false, loading: Loading });
const BacktestDialog = dynamic(() => import('@/components/terminal/BacktestDialog').then((m) => m.BacktestDialog), { ssr: false, loading: Loading });
const DeployDialog = dynamic(() => import('@/components/terminal/DeployDialog').then((m) => m.DeployDialog), { ssr: false, loading: Loading });
const ExplainDialog = dynamic(() => import('@/components/terminal/ExplainDialog').then((m) => m.ExplainDialog), { ssr: false, loading: Loading });
const BacktestReport = dynamic(() => import('@/components/terminal/BacktestReport').then((m) => m.BacktestReport), { ssr: false, loading: Loading });
const ChartTab = dynamic(() => import('@/components/terminal/ChartTab').then((m) => m.ChartTab), { ssr: false, loading: Loading });
const TradeTab = dynamic(() => import('@/components/terminal/TradeTab').then((m) => m.TradeTab), { ssr: false, loading: Loading });
const SettingsTab = dynamic(() => import('@/components/terminal/SettingsTab').then((m) => m.SettingsTab), { ssr: false, loading: Loading });
const Library = dynamic(() => import('@/components/terminal/Library').then((m) => m.Library), { ssr: false, loading: Loading });
const LiveTab = dynamic(() => import('@/components/terminal/LiveTab').then((m) => m.LiveTab), { ssr: false, loading: Loading });
const SipTab = dynamic(() => import('@/components/terminal/SipTab').then((m) => m.SipTab), { ssr: false, loading: Loading });
const SnapshotTab = dynamic(() => import('@/components/terminal/SnapshotTab').then((m) => m.SnapshotTab), { ssr: false, loading: Loading });
const ScreenerTab = dynamic(() => import('@/components/terminal/ScreenerTab').then((m) => m.ScreenerTab), { ssr: false, loading: Loading });
const DeskTab = dynamic(() => import('@/components/terminal/DeskTab').then((m) => m.DeskTab), { ssr: false, loading: Loading });

type PageId =
  | 'dashboard'
  | 'strategies'
  | 'charts'
  | 'trade'
  | 'options'
  | 'live'
  | 'builder'
  | 'settings'
  | 'sip'
  | 'research'
  | 'report'
  | 'deployment'
  | 'agents'
  | 'screener';

const ICONS: Record<RoomId, LucideIcon> = {
  today: Sunrise,
  ideas: Lightbulb,
  strategies: Boxes,
  trade: CandlestickChart,
  portfolio: BriefcaseBusiness,
  office: Building2,
  settings: Settings,
};

/** Charts need every pixel, a report has its own heading, and the office floor is itself the room. */
const NO_DESK = new Set<PageId>(['trade', 'charts', 'options', 'report', 'deployment']);

/** The strategy in a deployment id, `{mode}-{strategy}-{YYYY-MM-DD}-{hash}` (deploy/deployments.py). */
function strategyOfDeployment(id: string): string {
  return id.match(/^(?:paper|live)-(.+)-\d{4}-\d{2}-\d{2}-[0-9a-f]{6}$/)?.[1] ?? '';
}

const PAGE_IDS = Object.keys(HOSTS) as PageId[];

/** The Portfolio pages, by the end of their address; the names before ADR-251 still open them. */
const LIVE: Record<string, 'books' | 'performance' | 'risk' | 'desk'> = {
  performance: 'performance',
  risk: 'risk',
  overview: 'risk',
  stress: 'risk',
  desk: 'desk',
};

/** `#strategies`, or `#report/<strategy id>` for one strategy's report. */
function readHash(): { page: PageId; strategy: string } {
  if (typeof window === 'undefined') return { page: 'dashboard', strategy: '' };
  const asked = window.location.hash.replace(/^#\/?/, '') || readPref('start');
  const [id, strategy = ''] = (MOVED[asked] ?? asked).split('/');
  const page = PAGE_IDS.includes(id as PageId) ? (id as PageId) : 'dashboard';
  return { page, strategy: decodeURIComponent(strategy) };
}

export default function TerminalPage() {
  const [page, setPageState] = useState<PageId>('dashboard');
  // False until the URL's page is read. The first render used to be the
  // dashboard whatever the URL said, so every page also fetched the dashboard's
  // snapshot and market context before switching (2026-11-08).
  const [hashRead, setHashRead] = useState(false);
  const [fleet, setFleet] = useState<Fleet | null>(null);
  const [problem, setProblem] = useState('');
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>('system');
  const [deploying, setDeploying] = useState<FleetStrategy | null>(null);
  // Every backtest setting lives here, once. The Backtest dialog edits it, and
  // the Strategy Builder renders the same controls over the same state.
  const [days, setDays] = useState(800);
  const [tier, setTier] = useState<'A' | 'B'>('B');
  const [universe, setUniverse] = useState('all');
  const [assetClass, setAssetClass] = useState('equity');
  const [instruments, setInstruments] = useState<string[]>([]);
  const [dateRange, setDateRange] = useState({ start: '', end: '' });
  const [startingCash, setStartingCash] = useState(1_000_000);
  const [explaining, setExplaining] = useState<string | null>(null);
  // Which strategy the report page shows. An id rather than the object, so a
  // bookmarked report resolves once the registry has loaded.
  const [reportId, setReportId] = useState('');
  const [configuring, setConfiguring] = useState<FleetStrategy[] | null>(null);
  const [pendingRun, setPendingRun] = useState<string[]>([]);
  // The staff: who is working (the dot on Office), and the state of this page's own person.
  const [staff, setStaff] = useState<AgentActivity[]>([]);
  const agentsBusy = staff.filter((a) => a.state === 'running').length;
  // Where an agent's full card opens: under the desk, the width of the page.
  const [card, setCard] = useState<HTMLDivElement | null>(null);

  const workspace = '';

  // A dialog belongs to the page it was opened on. Left open, the Deploy and
  // explain dialogs followed the operator to every other page (2026-10-29).
  const closeDialogs = useCallback(() => {
    setDeploying(null);
    setExplaining(null);
    setConfiguring(null);
    setPaletteOpen(false);
  }, []);

  const setPage = useCallback((next: PageId, strategy = '') => {
    closeDialogs();
    setPageState(next);
    setReportId(strategy);
    const hash = strategy ? `#${next}/${encodeURIComponent(strategy)}` : `#${next}`;
    if (typeof window !== 'undefined' && window.location.hash !== hash) {
      window.history.pushState(null, '', hash);
    }
    window.scrollTo({ top: 0 });
  }, [closeDialogs]);

  /** Open an address from the bar, `live/performance`. */
  const go = useCallback(
    (hash: string) => {
      const [id, rest = ''] = hash.split('/');
      setPage(id as PageId, rest);
    },
    [setPage],
  );

  useEffect(() => {
    const apply = () => {
      closeDialogs();
      const { page: next, strategy } = readHash();
      setPageState(next);
      setReportId(strategy);
      setHashRead(true);
    };
    apply();
    const onHash = apply;
    window.addEventListener('popstate', onHash);
    window.addEventListener('hashchange', onHash);
    return () => {
      window.removeEventListener('popstate', onHash);
      window.removeEventListener('hashchange', onHash);
    };
  }, [closeDialogs]);

  const refresh = useCallback(() => {
    api
      .fleet()
      .then((next) => {
        setFleet(next);
        setProblem('');
      })
      .catch(() => setProblem('Cannot reach the API. Is it running on :8000?'));
  }, []);

  // The strategy list is 156 kB the chart pages do not show: they get their candles first.
  const wantsFleet = hashRead && !fleet;
  const quiet = page === 'trade' || page === 'charts' || page === 'options';
  useEffect(() => {
    if (!wantsFleet) return undefined;
    const timer = window.setTimeout(refresh, quiet ? 4000 : 0);
    return () => window.clearTimeout(timer);
  }, [wantsFleet, quiet, refresh]);

  useEffect(() => {
    const read = () =>
      agentsApi
        .activity(1)
        .then((r) => setStaff(r.agents ?? []))
        .catch(() => setStaff([]));
    read();
    const timer = window.setInterval(read, 20000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => AHEAD.forEach((load) => void load().catch(() => undefined)), 3000);
    return () => window.clearTimeout(timer);
  }, []);

  // "System" follows the OS. Only an explicit choice stamps the attribute.
  useEffect(() => {
    const root = document.querySelector('.terminal');
    if (!root) return;
    if (theme === 'system') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', theme);
  }, [theme]);
  useEffect(() => {
    const kept = readPref('theme');
    if (kept === 'light' || kept === 'dark') setTheme(kept);
  }, []);
  const chooseTheme = useCallback((next: Theme) => {
    setTheme(next);
    writePref('theme', next === 'system' ? '' : next);
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setPaletteOpen((open) => !open);
        return;
      }
      const on = event.target as HTMLElement;
      const typing = on.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(on.tagName);
      const room = ROOMS_NAV[Number(event.key) - 1];
      if (room && !typing && !event.metaKey && !event.ctrlKey && !event.altKey && !document.querySelector('[role="dialog"]')) {
        go(room.pages[0].hash);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [go]);

  const paletteTargets = useMemo(
    () => ROOMS_NAV.flatMap((room) => room.pages.map((p) => ({ id: p.hash, label: p.label, meta: room.pages.length > 1 ? room.label : 'page' }))),
    [],
  );

  const reporting = fleet?.strategies.find((s) => s.id === reportId) ?? null;
  const deployedStrategy =
    page === 'deployment' ? (fleet?.strategies.find((s) => s.id === strategyOfDeployment(reportId)) ?? null) : null;
  const at = whereIs(page, page === 'live' ? (LIVE[reportId] ?? '') : reportId);
  const office = page === 'agents' ? openView(reportId).view : null;
  const heading = page === 'agents' ? at.page.label : at.page.label === 'Library' ? 'Strategies' : at.page.label;
  useEffect(() => setHere(page, heading), [page, heading]);
  const isDark = theme === 'system' ? typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches : theme === 'dark';

  return (
    <>
      <header className="tbar">
        <button className="tbrand" type="button" onClick={() => setPage('dashboard')}>
          <Image className="tbrand-mark" src={logo} alt="" width={32} height={32} priority />
          <span className="tbrand-name">EulerLab</span>
        </button>
        <nav className="tnav" aria-label="Rooms">
          {ROOMS_NAV.filter((room) => room.id !== 'settings').map((room, i) => {
            const Icon = ICONS[room.id];
            return (
              <button
                key={room.id}
                type="button"
                title={`${room.label} (${i + 1})`}
                aria-current={room.id === at.room.id ? 'page' : undefined}
                onClick={() => go(room.pages[0].hash)}
              >
                <Icon size={16} strokeWidth={2} aria-hidden="true" />
                <span className="tnav-label">{room.label}</span>
                {room.id === 'office' && agentsBusy > 0 && (
                  <span className="tnav-dot" title={`${agentsBusy} agent${agentsBusy === 1 ? '' : 's'} working`} />
                )}
              </button>
            );
          })}
        </nav>
        {at.room.pages.length > 1 && (
          <nav className="tsub" aria-label={`Pages of ${at.room.label}`}>
            {at.room.pages.map((p) => (
              <button key={p.hash} type="button" aria-current={p.hash === at.page.hash ? 'page' : undefined} onClick={() => go(p.hash)}>
                {p.label}
              </button>
            ))}
          </nav>
        )}
        <div className="tright">
          {/* Mode first: no live broker adapter exists, so PAPER is a fact
              about the build rather than a setting someone can flip. */}
          <ModeBadge />
          <button className="tcmd" type="button" onClick={() => setPaletteOpen(true)}>
            <Search size={14} aria-hidden="true" />
            <span className="tcmd-label">Search</span>
            <kbd>⌘K</kbd>
          </button>
          <button
            className="tcmd tsettings"
            type="button"
            title="Settings (7)"
            aria-current={at.room.id === 'settings' ? 'page' : undefined}
            onClick={() => go(at.room.id === 'settings' ? at.page.hash : 'settings')}
          >
            <Settings size={16} aria-hidden="true" />
            <span>Settings</span>
          </button>
        </div>
      </header>

      <div className={page === 'trade' ? 'tpage twide' : 'tpage'}>
        {hashRead && !NO_DESK.has(page) && office !== 'office' && (page !== 'settings' || reportId === 'data') && (
          <>
            <RoomDesk
              page={page}
              title={heading}
              agent={staff.find((a) => a.name === hostOf(page).agent)}
              dark={isDark}
              onLamp={() => chooseTheme(isDark ? 'light' : 'dark')}
            >
              <AgentStrip page={page} into={card} onOpenAI={(view) => setPage('agents', view ?? 'results')} />
            </RoomDesk>
            <div ref={setCard} className="rd-card" />
          </>
        )}

        {hashRead && page === 'dashboard' && <SnapshotTab workspace={workspace} />}

        {page === 'strategies' && (
          <>
            <Library
              fleet={fleet}
              problem={problem}
              window={days}
              tier={tier}
              universe={universe}
              instruments={instruments}
              runClass={assetClass}
              onRefresh={refresh}
              onDeploy={setDeploying}
              onExplain={setExplaining}
              onReport={(strategy) => setPage('report', strategy.id)}
              onConfigure={setConfiguring}
              dateRange={dateRange}
              startingCash={startingCash}
              pendingRun={pendingRun}
              onRan={() => setPendingRun([])}
              onRecommend={(setting) => {
                setDateRange({ start: setting.start, end: setting.end });
                setDays(setting.window_days);
                setUniverse(setting.universe);
                setTier(setting.tier);
                setAssetClass(setting.asset_class);
                setStartingCash(setting.capital);
              }}
            />
          </>
        )}

        {page === 'report' &&
          (reporting ? (
            <BacktestReport
              key={reporting.id}
              strategy={reporting}
              bar={fleet?.bar ?? null}
              workspace={workspace}
              onBack={() => setPage('strategies')}
            />
          ) : (
            <div className="tempty">
              {fleet ? 'No strategy by that name in the registry.' : 'Reading the registry…'}
            </div>
          ))}

        {page === 'deployment' &&
          (deployedStrategy ? (
            <BacktestReport
              key={reportId}
              strategy={deployedStrategy}
              deployment={reportId}
              bar={fleet?.bar ?? null}
              workspace={workspace}
              backLabel="Books"
              onBack={() => setPage('live')}
            />
          ) : (
            <div className="tempty">
              {fleet ? 'No deployment by that name.' : 'Reading the registry…'}
            </div>
          ))}

        {page === 'agents' && <AgentsTab open={reportId} onView={(view) => setPage('agents', view)} />}
        {page === 'screener' && <ScreenerTab />}
        {page === 'charts' && <ChartTab />}
        {page === 'trade' && <TradeTab />}
        {page === 'options' && <OptionsTab />}

        {page === 'live' &&
          (LIVE[reportId] === 'desk' ? (
            <DeskTab titles={Object.fromEntries((fleet?.strategies ?? []).map((s) => [s.id, s.title]))} />
          ) : LIVE[reportId] === 'performance' ? (
            <RiskBookView view="performance" onReport={(id) => setPage('deployment', id)} />
          ) : LIVE[reportId] === 'risk' ? (
            <>
              <RiskBookView view="overview" onReport={(id) => setPage('deployment', id)} />
              <RiskBookView view="stress" onReport={(id) => setPage('deployment', id)} />
            </>
          ) : (
            <LiveTab
              fleet={fleet?.strategies ?? []}
              onDeploy={setDeploying}
              onChanged={refresh}
              onReport={(id) => setPage('deployment', id)}
              onStrategyReport={(id) => setPage('report', id)}
            />
          ))}

        {page === 'builder' && <StrategyBuilder onRefresh={refresh} />}
        {page === 'research' && (
          <ResearchLibrary
            selected={reportId}
            onSelect={(id) => setPage('research', id)}
            onBacktest={(ids) => {
              const chosen = (fleet?.strategies ?? []).filter((s) => ids.includes(s.id));
              if (chosen.length) setConfiguring(chosen);
            }}
            onReport={(id) => setPage('report', id)}
            onBuild={() => setPage('builder')}
          />
        )}
        {page === 'settings' && <SettingsTab view={reportId} theme={theme} onTheme={chooseTheme} />}
        {page === 'sip' && <SipTab />}
      </div>

      {paletteOpen && (
        <CommandPalette
          pages={paletteTargets}
          strategies={fleet?.strategies ?? []}
          onPage={go}
          onStrategy={(id) => {
            setPage('strategies');
            setExplaining(id);
          }}
          onClose={() => setPaletteOpen(false)}
        />
      )}
      {deploying && (
        <DeployDialog
          strategy={deploying}
          workspace={workspace}
          onClose={() => setDeploying(null)}
          onDeployed={() => {
            setDeploying(null);
            setPage('live');
          }}
        />
      )}
      {explaining !== null && (
        <ExplainDialog strategy={explaining} onClose={() => setExplaining(null)} />
      )}
      {configuring && (
        <BacktestDialog
          strategies={configuring}
          window={days}
          tier={tier}
          universe={universe}
          instruments={instruments}
          assetClass={assetClass}
          onWindow={setDays}
          onTier={setTier}
          onUniverse={setUniverse}
          onInstruments={setInstruments}
          onAssetClass={setAssetClass}
          dateRange={dateRange}
          onDateRange={setDateRange}
          startingCash={startingCash}
          onStartingCash={setStartingCash}
          onRun={() => {
            setPendingRun(configuring.map((s) => s.id));
            setConfiguring(null);
            // The run happens on the Strategies page, where its progress shows.
            setPage('strategies');
          }}
          onClose={() => setConfiguring(null)}
        />
      )}
    </>
  );
}
