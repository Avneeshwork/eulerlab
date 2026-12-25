'use client';

/**
 * Orders, stops, targets and positions on a chart (ADR-249).
 *
 * Each is a line at its price that you drag to change. React decides which
 * lines there are; where they sit is written straight to the page each time the
 * chart redraws, so they never trail the candles.
 */

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type PointerEvent as ReactPointer, type ReactNode, type RefObject } from 'react';
import { Plus, X } from 'lucide-react';
import type { DrawingManager } from 'lightweight-charts-drawing';
import type { ChartEngine } from '@/lib/chartEngine';
import { fmt } from '@/lib/chartBars';
import type { LiveTick } from '@/lib/live';
import { act, editDraft, leverageOf, lotsOf, place, productOf, type Listed, type PaperOrder, type PaperPosition, type Side } from '@/lib/paper';
import { digitsOf, gain, kindAt, leverOf, onTick, rupeeMove, sizeOf } from '@/lib/paperMath';
import { usePaper } from '@/lib/usePaper';
import { isShares } from '@/lib/whose';

/** Labels closer than this would overlap, so the second moves left. */
const APART = 22;
const LANE = 270;
/** A press that moves less than this is a click. */
const CLICK = 4;

type Tone = 'buy' | 'sell' | 'stop' | 'target' | 'held' | 'liquidation';
type Placed = { node: HTMLElement; price: number };

function Line({ id, at, tone, digits, faint, text, textRef, onMove, onCancel, cancel, children, register, priceNow }: {
  id: string;
  at: number;
  tone: Tone;
  digits: number;
  /** Not at the exchange: planned, or still being written. */
  faint?: boolean;
  text: (price: number) => string;
  /** For words that change with every price. */
  textRef?: RefObject<HTMLSpanElement>;
  onMove?: (price: number) => Promise<unknown> | void;
  onCancel?: () => void;
  cancel?: string;
  children?: ReactNode;
  register: (id: string, placed: Placed | null) => void;
  /** The price under a pointer. */
  priceNow: (event: { clientY: number }) => number | null;
}) {
  const node = useRef<HTMLDivElement | null>(null);
  const [dragged, setDragged] = useState<number | null>(null);
  const from = useRef<number | null>(null);
  const price = dragged ?? at;
  useLayoutEffect(() => {
    if (node.current) register(id, { node: node.current, price });
  }, [id, price, register]);
  useEffect(() => () => register(id, null), [id, register]);

  const down = (event: ReactPointer<HTMLElement>) => {
    if (!onMove || event.button !== 0 || (event.target as HTMLElement).closest('button')) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    from.current = event.clientY;
  };
  const move = (event: ReactPointer<HTMLElement>) => {
    if (from.current === null || (dragged === null && Math.abs(event.clientY - from.current) < CLICK)) return;
    const next = priceNow(event);
    if (next !== null) setDragged(next);
  };
  const up = () => {
    if (from.current === null) return;
    from.current = null;
    if (dragged === null || dragged === at) return setDragged(null);
    // Held where it was dropped until the server has answered.
    void Promise.resolve(onMove?.(dragged)).finally(() => setDragged(null));
  };
  return (
    <div
      ref={node}
      className="toline"
      data-tone={tone}
      data-faint={faint || undefined}
      data-drag={onMove ? '' : undefined}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={() => {
        from.current = null;
        setDragged(null);
      }}
    >
      <span className="tochip">
        <span ref={textRef}>{text(price)}</span>
        {children}
        {onCancel && (
          <button type="button" title={cancel} aria-label={cancel} onClick={onCancel}>
            <X size={11} />
          </button>
        )}
      </span>
      {/* A position's price is in its words: here it would cover the live price. */}
      {tone !== 'held' && <span className="totag">{fmt(price, digits)}</span>}
    </div>
  );
}

export function TradeLayer({ engine, manager, symbol, terms, lastTick, body, live }: {
  engine: ChartEngine;
  manager: DrawingManager;
  symbol: string;
  terms: Listed;
  lastTick: RefObject<LiveTick | null>;
  /** The chart's box, for the pointer's height on it. */
  body: RefObject<HTMLDivElement | null>;
  /** Prices are arriving: new orders can be placed. */
  live: boolean;
}) {
  const shares = usePaper((s) => isShares(s.money));
  // Held both for the day and for delivery: the chart shows the one the ticket is on.
  const position = usePaper((s) => {
    const mine = s.book?.positions.filter((p) => p.key === symbol) ?? [];
    return mine.find((p) => p.product === s.draft?.product) ?? mine[0];
  });
  const orders = usePaper((s) => s.book?.orders);
  const draft = usePaper((s) => (s.draft?.key === symbol ? s.draft : null));
  const mine = (orders ?? []).filter((o) => o.key === symbol && (!position || (o.role !== 'stop' && o.role !== 'target') || o.product === position.product));
  const which = shares && position ? { product: position.product } : {};
  const { tick, lot } = terms;
  const digits = digitsOf(tick);
  const worth = terms.multiplier * terms.rate;

  const lines = useRef(new Map<string, Placed>());
  const profit = useRef<HTMLSpanElement>(null);
  const held = useRef<PaperPosition | undefined>(position);
  held.current = position;
  const layer = useRef<HTMLDivElement | null>(null);

  const say = (p: PaperPosition, price: number) =>
    `${rupeeMove(gain(p.quantity, p.average, price, p.worth))} · ${p.quantity > 0 ? 'Long' : 'Short'} ${sizeOf(symbol, p.quantity, p.lot)}${p.liquidation === null ? '' : ` ${leverOf(p)}`} at ${fmt(p.average, digits)}`;
  const sayNow = useRef(say);
  sayNow.current = say;

  const put = useCallback(() => {
    const pane = engine.pane();
    if (!pane) return; // the chart went first
    const { height, width, axis } = pane;
    layer.current?.style.setProperty('--axis', `${axis}px`);
    const taken: { y: number; lane: number }[] = [];
    for (const { node, price } of lines.current.values()) {
      const y = engine.yOf(price);
      const seen = y !== null && y >= 0 && y <= height;
      node.style.visibility = seen ? '' : 'hidden';
      if (!seen) continue;
      node.style.transform = `translateY(${Math.round(y) - 6}px)`;
      const near = taken.filter((one) => Math.abs(one.y - y) < APART).map((one) => one.lane);
      let lane = 0;
      while (near.includes(lane)) lane += 1;
      taken.push({ y, lane });
      node.style.setProperty('--lane', `${(lane + 1) * LANE < width ? lane * LANE : 0}px`);
    }
    const p = held.current;
    if (p && profit.current && lastTick.current) {
      const price = p.own ? p.mark : lastTick.current.p;
      profit.current.textContent = sayNow.current(p, price);
      profit.current.dataset.way = gain(p.quantity, p.average, price, 1) >= 0 ? 'up' : 'down';
    }
  }, [engine, lastTick]);
  useEffect(() => engine.onRender(put), [engine, put]);
  const register = useCallback(
    (id: string, placed: Placed | null) => {
      if (placed) lines.current.set(id, placed);
      else lines.current.delete(id);
      put();
    },
    [put],
  );
  const priceNow = useCallback(
    (event: { clientY: number }) => {
      const box = body.current?.getBoundingClientRect();
      const price = box ? engine.priceAt(event.clientY - box.top) : null;
      return price === null || price <= 0 ? null : onTick(price, tick);
    },
    [body, engine, tick],
  );

  // Where things are, not where one is being dragged: the scale must hold still.
  const levels = [
    ...(position ? [position.average] : []),
    ...mine.flatMap((o) => [o.price, o.stop, o.target]),
    ...(draft ? [draft.kind === 'now' ? null : draft.price, draft.stop, draft.target] : []),
  ].filter((price): price is number => price !== null);
  const wanted = levels.join();
  useEffect(() => {
    engine.wantInView(wanted ? wanted.split(',').map(Number) : []);
    return () => engine.wantInView([]);
  }, [engine, wanted]);

  // --- a new stop or target: press the button, then drag or click its price ---
  const [aim, setAim] = useState<{ role: 'stop' | 'target'; price: number } | null>(null);
  const start = (role: 'stop' | 'target') => (event: ReactPointer<HTMLButtonElement>) => {
    event.preventDefault();
    const view = event.currentTarget.ownerDocument;
    const y = event.clientY;
    const first = priceNow(event);
    if (first === null) return;
    let at = first;
    let picked = false;
    setAim({ role, price: at });
    const move = (e: PointerEvent) => {
      at = priceNow(e) ?? at;
      setAim({ role, price: at });
    };
    const end = () => {
      view.removeEventListener('pointermove', move);
      view.removeEventListener('pointerup', up);
      view.removeEventListener('keydown', key);
      setAim(null);
    };
    const up = (e: PointerEvent) => {
      // Released where it was pressed: a click, so the next click is the price.
      if (!picked && Math.abs(e.clientY - y) < CLICK) {
        picked = true;
        return;
      }
      end();
      void act('protect', { key: symbol, role, price: at, ...which });
    };
    const key = (e: KeyboardEvent) => e.key === 'Escape' && end();
    view.addEventListener('pointermove', move);
    view.addEventListener('pointerup', up);
    view.addEventListener('keydown', key);
  };

  // --- the plus beside the price scale: an order at the price under the cursor ---
  const plus = useRef<HTMLDivElement | null>(null);
  const [menu, setMenu] = useState<number | null>(null);
  const menuOpen = useRef(false);
  menuOpen.current = menu !== null;
  useEffect(() => {
    const box = body.current;
    if (!box) return undefined;
    const follow = (event: PointerEvent) => {
      const node = plus.current;
      if (!node || menuOpen.current) return;
      const y = event.clientY - box.getBoundingClientRect().top;
      const seen = y > 0 && y < (engine.pane()?.height ?? 0) && manager.tool() === null && event.buttons === 0;
      node.style.visibility = seen ? 'visible' : 'hidden';
      node.style.transform = `translateY(${Math.round(y) - 9}px)`;
    };
    const leave = () => {
      if (plus.current && !menuOpen.current) plus.current.style.visibility = 'hidden';
    };
    box.addEventListener('pointermove', follow);
    box.addEventListener('pointerleave', leave);
    return () => {
      box.removeEventListener('pointermove', follow);
      box.removeEventListener('pointerleave', leave);
    };
  }, [body, engine, manager]);
  useEffect(() => {
    const view = body.current?.ownerDocument;
    if (menu === null || !view) return undefined;
    const away = (event: Event) => {
      if (event instanceof KeyboardEvent ? event.key === 'Escape' : !plus.current?.contains(event.target as Node)) setMenu(null);
    };
    view.addEventListener('pointerdown', away);
    view.addEventListener('keydown', away);
    return () => {
      view.removeEventListener('pointerdown', away);
      view.removeEventListener('keydown', away);
    };
  }, [menu, body]);

  // While a drawing tool is in hand, the lines must not take its clicks.
  const [drawing, setDrawing] = useState(manager.tool() !== null);
  useEffect(() => {
    setDrawing(manager.tool() !== null);
    return manager.on('tool', (tool) => setDrawing(tool !== null));
  }, [manager]);

  const lots = draft?.lots ?? lotsOf(symbol);
  const borrows = terms.leverages.length > 1;
  const leverage = borrows ? (draft?.leverage ?? leverageOf(terms)) : 1;
  const common = { digits, register, priceNow };
  const quick = (side: Side, price: number) => {
    const kind = kindAt(side, price, lastTick.current?.p ?? price);
    return (
      <button
        type="button"
        data-side={side}
        disabled={!live}
        onClick={() => {
          setMenu(null);
          void place({ key: symbol, side, quantity: lots * lot, kind, product: draft?.product ?? productOf(terms), leverage, price });
        }}
      >
        {side === 'buy' ? 'Buy' : 'Sell'} {sizeOf(symbol, lots * lot, lot)}
        <small>{kind}{borrows && ` · ${leverage}x`}</small>
      </button>
    );
  };

  /** A stop or target, with what it would make or lose from the entry. */
  const guard = (id: string, role: 'stop' | 'target', at: number, quantity: number, entry: number, more: Partial<Parameters<typeof Line>[0]>) => (
    <Line
      key={id}
      id={id}
      at={at}
      tone={role}
      text={(price) => `${role === 'stop' ? 'Stop' : 'Target'} ${rupeeMove(gain(quantity, entry, price, worth))}`}
      {...common}
      {...more}
    />
  );
  const signed = (o: { side: Side; quantity: number }) => (o.side === 'buy' ? 1 : -1) * o.quantity;
  const orderLine = (o: PaperOrder) => {
    const drop = { onCancel: () => void act('cancel', { id: o.id }), onMove: (price: number) => act('move', { id: o.id, price }) };
    if (o.role === 'stop' || o.role === 'target')
      return guard(`${symbol}-${o.role}`, o.role, o.price, position?.quantity ?? 0, position?.average ?? o.price, { ...drop, cancel: `Remove the ${o.role}` });
    const text = `${o.side === 'buy' ? 'Buy' : 'Sell'} ${sizeOf(symbol, o.quantity, lot)} ${o.kind === 'now' ? 'at the market' : o.kind}${o.filled ? ` · ${sizeOf(symbol, o.filled, lot)} filled` : ''}`;
    return [
      <Line key={o.id} id={o.id} at={o.price} tone={o.side} text={() => text} {...common} {...drop} onMove={o.kind === 'now' ? undefined : drop.onMove} cancel="Cancel the order" />,
      ...(['stop', 'target'] as const).map((role) => {
        const at = o[role];
        if (at === null) return null;
        return guard(`${o.id}-${role}`, role, at, signed(o), o.price, {
          faint: true,
          onMove: (price) => act('move', { id: o.id, [role]: price }),
          onCancel: () => void act('move', { id: o.id, clear: [role] }),
          cancel: `Remove the ${role}`,
        });
      }),
    ];
  };
  const entry = draft && (draft.kind === 'now' ? (lastTick.current?.p ?? null) : draft.price);

  return (
    <div className="torders" ref={layer} data-off={drawing || undefined}>
      {position && !position.expired && (
        <Line
          id="position"
          at={position.average}
          tone="held"
          text={(price) => say(position, position.own ? position.mark : (lastTick.current?.p ?? price))}
          textRef={profit}
          onCancel={() => void act('close', { key: symbol, ...which })}
          cancel="Close the position now"
          {...common}
        >
          {(['stop', 'target'] as const).map(
            (role) =>
              !mine.some((o) => o.role === role) && (
                <button key={role} type="button" title={`Drag to set a ${role}, or click here and then on a price`} onPointerDown={start(role)}>
                  {role === 'stop' ? 'Stop' : 'Target'}
                </button>
              ),
          )}
        </Line>
      )}
      {position && position.liquidation !== null && (
        <Line id="liquidation" at={position.liquidation} tone="liquidation" text={() => 'Liquidation'} {...common} />
      )}
      {mine.map(orderLine)}
      {aim && position && guard('aim', aim.role, aim.price, position.quantity, position.average, { faint: true })}
      {draft && draft.kind !== 'now' && draft.price !== null && (
        <Line
          id="draft"
          at={draft.price}
          tone={draft.side}
          faint
          text={() => `${draft.side === 'buy' ? 'Buy' : 'Sell'} ${sizeOf(symbol, draft.lots * lot, lot)} ${draft.kind} · not placed`}
          onMove={(price) => editDraft({ price })}
          {...common}
        />
      )}
      {draft &&
        entry &&
        (['stop', 'target'] as const).map((role) => {
          const at = draft[role];
          return (
            at !== null &&
            guard(`draft-${role}`, role, at, signed({ side: draft.side, quantity: draft.lots * lot }), entry, {
              faint: true,
              onMove: (price) => editDraft({ [role]: price }),
              onCancel: () => editDraft({ [role]: null }),
              cancel: `Remove the ${role}`,
            })
          );
        })}
      <div className="toplus" ref={plus}>
        <button type="button" aria-label="Order at this price" aria-expanded={menu !== null} title="Order at this price" onClick={(event) => setMenu(menu === null ? priceNow(event) : null)}>
          <Plus size={13} />
        </button>
        {menu !== null && (
          <div className="tomenu" role="menu">
            <span>{live ? `At ${fmt(menu, digits)}` : 'Prices are late: no new orders'}</span>
            {quick('buy', menu)}
            {quick('sell', menu)}
          </div>
        )}
      </div>
    </div>
  );
}
