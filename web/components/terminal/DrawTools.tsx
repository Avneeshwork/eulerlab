'use client';

/** The drawing tools beside a chart, the bar for a selected drawing, and the
 *  box for typing text onto the chart. The drawing itself is done by
 *  `lightweight-charts-drawing` (ADR-244). */

import { useEffect, useRef, useState } from 'react';
import {
  AlignJustify, ArrowUpDown, ChartBarDecreasing, Eye, EyeOff, Lock, LockOpen, Magnet, Minus, MousePointer2,
  Redo2, Ruler, Shapes, Slash, Spline, Trash2, Type, Undo2, Waypoints, type LucideIcon,
} from 'lucide-react';
import type { Drawing, DrawingKind, DrawingManager } from 'lightweight-charts-drawing';
import type { BookState, DrawingBook } from '@/lib/drawings';
import { token } from '@/lib/tokens';

type Group = { label: string; icon: LucideIcon; tools: [DrawingKind, string][] };

const GROUPS: Group[] = [
  { label: 'Trend line', icon: Slash, tools: [['trend-line', 'Trend line']] },
  { label: 'Horizontal line', icon: Minus, tools: [['horizontal-line', 'Horizontal line']] },
  {
    label: 'Lines and channels', icon: Spline,
    tools: [
      ['ray', 'Ray'], ['extended-line', 'Extended line'], ['vertical-line', 'Vertical line'], ['horizontal-ray', 'Horizontal ray'],
      ['cross-line', 'Cross line'], ['arrow', 'Arrow'], ['trend-angle', 'Trend angle'], ['parallel-channel', 'Parallel channel'],
      ['regression-trend', 'Regression trend'], ['pitchfork', 'Pitchfork'],
    ],
  },
  {
    label: 'Fibonacci', icon: AlignJustify,
    tools: [
      ['fib-retracement', 'Retracement'], ['trend-based-fib-extension', 'Extension'], ['fib-channel', 'Channel'],
      ['fib-time-zone', 'Time zones'], ['fib-speed-resistance-fan', 'Fan'],
    ],
  },
  {
    label: 'Shapes', icon: Shapes,
    tools: [
      ['rectangle', 'Rectangle'], ['ellipse', 'Ellipse'], ['triangle', 'Triangle'], ['path', 'Path'], ['brush', 'Brush'], ['highlighter', 'Highlighter'],
    ],
  },
  { label: 'Measure', icon: Ruler, tools: [['date-and-price-range', 'Price and time'], ['price-range', 'Price'], ['date-range', 'Time']] },
  { label: 'Trade plan', icon: ArrowUpDown, tools: [['long-position', 'Long position'], ['short-position', 'Short position']] },
  {
    label: 'Volume', icon: ChartBarDecreasing,
    tools: [
      ['fixed-range-volume-profile', 'Volume profile, range'], ['anchored-volume-profile', 'Volume profile, from here'], ['anchored-vwap', 'VWAP from here'],
    ],
  },
  {
    label: 'Patterns', icon: Waypoints,
    tools: [
      ['abcd-pattern', 'ABCD'], ['xabcd-pattern', 'XABCD'], ['head-and-shoulders', 'Head and shoulders'],
      ['elliott-impulse', 'Elliott impulse, 1 to 5'], ['elliott-correction', 'Elliott correction, ABC'],
    ],
  },
  { label: 'Text', icon: Type, tools: [['text', 'Text'], ['note', 'Note'], ['callout', 'Callout'], ['price-label', 'Price label']] },
];

const COLORS: [string, string, string][] = [
  ['Blue', '--accent', '#2563eb'], ['Green', '--up', '#16a34a'], ['Red', '--down', '#dc2626'], ['Amber', '--caveat', '#d97706'], ['Grey', '--ink-3', '#64748b'],
];

/** Hand the keyboard back to the chart, for Escape, Delete and undo. */
const toChart = (from: Element | null) => from?.closest<HTMLElement>('.tchart-row')?.focus();

export function DrawRail({ manager, book, state }: { manager: DrawingManager; book: DrawingBook; state: BookState }) {
  const [tool, setTool] = useState<DrawingKind | null>(manager.tool());
  const [open, setOpen] = useState<{ group: Group; top: number } | null>(null);
  const [magnet, setMagnet] = useState(false);
  const [visible, setVisible] = useState(true);
  const rail = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const off = [manager.on('tool', setTool), manager.on('visibility', setVisible)];
    setTool(manager.tool());
    setVisible(manager.drawingsVisible());
    manager.setMagnet(magnet ? 'strong' : 'off');
    return () => off.forEach((stop) => stop());
    // Only a new chart needs this; the button sets the magnet itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [manager]);
  const arm = (kind: DrawingKind | null) => {
    manager.setTool(kind);
    setOpen(null);
    toChart(rail.current);
  };
  const action = (label: string, Icon: LucideIcon, onClick: () => void, options: { on?: boolean; off?: boolean } = {}) => (
    <button type="button" title={label} aria-label={label} aria-pressed={options.on} disabled={options.off} onClick={onClick}>
      <Icon size={16} />
    </button>
  );
  return (
    <div className="trailbox" ref={rail} onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setOpen(null)}>
      <div className="trail" role="toolbar" aria-label="Drawing tools" aria-orientation="vertical">
        {action('Cursor', MousePointer2, () => arm(null), { on: tool === null })}
        {GROUPS.map((group) => {
          const on = group.tools.some(([kind]) => kind === tool);
          return (
            <button
              key={group.label}
              type="button"
              title={group.label}
              aria-label={group.label}
              aria-pressed={on}
              data-more={group.tools.length > 1 || undefined}
              aria-expanded={group.tools.length > 1 ? open?.group === group : undefined}
              onClick={(event) => {
                if (group.tools.length === 1) arm(on ? null : group.tools[0][0]);
                else {
                  const button = event.currentTarget;
                  const top = button.offsetTop - (button.parentElement?.scrollTop ?? 0);
                  setOpen(open?.group === group ? null : { group, top });
                }
              }}
            >
              <group.icon size={16} />
            </button>
          );
        })}
        <hr />
        {action('Magnet: snap to open, high, low and close', Magnet, () => {
          manager.setMagnet(magnet ? 'off' : 'strong');
          setMagnet(!magnet);
        }, { on: magnet })}
        {action('Undo', Undo2, () => book.undo(), { off: !state.undo })}
        {action('Redo', Redo2, () => book.redo(), { off: !state.redo })}
        {action(visible ? 'Hide drawings' : 'Show drawings', visible ? Eye : EyeOff, () => manager.setDrawingsVisible(!visible), { off: !state.count })}
        {action('Remove every drawing on this symbol', Trash2, () => manager.clear(), { off: !state.count })}
      </div>
      {open && (
        <div className="tchart-pop trail-pop" role="menu" aria-label={open.group.label} tabIndex={-1} style={{ top: open.top }}
          // A long list low in the rail would run off the chart: pull it up.
          ref={(node) => {
            const box = node?.offsetParent;
            if (node && box) node.style.top = `${Math.max(0, Math.min(open.top, box.clientHeight - node.offsetHeight))}px`;
          }}
        >
          {open.group.tools.map(([kind, label]) => (
            <button key={kind} type="button" role="menuitem" data-on={kind === tool || undefined} onClick={() => arm(kind)}>
              {label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** What can be done with the drawing that is selected. */
export function SelectedDrawing({ manager }: { manager: DrawingManager }) {
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  useEffect(() => {
    const look = () => {
      const ids = manager.selection();
      setDrawing((ids.length === 1 && manager.get(ids[0])) || null);
    };
    const off = [manager.on('selection', look), manager.on('change', look)];
    look();
    return () => off.forEach((stop) => stop());
  }, [manager]);
  if (!drawing) return null;
  const style = (change: Partial<Drawing['style']>) => manager.update({ ...drawing, style: { ...drawing.style, ...change } });
  return (
    <div className="tdrawbar" role="toolbar" aria-label="Selected drawing">
      {COLORS.map(([label, name, fallback]) => (
        <button key={name} type="button" title={label} aria-label={label} onClick={() => style({ color: token(name, fallback) })}>
          <i style={{ background: `var(${name})` }} />
        </button>
      ))}
      <select aria-label="Line width" value={drawing.style.width} onChange={(event) => style({ width: Number(event.target.value) })}>
        {[1, 2, 3, 4].map((width) => (
          <option key={width} value={width}>
            {width} px
          </option>
        ))}
      </select>
      <button type="button" title={drawing.locked ? 'Unlock' : 'Lock in place'} aria-label={drawing.locked ? 'Unlock' : 'Lock in place'}
        aria-pressed={Boolean(drawing.locked)} onClick={() => manager.update({ ...drawing, locked: !drawing.locked })}>
        {drawing.locked ? <Lock size={14} /> : <LockOpen size={14} />}
      </button>
      <button type="button" title="Remove" aria-label="Remove" onClick={() => manager.remove(drawing.id)}>
        <Trash2 size={14} />
      </button>
    </div>
  );
}

/** Typing the words of a text drawing, where it stands on the chart. */
export function DrawingText({ manager, book }: { manager: DrawingManager; book: DrawingBook }) {
  const [edit, setEdit] = useState<{ id: string; text: string; x: number; y: number } | null>(null);
  useEffect(
    () =>
      manager.on('textEdit', (d, screen) => {
        book.setTyping(true);
        setEdit({ id: d.id, text: (d as { text?: string }).text ?? '', x: screen.x, y: screen.y });
      }),
    [manager, book],
  );
  const box = useRef<HTMLInputElement | null>(null);
  // The click that placed the text is still going, and would take the cursor
  // straight back out of the box.
  useEffect(() => {
    if (!edit) return undefined;
    const timer = window.setTimeout(() => box.current?.focus(), 50);
    return () => window.clearTimeout(timer);
  }, [edit]);
  if (!edit) return null;
  const done = (text: string) => {
    const drawing = manager.get(edit.id);
    if (drawing && text.trim()) manager.update({ ...drawing, text } as Drawing);
    else if (drawing) manager.remove(edit.id); // nothing typed: nothing to show
    book.setTyping(false);
    setEdit(null);
  };
  return (
    <input
      key={edit.id}
      ref={box}
      className="tdrawtext"
      aria-label="Text on the chart"
      defaultValue={edit.text}
      style={{ left: edit.x, top: edit.y }}
      onBlur={(event) => done(event.target.value)}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === 'Escape') event.currentTarget.value = edit.text;
        if (event.key === 'Enter' || event.key === 'Escape') toChart(event.currentTarget); // leaving the box saves it
      }}
    />
  );
}
