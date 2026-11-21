import { useId, useRef } from 'react';
import { m } from 'motion/react';
import { spring } from '../lib/motion.js';

const STEP = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/**
 * iOS-style segmented control. Behaves as a radio group: one tab stop, arrow
 * keys move the selection. The thumb springs from its current position, so
 * rapid changes redirect it mid-flight instead of restarting.
 */
export default function SegmentedControl({ label, options, value, onChange, disabled = false }) {
  const id = useId();
  const refs = useRef([]);
  const selectedIndex = options.findIndex(option => option.value === value);

  const onKeyDown = event => {
    if (!(event.key in STEP) || disabled) return;
    event.preventDefault();
    const from = Math.max(selectedIndex, 0);
    const next = (from + STEP[event.key] + options.length) % options.length;
    onChange(options[next].value);
    refs.current[next]?.focus();
  };

  return <div className="segmented" role="radiogroup" aria-label={label} aria-disabled={disabled || undefined} onKeyDown={onKeyDown}>
    {options.map((option, index) => {
      const selected = index === selectedIndex;
      const Icon = option.icon;
      return <button
        key={option.value}
        ref={el => { refs.current[index] = el; }}
        type="button"
        role="radio"
        aria-checked={selected}
        tabIndex={selected || (selectedIndex < 0 && index === 0) ? 0 : -1}
        className="segmented-option"
        disabled={disabled}
        onClick={() => onChange(option.value)}
      >
        {selected && <m.span layoutId={`${id}-thumb`} className="segmented-thumb" transition={spring.snappy} aria-hidden="true"/>}
        <span className="segmented-label">{Icon && <Icon size={15} aria-hidden="true"/>}{option.label}</span>
      </button>;
    })}
  </div>;
}
