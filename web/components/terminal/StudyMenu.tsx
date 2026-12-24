'use client';

/** The Indicators button: what is on the chart with its settings, and what
 *  can be added. The same indicator can be added twice with other settings. */

import { useState } from 'react';
import { Activity, Plus, X } from 'lucide-react';
import { addStudy, LINE_TONES, oneLine, STUDIES, toneOf, type Study, type StudyKind } from '@/lib/studies';

export function StudyMenu({ studies, intraday, onChange }: {
  studies: Study[];
  intraday: boolean;
  onChange: (next: Study[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const set = (id: string, at: number, value: number) =>
    onChange(studies.map((s) => (s.id === id ? { ...s, values: s.values.map((v, i) => (i === at ? value : v)) } : s)));
  const recolour = (study: Study) => {
    const now = toneOf(study, STUDIES[study.kind].compute([], study.values)[0]);
    const tone = LINE_TONES[(LINE_TONES.indexOf(now) + 1) % LINE_TONES.length];
    onChange(studies.map((s) => (s.id === study.id ? { ...s, tone } : s)));
  };
  return (
    <div
      className="tchart-menu"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}
    >
      <button type="button" className="tbtn" onClick={() => setOpen(!open)} aria-expanded={open} aria-label="Indicators" title="Indicators">
        <Activity size={13} aria-hidden="true" />
        <span className="tlong">Indicators</span>
        {studies.length > 0 && ` · ${studies.length}`}
      </button>
      {open && (
        // Focusable, so a click on its background does not count as leaving.
        <div className="tchart-pop tstudies" role="dialog" aria-label="Indicators" tabIndex={-1}>
          {studies.map((study) => (
            <div key={study.id} className="tstudy">
              {oneLine(study.kind) && (
                <button type="button" title="Change colour" aria-label={`Change the colour of ${STUDIES[study.kind].label}`} onClick={() => recolour(study)}>
                  <i data-tone={toneOf(study, STUDIES[study.kind].compute([], study.values)[0])} />
                </button>
              )}
              <span>{STUDIES[study.kind].label}</span>
              {STUDIES[study.kind].settings.map((setting, i) => (
                <label key={setting.label}>
                  {setting.label}
                  <input
                    type="number"
                    min={setting.min}
                    max={1000}
                    step={setting.step ?? 1}
                    defaultValue={study.values[i]}
                    onChange={(event) => {
                      const value = event.target.valueAsNumber;
                      if (event.target.validity.valid && value >= setting.min) set(study.id, i, value);
                    }}
                  />
                </label>
              ))}
              <button type="button" aria-label={`Remove ${STUDIES[study.kind].label}`} onClick={() => onChange(studies.filter((s) => s.id !== study.id))}>
                <X size={14} />
              </button>
            </div>
          ))}
          <div className="tstudy-add">
            {(Object.keys(STUDIES) as StudyKind[]).map((kind) => {
              const blocked = STUDIES[kind].intradayOnly && !intraday;
              return (
                <button
                  key={kind}
                  type="button"
                  disabled={blocked}
                  title={blocked ? 'Needs candles smaller than a day' : undefined}
                  onClick={() => onChange(addStudy(studies, kind))}
                >
                  <Plus size={12} /> {STUDIES[kind].label}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
