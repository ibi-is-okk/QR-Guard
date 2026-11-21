import { m } from 'motion/react';
import { History, ScanLine, Settings, Shield } from 'lucide-react';
import { spring } from '../lib/motion.js';

const TABS = [
  { id: 'scan', label: 'Scan', icon: ScanLine },
  { id: 'history', label: 'History', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings },
];

const HEALTH_LABEL = { online: 'Analysis service connected', checking: 'Connecting…', offline: 'Analysis service offline' };

/**
 * One navigation element, laid out by CSS as a bottom tab bar on phones and a
 * sidebar on wider screens. Links are real hash links (#scan, #history,
 * #settings) so the back button and new-tab work.
 */
export default function AppNav({ current, health }) {
  return <nav className="app-nav" aria-label="Main">
    <div className="app-nav-brand" aria-hidden="true">
      <span className="app-nav-mark"><Shield size={17} strokeWidth={2.2}/></span>
      QRGuard
    </div>
    <ul className="app-nav-list">
      {TABS.map(({ id, label, icon: Icon }) => {
        const active = current === id;
        return <li key={id}>
          <a className="app-nav-item" href={`#${id}`} aria-current={active ? 'page' : undefined}>
            {active && <m.span layoutId="app-nav-selection" className="app-nav-selection" transition={spring.snappy} aria-hidden="true"/>}
            <Icon className="app-nav-icon" size={20} strokeWidth={active ? 2.2 : 1.9} aria-hidden="true"/>
            <span className="app-nav-label">{label}</span>
          </a>
        </li>;
      })}
    </ul>
    <div className={`app-nav-status ${health}`} role="status">
      <i aria-hidden="true"/>{HEALTH_LABEL[health]}
    </div>
  </nav>;
}
