import { useEffect, useState } from 'react';

export const VIEWS = ['scan', 'history', 'settings'];

const readView = () => {
  const hash = window.location.hash.slice(1);
  return VIEWS.includes(hash) ? hash : 'scan';
};

/**
 * The current top-level view, kept in the URL hash (#scan, #history,
 * #settings) so the back button and links work. `navigated` turns true after
 * the first in-app navigation, so views can move focus to their heading for
 * screen readers without stealing focus on the initial load.
 */
export function useHashView() {
  const [state, setState] = useState(() => ({ view: readView(), navigated: false }));

  useEffect(() => {
    const onHashChange = () => {
      setState({ view: readView(), navigated: true });
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  return state;
}
