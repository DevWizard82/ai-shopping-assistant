import { Moon, Sun } from 'lucide-react-native';
import React, { useEffect, useRef } from 'react';
import {
  Pressable,
  StyleSheet,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withTiming,
} from 'react-native-reanimated';

import { useTheme } from '@/hooks/use-theme';
import { useThemePreference } from '@/lib/theme-preference';

export type AnimatedThemeTogglerProps = {
  /** Optional className (used on web). */
  className?: string;
  /** Square button diameter in px. Defaults to 44. */
  size?: number;
  /** Optional width override in px (defaults to `size`). */
  width?: number;
  /** Optional height override in px (defaults to `size`). */
  height?: number;
  /** Optional corner radius in px (defaults to pill / `size / 2`). */
  borderRadius?: number;
  /** Optional 1px border color. */
  borderColor?: string;
  /** Icon size in px. Defaults to 19. */
  iconSize?: number;
  /** Icon stroke width. Defaults to 1.85. */
  strokeWidth?: number;
  /** Optional background color override. Defaults to theme.surfaceSubtle. */
  backgroundColor?: string;
  /** Optional icon color override. Defaults to theme.ink. */
  iconColor?: string;
  /** Optional style override for native layouts. */
  style?: StyleProp<ViewStyle>;
};

const ICON_EASING = Easing.bezier(0.23, 1, 0.32, 1);

export function AnimatedThemeToggler({
  size = 44,
  width,
  height,
  borderRadius,
  borderColor,
  iconSize = 19,
  strokeWidth = 1.85,
  backgroundColor,
  iconColor,
  style,
}: AnimatedThemeTogglerProps) {
  const theme = useTheme();
  const { isDark, toggle } = useThemePreference();

  const progress = useSharedValue(isDark ? 1 : 0);
  const mountedRef = useRef(false);

  useEffect(() => {
    const target = isDark ? 1 : 0;
    if (!mountedRef.current) {
      mountedRef.current = true;
      progress.value = target;
      return;
    }
    progress.value = withTiming(target, {
      duration: 330,
      easing: ICON_EASING,
    });
  }, [isDark, progress]);

  const sunStyle = useAnimatedStyle(() => ({
    opacity: progress.value,
    transform: [
      { scale: 0.55 + 0.45 * progress.value },
      { rotate: `${(1 - progress.value) * 25}deg` },
    ],
  }));

  const moonStyle = useAnimatedStyle(() => ({
    opacity: 1 - progress.value,
    transform: [
      { scale: 0.55 + 0.45 * (1 - progress.value) },
      { rotate: `${-progress.value * 25}deg` },
    ],
  }));

  const resolvedWidth = width ?? size;
  const resolvedHeight = height ?? size;
  const resolvedRadius =
    borderRadius ?? Math.min(resolvedWidth, resolvedHeight) / 2;
  const resolvedColor = iconColor ?? theme.ink;
  const resolvedBg = backgroundColor ?? theme.surfaceSubtle;

  return (
    <Pressable
      onPress={toggle}
      accessibilityRole="button"
      accessibilityLabel={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      style={({ pressed }) => [
        styles.button,
        {
          width: resolvedWidth,
          height: resolvedHeight,
          borderRadius: resolvedRadius,
          backgroundColor: resolvedBg,
          borderWidth: borderColor ? 1 : 0,
          borderColor: borderColor ?? 'transparent',
          transform: [{ scale: pressed ? 0.94 : 1 }],
        },
        style,
      ]}>
      <Animated.View
        pointerEvents="none"
        style={[
          styles.iconLayer,
          { width: iconSize, height: iconSize },
          sunStyle,
        ]}>
        <Sun size={iconSize} color={resolvedColor} strokeWidth={strokeWidth} />
      </Animated.View>
      <Animated.View
        pointerEvents="none"
        style={[
          styles.iconLayer,
          { width: iconSize, height: iconSize },
          moonStyle,
        ]}>
        <Moon size={iconSize} color={resolvedColor} strokeWidth={strokeWidth} />
      </Animated.View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  iconLayer: {
    position: 'absolute',
    alignItems: 'center',
    justifyContent: 'center',
  },
});
