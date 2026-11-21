import { useEffect, useId, useRef } from 'react';
import { AnimatePresence, m, useReducedMotion } from 'motion/react';
import { AlertTriangle } from 'lucide-react';
import { fade, spring } from '../lib/motion.js';

/**
 * Alert-style confirmation, shown above a sheet. Cancel is the default
 * (focused) action so Enter/Space never confirms by accident. Escape handling
 * belongs to the owning sheet, which routes it to onCancel.
 */
export default function AlertDialog({ open, title, message, cancelLabel = 'Cancel', confirmLabel, destructive = false, onCancel, onConfirm }) {
  return <AnimatePresence>
    {open && <AlertPanel key="alert" {...{ title, message, cancelLabel, confirmLabel, destructive, onCancel, onConfirm }}/>}
  </AnimatePresence>;
}

function AlertPanel({ title, message, cancelLabel, confirmLabel, destructive, onCancel, onConfirm }) {
  const id = useId();
  const cancelRef = useRef(null);
  const reduceMotion = useReducedMotion();
  useEffect(() => { cancelRef.current?.focus(); }, []);

  // iOS alerts settle down from slightly larger; reduced motion just fades.
  const panelMotion = reduceMotion
    ? { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: fade }
    : { initial: { opacity: 0, scale: 1.08 }, animate: { opacity: 1, scale: 1 }, exit: { opacity: 0, scale: 0.98 }, transition: spring.snappy };

  return <div className="alert-layer">
    <m.div className="alert-scrim" aria-hidden="true" onClick={onCancel}
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={fade}/>
    <m.div className={`alert ${destructive ? 'destructive' : ''}`} role="alertdialog" aria-modal="true"
      aria-labelledby={`${id}-title`} aria-describedby={`${id}-message`} {...panelMotion}>
      <div className="alert-symbol" aria-hidden="true"><AlertTriangle size={24}/></div>
      <h3 id={`${id}-title`}>{title}</h3>
      <p id={`${id}-message`}>{message}</p>
      <div className="alert-actions">
        <button ref={cancelRef} type="button" className="button-secondary" onClick={onCancel}>{cancelLabel}</button>
        <button type="button" className={`button-primary ${destructive ? 'danger-button' : ''}`} onClick={onConfirm}>{confirmLabel}</button>
      </div>
    </m.div>
  </div>;
}
