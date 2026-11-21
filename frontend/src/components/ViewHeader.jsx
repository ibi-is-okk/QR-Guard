import { useEffect, useRef } from 'react';

/**
 * Large-title header for a top-level view. After in-app navigation the title
 * takes focus so screen-reader users hear where they landed.
 */
export default function ViewHeader({ title, subtitle, focusOnMount = false, children }) {
  const titleRef = useRef(null);
  useEffect(() => { if (focusOnMount) titleRef.current?.focus({ preventScroll: true }); }, [focusOnMount]);

  return <header className="view-header">
    <div className="view-header-text">
      <h1 ref={titleRef} tabIndex={-1}>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
    </div>
    {children && <div className="view-header-accessory">{children}</div>}
  </header>;
}
