import { useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Copy, ExternalLink, ShieldAlert, ShieldCheck, ShieldQuestion } from 'lucide-react';

const verdictMeta = {
  safe: { label: 'No threats detected', icon: ShieldCheck, cls: 'safe' },
  suspicious: { label: 'Suspicious destination', icon: AlertTriangle, cls: 'suspicious' },
  dangerous: { label: 'Threat detected', icon: ShieldAlert, cls: 'dangerous' },
  unknown: { label: 'Unable to verify', icon: ShieldQuestion, cls: 'unknown' },
  not_applicable: { label: 'Not a web link', icon: CheckCircle2, cls: 'neutral' }
};
const modelLabels = { random_forest: 'Random Forest', xgboost: 'XGBoost', distilbert: 'DistilBERT' };

// "available" only means a model ran; it says nothing about the URL, so it is
// neutral. The model's verdict is shown separately by Prediction.
function Status({ value }) {
  const cls = value === 'match' ? 'dangerous' : value === 'clean' ? 'safe' : value === 'available' || value === 'disabled' ? 'neutral' : 'unknown';
  const label = value === 'match' ? 'Threat match' : value === 'clean' ? 'No match' : value === 'available' ? 'Completed' : value === 'disabled' ? 'Disabled' : 'Unavailable';
  return <span className={`status-tag ${cls}`}>{label}</span>;
}

// A malicious prediction from a completed model contributes to Suspicious, so
// it uses the warning style. Other predictions stay plain text, never green.
function Prediction({ value }) {
  if (!value) return null;
  if (value === 'malicious') return <span className="status-tag suspicious">Predicted malicious</span>;
  return <small>Predicted {value}</small>;
}

export default function Report({ report, onClose }) {
  const [technicalOpen, setTechnicalOpen] = useState(false);
  const [redirectOpen, setRedirectOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [modelsOpen, setModelsOpen] = useState(true);
  if (!report) return null;
  const meta = verdictMeta[report.verdict] || verdictMeta.unknown;
  const Icon = meta.icon;
  const isUrl = report.payload_type === 'url';
  const destination = report.resolved_url || report.original_url;
  const copy = async text => { try { await navigator.clipboard.writeText(text); } catch { /* Clipboard may be blocked outside secure contexts. */ } };
  const openDestination = () => {
    if (!destination || !/^https?:\/\//i.test(destination)) return;
    window.open(destination, '_blank', 'noopener,noreferrer');
    setConfirmOpen(false);
  };
  const modelResults = report.ml?.models || {};
  const reportText = `QRGuard security report\nVerdict: ${report.verdict}\nOriginal: ${report.original_url || report.display_value}\nResolved: ${report.resolved_url || 'Not available'}\nReasons: ${(report.reasons || []).join('; ')}`;
  return <div className="modal-backdrop" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
    <section className="report-modal" role="dialog" aria-modal="true" aria-labelledby="report-title">
      <div className="report-top"><div><div className="eyebrow">SCAN REPORT · {report.scan_id?.slice(0, 8) || 'LOCAL'}</div><h2 id="report-title">Security analysis</h2></div><button className="icon-button" onClick={onClose} aria-label="Close report">×</button></div>
      <div className={`verdict-panel ${meta.cls}`}><div className="verdict-icon"><Icon size={26}/></div><div><div className="eyebrow">QRGuard assessment</div><h3>{meta.label}</h3><p>{report.verdict === 'safe' ? 'No threat was detected by the checks that completed. This is not a guarantee.' : report.verdict === 'dangerous' ? 'Do not visit this destination.' : report.verdict === 'suspicious' ? 'Review the reasons below and avoid proceeding unless you trust the source.' : report.verdict === 'not_applicable' ? 'This payload is identified but is not a URL.' : 'Some checks were unavailable or evidence was insufficient.'}</p></div>{report.risk_score != null && <div className="risk-score"><strong>{report.risk_score}</strong><span>risk score</span></div>}</div>
      <div className="report-section"><div className="section-label">PAYLOAD</div><div className="url-line"><span>{report.payload_type?.toUpperCase()}</span><p>{report.original_url || report.display_value}</p>{report.original_url && <button className="tiny-icon" onClick={() => copy(report.original_url)} aria-label="Copy original URL"><Copy size={15}/></button>}</div>
        {report.resolved_url && report.resolved_url !== report.original_url && <div className="url-line resolved"><span>RESOLVED</span><p>{report.resolved_url}</p><button className="tiny-icon" onClick={() => copy(report.resolved_url)} aria-label="Copy resolved URL"><Copy size={15}/></button></div>}
        {report.details && <pre className="payload-details">{JSON.stringify(report.details, null, 2)}</pre>}
      </div>
      <div className="report-section"><div className="section-label">WHY THIS RESULT</div><ul className="reason-list">{(report.reasons || []).map((reason, i) => <li key={i}><span className="reason-mark"/>{reason}</li>)}</ul></div>
      {isUrl && <>
        <div className="report-section"><div className="section-label">THREAT INTELLIGENCE</div><div className="intel-list">{Object.entries(report.threat_intelligence || {}).map(([name, result]) => <div className="intel-row" key={name}><div><strong>{name.replaceAll('_', ' ')}</strong><small>{result.detail}</small></div><Status value={result.status}/></div>)}</div></div>
        <div className="report-section"><button className="expand-button" onClick={() => setModelsOpen(v => !v)}>{modelsOpen ? <ChevronUp size={16}/> : <ChevronDown size={16}/>} Machine-learning models <span>{report.ml?.status || 'not run'}</span></button>
          {modelsOpen && <div className="model-result-list">
            {Object.entries(modelLabels).map(([key, title]) => {
              const item = modelResults[key] || { status: 'unavailable', detail: 'No per-model result was returned.' };
              return <div className="model-result-row" key={key}>
                <div className="model-result-copy"><strong>{title}</strong><small>{item.detail || 'No additional model details.'}</small></div>
                <div className="model-result-meta"><Status value={item.status}/>{item.score != null && <span>{Math.round(item.score * 100)}% malicious score</span>}<Prediction value={item.prediction}/></div>
              </div>;
            })}
          </div>}
        </div>
        <div className="report-section"><button className="expand-button" onClick={() => setRedirectOpen(v => !v)}>{redirectOpen ? <ChevronUp size={16}/> : <ChevronDown size={16}/>} Redirect chain <span>{report.redirect_chain?.length || 0} hops</span></button>{redirectOpen && <ol className="redirect-list">{(report.redirect_chain || []).map((url, i) => <li key={`${url}-${i}`}><span>{i + 1}</span>{url}</li>)}</ol>}</div>
        <div className="report-section"><button className="expand-button" onClick={() => setTechnicalOpen(v => !v)}>{technicalOpen ? <ChevronUp size={16}/> : <ChevronDown size={16}/>} Technical analysis</button>{technicalOpen && <pre className="payload-details">{JSON.stringify(report.analysis || {}, null, 2)}</pre>}</div>
      </>}
      <div className="report-actions"><button className="button-secondary" onClick={() => copy(reportText)}><Copy size={15}/> Copy report</button>{destination && <button className={`button-primary ${report.verdict === 'dangerous' ? 'danger-button' : ''}`} onClick={() => setConfirmOpen(true)}><ExternalLink size={15}/> Review open destination</button>}</div>
      {confirmOpen && <div className="confirm-overlay"><div className="confirm-box"><div className="confirm-symbol"><AlertTriangle/></div><h3>{report.verdict === 'dangerous' ? 'This URL is dangerous' : 'Open external destination?'}</h3><p>{report.verdict === 'dangerous' ? 'QRGuard found a confirmed threat. Opening it may expose your device or information. Only continue if you fully understand the risk.' : 'You are leaving QRGuard. Only proceed if you trust the source.'}</p><div className="confirm-actions"><button className="button-secondary" onClick={() => setConfirmOpen(false)}>Cancel</button><button className="button-primary danger-button" onClick={openDestination}>I understand, open</button></div></div></div>}
    </section>
  </div>;
}
