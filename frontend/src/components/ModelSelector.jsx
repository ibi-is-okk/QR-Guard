import { Cpu, Zap } from 'lucide-react';

const modelInfo = [
  { key: 'random_forest', title: 'Random Forest', note: 'Fast feature-based classifier' },
  { key: 'xgboost', title: 'XGBoost', note: 'Gradient-boosted URL features' },
  { key: 'distilbert', title: 'DistilBERT', note: 'Transformer; highest local compute cost' },
];

export default function ModelSelector({ selectedModels, onChange, disabled = false }) {
  const enabledCount = Object.values(selectedModels).filter(Boolean).length;
  return <section className="card model-selector-card" aria-labelledby="model-selector-title">
    <div className="model-selector-heading">
      <div className="model-selector-icon"><Cpu size={17}/></div>
      <div>
        <div className="eyebrow">SCAN PERFORMANCE</div>
        <h2 id="model-selector-title">Choose ML models</h2>
        <p>Turn off models to reduce local inference work for this and future scans.</p>
      </div>
      <span className="subtle-tag">{enabledCount}/3 ON</span>
    </div>
    <div className="model-selector-options">
      {modelInfo.map(model => <label className={`model-toggle ${selectedModels[model.key] ? 'enabled' : ''}`} key={model.key}>
        <input
          type="checkbox"
          checked={Boolean(selectedModels[model.key])}
          disabled={disabled}
          onChange={event => onChange({ ...selectedModels, [model.key]: event.target.checked })}
        />
        <span className="model-toggle-copy"><strong>{model.title}</strong><small>{model.note}</small></span>
        <span className="toggle-state">{selectedModels[model.key] ? 'On' : 'Off'}</span>
      </label>)}
    </div>
    <div className="model-selector-foot"><Zap size={14}/>
      {enabledCount === 0
        ? 'ML is off. Scans will rely on URL safety checks and configured threat-intelligence services.'
        : `${3 - enabledCount} model${3 - enabledCount === 1 ? '' : 's'} disabled. Threat-intelligence checks still run regardless of these switches.`}
    </div>
  </section>;
}
