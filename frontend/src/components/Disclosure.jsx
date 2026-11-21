import { useId, useState } from 'react';
import { AnimatePresence, m } from 'motion/react';
import { ChevronRight } from 'lucide-react';
import { spring } from '../lib/motion.js';

/**
 * Expandable section. Height animates with a critically damped spring from
 * its current value, so toggling quickly reverses smoothly mid-flight.
 */
export default function Disclosure({ title, summary, defaultOpen = false, children }) {
  const [open, setOpen] = useState(defaultOpen);
  const panelId = useId();

  return <div className="disclosure">
    <button type="button" className="disclosure-button" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(value => !value)}>
      <span className="disclosure-title">{title}</span>
      {summary != null && <span className="disclosure-summary">{summary}</span>}
      <ChevronRight className="disclosure-chevron" size={18} aria-hidden="true"/>
    </button>
    <AnimatePresence initial={false}>
      {open && <m.div
        key="panel"
        id={panelId}
        className="disclosure-panel"
        initial={{ height: 0, opacity: 0 }}
        animate={{ height: 'auto', opacity: 1 }}
        exit={{ height: 0, opacity: 0 }}
        transition={spring.standard}
      >
        <div className="disclosure-content">{children}</div>
      </m.div>}
    </AnimatePresence>
  </div>;
}
