import { useEffect, useMemo, useState } from 'react';
import { LazyMotion, MotionConfig, domMax, m } from 'motion/react';
import AppNav from './components/AppNav.jsx';
import Report from './components/Report.jsx';
import ScanView from './views/ScanView.jsx';
import HistoryView from './views/HistoryView.jsx';
import SettingsView from './views/SettingsView.jsx';
import { getHealth, getProviders, scanPayload } from './lib/api.js';
import { useTheme } from './lib/theme.js';
import { useHashView } from './lib/route.js';
import { fade } from './lib/motion.js';

const STORAGE_KEY = 'qrguard.scan-history.v1';
const MODEL_PREFS_KEY = 'qrguard.model-selection.v1';
const DEFAULT_MODELS = { random_forest: true, xgboost: true, distilbert: true };

export default function App() {
  const [history, setHistory] = useState(() => { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]'); } catch { return []; } });
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [health, setHealth] = useState('checking');
  const [providers, setProviders] = useState(null);
  const [providersState, setProvidersState] = useState('loading');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [sort, setSort] = useState('newest');
  const { preference: themePreference, setPreference: setThemePreference } = useTheme();
  const { view, navigated } = useHashView();
  const [modelSelection, setModelSelection] = useState(() => { try { return { ...DEFAULT_MODELS, ...JSON.parse(localStorage.getItem(MODEL_PREFS_KEY) || '{}') }; } catch { return DEFAULT_MODELS; } });

  useEffect(() => { localStorage.setItem(STORAGE_KEY, JSON.stringify(history.slice(0, 100))); }, [history]);
  useEffect(() => { localStorage.setItem(MODEL_PREFS_KEY, JSON.stringify(modelSelection)); }, [modelSelection]);
  useEffect(() => {
    getHealth().then(() => setHealth('online')).catch(() => setHealth('offline'));
    getProviders().then(data => { setProviders(data); setProvidersState('ready'); }).catch(() => { setProviders(null); setProvidersState('error'); });
  }, []);

  async function handleDecoded(payload) {
    setBusy(true); setError('');
    try {
      const result = await scanPayload(payload, modelSelection);
      const entry = { ...result, created_at: new Date().toISOString() };
      setHistory(current => [entry, ...current].slice(0, 100));
      setReport(entry);
    } catch (err) { setError(err.message || 'Could not analyze this QR code.'); }
    finally { setBusy(false); }
  }

  const stats = useMemo(() => ({ total: history.length, safe: history.filter(x => x.verdict === 'safe').length, suspicious: history.filter(x => x.verdict === 'suspicious').length, dangerous: history.filter(x => x.verdict === 'dangerous').length }), [history]);
  const filtered = useMemo(() => {
    const list = history.filter(item => (filter === 'all' || item.verdict === filter) && `${item.display_value || ''} ${item.original_url || ''}`.toLowerCase().includes(query.toLowerCase()));
    return list.sort((a, b) => sort === 'oldest' ? new Date(a.created_at) - new Date(b.created_at) : new Date(b.created_at) - new Date(a.created_at));
  }, [history, filter, query, sort]);

  return <LazyMotion features={domMax} strict><MotionConfig reducedMotion="user">
    <div className="app-shell">
      <AppNav current={view} health={health}/>
      <main className="app-main">
        {/* Keyed by view: the outgoing view unmounts at once (no exit wait), the new one fades in. */}
        <m.div key={view} className={`view view-${view}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={fade}>
          {view === 'scan' && <ScanView
            onDecoded={handleDecoded} busy={busy} error={error} onDismissError={() => setError('')}
            health={health} modelSelection={modelSelection} focusOnMount={navigated}/>}
          {view === 'history' && <HistoryView
            history={history} filtered={filtered} stats={stats}
            query={query} onQueryChange={setQuery} filter={filter} onFilterChange={setFilter}
            sort={sort} onToggleSort={() => setSort(s => s === 'newest' ? 'oldest' : 'newest')}
            onClearFilters={() => { setFilter('all'); setQuery(''); }} onOpen={setReport} focusOnMount={navigated}/>}
          {view === 'settings' && <SettingsView
            themePreference={themePreference} onThemeChange={setThemePreference}
            modelSelection={modelSelection} onModelSelectionChange={setModelSelection} busy={busy}
            providers={providers} providersState={providersState} health={health} focusOnMount={navigated}/>}
        </m.div>
      </main>
      <Report report={report} onClose={() => setReport(null)}/>
    </div>
  </MotionConfig></LazyMotion>;
}
