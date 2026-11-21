import { useEffect, useRef } from 'react';
import { m, useDragControls, useIsPresent, useReducedMotion } from 'motion/react';
import { fade, spring } from '../lib/motion.js';
import { useMediaQuery } from '../lib/useMediaQuery.js';

// Apple's momentum projection (Designing Fluid Interfaces): where a flick
// would come to rest under scroll-like deceleration.
const project = (velocity, decelerationRate = 0.998) => (velocity / 1000) * decelerationRate / (1 - decelerationRate);

const COMPACT_QUERY = '(max-width: 767px)';

/**
 * Modal sheet. Render it as the direct child of <AnimatePresence> (inside a
 * portal) so it can animate out.
 *
 * Phones: a bottom sheet that enters and leaves along the same path; the
 * header is a drag handle that tracks the finger 1:1, rubber-bands upward,
 * and on release projects the flick's momentum to decide dismiss vs. return
 * (the spring inherits the release velocity).
 * Wider screens: a centred dialog that scales and fades in.
 *
 * While present: the app root is inert, page scroll is locked, Escape calls
 * onEscape, and focus starts on the sheet and returns to where it was. All of
 * that is released as soon as the exit starts, not after it finishes.
 */
export default function Sheet({ labelledBy, describedBy, onClose, onEscape = onClose, header, footer, overlay = null, overlayOpen = false, children }) {
  const compact = useMediaQuery(COMPACT_QUERY);
  const reduceMotion = useReducedMotion();
  const isPresent = useIsPresent();
  const dragControls = useDragControls();
  const panelRef = useRef(null);
  const escapeRef = useRef(onEscape);
  escapeRef.current = onEscape;

  useEffect(() => {
    if (!isPresent) return undefined;
    const root = document.getElementById('root');
    const previousFocus = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    root?.setAttribute('inert', '');
    document.body.style.overflow = 'hidden';
    panelRef.current?.focus({ preventScroll: true });
    const onKeyDown = event => { if (event.key === 'Escape') { event.preventDefault(); escapeRef.current(); } };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      root?.removeAttribute('inert');
      document.body.style.overflow = previousOverflow;
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected) previousFocus.focus({ preventScroll: true });
    };
  }, [isPresent]);

  const draggable = compact && !reduceMotion;
  const motionProps = reduceMotion
    ? { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: fade }
    : compact
      ? { initial: { y: '100%' }, animate: { y: 0 }, exit: { y: '100%' }, transition: spring.standard }
      : { initial: { opacity: 0, scale: 0.96 }, animate: { opacity: 1, scale: 1 }, exit: { opacity: 0, scale: 0.98 }, transition: spring.standard };

  const onDragEnd = (_, info) => {
    const height = panelRef.current?.offsetHeight || window.innerHeight;
    const restingPoint = info.offset.y + project(info.velocity.y);
    if (restingPoint > Math.min(height * 0.4, 280)) onClose();
  };

  return <div className="sheet-layer" style={{ pointerEvents: isPresent ? 'auto' : 'none' }}>
    <m.div className="sheet-scrim" aria-hidden="true" onClick={onClose}
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={fade}/>
    <m.div
      ref={panelRef}
      className="sheet"
      role="dialog"
      aria-modal="true"
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      tabIndex={-1}
      inert={overlayOpen ? '' : undefined}
      drag={draggable ? 'y' : false}
      dragListener={false}
      dragControls={dragControls}
      dragConstraints={{ top: 0, bottom: 0 }}
      dragElastic={{ top: 0.06, bottom: 1 }}
      dragMomentum={false}
      dragTransition={{ bounceStiffness: 500, bounceDamping: 45 }}
      onDragEnd={onDragEnd}
      {...motionProps}
    >
      <div className="sheet-header" onPointerDown={event => { if (draggable) dragControls.start(event); }}>
        {compact && <div className="sheet-grabber" aria-hidden="true"/>}
        {header}
      </div>
      <div className="sheet-body">{children}</div>
      {footer && <div className="sheet-footer">{footer}</div>}
    </m.div>
    {overlay}
  </div>;
}
