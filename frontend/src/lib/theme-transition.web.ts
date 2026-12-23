import { flushSync } from 'react-dom';

export interface ThemeTransitionOrigin {
  x: number;
  y: number;
}

interface ViewTransitionLike {
  ready: Promise<void>;
  finished: Promise<void>;
  skipTransition?: () => void;
}

type DocumentWithViewTransition = Document & {
  startViewTransition?: (
    updateCallback: () => void | Promise<void>,
  ) => ViewTransitionLike;
};

let activeTransition: ViewTransitionLike | null = null;

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Runs a circular View Transition reveal expanding from `origin` across the viewport.
 * Falls back cleanly to an immediate switch when View Transitions are unavailable
 * or when `prefers-reduced-motion: reduce` is active.
 */
export async function runThemeTransition(
  applyThemeChange: () => void,
  origin?: ThemeTransitionOrigin,
): Promise<void> {
  if (typeof document === 'undefined' || typeof window === 'undefined') {
    applyThemeChange();
    return;
  }

  const doc = document as DocumentWithViewTransition;
  if (typeof doc.startViewTransition !== 'function' || prefersReducedMotion()) {
    applyThemeChange();
    return;
  }

  // If a rapid second toggle interrupts an in-flight transition, skip it cleanly
  // so the new circular reveal retargets immediately without visual artifacts.
  if (activeTransition?.skipTransition) {
    try {
      activeTransition.skipTransition();
    } catch {
      // Ignore already-finished transitions
    }
    activeTransition = null;
  }

  const centerX =
    typeof origin?.x === 'number' && Number.isFinite(origin.x)
      ? origin.x
      : window.innerWidth / 2;
  const centerY =
    typeof origin?.y === 'number' && Number.isFinite(origin.y)
      ? origin.y
      : window.innerHeight / 2;

  const maxDistance = Math.hypot(
    Math.max(centerX, window.innerWidth - centerX),
    Math.max(centerY, window.innerHeight - centerY),
  );

  let applied = false;
  const commit = () => {
    if (applied) return;
    applied = true;
    applyThemeChange();
  };

  try {
    const transition = doc.startViewTransition(() => {
      flushSync(() => {
        commit();
      });
    });

    activeTransition = transition;
    transition.finished
      .catch(() => undefined)
      .finally(() => {
        if (activeTransition === transition) {
          activeTransition = null;
        }
      });

    await transition.ready;

    document.documentElement.animate(
      {
        clipPath: [
          `circle(0px at ${centerX}px ${centerY}px)`,
          `circle(${maxDistance}px at ${centerX}px ${centerY}px)`,
        ],
      },
      {
        duration: 700,
        easing: 'cubic-bezier(0.77, 0, 0.175, 1)',
        pseudoElement: '::view-transition-new(root)',
      },
    );
  } catch {
    // Only commit if startViewTransition failed before invoking the update callback
    commit();
  }
}
