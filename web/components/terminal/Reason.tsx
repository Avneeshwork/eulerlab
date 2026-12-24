'use client';

import { useState } from 'react';

/** A reason, then the button. Every step you take is logged with it. */
export function Reason({
  ask,
  go,
  danger = false,
  optional = false,
  onGo,
  onCancel,
  children,
}: {
  ask: string;
  go: string;
  danger?: boolean;
  optional?: boolean;
  onGo: (reason: string) => void;
  onCancel: () => void;
  children?: React.ReactNode;
}) {
  const [text, setText] = useState('');
  return (
    <form
      className="of-reason"
      onSubmit={(e) => {
        e.preventDefault();
        onGo(text.trim());
      }}
    >
      <label>
        {ask}
        <textarea autoFocus rows={2} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      {children}
      <span className="of-row">
        <button type="submit" className={danger ? 'tbtn sm danger' : 'tbtn sm go'} disabled={!optional && !text.trim()}>
          {go}
        </button>
        <button type="button" className="tbtn sm" onClick={onCancel}>
          Cancel
        </button>
      </span>
    </form>
  );
}
