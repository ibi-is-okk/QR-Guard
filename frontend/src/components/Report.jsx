import { useState } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence } from 'motion/react';
import { AlertTriangle, CheckCircle2, ExternalLink, ShieldAlert, ShieldCheck, ShieldQuestion, X } from 'lucide-react';
import Sheet from './Sheet.jsx';
import AlertDialog from './AlertDialog.jsx';
import Disclosure from './Disclosure.jsx';
import CopyButton from './CopyButton.jsx';

const verdictMeta = {
  safe: { label: 'No threats detected', icon: ShieldCheck, cls: 'safe' },
  suspicious: { label: 'Suspicious destination', icon: AlertTriangle, cls: 'suspicious' },
  dangerous: { label: 'Threat detected', icon: ShieldAlert, cls: 'dangerous' },
  unknown: { label: 'Unable to verify', icon: ShieldQuestion, cls: 'unknown' },
  not_applicable: { label: 'Not a web link', icon: CheckCircle2, cls: 'neutral' }
};
const verdictText = {
  safe: 'No threat was detected by the checks that completed. This is not a guarantee.',
  dangerous: 'Do not visit this destination.',
  suspicious: 'Review the reasons below and avoid proceeding unless you trust the source.',
  not_applicable: 'This payload is identified but is not a URL.',
};
const modelLabels = { random_forest: 'Random Forest', xgboost: 'XGBoost', distilbert: 'DistilBERT' };
const providerLabels = { openphish: 'OpenPhish', urlhaus: 'URLhaus', google_safe_browsing: 'Google Safe Browsing' };
const titleCase = value => value.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase());

// Status colours:
//   match → red · clean → green · unavailable → purple ("couldn't verify")
//   available (model ran) / disabled → grey. Never green for unavailable/disabled.
function Status({ value }) {
  const cls = value === 'match' ? 'dangerous' : value === 'clean' ? 'safe' : value === 'available' || value === 'disabled' ? 'neutral' : 'unavailable';
  const label = value === 'match' ? 'Threat match' : value === 'clean' ? 'No match' : value === 'available' ? 'Completed' : value === 'disabled' ? 'Disabled' : 'Unavailable';
  return <span className={`status-tag ${cls}`}>{label}</span>;
}

// A malicious prediction from a completed model contributes to Suspicious, so
// it uses the warning style. Other predictions stay plain text, never green.
function Prediction({ value }) {
  if (!value) return null;
  if (value === 'malicious') return <span className="status-tag suspicious">Predicted malicious</span>;
  return <span className="model-meta-text">Predicted {value}</span>;
}

export default function Report({ report, onClose }) {
  // Keyed per report: each report opens with fresh section/confirm state.
  return createPortal(<AnimatePresence>
    {report && <ReportSheet key={report.scan_id || report.created_at} report={report} onClose={onClose}/>}
  </AnimatePresence>, document.body);
}

function ReportSheet({ report, onClose }) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const meta = verdictMeta[report.verdict] || verdictMeta.unknown;
  const Icon = meta.icon;
  const isUrl = report.payload_type === 'url';
  const dangerous = report.verdict === 'dangerous';
  const destination = report.resolved_url || report.original_url;
  const openDestination = () => {
    if (!destination || !/^https?:\/\//i.test(destination)) return;
    window.open(destination, '_blank', 'noopener,noreferrer');
    setConfirmOpen(false);
  };
  const modelResults = report.ml?.models || {};
  const reasons = report.reasons || [];
  const hops = report.redirect_chain?.length || 0;
  const reportText = `QRGuard security report\nVerdict: ${report.verdict}\nOriginal: ${report.original_url || report.display_value}\nResolved: ${report.resolved_url || 'Not available'}\nReasons: ${reasons.join('; ')}`;

  return <Sheet
    labelledBy="report-title"
    describedBy="report-verdict"
    onClose={onClose}
    onEscape={() => (confirmOpen ? setConfirmOpen(false) : onClose())}
    overlayOpen={confirmOpen}
    header={<div className="sheet-titlebar">
      <div className="sheet-titles">
        <h2 id="report-title">Security analysis</h2>
        <span className="sheet-subtitle">Scan report · {report.scan_id?.slice(0, 8) || 'local'}</span>
      </div>
      <button type="button" className="sheet-close" onClick={onClose} aria-label="Close report"><X size={17} strokeWidth={2.4}/></button>
    </div>}
    footer={<div className="report-actions">
      <CopyButton text={reportText} className="button-secondary">Copy report</CopyButton>
      {destination && <button type="button" className={`button-primary ${dangerous ? 'danger-button' : ''}`} onClick={() => setConfirmOpen(true)}><ExternalLink size={17}/> Review open destination</button>}
    </div>}
    overlay={<AlertDialog
      open={confirmOpen}
      destructive={dangerous}
      title={dangerous ? 'This URL is dangerous' : 'Open external destination?'}
      message={dangerous
        ? 'QRGuard found a confirmed threat. Opening it may expose your device or information. Only continue if you fully understand the risk.'
        : 'You are leaving QRGuard. Only proceed if you trust the source.'}
      confirmLabel="I understand, open"
      onCancel={() => setConfirmOpen(false)}
      onConfirm={openDestination}
    />}
  >
    <section className={`verdict-hero ${meta.cls}`}>
      <div className="verdict-symbol" aria-hidden="true"><Icon size={30}/></div>
      <p className="verdict-kicker">QRGuard assessment</p>
      <h3 className="verdict-title" id="report-verdict">{meta.label}</h3>
      <p className="verdict-text">{verdictText[report.verdict] || 'Some checks were unavailable or evidence was insufficient.'}</p>
      {report.risk_score != null && <p className="risk-pill">Risk score <strong>{report.risk_score}</strong></p>}
    </section>

    <ReportGroup title="Payload">
      <ul className="grouped">
        <li className="grouped-row value-row">
          <span className="value-row-label">{report.payload_type || 'payload'}</span>
          <span className={`value-row-value ${report.original_url ? 'mono' : ''}`}>{report.original_url || report.display_value}</span>
          {report.original_url && <CopyButton text={report.original_url} label="Copy original URL"/>}
        </li>
        {report.resolved_url && report.resolved_url !== report.original_url && <li className="grouped-row value-row">
          <span className="value-row-label">Resolved</span>
          <span className="value-row-value mono">{report.resolved_url}</span>
          <CopyButton text={report.resolved_url} label="Copy resolved URL"/>
        </li>}
        {report.details && <li className="grouped-row"><pre className="code-block">{JSON.stringify(report.details, null, 2)}</pre></li>}
      </ul>
    </ReportGroup>

    {reasons.length > 0 && <ReportGroup title="Why this result">
      <ul className={`grouped reason-list ${meta.cls}`}>
        {reasons.map((reason, i) => <li className="grouped-row" key={i}><span className="reason-mark" aria-hidden="true"/>{reason}</li>)}
      </ul>
    </ReportGroup>}

    {isUrl && <>
      <ReportGroup title="Threat intelligence">
        <ul className="grouped">
          {Object.entries(report.threat_intelligence || {}).map(([name, result]) => <li className="grouped-row" key={name}>
            <span className="grouped-row-text">
              <span className="grouped-row-title">{providerLabels[name] || titleCase(name)}</span>
              {result.detail && <span className="grouped-row-detail">{result.detail}</span>}
            </span>
            <Status value={result.status}/>
          </li>)}
        </ul>
      </ReportGroup>

      <div className="report-group grouped disclosure-group">
        <Disclosure title="Machine-learning models" summary={report.ml?.status ? titleCase(report.ml.status) : 'Not run'} defaultOpen>
          <ul className="model-results">
            {Object.entries(modelLabels).map(([key, title]) => {
              const item = modelResults[key] || { status: 'unavailable', detail: 'No per-model result was returned.' };
              return <li className="model-result" key={key}>
                <span className="grouped-row-text">
                  <span className="grouped-row-title">{title}</span>
                  <span className="grouped-row-detail">{item.detail || 'No additional model details.'}</span>
                </span>
                <span className="model-meta">
                  <Status value={item.status}/>
                  {item.score != null && <span className="model-meta-text">{Math.round(item.score * 100)}% malicious score</span>}
                  <Prediction value={item.prediction}/>
                </span>
              </li>;
            })}
          </ul>
        </Disclosure>
        <Disclosure title="Redirect chain" summary={`${hops} ${hops === 1 ? 'hop' : 'hops'}`}>
          <ol className="redirect-list">
            {(report.redirect_chain || []).map((url, i) => <li key={`${url}-${i}`}><span className="redirect-step">{i + 1}</span><span className="mono">{url}</span></li>)}
          </ol>
        </Disclosure>
        <Disclosure title="Technical analysis">
          <pre className="code-block">{JSON.stringify(report.analysis || {}, null, 2)}</pre>
        </Disclosure>
      </div>
    </>}
  </Sheet>;
}

function ReportGroup({ title, children }) {
  return <section className="report-group">
    <h4 className="settings-group-title">{title}</h4>
    {children}
  </section>;
}
