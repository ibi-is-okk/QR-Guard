import { useCallback, useEffect, useState } from 'react';

// Stored as a plain string so the inline script in index.html can read it
// before first paint without JSON parsing.
export const THEME_KEY = 'qrguard.theme.v1';
const PREFERENCES = ['system', 'light', 'dark'];
const THEME_COLORS = { light: '#f2f2f7', dark: '#000000' };
const darkQuery = () => window.matchMedia('(prefers-color-scheme: dark)');

function readPreference() {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return PREFERENCES.includes(value) ? value : 'system';
  } catch {
    return 'system';
  }
}

/**
 * Follows the system appearance by default. An explicit choice ("light" or
 * "dark") is remembered in localStorage; "system" clears it back to following
 * the OS. The resolved theme is written to <html data-theme>.
 */
export function useTheme() {
  const [preference, setPreferenceState] = useState(readPreference);
  const [systemDark, setSystemDark] = useState(() => darkQuery().matches);

  useEffect(() => {
    const query = darkQuery();
    const onChange = event => setSystemDark(event.matches);
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);

  const resolved = preference === 'system' ? (systemDark ? 'dark' : 'light') : preference;

  useEffect(() => {
    document.documentElement.dataset.theme = resolved;
    document.querySelectorAll('meta[name="theme-color"]').forEach(meta => meta.setAttribute('content', THEME_COLORS[resolved]));
  }, [resolved]);

  const setPreference = useCallback(next => {
    if (!PREFERENCES.includes(next)) return;
    setPreferenceState(next);
    try {
      if (next === 'system') localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, next);
    } catch { /* storage may be unavailable; the choice still applies for this session */ }
  }, []);

  return { preference, resolved, setPreference };
}
