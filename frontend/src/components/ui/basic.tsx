import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react-native';
import React, { useState } from 'react';
import {
  ActivityIndicator,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import {
  BottomTabInset,
  Fonts,
  MaxContentWidth,
  Radii,
  SidebarWidth,
  Spacing,
} from '@/constants/theme';
import { useIsDesktopWeb } from '@/hooks/use-responsive';
import { useTheme } from '@/hooks/use-theme';

export { useIsDesktopWeb };

export function ScreenShell({
  title,
  subtitle,
  rightAction,
  refreshing,
  onRefresh,
  maxWidth = MaxContentWidth,
  children,
}: {
  title?: string;
  subtitle?: string;
  rightAction?: React.ReactNode;
  refreshing?: boolean;
  onRefresh?: () => void;
  maxWidth?: number;
  children: React.ReactNode;
}) {
  const theme = useTheme();
  const isDesktopWeb = useIsDesktopWeb();

  return (
    <SafeAreaView
      style={[
        styles.safe,
        { backgroundColor: theme.canvas },
        isDesktopWeb && { paddingLeft: SidebarWidth },
      ]}>
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={[
          styles.scrollContent,
          Platform.OS === 'web' && !isDesktopWeb && styles.mobileWebTop,
          isDesktopWeb && styles.desktopWebPad,
        ]}
        keyboardShouldPersistTaps="handled"
        refreshControl={
          onRefresh ? (
            <RefreshControl
              refreshing={Boolean(refreshing)}
              onRefresh={onRefresh}
              tintColor={theme.cobalt}
            />
          ) : undefined
        }>
        <View style={[styles.inner, { maxWidth }]}>
          {title ? (
            <View style={styles.headerRow}>
              <View style={styles.headerTextWrap}>
                <Text style={[styles.screenTitle, { color: theme.ink }]}>
                  {title}
                </Text>
                {subtitle ? (
                  <Text
                    style={[
                      styles.screenSubtitle,
                      { color: theme.inkSecondary },
                    ]}>
                    {subtitle}
                  </Text>
                ) : null}
              </View>
              {rightAction ? (
                <View style={styles.headerRight}>{rightAction}</View>
              ) : null}
            </View>
          ) : null}
          {children}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

export function Card({
  children,
  variant = 'outlined',
  padding = 'md',
  style,
}: {
  children: React.ReactNode;
  variant?: 'outlined' | 'elevated' | 'subtle';
  padding?: 'sm' | 'md' | 'lg';
  style?: StyleProp<ViewStyle>;
}) {
  const theme = useTheme();
  const padStyle =
    padding === 'sm'
      ? styles.cardPadSm
      : padding === 'lg'
        ? styles.cardPadLg
        : styles.cardPadMd;

  const surfaceStyle: ViewStyle =
    variant === 'elevated'
      ? {
          backgroundColor: theme.surface,
          borderWidth: 0,
          ...Platform.select({
            web: {
              boxShadow: '0 8px 30px rgba(15, 23, 42, 0.07), 0 1px 3px rgba(15, 23, 42, 0.04)',
            } as ViewStyle,
            default: {
              shadowColor: '#0F172A',
              shadowOpacity: 0.08,
              shadowRadius: 16,
              shadowOffset: { width: 0, height: 6 },
              elevation: 3,
            },
          }),
        }
      : variant === 'subtle'
        ? {
            backgroundColor: theme.surfaceSubtle,
            borderWidth: 0,
          }
        : {
            backgroundColor: theme.surface,
            borderColor: theme.border,
            borderWidth: 1,
          };

  return <View style={[styles.card, padStyle, surfaceStyle, style]}>{children}</View>;
}

export function SectionTitle({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
}) {
  const theme = useTheme();
  return (
    <View style={styles.sectionHeader}>
      <View style={styles.sectionTitleWrap}>
        <Text style={[styles.sectionTitle, { color: theme.ink }]}>{title}</Text>
        {subtitle ? (
          <Text style={[styles.sectionSubtitle, { color: theme.inkSecondary }]}>
            {subtitle}
          </Text>
        ) : null}
      </View>
      {right}
    </View>
  );
}

export function Button({
  label,
  onPress,
  icon,
  variant = 'primary',
  size = 'md',
  disabled = false,
  loading = false,
  style,
}: {
  label: string;
  onPress: () => void;
  icon?: React.ReactNode;
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost' | 'emerald';
  size?: 'sm' | 'md' | 'lg';
  disabled?: boolean;
  loading?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const theme = useTheme();

  const bg =
    variant === 'primary'
      ? theme.cobalt
      : variant === 'emerald'
        ? theme.emerald
        : variant === 'danger'
          ? theme.crimsonSoft
          : variant === 'secondary'
            ? theme.surfaceSubtle
            : 'transparent';

  const fg =
    variant === 'primary' || variant === 'emerald'
      ? '#FFFFFF'
      : variant === 'danger'
        ? theme.crimson
        : theme.ink;

  const borderColor = variant === 'ghost' ? theme.borderStrong : 'transparent';

  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        styles.button,
        size === 'sm'
          ? styles.buttonSm
          : size === 'lg'
            ? styles.buttonLg
            : styles.buttonMd,
        {
          backgroundColor: bg,
          borderColor,
          borderWidth: variant === 'ghost' ? 1 : 0,
          opacity: disabled || loading ? 0.48 : pressed ? 0.88 : 1,
          transform: [{ scale: pressed && !disabled ? 0.985 : 1 }],
        },
        style,
      ]}>
      {loading ? (
        <ActivityIndicator size="small" color={fg} />
      ) : (
        <>
          {icon ? <View style={styles.buttonIcon}>{icon}</View> : null}
          <Text
            style={[
              styles.buttonLabel,
              size === 'sm' && styles.buttonLabelSm,
              size === 'lg' && styles.buttonLabelLg,
              { color: fg },
            ]}>
            {label}
          </Text>
        </>
      )}
    </Pressable>
  );
}

export function Field({
  label,
  helper,
  leadingIcon,
  style,
  ...inputProps
}: TextInputProps & {
  label?: string;
  helper?: string;
  leadingIcon?: React.ReactNode;
}) {
  const theme = useTheme();
  const [focused, setFocused] = useState(false);

  return (
    <View style={styles.fieldWrap}>
      {label ? (
        <Text style={[styles.fieldLabel, { color: theme.inkSecondary }]}>
          {label}
        </Text>
      ) : null}
      <View
        style={[
          styles.inputContainer,
          {
            backgroundColor: theme.canvas,
            borderColor: focused ? theme.cobalt : theme.border,
          },
        ]}>
        {leadingIcon ? (
          <View style={styles.leadingIcon}>{leadingIcon}</View>
        ) : null}
        <TextInput
          placeholderTextColor={theme.inkTertiary}
          onFocus={(e) => {
            setFocused(true);
            inputProps.onFocus?.(e);
          }}
          onBlur={(e) => {
            setFocused(false);
            inputProps.onBlur?.(e);
          }}
          style={[styles.input, { color: theme.ink }, style]}
          {...inputProps}
        />
      </View>
      {helper ? (
        <Text style={[styles.fieldHelper, { color: theme.inkTertiary }]}>
          {helper}
        </Text>
      ) : null}
    </View>
  );
}

export function Badge({
  label,
  tone = 'neutral',
  dot = false,
  icon,
}: {
  label: string;
  tone?: 'neutral' | 'success' | 'danger' | 'warning' | 'accent';
  dot?: boolean;
  icon?: React.ReactNode;
}) {
  const theme = useTheme();
  const bg =
    tone === 'success'
      ? theme.emeraldSoft
      : tone === 'danger'
        ? theme.crimsonSoft
        : tone === 'warning'
          ? theme.amberSoft
          : tone === 'accent'
            ? theme.cobaltSoft
            : theme.surfaceSubtle;

  const fg =
    tone === 'success'
      ? theme.emerald
      : tone === 'danger'
        ? theme.crimson
        : tone === 'warning'
          ? theme.amber
          : tone === 'accent'
            ? theme.cobaltInk
            : theme.inkSecondary;

  return (
    <View style={[styles.badge, { backgroundColor: bg }]}>
      {dot ? <View style={[styles.badgeDot, { backgroundColor: fg }]} /> : null}
      {icon ? <View style={styles.badgeIcon}>{icon}</View> : null}
      <Text style={[styles.badgeText, { color: fg }]}>{label}</Text>
    </View>
  );
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (next: T) => void;
}) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.segmentedWrap,
        { backgroundColor: theme.surfaceSubtle, borderColor: theme.border },
      ]}>
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <Pressable
            key={opt.value}
            onPress={() => onChange(opt.value)}
            style={[
              styles.segmentedItem,
              active && {
                backgroundColor: theme.surface,
                borderColor: theme.border,
                borderWidth: 1,
              },
            ]}>
            <Text
              style={[
                styles.segmentedLabel,
                {
                  color: active ? theme.ink : theme.inkSecondary,
                  fontWeight: active ? '700' : '500',
                },
              ]}>
              {opt.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Banner({
  message,
  tone = 'danger',
  onDismiss,
}: {
  message: string;
  tone?: 'danger' | 'success' | 'warning';
  onDismiss?: () => void;
}) {
  const theme = useTheme();
  const bg =
    tone === 'success'
      ? theme.emeraldSoft
      : tone === 'warning'
        ? theme.amberSoft
        : theme.crimsonSoft;
  const fg =
    tone === 'success'
      ? theme.emerald
      : tone === 'warning'
        ? theme.amber
        : theme.crimson;

  const Icon =
    tone === 'success'
      ? CheckCircle2
      : tone === 'warning'
        ? Info
        : AlertCircle;

  return (
    <View style={[styles.banner, { backgroundColor: bg }]}>
      <Icon size={16} color={fg} strokeWidth={2} />
      <Text style={[styles.bannerText, { color: fg }]}>{message}</Text>
      {onDismiss ? (
        <Pressable
          onPress={onDismiss}
          hitSlop={8}
          accessibilityLabel="Dismiss notice">
          <X size={15} color={fg} strokeWidth={2.2} />
        </Pressable>
      ) : null}
    </View>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.emptyState,
        { backgroundColor: theme.surface, borderColor: theme.border },
      ]}>
      {icon ? (
        <View
          style={[
            styles.emptyIconCircle,
            { backgroundColor: theme.surfaceSubtle },
          ]}>
          {icon}
        </View>
      ) : null}
      <Text style={[styles.emptyTitle, { color: theme.ink }]}>{title}</Text>
      {description ? (
        <Text style={[styles.emptyDesc, { color: theme.inkSecondary }]}>
          {description}
        </Text>
      ) : null}
      {action ? <View style={styles.emptyAction}>{action}</View> : null}
    </View>
  );
}

export function LoadingState({ label = 'Loading...' }: { label?: string }) {
  const theme = useTheme();
  return (
    <View style={styles.loadingState}>
      <ActivityIndicator size="small" color={theme.cobalt} />
      <Text style={[styles.loadingText, { color: theme.inkSecondary }]}>
        {label}
      </Text>
    </View>
  );
}

export function PriceText({
  children,
  size = 'md',
  tone = 'default',
  style,
}: {
  children: React.ReactNode;
  size?: 'sm' | 'md' | 'lg';
  tone?: 'default' | 'emerald' | 'cobalt' | 'muted';
  style?: StyleProp<TextStyle>;
}) {
  const theme = useTheme();
  const color =
    tone === 'emerald'
      ? theme.emerald
      : tone === 'cobalt'
        ? theme.cobalt
        : tone === 'muted'
          ? theme.inkSecondary
          : theme.ink;

  const fontSize = size === 'lg' ? 20 : size === 'sm' ? 13 : 16;

  return (
    <Text
      style={[
        styles.priceText,
        { color, fontSize },
        style,
      ]}>
      {children}
    </Text>
  );
}

export function MonoText({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: StyleProp<TextStyle>;
}) {
  const theme = useTheme();
  return (
    <Text style={[styles.mono, { color: theme.inkTertiary }, style]} selectable>
      {children}
    </Text>
  );
}

export function Divider() {
  const theme = useTheme();
  return <View style={[styles.divider, { backgroundColor: theme.border }]} />;
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    width: '100%',
  },
  scroll: {
    flex: 1,
    width: '100%',
  },
  scrollContent: {
    width: '100%',
    paddingHorizontal: Spacing.three,
    paddingTop: Spacing.four,
    paddingBottom: BottomTabInset + Spacing.six,
    alignItems: 'center',
  },
  mobileWebTop: {
    paddingTop: Spacing.four,
    paddingBottom: 92,
  },
  desktopWebPad: {
    paddingHorizontal: Spacing.five,
    paddingTop: Spacing.five,
    paddingBottom: Spacing.six,
  },
  inner: {
    width: '100%',
    minWidth: 0,
    gap: Spacing.four,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  headerTextWrap: {
    flex: 1,
    minWidth: 220,
    gap: 4,
  },
  headerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.two,
  },
  screenTitle: {
    fontSize: 30,
    fontWeight: '800',
    letterSpacing: -0.75,
    fontFamily: Fonts.sans,
  },
  screenSubtitle: {
    fontSize: 15,
    lineHeight: 22,
    fontFamily: Fonts.sans,
  },
  card: {
    borderRadius: Radii.lg,
    gap: Spacing.three,
  },
  cardPadSm: {
    padding: Spacing.two + 4,
  },
  cardPadMd: {
    padding: Spacing.three + 4,
  },
  cardPadLg: {
    padding: Spacing.four,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
    flexWrap: 'wrap',
  },
  sectionTitleWrap: {
    flex: 1,
    minWidth: 160,
    gap: 2,
  },
  sectionTitle: {
    fontSize: 17,
    fontWeight: '700',
    letterSpacing: -0.3,
    fontFamily: Fonts.sans,
  },
  sectionSubtitle: {
    fontSize: 13,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  button: {
    borderRadius: Radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    gap: 7,
  },
  buttonSm: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: Radii.sm + 2,
  },
  buttonMd: {
    paddingHorizontal: 16,
    paddingVertical: 11,
  },
  buttonLg: {
    paddingHorizontal: 20,
    paddingVertical: 13,
  },
  buttonIcon: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonLabel: {
    fontSize: 14,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  buttonLabelSm: {
    fontSize: 13,
  },
  buttonLabelLg: {
    fontSize: 15,
    fontWeight: '700',
  },
  fieldWrap: {
    gap: 6,
  },
  fieldLabel: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  inputContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderRadius: Radii.md,
    paddingHorizontal: 12,
    minHeight: 42,
    gap: 8,
  },
  leadingIcon: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  input: {
    flex: 1,
    minWidth: 0,
    fontSize: 14,
    paddingVertical: 10,
    fontFamily: Fonts.sans,
  },
  fieldHelper: {
    fontSize: 12,
    lineHeight: 17,
    fontFamily: Fonts.sans,
  },
  badge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radii.pill,
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  badgeDot: {
    width: 6,
    height: 6,
    borderRadius: 999,
  },
  badgeIcon: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  badgeText: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  segmentedWrap: {
    flexDirection: 'row',
    borderRadius: Radii.md,
    borderWidth: 1,
    padding: 4,
    gap: 4,
  },
  segmentedItem: {
    flex: 1,
    paddingVertical: 9,
    paddingHorizontal: 10,
    borderRadius: Radii.sm + 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  segmentedLabel: {
    fontSize: 13,
    fontFamily: Fonts.sans,
  },
  banner: {
    borderRadius: Radii.md,
    paddingHorizontal: 14,
    paddingVertical: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  bannerText: {
    flex: 1,
    fontSize: 13,
    lineHeight: 19,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  emptyState: {
    borderWidth: 1,
    borderRadius: Radii.lg,
    paddingVertical: Spacing.five,
    paddingHorizontal: Spacing.four,
    alignItems: 'center',
    gap: 10,
  },
  emptyIconCircle: {
    width: 48,
    height: 48,
    borderRadius: 999,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  emptyTitle: {
    fontSize: 16,
    fontWeight: '700',
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  emptyDesc: {
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
    maxWidth: 420,
    fontFamily: Fonts.sans,
  },
  emptyAction: {
    marginTop: Spacing.one,
  },
  loadingState: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    paddingVertical: Spacing.four,
  },
  loadingText: {
    fontSize: 13,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  priceText: {
    fontFamily: Fonts.mono,
    fontWeight: '600',
    fontVariant: ['tabular-nums'],
    letterSpacing: -0.3,
  },
  mono: {
    fontFamily: Fonts.mono,
    fontSize: 12,
    fontVariant: ['tabular-nums'],
  },
  divider: {
    height: 1,
    width: '100%',
  },
});
