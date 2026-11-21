const modelInfo = [
  { key: 'random_forest', title: 'Random Forest', note: 'Fast feature-based classifier' },
  { key: 'xgboost', title: 'XGBoost', note: 'Gradient-boosted URL features' },
  { key: 'distilbert', title: 'DistilBERT', note: 'Transformer; highest local compute cost' },
];

/**
 * Per-scan model switches, as an inset grouped list of iOS-style switches.
 * `availability` is /api/providers `ml.models` (artifact installed or not);
 * when it is unknown nothing is claimed either way.
 */
export default function ModelSelector({ selectedModels, onChange, disabled = false, availability = null }) {
  const enabledCount = Object.values(selectedModels).filter(Boolean).length;

  return <section className="settings-group" aria-labelledby="model-selector-title">
    <h2 className="settings-group-title" id="model-selector-title">Machine-learning models</h2>
    <ul className="grouped">
      {modelInfo.map(model => {
        const id = `model-switch-${model.key}`;
        const installed = availability?.[model.key]?.available;
        const notInstalled = availability && installed === false;
        return <li className="grouped-row switch-row" key={model.key}>
          <label className="switch-row-label" htmlFor={id}>
            <span className="grouped-row-text">
              <span className="grouped-row-title">{model.title}</span>
              <span className="grouped-row-detail">{model.note}</span>
              {notInstalled && <span className="model-availability">
                {selectedModels[model.key] ? 'Not installed · results will show as unavailable' : 'Not installed'}
              </span>}
            </span>
          </label>
          <input
            id={id}
            className="switch"
            type="checkbox"
            role="switch"
            checked={Boolean(selectedModels[model.key])}
            disabled={disabled}
            onChange={event => onChange({ ...selectedModels, [model.key]: event.target.checked })}
          />
        </li>;
      })}
    </ul>
    <p className="settings-group-footer">
      Turn off models to reduce local inference work for this and future scans.{' '}
      {enabledCount === 0
        ? 'ML is off. Scans will rely on URL safety checks and configured threat-intelligence services.'
        : `${3 - enabledCount} model${3 - enabledCount === 1 ? '' : 's'} disabled. Threat-intelligence checks still run regardless of these switches.`}
    </p>
  </section>;
}
