'use client';

import { useEffect, useState } from 'react';

import { token } from './tokens';

/** Changes when the page turns light or dark: the chart is drawn, not styled. */
export function useTheme(): string {
  const [theme, setTheme] = useState('');
  useEffect(() => {
    const root = document.querySelector('.terminal');
    const night = window.matchMedia('(prefers-color-scheme: dark)');
    const look = () => setTheme(token('--ink-3') + token('--rule'));
    look();
    const watch = new MutationObserver(look);
    if (root) watch.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
    night.addEventListener('change', look);
    return () => {
      watch.disconnect();
      night.removeEventListener('change', look);
    };
  }, []);
  return theme;
}
