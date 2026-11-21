// Spring presets, after Apple's damping-ratio + response model.
// Motion's `bounce` ~ (1 - damping ratio); `duration` ~ response (seconds).
// Default to critically damped (bounce 0). Bounce is reserved for motion that
// follows a gesture carrying momentum (a flick or drag release).
export const spring = {
  // Repositioning surfaces and content.
  standard: { type: 'spring', bounce: 0, duration: 0.4 },
  // Small controls: selection indicators, segmented thumbs, toggles.
  snappy: { type: 'spring', bounce: 0, duration: 0.3 },
  // Only after a flick or drag release.
  momentum: { type: 'spring', bounce: 0.2, duration: 0.4 },
};

// Content swaps (e.g. changing views): a short fade with no movement.
export const fade = { duration: 0.18, ease: [0.25, 0.1, 0.25, 1] };
