'use client';

/**
 * Books: what is trading, on paper first, then the real-money pilot, then what has
 * passed the gate and could start. Nothing here is a claim about what is built; the
 * order path's safety list lives in docs/ARCHITECTURE.md.
 */

import { useState } from 'react';
import { LiveMoney } from '@/components/terminal/LiveMoney';
import { PaperDeployments } from '@/components/terminal/PaperDeployments';
import { belowPaperFloor, paperSharpe } from '@/lib/paperFloor';
import type { FleetStrategy } from '@/lib/api';

export function LiveTab({
  fleet,
  onDeploy,
  onChanged,
  onReport,
  onStrategyReport,
}: {
  fleet: FleetStrategy[];
  onDeploy: (strategy: FleetStrategy) => void;
  onChanged?: () => void;
  onReport?: (deploymentId: string) => void;
  /** Open a strategy's backtest report. */
  onStrategyReport?: (strategyId: string) => void;
}) {
  const [showAll, setShowAll] = useState(false);
  // A row is real when it has a stored backtest report (the report's period is
  // set) and paper trading can run it. The rest are hidden until they do: a
  // strategy waiting on its rebacktest shows up by itself once its report lands.
  const hasReport = (s: FleetStrategy) => !!s.table?.period?.[0];
  // The Sharpe at fills an order could get when the server has it (ADR-205).
  const sharpeOf = paperSharpe;
  const bySharpe = (a: FleetStrategy, b: FleetStrategy) => (sharpeOf(b) ?? -99) - (sharpeOf(a) ?? -99);
  // Passed the gate (PROMOTE or PAPER, ADR-141) and not yet paper-traded.
  const gatedAll = fleet
    .filter((s) => s.stage === 'promoted' || s.stage === 'paper_candidate')
    .sort(bySharpe);
  const ready = gatedAll.filter((s) => hasReport(s) && !s.deploy_blocker && !belowPaperFloor(s));
  const weak = gatedAll.filter((s) => hasReport(s) && !s.deploy_blocker && belowPaperFloor(s)).length;
  const noReport = gatedAll.filter((s) => !hasReport(s)).length;
  const blocked = gatedAll.filter((s) => hasReport(s) && s.deploy_blocker).length;
  const TOP = 15;
  const short = (text: string) => (text.length > 80 ? `${text.slice(0, 79)}…` : text);
  const yearly = (v: number | null | undefined) =>
    v === null || v === undefined ? '—' : `${v < 0 ? '−' : '+'}${Math.abs(v * 100).toFixed(1)}%`;
  const gated = showAll ? gatedAll : ready.slice(0, TOP);

  return (
    <>
      <PaperDeployments fleet={fleet} onReport={onReport} onBacktest={onStrategyReport} onChanged={onChanged} />
      <LiveMoney onReport={onStrategyReport} />
      <details className="tpanel book-next">
        <summary>
          <b>Start another paper book</b>{' '}
          <span className="tfine">
            {ready.length} passed the gate and are ready{ready.length > TOP && !showAll ? `, best ${TOP} shown` : ''}
            {noReport + blocked + weak > 0 &&
              ` · hidden: ${weak} below Sharpe 0.5, ${noReport} without a report, ${blocked} paper can't run`}
          </span>
        </summary>
        {gated.length === 0 ? (
          <div className="tempty">Nothing is waiting.</div>
        ) : (
          <table className="ttable">
            <thead>
              <tr>
                <th>Strategy</th>
                <th>Verdict</th>
                <th className="r">Sharpe</th>
                <th className="r">Per year</th>
                <th className="r">Trades</th>
                <th>Tested</th>
                <th>Bars</th>
                <th className="r" />
              </tr>
            </thead>
            <tbody>
              {gated.map((strategy) => (
                <tr key={strategy.id}>
                  <td title={strategy.summary}>
                    {hasReport(strategy) && onStrategyReport ? (
                      <button className="paper-bt" type="button" onClick={() => onStrategyReport(strategy.id)}>
                        <b>{short(strategy.title)}</b>
                      </button>
                    ) : (
                      <b>{short(strategy.title)}</b>
                    )}
                  </td>
                  <td title={strategy.gate_verdict === 'PAPER' ? 'paper only, never live' : 'paper, then live'}>
                    {strategy.gate_verdict || '—'}
                  </td>
                  <td className="r">{sharpeOf(strategy)?.toFixed(2) ?? '—'}</td>
                  <td className="r">{yearly(strategy.table?.annual_return)}</td>
                  <td className="r">{strategy.table?.trades?.toLocaleString('en-IN') ?? '—'}</td>
                  <td className="tfine">
                    {strategy.table?.period?.[0]
                      ? `${strategy.table.period[0].slice(0, 4)}–${(strategy.table.period[1] ?? '').slice(0, 4)}`
                      : '—'}
                  </td>
                  <td className="tfine">{strategy.timeframe === '1m' ? 'minute' : 'daily'}</td>
                  <td className="r">
                    {!hasReport(strategy) ? (
                      <span className="tfine">no report yet</span>
                    ) : belowPaperFloor(strategy) ? (
                      <span className="tfine" title={belowPaperFloor(strategy)}>
                        below 0.5
                      </span>
                    ) : strategy.deploy_blocker ? (
                      <span className="tfine" title={strategy.deploy_blocker}>
                        blocked
                      </span>
                    ) : (
                      <span className="tbtn-pair">
                        {onStrategyReport && (
                          <button className="tbtn sm" type="button" onClick={() => onStrategyReport(strategy.id)}>
                            Report
                          </button>
                        )}
                        <button className="tbtn sm" type="button" onClick={() => onDeploy(strategy)}>
                          Paper trade
                        </button>
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {gatedAll.length > gated.length || showAll ? (
          <button className="tbtn sm ghost-line" type="button" onClick={() => setShowAll((v) => !v)}>
            {showAll ? `Show the best ${TOP} ready` : `Show all ${gatedAll.length}`}
          </button>
        ) : null}
      </details>
    </>
  );
}
