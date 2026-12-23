'use client';

import {
  useEffect,
  useId,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
  type RefObject,
} from 'react';

/**
 * Liquid Glass Tab Bar. MIT. Troy Lorents / AutomateFlows.
 *
 * A bottom tab bar whose top rim opens into a notch under the current destination.
 * The active icon rides in a glass bubble seated in that notch. On navigation the
 * notch travels along the rim and drags the bubble with it: the bowl widens, the
 * bubble stretches, and both settle under the new destination. Labels and neighbouring
 * targets never move.
 */

type TabBarItem = {
  id: string;
  label: string;
  href: string;
  icon: ReactNode;
  /** Shown as a dot and read aloud, for example "3 new comments". */
  badge?: string;
};

type TabBarGlass = {
  /** Backdrop blur in px. 0 to 40. Default 3: clear liquid glass. Raise it for frosted glass. */
  blur?: number;
  /** How much of the card color fills the glass. 0 to 0.95. Default 0.16. */
  opacity?: number;
  /** Backdrop saturation. 0.5 to 2. Default 1.6. */
  saturation?: number;
  /** Any CSS color. Defaults to the host card color. */
  tint?: string;
  /** Specular rim strength. 0 to 1. Default 1. */
  edge?: number;
  /** Edge refraction in px, Chromium only. 0 to 90. Default 20. */
  distortion?: number;
};

type LiquidGlassTabBarProps = {
  items: TabBarItem[];
  /** The current destination. Omit it and the bar renders as a plain pill. */
  activeId?: string;
  /** Accessible name of the navigation landmark. */
  label?: string;
  /** How deep the notch sits. 0 to 1.5. Default 1. */
  notchDepth?: number;
  /** Alias of `notchDepth`, kept for earlier versions. */
  effectIntensity?: number;
  glass?: TabBarGlass;
  /** Force a scheme. Omit to follow the host theme. */
  theme?: 'light' | 'dark';
  /** Bubble color. Defaults to the host primary color. */
  accent?: string;
  /** Set false to disable the travel animation. Reduced-motion users never get it. */
  motion?: boolean;
  effects?: { /** Travel speed multiplier. 0.5 to 2. */ speed?: number };
  /** "fixed" pins the bar to the viewport bottom with safe-area padding. */
  placement?: 'inline' | 'fixed';
  /** For client routers. Call event.preventDefault() to take over the navigation. */
  onNavigate?: (item: TabBarItem, event: MouseEvent<HTMLAnchorElement>) => void;
  className?: string;
  style?: CSSProperties;
};

/** Bar geometry in px. The bar starts at `top`; the band above it is headroom for the bubble. */
const TOP = 34;
const BAR = 62;
const HEIGHT = TOP + BAR;
const RADIUS = BAR / 2;
const BUBBLE = 50;
const GAP = 5;

const clamp = (
  value: number | undefined,
  fallback: number,
  min: number,
  max: number,
) =>
  typeof value === 'number' && Number.isFinite(value)
    ? Math.min(max, Math.max(min, value))
    : fallback;

/** Top edge of the bar at x: the pill's corner arc or the notch bowl, whichever is lower. */
function topEdge(
  x: number,
  width: number,
  center: number,
  depth: number,
  scoop: number,
) {
  const edge = Math.min(x, width - x);
  const corner =
    edge < RADIUS
      ? RADIUS - Math.sqrt(Math.max(0, RADIUS * RADIUS - (RADIUS - edge) ** 2))
      : 0;
  const t = Math.min(1, Math.abs(x - center) / scoop);
  return TOP + Math.max(corner, depth * (1 - t * t) ** 2);
}

function barPath(width: number, center: number, depth: number, scoop: number) {
  let path = `M0 ${TOP + RADIUS}`;
  const scoopLeft = center - scoop - 6;
  const scoopRight = center + scoop + 6;
  let x = 0;
  while (x < width) {
    path += `L${x} ${topEdge(x, width, center, depth, scoop).toFixed(2)}`;
    const inCurve =
      x < RADIUS + 4 ||
      x > width - RADIUS - 4 ||
      (x >= scoopLeft && x <= scoopRight);
    x += inCurve ? 2 : 8;
  }
  return `${path}L${width} ${TOP + RADIUS}A${RADIUS} ${RADIUS} 0 0 1 ${width - RADIUS} ${HEIGHT}H${RADIUS}A${RADIUS} ${RADIUS} 0 0 1 0 ${TOP + RADIUS}Z`;
}

/** Exact cubic-bezier(x1, y1, x2, y2) evaluator for crisp, frame-smooth motion. */
function cubicBezier(x1: number, y1: number, x2: number, y2: number) {
  const sampleX = (u: number) =>
    ((3 * x1 - 3 * x2 + 1) * u + (3 * x2 - 6 * x1)) * u * u + 3 * x1 * u;
  const sampleDX = (u: number) =>
    (3 * (3 * x1 - 3 * x2 + 1) * u + 2 * (3 * x2 - 6 * x1)) * u + 3 * x1;
  const sampleY = (u: number) =>
    ((3 * y1 - 3 * y2 + 1) * u + (3 * y2 - 6 * y1)) * u * u + 3 * y1 * u;

  return (t: number) => {
    if (t <= 0) return 0;
    if (t >= 1) return 1;
    let u = t;
    for (let i = 0; i < 6; i++) {
      const err = sampleX(u) - t;
      if (Math.abs(err) < 1e-5) break;
      const dx = sampleDX(u);
      if (Math.abs(dx) < 1e-6) break;
      u -= err / dx;
    }
    u = Math.min(1, Math.max(0, u));
    return sampleY(u);
  };
}

/** Strong fast ease-in-out curve for on-screen movement: cubic-bezier(0.77, 0, 0.175, 1). */
const easeInOutFast = cubicBezier(0.77, 0, 0.175, 1);

const styles = `
.lgd {
  --lgd-card: var(--color-card, Canvas);
  --lgd-ink: var(--color-card-foreground, var(--color-foreground, CanvasText));
  --lgd-accent: var(--color-primary, Highlight);
  --lgd-on-accent: var(--color-primary-foreground, HighlightText);
  --lgd-focus: color-mix(in srgb, var(--color-ring, Highlight) 35%, var(--lgd-ink));
  --lgd-tint: var(--lgd-card);
  --lgd-halo: color-mix(in srgb, var(--lgd-card) 92%, transparent);
  --lgd-light: light-dark(Canvas, CanvasText);
  --lgd-shade: light-dark(CanvasText, Canvas);
  box-sizing: border-box;
  inline-size: 100%;
  min-inline-size: 0;
  color: var(--lgd-ink);
  font: inherit;
}
.lgd[data-theme="light"] {
  color-scheme: light;
  --lgd-light: #ffffff;
  --lgd-shade: #1c103b;
}
.lgd[data-theme="dark"] {
  color-scheme: dark;
  --lgd-light: #f6f3ff;
  --lgd-shade: #090514;
}
.lgd[data-placement="fixed"] {
  position: fixed;
  inset-inline: 0;
  inset-block-end: 0;
  z-index: 40;
  padding: 0 max(16px, env(safe-area-inset-left)) calc(12px + env(safe-area-inset-bottom)) max(16px, env(safe-area-inset-right));
  pointer-events: none;
}
.lgd *, .lgd *::before, .lgd *::after { box-sizing: border-box; }

.lgd-rail {
  position: relative;
  inline-size: 100%;
  max-inline-size: 520px;
  block-size: ${HEIGHT}px;
  margin-inline: auto;
  pointer-events: auto;
}
.lgd-shadow {
  position: absolute;
  inset: auto 14% -6px;
  block-size: 20px;
  border-radius: 50%;
  background: var(--lgd-shade);
  opacity: .26;
  filter: blur(12px);
  pointer-events: none;
}
.lgd-surface {
  position: absolute;
  inset: 0;
  clip-path: inset(${TOP}px 0 0 round ${RADIUS}px);
  background:
    linear-gradient(to bottom, color-mix(in srgb, var(--lgd-light) 20%, transparent), transparent 46%, color-mix(in srgb, var(--lgd-light) 8%, transparent)),
    color-mix(in srgb, var(--lgd-tint) calc(var(--lgd-fill) * 100%), transparent);
  -webkit-backdrop-filter: blur(var(--lgd-frost)) saturate(var(--lgd-saturation)) brightness(1.04);
  backdrop-filter: blur(var(--lgd-frost)) saturate(var(--lgd-saturation)) brightness(1.04);
  pointer-events: none;
}
/* Without the refraction filter, clear glass is only a hole, so it falls back to frost. */
.lgd { --lgd-frost: max(var(--lgd-blur), 12px); --lgd-fill: max(var(--lgd-opacity), .3); }
.lgd[data-lensed] { --lgd-frost: var(--lgd-blur); --lgd-fill: var(--lgd-opacity); }
.lgd[data-lensed] .lgd-surface {
  backdrop-filter: var(--lgd-lens, blur(0px)) blur(var(--lgd-frost)) saturate(var(--lgd-saturation)) brightness(1.04);
}
.lgd-svg { position: absolute; inset: 0 auto auto 0; overflow: visible; pointer-events: none; }
.lgd-svg path { fill: none; stroke-linejoin: round; }
.lgd-glow { stroke: var(--lgd-light); stroke-width: 9; opacity: calc(var(--lgd-edge) * .55); filter: blur(5px); }
.lgd-rim { stroke-width: 1.5; opacity: var(--lgd-edge); }
.lgd-outline { stroke: var(--lgd-shade); stroke-width: 1; opacity: .16; translate: 0 .75px; }
.lgd-rail:not([data-ready]) :is(.lgd-svg, .lgd-bubble) { visibility: hidden; }

.lgd-bubble {
  position: absolute;
  inset: 0 auto auto 0;
  inline-size: ${BUBBLE}px;
  block-size: ${BUBBLE}px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: var(--lgd-on-accent);
  background:
    radial-gradient(120% 90% at 50% 0%, color-mix(in srgb, var(--lgd-light) 30%, transparent), transparent 58%),
    color-mix(in srgb, var(--lgd-accent) 90%, transparent);
  -webkit-backdrop-filter: blur(10px) saturate(1.6);
  backdrop-filter: blur(10px) saturate(1.6) var(--lgd-lens, blur(0px));
  box-shadow:
    inset 0 1px 1px color-mix(in srgb, var(--lgd-light) 62%, transparent),
    inset 0 -8px 10px -8px color-mix(in srgb, var(--lgd-shade) 55%, transparent),
    0 10px 18px -10px color-mix(in srgb, var(--lgd-shade) 80%, transparent);
  will-change: transform;
  pointer-events: none;
}
.lgd-bubble-icon { display: grid; animation: lgd-icon .22s cubic-bezier(.23, 1, .32, 1); }
@keyframes lgd-icon { from { opacity: 0; scale: .84; } }

.lgd-links {
  position: absolute;
  inset: 0;
  display: flex;
  padding-inline: 14px;
}
.lgd-link {
  position: relative;
  flex: 1 1 0;
  min-inline-size: 44px;
  display: flex;
  justify-content: center;
  padding-block-start: ${TOP + 11}px;
  border-radius: ${RADIUS}px;
  color: inherit;
  text-decoration: none;
  -webkit-tap-highlight-color: transparent;
  touch-action: manipulation;
}
.lgd-link:focus-visible { outline: none; }
.lgd-link:focus-visible::before {
  content: "";
  position: absolute;
  inset: ${TOP + 5}px 3px 5px;
  border-radius: ${RADIUS - 5}px;
  outline: 2px solid var(--lgd-focus);
}
.lgd-icon {
  display: grid;
  block-size: 24px;
  place-items: center;
  filter: drop-shadow(0 0 2px var(--lgd-halo)) drop-shadow(0 0 7px var(--lgd-halo));
  transition: translate .2s cubic-bezier(.23, 1, .32, 1), scale .14s cubic-bezier(.23, 1, .32, 1);
}
.lgd-icon svg, .lgd-bubble svg { inline-size: 22px; block-size: 22px; stroke-width: 1.8; }
@media (hover: hover) and (pointer: fine) {
  .lgd-link:hover .lgd-icon { translate: 0 -2px; }
}
.lgd-link:active .lgd-icon { scale: .92; }
.lgd-rail[data-ready] .lgd-link[aria-current="page"] .lgd-icon { visibility: hidden; }
.lgd-label {
  position: absolute;
  inset-block-end: 9px;
  inset-inline: 2px;
  overflow: hidden;
  font-size: .6875rem;
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: .005em;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-shadow: 0 0 2px var(--lgd-halo), 0 0 5px var(--lgd-halo), 0 0 10px var(--lgd-halo), 0 0 16px var(--lgd-halo);
}
.lgd-link[aria-current="page"] .lgd-label { font-weight: 750; }
.lgd-rail[data-compact="true"] .lgd-link:not([aria-current="page"]) .lgd-label { display: none; }
.lgd-rail[data-compact="true"] .lgd-link:not([aria-current="page"]) { padding-block-start: ${TOP + 19}px; }
.lgd-badge {
  position: absolute;
  inset-block-start: ${TOP + 9}px;
  inset-inline-start: calc(50% + 8px);
  inline-size: 8px;
  block-size: 8px;
  border-radius: 50%;
  background: var(--lgd-accent);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--lgd-card) 80%, transparent);
}
.lgd-link[aria-current="page"] .lgd-badge { display: none; }

@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) {
  .lgd-surface { background: var(--lgd-card); }
  .lgd-bubble { background: var(--lgd-accent); }
}
@media (prefers-reduced-transparency: reduce), (prefers-contrast: more) {
  .lgd-surface { background: var(--lgd-card); -webkit-backdrop-filter: none; backdrop-filter: none; }
  .lgd-bubble { background: var(--lgd-accent); -webkit-backdrop-filter: none; backdrop-filter: none; }
}
@media (prefers-reduced-motion: reduce) {
  .lgd-icon { transition: none; }
  .lgd-bubble-icon { animation: lgd-fade .16s ease-out; }
}
@keyframes lgd-fade { from { opacity: 0; } }
@media (forced-colors: active) {
  .lgd-surface { background: Canvas; -webkit-backdrop-filter: none; backdrop-filter: none; }
  .lgd-rim { stroke: CanvasText; opacity: 1; }
  .lgd-glow, .lgd-shadow, .lgd-outline { display: none; }
  .lgd-bubble { background: Highlight; color: HighlightText; forced-color-adjust: none; }
  .lgd-link { color: LinkText; }
  .lgd-link:focus-visible::before { outline-color: Highlight; }
}
`;

function useReducedMotion(motion: boolean) {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduced(media.matches);
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  return reduced || !motion;
}

const SVG = 'http://www.w3.org/2000/svg';

/**
 * Chromium only: bend the backdrop along the glass edge with an SVG displacement
 * map drawn from the bar and bubble outlines. The map depends on size alone, so it
 * is built once per resize and never during travel. Other browsers keep plain frost.
 */
function useEdgeRefraction(
  root: RefObject<HTMLDivElement | null>,
  distortion: number,
  id: string,
) {
  useEffect(() => {
    const node = root.current;
    if (typeof window === 'undefined' || typeof CSS === 'undefined') return;
    const chromium =
      /Chrome|Chromium|Edg/.test(navigator.userAgent) &&
      !/CriOS/.test(navigator.userAgent);
    if (
      !node ||
      distortion === 0 ||
      !chromium ||
      !CSS.supports('backdrop-filter', 'url(#lens)')
    ) {
      return;
    }

    const calm = window.matchMedia(
      '(prefers-reduced-transparency: reduce), (prefers-contrast: more), (forced-colors: active)',
    );
    const svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.setAttribute('aria-hidden', 'true');
    svg.style.position = 'absolute';
    node.append(svg);
    const built = new Map<string, string>();
    let frame = 0;

    const build = () => {
      frame = 0;
      for (const lens of node.querySelectorAll<HTMLElement>('[data-lens]')) {
        const kind = lens.dataset.lens ?? '';
        const width = lens.offsetWidth;
        const height = lens.offsetHeight;
        if (calm.matches || !width || !height) {
          lens.style.removeProperty('--lgd-lens');
          lens.style.removeProperty('mask-image');
          delete node.dataset.lensed;
          built.delete(kind);
          continue;
        }
        const signature = `${width}:${height}`;
        if (built.get(kind) === signature) continue;

        // Signed distance to the glass edge, negative inside.
        const distance =
          kind === 'rail'
            ? (x: number, y: number) => {
                const dx = Math.abs(x - width / 2) - width / 2 + RADIUS;
                const dy = Math.abs(y - TOP - RADIUS);
                return Math.hypot(Math.max(dx, 0), dy) - RADIUS;
              }
            : (x: number, y: number) =>
                Math.hypot(x - width / 2, y - height / 2) - width / 2;

        const map = document.createElement('canvas');
        map.width = Math.min(280, Math.ceil(width / 2));
        map.height = Math.ceil(height / 2);
        const context = map.getContext('2d');
        if (!context) continue;
        const image = context.createImageData(map.width, map.height);
        const bevel = kind === 'rail' ? 13 : 10;
        for (let row = 0; row < map.height; row++) {
          for (let column = 0; column < map.width; column++) {
            const x = ((column + 0.5) * width) / map.width;
            const y = ((row + 0.5) * height) / map.height;
            const d = distance(x, y);
            // Strongest at the rim and gone by the bevel depth, like a thick rounded edge.
            const bend = d < 0 ? (1 - Math.min(1, -d / bevel)) ** 2 : 0;
            const gx = distance(x + 1, y) - distance(x - 1, y);
            const gy = distance(x, y + 1) - distance(x, y - 1);
            const length = Math.hypot(gx, gy) || 1;
            const pixel = (row * map.width + column) * 4;
            image.data[pixel] = 128 + (gx / length) * bend * 110;
            image.data[pixel + 1] = 128 + (gy / length) * bend * 110;
            image.data[pixel + 2] = 128;
            image.data[pixel + 3] = 255;
          }
        }
        context.putImageData(image, 0, 0);

        const filterId = `lgd-lens-${id}-${kind}`;
        svg.querySelector(`#${filterId}`)?.remove();
        const filter = document.createElementNS(SVG, 'filter');
        const source = document.createElementNS(SVG, 'feImage');
        const set = (element: SVGElement, values: Record<string, string>) => {
          for (const [key, value] of Object.entries(values)) {
            element.setAttribute(key, value);
          }
        };
        set(filter, {
          id: filterId,
          x: '0',
          y: '0',
          width: '100%',
          height: '100%',
          'color-interpolation-filters': 'sRGB',
        });
        set(source, {
          href: map.toDataURL(),
          width: '100%',
          height: '100%',
          preserveAspectRatio: 'none',
          result: 'map',
        });
        filter.append(source);
        // Each colour bends by a slightly different amount, which fringes the edge the way real glass does.
        const strength = kind === 'rail' ? distortion : distortion * 0.6;
        const channels = [
          ['1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0', 1],
          ['0 0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1 0', 0.94],
          ['0 0 0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0 1 0', 0.88],
        ] as const;
        channels.forEach(([matrix, amount], channel) => {
          const displace = document.createElementNS(SVG, 'feDisplacementMap');
          const isolate = document.createElementNS(SVG, 'feColorMatrix');
          set(displace, {
            in: 'SourceGraphic',
            in2: 'map',
            scale: String(strength * amount),
            xChannelSelector: 'R',
            yChannelSelector: 'G',
          });
          set(isolate, {
            type: 'matrix',
            values: matrix,
            result: `c${channel}`,
          });
          filter.append(displace, isolate);
          if (channel === 0) return;
          const merge = document.createElementNS(SVG, 'feBlend');
          set(merge, {
            in: channel === 1 ? 'c0' : 'c01',
            in2: `c${channel}`,
            mode: 'screen',
            ...(channel === 1 ? { result: 'c01' } : {}),
          });
          filter.append(merge);
        });
        svg.append(filter);
        lens.style.setProperty('--lgd-lens', `url(#${filterId})`);
        // Displaced pixels can escape a CSS clip in Chromium, so the bar is also masked by its outline.
        if (kind === 'rail') {
          lens.style.setProperty('mask-image', `url(#lgd-mask-${id})`);
        }
        node.dataset.lensed = 'true';
        built.set(kind, signature);
      }
    };

    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(build);
    };
    const observer = new ResizeObserver(schedule);
    observer.observe(node);
    calm.addEventListener('change', schedule);
    schedule();
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      calm.removeEventListener('change', schedule);
      node.querySelectorAll<HTMLElement>('[data-lens]').forEach((lens) => {
        lens.style.removeProperty('--lgd-lens');
        lens.style.removeProperty('mask-image');
      });
      delete node.dataset.lensed;
      svg.remove();
    };
  }, [root, distortion, id]);
}

function moveFocus(event: KeyboardEvent<HTMLDivElement>) {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const { key, currentTarget } = event;
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(key)) return;
  const links = Array.from(currentTarget.querySelectorAll('a'));
  const index = links.findIndex((link) => link === document.activeElement);
  if (index < 0) return;
  const forward =
    getComputedStyle(currentTarget).direction === 'rtl'
      ? 'ArrowLeft'
      : 'ArrowRight';
  const next =
    key === 'Home'
      ? 0
      : key === 'End'
        ? links.length - 1
        : (index + (key === forward ? 1 : -1) + links.length) % links.length;
  event.preventDefault();
  links[next]?.focus();
}

function isPlainClick(event: MouseEvent<HTMLAnchorElement>) {
  return (
    !event.defaultPrevented &&
    event.button === 0 &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.shiftKey &&
    !event.altKey &&
    event.currentTarget.target !== '_blank'
  );
}

function LiquidGlassTabBar({
  items,
  activeId,
  label = 'Primary',
  notchDepth,
  effectIntensity,
  glass,
  theme,
  accent,
  motion = true,
  effects,
  placement = 'inline',
  onNavigate,
  className = '',
  style,
}: LiquidGlassTabBarProps) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, '');
  const root = useRef<HTMLDivElement>(null);
  const rail = useRef<HTMLElement>(null);
  const surface = useRef<HTMLDivElement>(null);
  const rim = useRef<SVGPathElement>(null);
  const glow = useRef<SVGPathElement>(null);
  const outline = useRef<SVGPathElement>(null);
  const cutout = useRef<SVGPathElement>(null);
  const bubble = useRef<HTMLDivElement>(null);
  const pose = useRef<{ x: number; width: number } | null>(null);
  const [layout, setLayout] = useState<{
    width: number;
    center: number | null;
    slot: number;
  }>({ width: 0, center: null, slot: 0 });

  const reduced = useReducedMotion(motion);
  const index = items.findIndex((item) => item.id === activeId);
  const depth = 24 + clamp(notchDepth ?? effectIntensity, 1, 0, 1.5) * 8;
  const speed = clamp(effects?.speed, 1, 0.5, 2);
  const distortion = clamp(glass?.distortion, 20, 0, 90);
  useEdgeRefraction(root, distortion, id);

  // Measure the real link boxes so RTL, uneven widths and resizes all land correctly.
  useEffect(() => {
    const node = rail.current;
    if (!node) return;
    const measure = () => {
      const current = node.querySelector<HTMLElement>('a[aria-current="page"]');
      const width = node.clientWidth;
      const center = current
        ? current.offsetLeft + current.offsetWidth / 2
        : null;
      const slot = node.querySelector<HTMLElement>('a')?.offsetWidth ?? 0;
      setLayout((old) =>
        old.width === width && old.center === center && old.slot === slot
          ? old
          : { width, center, slot },
      );
    };
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    measure();
    return () => observer.disconnect();
  }, [items.length, index]);

  // Paint the outline, and glide when only the destination changed.
  useEffect(() => {
    const node = rail.current;
    const { width, center, slot } = layout;
    if (!node || !width) return;
    const scoop = Math.min(48, Math.max(30, slot * 0.8));

    // `momentum` is signed (-1..1) from instantaneous velocity: drives liquid stretch, directional lean, lift arc, and rim wave.
    const paint = (x: number | null, momentum: number) => {
      const mag = Math.abs(momentum);
      const dir = Math.sign(momentum);
      const bowl = x === null ? 0 : depth * (1 - 0.28 * mag);
      const path = barPath(width, x ?? 0, bowl, scoop * (1 + 0.36 * mag));
      if (surface.current) surface.current.style.clipPath = `path("${path}")`;
      rim.current?.setAttribute('d', path);
      glow.current?.setAttribute('d', path);
      outline.current?.setAttribute('d', path);
      cutout.current?.setAttribute('d', path);
      if (bubble.current && x !== null) {
        const lift = mag * 4.5;
        const scaleX = 1 + 0.24 * mag;
        const scaleY = 1 - 0.14 * mag;
        const skew = -dir * mag * 7;
        bubble.current.style.transform = `translate3d(${(x - BUBBLE / 2).toFixed(2)}px, ${(TOP + bowl - BUBBLE - GAP - lift).toFixed(2)}px, 0) skewX(${skew.toFixed(2)}deg) scale(${scaleX.toFixed(3)}, ${scaleY.toFixed(3)})`;
      }
    };
    const settle = (_x: number | null) => {
      node.dataset.ready = 'true';
    };

    const from = pose.current;
    if (
      center === null ||
      !from ||
      from.width !== width ||
      reduced ||
      Math.abs(from.x - center) < 0.5
    ) {
      pose.current = center === null ? null : { x: center, width };
      paint(center, 0);
      settle(center);
      return;
    }

    // Fast strong ease-in-out (cubic-bezier(0.77, 0, 0.175, 1)) scaled smoothly by travel distance.
    const origin = from.x;
    const distance = Math.abs(center - origin);
    const baseDuration = 240 + Math.min(80, (distance / Math.max(1, width)) * 95);
    const duration = baseDuration / speed;
    const start = performance.now();
    let prevX = origin;
    let prevTime = start;
    let smoothMom = 0;
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const progress = easeInOutFast(t);
      const x = origin + (center - origin) * progress;
      const dt = Math.max(4, now - prevTime);
      const vx = (x - prevX) / dt; // px per ms
      // Normalize velocity into a smooth -1..1 liquid momentum envelope, clamped to 0 at rest.
      const rawMom = Math.max(-1, Math.min(1, vx / 1.45));
      const envelope = Math.sin(Math.PI * t);
      const targetMom = rawMom * envelope;
      smoothMom += (targetMom - smoothMom) * 0.42;

      prevX = x;
      prevTime = now;
      pose.current = { x, width };

      if (t < 1) {
        paint(x, smoothMom);
        frame = requestAnimationFrame(tick);
      } else {
        paint(center, 0);
        settle(center);
      }
    };
    frame = requestAnimationFrame(tick);
    // An interrupted glide resumes seamlessly from the bubble's live position.
    return () => cancelAnimationFrame(frame);
  }, [layout, depth, speed, reduced]);

  if (items.length === 0) return null;

  const variables = {
    '--lgd-blur': `${clamp(glass?.blur, 3, 0, 40)}px`,
    '--lgd-opacity': clamp(glass?.opacity, 0.16, 0, 0.95),
    '--lgd-saturation': clamp(glass?.saturation, 1.5, 0.5, 2),
    '--lgd-edge': clamp(glass?.edge, 1, 0, 1),
    ...(glass?.tint ? { '--lgd-tint': glass.tint } : {}),
    ...(accent ? { '--lgd-accent': accent } : {}),
    ...style,
  } as CSSProperties;

  return (
    <div
      ref={root}
      className={`lgd ${className}`}
      data-theme={theme}
      data-placement={placement}
      style={variables}>
      <style>{styles}</style>
      <nav
        ref={rail}
        className="lgd-rail"
        aria-label={label}
        data-compact={layout.slot > 0 && layout.slot < 58}>
        <span className="lgd-shadow" aria-hidden="true" />
        <div
          ref={surface}
          className="lgd-surface"
          data-lens="rail"
          aria-hidden="true">
          <svg
            className="lgd-svg"
            width={layout.width}
            height={HEIGHT}
            focusable="false">
            <path ref={glow} className="lgd-glow" />
          </svg>
        </div>
        <svg
          className="lgd-svg"
          width={layout.width}
          height={HEIGHT}
          aria-hidden="true"
          focusable="false">
          <defs>
            {/* Light from the upper left: bright where it enters, bright again where it exits. */}
            <linearGradient
              id={`lgd-rim-${id}`}
              gradientUnits="userSpaceOnUse"
              x1="0"
              y1={TOP}
              x2={layout.width}
              y2={HEIGHT}>
              <stop
                offset="0"
                style={{ stopColor: 'var(--lgd-light)', stopOpacity: 1 }}
              />
              <stop
                offset=".3"
                style={{ stopColor: 'var(--lgd-light)', stopOpacity: 0.28 }}
              />
              <stop
                offset=".62"
                style={{ stopColor: 'var(--lgd-light)', stopOpacity: 0.16 }}
              />
              <stop
                offset="1"
                style={{ stopColor: 'var(--lgd-light)', stopOpacity: 0.9 }}
              />
            </linearGradient>
            <mask
              id={`lgd-mask-${id}`}
              maskUnits="userSpaceOnUse"
              x="0"
              y="0"
              width={layout.width}
              height={HEIGHT}>
              <path ref={cutout} style={{ fill: 'white' }} />
            </mask>
          </defs>
          <path ref={outline} className="lgd-outline" />
          <path
            ref={rim}
            className="lgd-rim"
            stroke={`url(#lgd-rim-${id})`}
          />
        </svg>
        <div className="lgd-links" onKeyDown={moveFocus}>
          {items.map((item, i) => (
            <a
              key={item.id}
              className="lgd-link"
              href={item.href}
              aria-current={i === index ? 'page' : undefined}
              aria-label={item.badge ? `${item.label}, ${item.badge}` : undefined}
              onClick={(event) => {
                if (isPlainClick(event)) onNavigate?.(item, event);
              }}>
              <span className="lgd-icon" aria-hidden="true">
                {item.icon}
              </span>
              <span className="lgd-label">{item.label}</span>
              {item.badge && <span className="lgd-badge" aria-hidden="true" />}
            </a>
          ))}
        </div>
        {index >= 0 && (
          <div
            ref={bubble}
            className="lgd-bubble"
            data-lens="bubble"
            aria-hidden="true">
            <span key={activeId} className="lgd-bubble-icon">
              {items[index].icon}
            </span>
          </div>
        )}
      </nav>
    </div>
  );
}

export default LiquidGlassTabBar;
export { LiquidGlassTabBar };
export type {
  LiquidGlassTabBarProps,
  TabBarItem,
  TabBarGlass,
  LiquidGlassTabBarProps as GlassNavProps,
  TabBarItem as GlassNavItem,
  TabBarGlass as GlassSettings,
};
