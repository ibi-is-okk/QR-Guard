import { ArrowDownUp, ArrowUpRight, History, Search, ShieldAlert, ShieldCheck, ShieldQuestion, Wifi } from 'lucide-react';
import ViewHeader from '../components/ViewHeader.jsx';

const verdicts = ['all', 'safe', 'suspicious', 'dangerous', 'unknown'];
const label = v => ({ safe: 'Safe', suspicious: 'Suspicious', dangerous: 'Dangerous', unknown: 'Unknown', not_applicable: 'Identified' }[v] || v);
const timeAgo = value => { const diff = Math.max(0, Date.now() - new Date(value).getTime()); if (diff < 60000) return 'Just now'; if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`; if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`; return new Date(value).toLocaleDateString(); };

export default function HistoryView({ history, filtered, stats, query, onQueryChange, filter, onFilterChange, sort, onToggleSort, onClearFilters, onOpen, focusOnMount }) {
  return <>
    <ViewHeader title="History" subtitle="Destinations you’ve checked, saved on this device." focusOnMount={focusOnMount}/>

    <dl className="summary-strip" aria-label="Scan summary">
      <div><dt>Total</dt><dd>{stats.total}</dd></div>
      <div className="safe"><dt>Safe</dt><dd>{stats.safe}</dd></div>
      <div className="suspicious"><dt>Suspicious</dt><dd>{stats.suspicious}</dd></div>
      <div className="dangerous"><dt>Dangerous</dt><dd>{stats.dangerous}</dd></div>
    </dl>

    <section className="card activity-card" aria-label="Scan history">
      <div className="activity-controls"><div className="search-box"><Search size={15}/><input value={query} onChange={e => onQueryChange(e.target.value)} placeholder="Search scans…" aria-label="Search scans"/></div><select value={filter} onChange={e => onFilterChange(e.target.value)} aria-label="Filter by verdict">{verdicts.map(v => <option value={v} key={v}>{v === 'all' ? 'All verdicts' : label(v)}</option>)}</select><button className="sort-button" onClick={onToggleSort}><ArrowDownUp size={14}/>{sort === 'newest' ? 'Newest' : 'Oldest'}</button></div>
      {filtered.length ? <div className="activity-list">{filtered.slice(0, 8).map(item => <button className="activity-row" key={item.scan_id} onClick={() => onOpen(item)}><div className={`activity-symbol ${item.verdict}`}><VerdictIcon verdict={item.verdict}/></div><div className="activity-main"><strong>{(item.original_url || item.display_value || 'QR payload').replace(/^https?:\/\//, '').slice(0, 42)}</strong><span>{item.payload_type} <i/> {timeAgo(item.created_at)}</span></div><span className={`verdict-chip ${item.verdict}`}>{label(item.verdict)}</span><ArrowUpRight className="row-arrow" size={15}/></button>)}</div> : <div className="empty-state"><div className="empty-icon"><History size={22}/></div><strong>{history.length ? 'No matching scans' : 'No scans yet'}</strong><span>{history.length ? 'Try changing your search or filter.' : 'Your scan history will appear here after your first QR check.'}</span></div>}
      {history.length > 8 && <div className="activity-footer"><span>Showing {Math.min(filtered.length, 8)} of {filtered.length} matching scans</span><button onClick={onClearFilters}>Clear filters <ArrowUpRight size={13}/></button></div>}
    </section>
  </>;
}

function VerdictIcon({ verdict }) { if (verdict === 'safe') return <ShieldCheck size={17}/>; if (verdict === 'dangerous') return <ShieldAlert size={17}/>; if (verdict === 'suspicious') return <ShieldQuestion size={17}/>; return <Wifi size={17}/>; }
