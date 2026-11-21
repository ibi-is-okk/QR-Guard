import { useEffect, useRef, useState } from 'react';
import { Check, Copy } from 'lucide-react';

/**
 * Copies `text` and confirms success in place (icon swap + announcement).
 * If the clipboard is blocked (e.g. outside a secure context) nothing is
 * claimed, matching the previous silent behaviour.
 */
export default function CopyButton({ text, label, className = 'tiny-icon', children }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), 1600);
    } catch { /* Clipboard may be blocked outside secure contexts. */ }
  };

  const Icon = copied ? Check : Copy;
  return <button type="button" className={`${className} ${copied ? 'is-copied' : ''}`} onClick={copy} aria-label={children ? undefined : label}>
    <Icon size={children ? 17 : 16} aria-hidden="true"/>
    {children && <span>{copied ? 'Copied' : children}</span>}
    <span className="visually-hidden" aria-live="polite">{copied ? 'Copied to clipboard' : ''}</span>
  </button>;
}
