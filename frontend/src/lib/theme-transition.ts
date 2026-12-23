export interface ThemeTransitionOrigin {
  x: number;
  y: number;
}

/**
 * Native fallback: apply theme state change immediately.
 * On web, `theme-transition.web.ts` wraps this in a circular View Transition.
 */
export function runThemeTransition(
  applyThemeChange: () => void,
  _origin?: ThemeTransitionOrigin,
): Promise<void> {
  applyThemeChange();
  return Promise.resolve();
}
