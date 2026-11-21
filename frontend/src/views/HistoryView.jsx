import { AlertTriangle, ArrowDownUp, ChevronRight, CircleX, ContactRound, History, QrCode, ScanLine, Search, ShieldAlert, ShieldCheck, ShieldQuestion, Wifi } from 'lucide-react';
import SegmentedControl from '../components/SegmentedControl.jsx';
import ViewHeader from '../components/ViewHeader.jsx';
import { useMediaQuery } from '../lib/useMediaQuery.js';

const verdicts = ['all', 'safe', 'suspicious', 'dangerous', 'unknown'];
const label = v => ({ safe: 'Safe', suspicious: 'Suspicious', dangerous: 'Dangerous', unknown: 'Unknown', not_applicable: 'Identified' }[v] || v);
const FILTER_OPTIONS = verdicts.map(v => ({ value: v, label: v === 'all' ? 'All' : label(v) }));
const timeAgo = value => { const diff = Math.max(0, Date.now() - new Date(value).getTime()); if (diff < 60000) return 'Just now'; if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`; if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`; return new Date(value).toLocaleDateString(); };
const typeLabel = t => ({ url: 'URL', wifi: 'Wi-Fi', contact: 'Contact', unsupported: 'Unsupported', error: 'Error' }[t] || t || 'Payload');
const rowTitle = item => (item.original_url || item.display_value || 'QR payload').replace(/^https?:\/\//, '');

export default function HistoryView({ history, filtered, stats, query, onQueryChange, filter, onFilterChange, sort, onToggleSort, onClearFilters, onOpen, focusOnMount }) {
  // Five filters fit a segmented control from ~560px; below that use a menu.
  const roomy = useMediaQuery('(min-width: 560px)');
  const filtering = filter !== 'all' || query !== '';

  return <>
    <ViewHeader title="History" subtitle="Destinations you’ve checked, saved on this device." focusOnMount={focusOnMount}/>

    <dl className="summary-strip" aria-label="Scan summary">
      <div><dt>Total</dt><dd>{stats.total}</dd></div>
      <div className="safe"><dt>Safe</dt><dd>{stats.safe}</dd></div>
      <div className="suspicious"><dt>Suspicious</dt><dd>{stats.suspicious}</dd></div>
      <div className="dangerous"><dt>Dangerous</dt><dd>{stats.dangerous}</dd></div>
    </dl>

    {history.length > 0 && <div className="history-toolbar">
      <div className="search-field">
        <Search size={17} aria-hidden="true"/>
        <input type="search" value={query} onChange={e => onQueryChange(e.target.value)} placeholder="Search scans" aria-label="Search scans" enterKeyHint="search"/>
        {query && <button type="button" className="search-clear" onClick={() => onQueryChange('')} aria-label="Clear search"><CircleX size={17} aria-hidden="true"/></button>}
      </div>
      <div className="history-filters">
        {roomy
          ? <SegmentedControl label="Filter by verdict" options={FILTER_OPTIONS} value={filter} onChange={onFilterChange}/>
          : <select className="select" value={filter} onChange={e => onFilterChange(e.target.value)} aria-label="Filter by verdict">
              {verdicts.map(v => <option value={v} key={v}>{v === 'all' ? 'All verdicts' : label(v)}</option>)}
            </select>}
        <button type="button" className="sort-button" onClick={onToggleSort} aria-label={`Sort: ${sort === 'newest' ? 'newest first' : 'oldest first'}`}>
          <ArrowDownUp size={16} aria-hidden="true"/>{sort === 'newest' ? 'Newest' : 'Oldest'}
        </button>
      </div>
    </div>}

    {filtered.length
      ? <ul className="grouped history-list" aria-label="Scan history">
          {filtered.map(item => <li key={item.scan_id || item.created_at}>
            <button type="button" className="history-row" onClick={() => onOpen(item)}>
              <span className={`history-symbol ${item.verdict}`} aria-hidden="true"><VerdictIcon item={item}/></span>
              <span className="history-main">
                <span className="history-title">{rowTitle(item)}</span>
                <span className="history-meta">{typeLabel(item.payload_type)}{' · '}<time dateTime={item.created_at}>{timeAgo(item.created_at)}</time></span>
              </span>
              <span className={`verdict-chip ${item.verdict}`}>{label(item.verdict)}</span>
              <ChevronRight className="history-chevron" size={18} aria-hidden="true"/>
            </button>
          </li>)}
        </ul>
      : <div className="empty-state">
          <span className="empty-icon" aria-hidden="true"><History size={26}/></span>
          <strong>{history.length ? 'No matching scans' : 'No scans yet'}</strong>
          <span>{history.length ? 'Try changing your search or filter.' : 'Your scan history will appear here after your first QR check.'}</span>
          {history.length
            ? <button type="button" className="button-secondary" onClick={onClearFilters}>Clear filters</button>
            : <a className="button-secondary" href="#scan"><ScanLine size={17} aria-hidden="true"/> Scan a code</a>}
        </div>}

    {filtered.length > 0 && <div className="history-footer">
      <span>{filtering ? `${filtered.length} of ${history.length} scans` : `${history.length} ${history.length === 1 ? 'scan' : 'scans'}`}</span>
      {filtering && <button type="button" className="text-button" onClick={onClearFilters}>Clear filters</button>}
    </div>}
  </>;
}

// Same icons and colours as the report, so a row and its report match.
function VerdictIcon({ item }) {
  if (item.verdict === 'safe') return <ShieldCheck size={18}/>;
  if (item.verdict === 'dangerous') return <ShieldAlert size={18}/>;
  if (item.verdict === 'suspicious') return <AlertTriangle size={18}/>;
  if (item.verdict === 'unknown') return <ShieldQuestion size={18}/>;
  if (item.payload_type === 'wifi') return <Wifi size={18}/>;
  if (item.payload_type === 'contact') return <ContactRound size={18}/>;
  return <QrCode size={18}/>;
}
