import { ChevronRight, Cpu, ShieldAlert, WifiOff, X } from 'lucide-react';
import Scanner from '../components/Scanner.jsx';
import ViewHeader from '../components/ViewHeader.jsx';

export default function ScanView({ onDecoded, busy, error, onDismissError, health, modelSelection, focusOnMount }) {
  const enabledCount = Object.values(modelSelection).filter(Boolean).length;

  return <>
    <ViewHeader title="Scan" subtitle="Check where a QR code leads before you open it." focusOnMount={focusOnMount}/>

    {health === 'offline' && <div className="notice warning" role="status">
      <WifiOff size={17} aria-hidden="true"/>
      <span>The analysis service is offline. Codes can still be decoded, but they can’t be checked until it’s reachable again.</span>
    </div>}
    {error && <div className="notice error" role="alert">
      <ShieldAlert size={17} aria-hidden="true"/>
      <span className="notice-text">{error}</span>
      <button type="button" className="tiny-icon" onClick={onDismissError} aria-label="Dismiss error"><X size={16}/></button>
    </div>}
    {busy && <div className="notice progress" role="status">
      <span className="spinner" aria-hidden="true"/>
      <span className="notice-text">Analyzing QR payload and checking available security sources…</span>
    </div>}

    <Scanner onDecoded={onDecoded} busy={busy}/>

    <a className="link-row" href="#settings">
      <Cpu size={17} aria-hidden="true"/>
      <span>{enabledCount === 0
        ? 'ML models off · URL and threat-intelligence checks only'
        : `${enabledCount} of 3 ML models on`}</span>
      <span className="link-row-action">Change<ChevronRight size={16} aria-hidden="true"/></span>
    </a>

    <p className="view-footnote">QRGuard is security screening, not a guarantee of safety.</p>
  </>;
}
