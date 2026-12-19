import '@/global.css';

import { Platform } from 'react-native';

export const Colors = {
  light: {
    // Primary design tokens
    canvas: '#F5F7FA',
    surface: '#FFFFFF',
    surfaceSubtle: '#EEF2F6',
    surfaceMuted: '#E5EBF2',
    ink: '#0F172A',
    inkSecondary: '#475569',
    inkTertiary: '#64748B',
    border: '#E2E8F0',
    borderStrong: '#CBD5E1',
    cobalt: '#1D4ED8',
    cobaltPressed: '#1E40AF',
    cobaltSoft: '#EFF6FF',
    cobaltInk: '#1E40AF',
    emerald: '#047857',
    emeraldSoft: '#ECFDF5',
    amber: '#B45309',
    amberSoft: '#FFFBEB',
    crimson: '#BE123C',
    crimsonSoft: '#FFF1F2',

    // Compatibility aliases
    text: '#0F172A',
    background: '#F5F7FA',
    backgroundElement: '#EEF2F6',
    backgroundSelected: '#E2E8F0',
    textSecondary: '#475569',
    accent: '#1D4ED8',
    accentText: '#FFFFFF',
    success: '#047857',
    successBg: '#ECFDF5',
    danger: '#BE123C',
    dangerBg: '#FFF1F2',
    warning: '#B45309',
    warningBg: '#FFFBEB',
  },
  dark: {
    // Primary design tokens
    canvas: '#090D16',
    surface: '#111827',
    surfaceSubtle: '#172033',
    surfaceMuted: '#1E293B',
    ink: '#F8FAFC',
    inkSecondary: '#94A3B8',
    inkTertiary: '#64748B',
    border: '#1F2A3E',
    borderStrong: '#334155',
    cobalt: '#3B82F6',
    cobaltPressed: '#2563EB',
    cobaltSoft: '#172554',
    cobaltInk: '#93C5FD',
    emerald: '#34D399',
    emeraldSoft: '#064E3B',
    amber: '#FBBF24',
    amberSoft: '#451A03',
    crimson: '#FB7185',
    crimsonSoft: '#4C0519',

    // Compatibility aliases
    text: '#F8FAFC',
    background: '#090D16',
    backgroundElement: '#172033',
    backgroundSelected: '#1E293B',
    textSecondary: '#94A3B8',
    accent: '#3B82F6',
    accentText: '#FFFFFF',
    success: '#34D399',
    successBg: '#064E3B',
    danger: '#FB7185',
    dangerBg: '#4C0519',
    warning: '#FBBF24',
    warningBg: '#451A03',
  },
} as const;

export type ThemeColor = keyof typeof Colors.light & keyof typeof Colors.dark;

export const Fonts = Platform.select({
  ios: {
    sans: 'system-ui',
    serif: 'ui-serif',
    rounded: 'ui-rounded',
    mono: 'ui-monospace',
  },
  default: {
    sans: 'normal',
    serif: 'serif',
    rounded: 'normal',
    mono: 'monospace',
  },
  web: {
    sans: 'var(--font-display)',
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
  sm: 8,
  md: 12,
  lg: 16,
  pill: 999,
} as const;

export const SidebarWidth = 248;
export const BottomTabInset = Platform.select({ ios: 56, android: 76 }) ?? 0;
export const MaxContentWidth = 1120;
