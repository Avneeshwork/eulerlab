/**
 * "Wrong?" under an answer (ADR-283). You say what it should have been. The next question
 * like it is answered with that in mind, and it becomes a test of its own.
 */

'use client';

import { useState } from 'react';
import { Flag } from 'lucide-react';

import { correctAnswer } from '@/lib/api';

export function WrongButton({ question, answer, desk }: { question: string; answer: string; desk: string }) {
  const [step, setStep] = useState<'shut' | 'open' | 'saving' | 'kept'>('shut');
  const [right, setRight] = useState('');
  const [error, setError] = useState('');

  if (step === 'kept') return <span className="wr-kept">Remembered. It will be tested from now on.</span>;
  if (step === 'shut') {
    return (
      <button type="button" className="vo-read" onClick={() => setStep('open')}>
        <Flag size={12} /> Wrong?
      </button>
    );
  }
  const save = () => {
    setStep('saving');
    correctAnswer({ question, answer, right: right.trim(), desk })
      .then((r) => {
        setError(r.ok ? '' : (r.error ?? 'It was not saved.'));
        setStep(r.ok ? 'kept' : 'open');
      })
      .catch(() => {
        setError('The workbench could not be reached, so it was not saved.');
        setStep('open');
      });
  };
  return (
    <form
      className="wr"
      onSubmit={(event) => {
        event.preventDefault();
        if (right.trim() && step === 'open') save();
      }}
    >
      <label>
        What should it have said?
        <textarea rows={2} maxLength={1000} autoFocus value={right} onChange={(event) => setRight(event.target.value)} />
      </label>
      {error && <p role="alert">{error}</p>}
      <span>
        <button type="submit" disabled={!right.trim() || step === 'saving'}>
          {step === 'saving' ? 'Saving…' : 'Remember this'}
        </button>
        <button type="button" onClick={() => setStep('shut')}>
          Cancel
        </button>
      </span>
    </form>
  );
}
