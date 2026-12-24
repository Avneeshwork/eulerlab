/** Every dataset's grade against one contract. A backtest refuses data below its grade. */

'use client';

import { useEffect, useState } from 'react';

import { agentsApi } from '@/lib/api';
import type { DatasetGrade } from '@/lib/api';

type Quality = { grades: DatasetGrade[]; held: { dataset: string; path: string; reason: string; at: string }[] };
type Tone = 'up' | 'down' | 'caveat';

const GRADE_TONE: Record<string, Tone> = { A: 'up', B: 'up', C: 'caveat', D: 'down' };

export function DataQuality() {
  const [quality, setQuality] = useState<Quality | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    agentsApi
      .quality()
      .then(setQuality)
      .catch((e: unknown) => setError(String(e)));
  }, []);
  return (
    <div>
      <p className="tfine">
        Every dataset graded against one contract: registered, provenance, fingerprint, sense checks, quarantine.
        Freshness is shown apart; a backtest refuses a panel below its grade.
      </p>
      {error && <p className="tnote bad">{error}</p>}
      {quality && (
        <>
          <div className="tscroll">
            <table className="ttable">
              <thead>
                <tr>
                  <th>Dataset</th>
                  <th>Grade</th>
                  <th>Freshness</th>
                  <th>Checks</th>
                </tr>
              </thead>
              <tbody>
                {quality.grades.map((g) => (
                  <tr key={g.name}>
                    <td>
                      <b>{g.name}</b>
                      {g.critical && <span className="tfine"> · critical</span>}
                      {!g.point_in_time && <span className="tfine"> · not point-in-time</span>}
                    </td>
                    <td>
                      <span className="tbadge" data-tone={g.usable ? GRADE_TONE[g.grade] : 'down'}>
                        {g.grade}
                      </span>
                      {!g.usable && <span className="tfine"> below {g.min_grade}</span>}
                    </td>
                    <td>{g.freshness}</td>
                    <td className="tfine">
                      {g.checks
                        .filter((c) => c.state !== 'pass')
                        .map((c) => `${c.name}: ${c.detail}`)
                        .join(' · ') || 'all pass'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="tfine" style={{ marginTop: 8 }}>
            Held in quarantine:{' '}
            {quality.held.length === 0 ? 'none' : quality.held.map((h) => `${h.path} (${h.reason})`).join('; ')}
          </p>
        </>
      )}
    </div>
  );
}

