'use client';

import { Moon, Sun } from 'lucide-react-native';
import React, { useCallback, useRef } from 'react';
import { type StyleProp, type ViewStyle } from 'react-native';

import { useTheme } from '@/hooks/use-theme';
import {
  toggleColorScheme,
  useThemePreference,
} from '@/lib/theme-preference';
import { runThemeTransition } from '@/lib/theme-transition';

export type AnimatedThemeTogglerProps = {
  className?: string;
  size?: number;
  width?: number;
  height?: number;
  borderRadius?: number;
  borderColor?: string;
  iconSize?: number;
  strokeWidth?: number;
  backgroundColor?: string;
  iconColor?: string;
  style?: StyleProp<ViewStyle>;
};

export function AnimatedThemeToggler({
  className,
  size = 44,
  width,
  height,
  borderRadius,
  borderColor,
  iconSize = 19,
  strokeWidth = 1.85,
  backgroundColor,
  iconColor,
}: AnimatedThemeTogglerProps) {
  const buttonRef = useRef<HTMLButtonElement>(null);
  const theme = useTheme();
  const { isDark } = useThemePreference();

  const onToggle = useCallback(async () => {
    const button = buttonRef.current;
    const rect = button?.getBoundingClientRect();
    const origin = rect
      ? {
          x: rect.left + rect.width / 2,
          y: rect.top + rect.height / 2,
        }
      : undefined;

    await runThemeTransition(() => {
      toggleColorScheme();
    }, origin);
  }, []);

  const resolvedWidth = width ?? size;
  const resolvedHeight = height ?? size;
  const resolvedRadius =
    borderRadius ?? Math.min(resolvedWidth, resolvedHeight) / 2;
  const resolvedColor = iconColor ?? theme.ink;
  const resolvedBg = backgroundColor ?? theme.surfaceSubtle;

  return (
    <button
      ref={buttonRef}
      type="button"
      onClick={() => {
        void onToggle();
      }}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      aria-pressed={isDark}
      className={
        className
          ? `animated-theme-toggler ${className}`
          : 'animated-theme-toggler'
      }
      style={{
        width: resolvedWidth,
        height: resolvedHeight,
        borderRadius: resolvedRadius,
        backgroundColor: resolvedBg,
        color: resolvedColor,
        border: borderColor ? `1px solid ${borderColor}` : 'none',
        flexShrink: 0,
      }}>
      <span
        className="animated-theme-toggler__stage"
        style={{ width: iconSize, height: iconSize }}>
        <span
          aria-hidden={!isDark}
          className={`animated-theme-toggler__icon ${
            isDark
              ? 'animated-theme-toggler__icon--active'
              : 'animated-theme-toggler__icon--sun-hidden'
          }`}>
          <Sun size={iconSize} color={resolvedColor} strokeWidth={strokeWidth} />
        </span>
        <span
          aria-hidden={isDark}
          className={`animated-theme-toggler__icon ${
            !isDark
              ? 'animated-theme-toggler__icon--active'
              : 'animated-theme-toggler__icon--moon-hidden'
          }`}>
          <Moon size={iconSize} color={resolvedColor} strokeWidth={strokeWidth} />
        </span>
      </span>
    </button>
  );
}
