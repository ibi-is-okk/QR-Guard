import { Monitor, Moon, Sun } from 'lucide-react';
import ModelSelector from '../components/ModelSelector.jsx';
import SegmentedControl from '../components/SegmentedControl.jsx';
import ViewHeader from '../components/ViewHeader.jsx';

const THEME_OPTIONS = [
  { value: 'system', label: 'System', icon: Monitor },
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
];

const HEALTH = { online: 'Connected', checking: 'Checking…', offline: 'Offline' };

// Configuration flags only: being configured does not prove a provider is reachable.
function providerRows(providers, state) {
  const value = (configured, yes, no) => state === 'loading' ? 'Checking…' : state === 'error' ? 'Unavailable' : configured ? yes : no;
  const models = Object.values(providers?.ml?.models || {});
  const installed = models.filter(model => model.available).length;
  return [
    { name: 'OpenPhish', detail: 'Community phishing feed', value: value(providers?.openphish?.configured, 'Feed configured', 'Not configured') },
    { name: 'URLhaus', detail: 'Malware URL database', value: value(providers?.urlhaus?.configured, 'Key configured', 'API key required') },
    { name: 'Google Safe Browsing', detail: 'Known unsafe web resources', value: value(providers?.google_safe_browsing?.configured, 'Key configured', 'API key required') },
    { name: 'Local ML models', detail: 'Random Forest, XGBoost, DistilBERT', value: value(installed > 0, `${installed} of ${models.length || 3} installed`, 'None installed') },
  ];
}

export default function SettingsView({ themePreference, onThemeChange, modelSelection, onModelSelectionChange, busy, providers, providersState, health, focusOnMount }) {
  return <>
    <ViewHeader title="Settings" focusOnMount={focusOnMount}/>

    <section className="settings-group" aria-labelledby="settings-appearance">
      <h2 className="settings-group-title" id="settings-appearance">Appearance</h2>
      <div className="grouped">
        <div className="grouped-row">
          <span className="grouped-row-title">Theme</span>
          <SegmentedControl label="Theme" options={THEME_OPTIONS} value={themePreference} onChange={onThemeChange}/>
        </div>
      </div>
      <p className="settings-group-footer">System matches your device’s light or dark setting.</p>
    </section>

    <section className="settings-group" aria-label="Machine-learning models">
      <ModelSelector selectedModels={modelSelection} onChange={onModelSelectionChange} disabled={busy}/>
    </section>

    <section className="settings-group" aria-labelledby="settings-intel">
      <h2 className="settings-group-title" id="settings-intel">Threat intelligence</h2>
      <ul className="grouped">
        {providerRows(providers, providersState).map(row => <li className="grouped-row" key={row.name}>
          <span className="grouped-row-text"><span className="grouped-row-title">{row.name}</span><span className="grouped-row-detail">{row.detail}</span></span>
          <span className="grouped-row-value">{row.value}</span>
        </li>)}
      </ul>
      <p className="settings-group-footer">Shows configuration only, not live provider health. Unavailable checks are never counted as clean.</p>
    </section>

    <section className="settings-group" aria-labelledby="settings-connection">
      <h2 className="settings-group-title" id="settings-connection">Connection</h2>
      <div className="grouped">
        <div className="grouped-row">
          <span className="grouped-row-title">Analysis service</span>
          <span className={`grouped-row-value status-value ${health}`}><i aria-hidden="true"/>{HEALTH[health]}</span>
        </div>
      </div>
    </section>

    <p className="view-footnote">QRGuard is security screening, not a guarantee of safety. “Safe” means no threat was detected by the checks that ran.</p>
  </>;
}
