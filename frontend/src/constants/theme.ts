import '@/global.css';

import { Platform } from 'react-native';

/**
 * Royal Violet & Soft Lavender Design Tokens
 * Airy lavender-white canvas (#F5F2FF), soft pastel lilac tiles (#E9E2FC),
 * crisp white cards (#FFFFFF), deep royal violet ink (#1F1342) and primary CTA (#2A185E),
 * paired with a Midnight Violet dark mode.
 */
export const Colors = {
  light: {
    // Core light lavender surfaces (true inverse of Midnight Violet dark mode)
    canvas: '#F2ECFF',
    surface: '#FFFFFF',
    surfaceWarm: '#ECE3FF',
    surfaceSubtle: '#E6DCFD',
    surfaceMuted: '#D9CBF9',

    // Deep dark purple ink hierarchy
    ink: '#1C103B',
    inkBody: '#352560',
    inkSecondary: '#6B5C92',
    inkTertiary: '#988BB8',

    // Soft lavender hairlines & borders
    border: '#DFD4FA',
    borderLight: '#ECE4FE',
    borderStrong: '#C5B3F2',

    // Dark purple actions (inverse of dark mode's light purple buttons)
    primary: '#4E2FA8',
    secondary: '#6C49D4',
    ctaBg: '#2A185E',
    ctaText: '#FFFFFF',

    // Semantic & compatibility tokens
    cobalt: '#4E2FA8',
    cobaltPressed: '#3B2285',
    cobaltSoft: '#E6DCFD',
    cobaltInk: '#2A185E',
    emerald: '#15803D',
    emeraldSoft: '#DCFCE7',
    amber: '#B45309',
    amberSoft: '#FEF3C7',
    crimson: '#DC2626',
    crimsonSoft: '#FEE2E2',

    // Compatibility aliases
    text: '#1C103B',
    background: '#F2ECFF',
    backgroundElement: '#E6DCFD',
    backgroundSelected: '#D9CBF9',
    textSecondary: '#6B5C92',
    accent: '#4E2FA8',
    accentText: '#FFFFFF',
    success: '#15803D',
    successBg: '#DCFCE7',
    danger: '#DC2626',
    dangerBg: '#FEE2E2',
    warning: '#B45309',
    warningBg: '#FEF3C7',
  },
  dark: {
    // Midnight violet dark surfaces
    canvas: '#120C24',
    surface: '#1B1333',
    surfaceWarm: '#241A44',
    surfaceSubtle: '#231942',
    surfaceMuted: '#2F2357',

    // Crisp lavender-white ink hierarchy
    ink: '#F6F3FF',
    inkBody: '#DDD6F3',
    inkSecondary: '#A89BC9',
    inkTertiary: '#7B6EA0',

    // Subtle violet dark borders
    border: '#2E2252',
    borderLight: '#241A42',
    borderStrong: '#443375',

    // Soft pastel lavender actions
    primary: '#BBA2F7',
    secondary: '#9A7BEF',
    ctaBg: '#BBA2F7',
    ctaText: '#1A0F38',

    // Semantic & compatibility tokens
    cobalt: '#BBA2F7',
    cobaltPressed: '#CFC0FA',
    cobaltSoft: '#2B1F50',
    cobaltInk: '#F6F3FF',
    emerald: '#4ADE80',
    emeraldSoft: '#14291D',
    amber: '#FBBF24',
    amberSoft: '#2E2311',
    crimson: '#F87171',
    crimsonSoft: '#2F1517',

    // Compatibility aliases
    text: '#F6F3FF',
    background: '#120C24',
    backgroundElement: '#231942',
    backgroundSelected: '#2F2357',
    textSecondary: '#A89BC9',
    accent: '#BBA2F7',
    accentText: '#1A0F38',
    success: '#4ADE80',
    successBg: '#14291D',
    danger: '#F87171',
    dangerBg: '#2F1517',
    warning: '#FBBF24',
    warningBg: '#2E2311',
  },
} as const;

export type ThemeColor = keyof typeof Colors.light & keyof typeof Colors.dark;

export const Fonts = Platform.select({
  ios: {
    sans: 'System',
    editorial: 'System',
    serif: 'Georgia',
    rounded: 'System',
    mono: 'Menlo',
  },
  default: {
    sans: 'sans-serif',
    editorial: 'sans-serif',
    serif: 'serif',
    rounded: 'sans-serif',
    mono: 'monospace',
  },
  web: {
    sans: 'var(--font-display)',
    editorial: 'var(--font-editorial)',
    serif: 'var(--font-serif)',
    rounded: 'var(--font-rounded)',
    mono: 'var(--font-mono)',
  },
});

export const Spacing = {
  half: 2,
  one: 4,
  two: 8,
  three: 16,
  four: 24,
  five: 32,
  six: 48,
} as const;

export const Radii = {
  none: 0,
  xs: 8,
  sm: 12,
  md: 16,
  lg: 22,
  pill: 999,
} as const;

export const SidebarWidth = 248;
export const BottomTabInset = Platform.select({ ios: 88, android: 92 }) ?? 88;
export const MaxContentWidth = 1080;
