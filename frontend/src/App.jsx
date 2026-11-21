import { useEffect, useMemo, useState } from 'react';
import { Activity, ArrowDownUp, ArrowUpRight, Bell, Check, ChevronDown, CircleHelp, Clock3, Command, ExternalLink, Filter, History, LayoutDashboard, Moon, Search, Settings2, Shield, ShieldAlert, ShieldCheck, ShieldQuestion, Sun, Wifi, X } from 'lucide-react';
import Scanner from './components/Scanner.jsx';
import Report from './components/Report.jsx';
import ModelSelector from './components/ModelSelector.jsx';
import { getHealth, getProviders, scanPayload } from './lib/api.js';

const STORAGE_KEY = 'qrguard.scan-history.v1';
const MODEL_PREFS_KEY = 'qrguard.model-selection.v1';
const DEFAULT_MODELS = { random_forest: true, xgboost: true, distilbert: true };
const verdicts = ['all', 'safe', 'suspicious', 'dangerous', 'unknown'];
const label = v => ({ safe: 'Safe', suspicious: 'Suspicious', dangerous: 'Dangerous', unknown: 'Unknown', not_applicable: 'Identified' }[v] || v);
const timeAgo = value => { const diff = Math.max(0, Date.now() - new Date(value).getTime()); if (diff < 60000) return 'Just now'; if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`; if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`; return new Date(value).toLocaleDateString(); };

export default function App() {
  const [history, setHistory] = useState(() => { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]'); } catch { return []; } });
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [health, setHealth] = useState('checking');
  const [providers, setProviders] = useState(null);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const [sort, setSort] = useState('newest');
  const [theme, setTheme] = useState('dark');
  const [showSettings, setShowSettings] = useState(false);
  const [modelSelection, setModelSelection] = useState(() => { try { return { ...DEFAULT_MODELS, ...JSON.parse(localStorage.getItem(MODEL_PREFS_KEY) || '{}') }; } catch { return DEFAULT_MODELS; } });

  useEffect(() => { document.documentElement.dataset.theme = theme; }, [theme]);
  useEffect(() => { localStorage.setItem(STORAGE_KEY, JSON.stringify(history.slice(0, 100))); }, [history]);
  useEffect(() => { localStorage.setItem(MODEL_PREFS_KEY, JSON.stringify(modelSelection)); }, [modelSelection]);
  useEffect(() => { getHealth().then(() => setHealth('online')).catch(() => setHealth('offline')); getProviders().then(setProviders).catch(() => setProviders(null)); }, []);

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
  const openHistory = item => setReport(item);

  return <div className="app-shell">
    <aside className="sidebar"><div className="brand"><div className="brand-mark"><Shield size={21}/><span/></div><span>QR<span className="brand-accent">Guard</span></span><span className="brand-version">BETA</span></div>
      <div className="sidebar-label">WORKSPACE</div><a className="nav-item active" href="#dashboard"><LayoutDashboard size={17}/> Dashboard</a><a className="nav-item" href="#scanner"><Command size={17}/> Quick scan <kbd>⌘ K</kbd></a><a className="nav-item" href="#activity"><History size={17}/> Scan history</a>
      <div className="sidebar-label security-label">SECURITY</div><div className="security-card"><div className="security-icon"><ShieldCheck size={17}/></div><div><strong>Protection status</strong><span><i className={health === 'online' ? 'dot-green' : 'dot-amber'}/>{health === 'online' ? 'API connected' : health === 'checking' ? 'Checking API…' : 'API unavailable'}</span></div></div>
      <div className="sidebar-bottom"><div className="sidebar-help"><CircleHelp size={16}/><div><strong>Need a hand?</strong><span>Learn how QRGuard works</span></div><ArrowUpRight size={14}/></div><div className="profile"><div className="avatar">Q</div><div><strong>QRGuard workspace</strong><span>Local session</span></div><button className="tiny-icon" aria-label="Settings" onClick={() => setShowSettings(v => !v)}><Settings2 size={16}/></button></div></div>
    </aside>
    <main className="main-content" id="dashboard">
      <header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <strong>Dashboard</strong></div><div className="top-actions"><span className={`api-indicator ${health}`}><i/>{health === 'online' ? 'System operational' : health === 'checking' ? 'Connecting' : 'Backend offline'}</span><button className="icon-button" aria-label="Toggle theme" title="Toggle theme" onClick={() => setTheme(t => t === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? <Sun size={17}/> : <Moon size={17}/>}</button><button className="icon-button" aria-label="Settings" onClick={() => setShowSettings(v => !v)}><Settings2 size={17}/></button></div></header>
      {showSettings && <div className="settings-popover"><div><strong>Appearance</strong><span>Choose your dashboard theme</span></div><button className="button-secondary" onClick={() => setTheme(t => t === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? 'Switch to light' : 'Switch to dark'}</button><button className="tiny-icon" aria-label="Close settings" onClick={() => setShowSettings(false)}><X size={15}/></button></div>}
      <div className="page-heading"><div><div className="eyebrow">{new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(new Date()).toUpperCase()}</div><h1>Your QR security dashboard<span>.</span></h1><p>Scan with confidence. Know what’s behind every code.</p></div><a className="button-primary quick-scan" href="#scanner"><Command size={16}/> Quick scan <ArrowUpRight size={15}/></a></div>
      {error && <div className="error-banner" role="alert"><ShieldAlert size={17}/><span>{error}</span><button className="tiny-icon" onClick={() => setError('')} aria-label="Dismiss error"><X size={15}/></button></div>}
      {busy && <div className="processing-banner"><span className="spinner"/> Analyzing QR payload and checking available security sources…</div>}
      <div className="dashboard-grid">
        <div className="scanner-slot"><Scanner onDecoded={handleDecoded} busy={busy}/><ModelSelector selectedModels={modelSelection} onChange={setModelSelection} disabled={busy}/></div>
        <section className="card overview-card"><div className="card-heading compact"><div><div className="eyebrow">YOUR ACTIVITY</div><h2>Security overview</h2></div><span className="subtle-tag">ALL TIME</span></div><div className="overview-total"><div><span>Total scans</span><strong>{stats.total}</strong></div><div className="overview-icon"><Activity size={21}/></div></div><div className="stat-divider"/><div className="mini-stats"><div><span className="stat-dot green"/><div><strong>{stats.safe}</strong><small>Safe</small></div></div><div><span className="stat-dot amber"/><div><strong>{stats.suspicious}</strong><small>Suspicious</small></div></div><div><span className="stat-dot red"/><div><strong>{stats.dangerous}</strong><small>Dangerous</small></div></div></div><div className="overview-foot"><span>Based on your saved scan history</span><span className="history-count"><History size={13}/> {history.length} records</span></div></section>
        <section className="card intel-card"><div className="card-heading compact"><div><div className="eyebrow">DEFENSE NETWORK</div><h2>Threat intelligence</h2></div><span className="intel-orbit"><ShieldCheck size={17}/></span></div><p className="intel-intro">Connected checks used during URL analysis.</p><div className="provider-list"><Provider name="OpenPhish" detail="Community phishing feed" state={providers ? (providers.openphish?.configured ? "Feed configured" : "Not configured") : "Checking setup"}/><Provider name="URLhaus" detail="Malware URL database" state={providers ? (providers.urlhaus?.configured ? "Key configured" : "API key required") : "Checking setup"}/><Provider name="Google Safe Browsing" detail="Known unsafe web resources" state={providers ? (providers.google_safe_browsing?.configured ? "Key configured" : "API key required") : "Checking setup"}/><Provider name="ML classifier" detail="Local URL model" state={providers ? (providers.ml?.configured ? "Model loaded" : "Train model to enable") : "Checking setup"}/></div><div className="intel-note"><CircleHelp size={14}/> Unavailable checks are never counted as clean.</div></section>
        <section className="card activity-card" id="activity"><div className="card-heading activity-heading"><div><div className="eyebrow">YOUR SCAN LOG</div><h2>Recent activity</h2><p>Review destinations you have checked.</p></div><span className="subtle-tag">{history.length} TOTAL</span></div><div className="activity-controls"><div className="search-box"><Search size={15}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search scans…" aria-label="Search scans"/></div><select value={filter} onChange={e => setFilter(e.target.value)} aria-label="Filter by verdict">{verdicts.map(v => <option value={v} key={v}>{v === 'all' ? 'All verdicts' : label(v)}</option>)}</select><button className="sort-button" onClick={() => setSort(s => s === 'newest' ? 'oldest' : 'newest')}><ArrowDownUp size={14}/>{sort === 'newest' ? 'Newest' : 'Oldest'}</button></div>
          {filtered.length ? <div className="activity-list">{filtered.slice(0, 8).map(item => <button className="activity-row" key={item.scan_id} onClick={() => openHistory(item)}><div className={`activity-symbol ${item.verdict}`}><VerdictIcon verdict={item.verdict}/></div><div className="activity-main"><strong>{(item.original_url || item.display_value || 'QR payload').replace(/^https?:\/\//, '').slice(0, 42)}</strong><span>{item.payload_type} <i/> {timeAgo(item.created_at)}</span></div><span className={`verdict-chip ${item.verdict}`}>{label(item.verdict)}</span><ArrowUpRight className="row-arrow" size={15}/></button>)}</div> : <div className="empty-state"><div className="empty-icon"><History size={22}/></div><strong>{history.length ? 'No matching scans' : 'No scans yet'}</strong><span>{history.length ? 'Try changing your search or filter.' : 'Your scan history will appear here after your first QR check.'}</span></div>}
          {history.length > 8 && <div className="activity-footer"><span>Showing {Math.min(filtered.length, 8)} of {filtered.length} matching scans</span><button onClick={() => { setFilter('all'); setQuery(''); }}>Clear filters <ArrowUpRight size={13}/></button></div>}
        </section>
        <section className="card trust-card"><div className="trust-art"><div className="trust-ring ring-one"/><div className="trust-ring ring-two"/><div className="trust-shield"><ShieldCheck size={27}/></div><span className="orbit-dot dot-a"/><span className="orbit-dot dot-b"/></div><div className="trust-copy"><div className="eyebrow">A SAFER FIRST STEP</div><h2>Think before<br/>you tap.</h2><p>A QR code can hide a destination. QRGuard helps reveal it before you decide to visit.</p><a href="#scanner">Scan a code <ArrowUpRight size={14}/></a></div></section>
      </div>
      <footer className="footer"><span>QRGuard <i/> Security screening, not a guarantee of safety.</span><span>Built for safer QR interactions</span></footer>
    </main>
    <Report report={report} onClose={() => setReport(null)}/>
  </div>;
}

function Provider({ name, detail, state }) { return <div className="provider-row"><div className="provider-logo">{name === 'OpenPhish' ? 'OP' : name === 'URLhaus' ? 'UH' : name === 'ML classifier' ? 'ML' : 'GS'}</div><div className="provider-info"><strong>{name}</strong><small>{detail}</small></div><span className="provider-state"><i/>{state}</span></div>; }
function VerdictIcon({ verdict }) { if (verdict === 'safe') return <ShieldCheck size={17}/>; if (verdict === 'dangerous') return <ShieldAlert size={17}/>; if (verdict === 'suspicious') return <ShieldQuestion size={17}/>; return <Wifi size={17}/>; }
