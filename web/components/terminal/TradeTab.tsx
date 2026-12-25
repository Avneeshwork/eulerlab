'use client';

/**
 * The Trade page: live charts arranged however you like (ADR-244).
 *
 * Dockview does the arranging. Drag a tab to split, stack or float a chart, or
 * use the buttons on each one; a chart can also open in its own window. The
 * arrangement, and each chart's symbol, candles, indicators and scale, are
 * saved in this browser as you go. Orders placed here are paper (ADR-249)
 * unless you choose a Delta account at the foot of the page (ADR-264).
 */

import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  DockviewReact,
  type DockviewApi,
  type DockviewReadyEvent,
  type IDockviewHeaderActionsProps,
  type IDockviewPanel,
  type IDockviewPanelProps,
  type SerializedDockview,
} from 'dockview-react';
import 'dockview-react/dist/styles/dockview.css';
import { ChevronDown, Columns2, Crosshair, ExternalLink, List, Maximize2, Minimize2, PictureInPicture2, Plus, ReceiptIndianRupee, Rows2, Trash2, type LucideIcon } from 'lucide-react';
import { readPicks } from '@/lib/marks';
import { readStudies } from '@/lib/studies';
import { askedSymbol, ownOf, symbolName } from '@/lib/symbols';
import { LINKS, PRESETS, readNow, readSaved, readWatch, writeNow, writeSaved, writeWatch, type Preset } from '@/lib/workspace';
import { OwnChart, readFrame, type ChartSettings } from './OwnChart';
import { Confirm, MoneyBar } from './MoneyBar';
import { OrderTicket } from './OrderTicket';
import { PaperNews, PaperStrip } from './PaperStrip';
import { SymbolSearch } from './SymbolSearch';
import { Watchlist } from './Watchlist';
import './trade.css';

type Params = { symbol: string; link: string; settings: ChartSettings };

/** A saved chart, with anything unreadable put back to its default. */
function readParams(saved: Partial<Params> | undefined): Params {
  const { settings } = saved ?? {};
  return {
    symbol: typeof saved?.symbol === 'string' && ownOf(saved.symbol) ? saved.symbol : 'NSE:NIFTY 50',
    link: LINKS.find((link) => link === saved?.link) ?? '',
    settings: { frame: settings ? readFrame(settings.frame) : '5', studies: readStudies(settings?.studies), log: Boolean(settings?.log), strategies: readPicks(settings?.strategies) },
  };
}
const paramsOf = (panel: IDockviewPanel | undefined) => readParams(panel?.params as Partial<Params> | undefined);

/** Put a symbol on a chart, and on every chart linked to it. */
function show(api: DockviewApi, panel: IDockviewPanel, symbol: string) {
  const { link } = paramsOf(panel);
  for (const other of api.panels) {
    if (other !== panel && !(link && paramsOf(other).link === link)) continue;
    other.api.updateParameters({ ...paramsOf(other), symbol });
    other.setTitle(symbolName(symbol));
  }
}

let made = 0;
function add(api: DockviewApi, params: Params, position?: Parameters<DockviewApi['addPanel']>[0]['position']): IDockviewPanel {
  made += 1;
  return api.addPanel({ id: `chart-${Date.now().toString(36)}-${made}`, component: 'chart', title: symbolName(params.symbol), params, position });
}

/** Whether every chart's crosshair moves together. */
const Together = createContext(true);

function ChartPanel({ api, containerApi, params }: IDockviewPanelProps<Partial<Params>>) {
  const { symbol, link, settings } = readParams(params);
  const [searching, setSearching] = useState(false);
  const [visible, setVisible] = useState(api.isVisible);
  useEffect(() => {
    const watch = api.onDidVisibilityChange((event) => setVisible(event.isVisible));
    return () => watch.dispose();
  }, [api]);
  // Kept as one object, or every price would look like changed settings.
  const [first] = useState(settings);
  const used = (params.settings as ChartSettings | undefined) ?? first;
  const together = useContext(Together);
  const own = ownOf(symbol) as NonNullable<ReturnType<typeof ownOf>>;
  const me = containerApi.getPanel(api.id);
  return (
    <OwnChart
      symbol={own.symbol}
      assetClass={own.assetClass}
      live={own.live}
      fill
      hidden={!visible}
      link={together ? 'all' : null}
      settings={used}
      onSettings={(next) => api.updateParameters({ symbol, link, settings: next })}
      title={
        <span className="tpanel-title">
          <button
            type="button"
            className="tlink"
            data-link={link || undefined}
            title={link ? `Linked: every ${link} chart changes symbol together` : 'Link charts: give two the same colour and they change symbol together'}
            aria-label={`Link colour: ${link || 'none'}`}
            onClick={() => api.updateParameters({ symbol, settings: used, link: LINKS[(LINKS.indexOf(link as (typeof LINKS)[number]) + 1) % LINKS.length] })}
          />
          <button type="button" className="tsymbol" aria-expanded={searching} onClick={() => setSearching(!searching)}>
            {symbolName(symbol)}
            <ChevronDown size={13} />
          </button>
          {searching && (
            <SymbolSearch
              onClose={() => setSearching(false)}
              onPick={(next) => {
                if (me) show(containerApi, me, next);
                setSearching(false);
              }}
            />
          )}
        </span>
      }
    />
  );
}

/** Buttons at the right of each group of charts. */
function GroupActions({ containerApi, activePanel, group, api }: IDockviewHeaderActionsProps) {
  const [where, setWhere] = useState(api.location.type);
  const [big, setBig] = useState(api.isMaximized());
  useEffect(() => {
    const watch = [
      api.onDidLocationChange((event) => setWhere(event.location.type)),
      containerApi.onDidMaximizedGroupChange(() => setBig(api.isMaximized())),
    ];
    return () => watch.forEach((one) => one.dispose());
  }, [api, containerApi]);
  if (!activePanel) return null;
  const split = (direction: 'right' | 'below') => add(containerApi, { ...paramsOf(activePanel), link: '' }, { referenceGroup: group, direction });
  const button = (label: string, Icon: LucideIcon, onClick: () => void) => (
    <button type="button" title={label} aria-label={label} onClick={onClick}>
      <Icon size={14} />
    </button>
  );
  return (
    <div className="tgroup">
      {button('Add a tab here', Plus, () => add(containerApi, { ...paramsOf(activePanel), link: '' }, { referenceGroup: group }))}
      {where === 'grid' && button('Split: new chart on the right', Columns2, () => split('right'))}
      {where === 'grid' && button('Split: new chart below', Rows2, () => split('below'))}
      {where === 'grid' &&
        button('Float over the others', PictureInPicture2, () => containerApi.addFloatingGroup(group, { width: 620, height: 420, x: 80, y: 60 }))}
      {where !== 'grid' && button('Put back with the others', PictureInPicture2, () => api.moveTo({ position: 'right' }))}
      {where !== 'popout' &&
        button('Open in its own window', ExternalLink, () => void containerApi.addPopoutGroup(group, { popoutUrl: '/popout' }))}
      {where === 'grid' && button(big ? 'Back to the layout' : 'Fill the screen', big ? Minimize2 : Maximize2, () => (big ? api.exitMaximized() : api.maximize()))}
    </div>
  );
}

const components = { chart: ChartPanel };
const theme = { name: 'eulerlab', className: 'dockview-theme-eulerlab', gap: 6 };

function arrange(api: DockviewApi, preset: Preset, watch: string[]) {
  const keep = api.panels.map(paramsOf);
  api.clear();
  const placed: IDockviewPanel[] = [];
  PRESETS[preset].at.forEach((at, i) => {
    const params = keep[i] ?? readParams({ symbol: watch[i] });
    placed.push(add(api, params, at ? { referencePanel: placed[at.of], direction: at.direction } : undefined));
  });
  placed[0].api.setActive();
}

export function TradeTab() {
  const dock = useRef<DockviewApi | null>(null);
  const [watch, setWatch] = useState<string[]>(readWatch);
  const [list, setList] = useState(true);
  const [ticket, setTicket] = useState(true);
  const [together, setTogether] = useState(true);
  const [saved, setSaved] = useState<Record<string, SerializedDockview>>(readSaved);
  const [name, setName] = useState('');
  const [active, setActive] = useState<string | null>(null);
  const [problem, setProblem] = useState('');
  const timer = useRef(0);
  const saveNow = useCallback(() => {
    window.clearTimeout(timer.current);
    timer.current = 0;
    if (dock.current) writeNow(dock.current.toJSON());
  }, []);
  useEffect(
    () => () => {
      if (timer.current) saveNow();
      dock.current = null;
    },
    [saveNow],
  );

  const open = (layout: SerializedDockview, api: DockviewApi) => {
    try {
      api.fromJSON(layout);
    } catch (error) {
      console.error('saved layout not readable', error);
    }
    if (!api.panels.length) arrange(api, 'three', watch);
  };

  const ready = ({ api }: DockviewReadyEvent) => {
    dock.current = api;
    const look = () => setActive(api.activePanel ? paramsOf(api.activePanel).symbol : null);
    const later = () => {
      look();
      if (!timer.current) timer.current = window.setTimeout(saveNow, 400);
    };
    api.onDidActivePanelChange(look);
    api.onDidLayoutChange(later);
    api.onDidAddPanel((panel) => panel.api.onDidParametersChange(later));
    api.onDidOpenPopoutWindowFail(() => setProblem('The browser blocked the separate window. Allow pop-ups for this page, then try again.'));
    // A separate window starts without this page's theme.
    api.onDidAddPopoutGroup(({ window: other }) => {
      const root = document.querySelector('.terminal');
      other.document.title = 'EulerLab chart';
      other.document.body.classList.add('terminal');
      const mode = root?.getAttribute('data-theme');
      if (mode) other.document.body.setAttribute('data-theme', mode);
    });
    const last = readNow();
    if (last) open(last, api);
    else arrange(api, 'three', watch);
    const asked = askedSymbol();
    if (asked) put(asked);
    look();
  };

  const put = (symbol: string) => {
    const api = dock.current;
    if (!api) return;
    const panel = api.activePanel ?? api.panels[0];
    if (panel) show(api, panel, symbol);
    else add(api, readParams({ symbol }));
  };
  const keep = (next: Record<string, SerializedDockview>) => {
    setSaved(next);
    writeSaved(next);
  };

  return (
    <Together.Provider value={together}>
      <div className="ttrade">
        <MoneyBar />
        <div className="ttrade-bar">
          <button type="button" className="ttrade-toggle" aria-pressed={list} title="Watchlist" aria-label="Watchlist" onClick={() => setList(!list)}>
            <List size={15} />
          </button>
          <button type="button" className="ttrade-toggle" aria-pressed={ticket} title="Order ticket" aria-label="Order ticket" onClick={() => setTicket(!ticket)}>
            <ReceiptIndianRupee size={15} />
          </button>
          <div className="mkttoggle" role="group" aria-label="Layout">
            {(Object.keys(PRESETS) as Preset[]).map((preset) => (
              <button key={preset} type="button" title={PRESETS[preset].label} onClick={() => dock.current && arrange(dock.current, preset, watch)}>
                {PRESETS[preset].label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="ttrade-toggle"
            aria-pressed={together}
            title="Move the crosshair on every chart together"
            aria-label="Move the crosshair on every chart together"
            onClick={() => setTogether(!together)}
          >
            <Crosshair size={15} />
          </button>
          {problem && <span className="tfine" role="status">{problem}</span>}
          <form
            className="ttrade-saved"
            onSubmit={(event) => {
              event.preventDefault();
              if (!dock.current || !name.trim()) return;
              keep({ ...saved, [name.trim()]: dock.current.toJSON() });
            }}
          >
            {Object.keys(saved).length > 0 && (
              <select
                className="tframe"
                aria-label="Saved layouts"
                value={name in saved ? name : ''}
                onChange={(event) => {
                  setName(event.target.value);
                  if (dock.current && saved[event.target.value]) open(saved[event.target.value], dock.current);
                }}
              >
                <option value="">Saved layouts</option>
                {Object.keys(saved).map((one) => (
                  <option key={one}>{one}</option>
                ))}
              </select>
            )}
            <input className="tframe" placeholder="Name this layout" aria-label="Layout name" value={name} onChange={(event) => setName(event.target.value)} />
            <button type="submit" className="tframe" disabled={!name.trim()}>
              {name.trim() in saved ? 'Update' : 'Save'}
            </button>
            {name in saved && (
              <button
                type="button"
                className="ttrade-toggle"
                aria-label={`Delete the layout ${name}`}
                title="Delete this saved layout"
                onClick={() => {
                  keep(Object.fromEntries(Object.entries(saved).filter(([one]) => one !== name)));
                  setName('');
                }}
              >
                <Trash2 size={14} />
              </button>
            )}
          </form>
        </div>
        <div className="ttrade-main">
          {list && (
            <Watchlist
              symbols={watch}
              active={active}
              onOpen={put}
              onChange={(next) => {
                setWatch(next);
                writeWatch(next);
              }}
            />
          )}
          <div className="ttrade-dock">
            <DockviewReact components={components} rightHeaderActionsComponent={GroupActions} theme={theme} popoutUrl="/popout" onReady={ready} />
          </div>
          {ticket && <OrderTicket symbol={active} />}
        </div>
        <PaperStrip onOpen={put} />
        <PaperNews />
        <Confirm />
      </div>
    </Together.Provider>
  );
}
