import { LinearGradient } from 'expo-linear-gradient';
import { ChevronRight, Pencil, X } from 'lucide-react-native';
import React from 'react';
import {
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import Svg, { Defs, RadialGradient, Rect, Stop } from 'react-native-svg';

import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useIsDesktopWeb } from '@/hooks/use-responsive';
import { useTheme } from '@/hooks/use-theme';
import { useThemePreference } from '@/lib/theme-preference';

export function ProfileAmbientBloom({ size = 320 }: { size?: number }) {
  const { isDark } = useThemePreference();
  const bloomColor = isDark ? '#7B54E6' : '#B79CF8';
  const bloomOpacity = isDark ? 0.24 : 0.34;

  return (
    <View
      pointerEvents="none"
      style={[
        styles.bloomWrap,
        {
          width: size,
          height: size,
          marginLeft: -size / 2,
          top: -size * 0.34,
        },
      ]}>
      <Svg width={size} height={size}>
        <Defs>
          <RadialGradient id="profile-hero-bloom" cx="50%" cy="50%" r="50%">
            <Stop offset="0" stopColor={bloomColor} stopOpacity={bloomOpacity} />
            <Stop offset="0.6" stopColor={bloomColor} stopOpacity={bloomOpacity * 0.28} />
            <Stop offset="1" stopColor={bloomColor} stopOpacity={0} />
          </RadialGradient>
        </Defs>
        <Rect width={size} height={size} fill="url(#profile-hero-bloom)" />
      </Svg>
    </View>
  );
}

export function MonogramAvatar({
  initials,
  size = 86,
  onEditPress,
}: {
  initials: string;
  size?: number;
  onEditPress?: () => void;
}) {
  const theme = useTheme();
  const { isDark } = useThemePreference();

  const gradientColors: [string, string] = isDark
    ? ['#C9B4FA', '#7A54D6']
    : ['#5C3AC4', '#261458'];

  const textColor = isDark ? '#140C29' : '#FFFFFF';

  const avatar = (
    <View
      style={[
        styles.avatarOuterRing,
        {
          width: size + 8,
          height: size + 8,
          borderRadius: (size + 8) / 2,
          borderColor: isDark
            ? 'rgba(187, 162, 247, 0.32)'
            : 'rgba(78, 47, 168, 0.2)',
          backgroundColor: theme.surface,
        },
      ]}>
      <LinearGradient
        colors={gradientColors}
        start={{ x: 0.15, y: 0.1 }}
        end={{ x: 0.85, y: 0.92 }}
        style={[
          styles.avatarCore,
          {
            width: size,
            height: size,
            borderRadius: size / 2,
          },
        ]}>
        <Text
          style={[
            styles.avatarInitials,
            {
              color: textColor,
              fontSize: Math.round(size * 0.34),
            },
          ]}>
          {initials}
        </Text>
      </LinearGradient>

      {onEditPress ? (
        <View
          style={[
            styles.avatarEditPip,
            {
              backgroundColor: theme.surface,
              borderColor: theme.canvas,
            },
          ]}>
          <Pencil size={12} color={theme.primary} strokeWidth={2.2} />
        </View>
      ) : null}
    </View>
  );

  if (!onEditPress) return avatar;

  return (
    <Pressable
      onPress={onEditPress}
      accessibilityRole="button"
      accessibilityLabel="Edit personal details"
      style={({ pressed }) => ({
        opacity: pressed ? 0.9 : 1,
        transform: [{ scale: pressed ? 0.97 : 1 }],
      })}>
      {avatar}
    </Pressable>
  );
}

export function SettingsSection({
  title,
  footer,
  children,
  style,
}: {
  title?: string;
  footer?: string;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  const theme = useTheme();
  const { isDark } = useThemePreference();

  return (
    <View style={[styles.sectionWrap, style]}>
      {title ? (
        <Text style={[styles.sectionLabel, { color: theme.inkSecondary }]}>
          {title}
        </Text>
      ) : null}
      <View
        style={[
          styles.groupCard,
          {
            backgroundColor: theme.surface,
            borderColor: isDark ? theme.border : theme.borderLight,
            ...Platform.select({
              web: {
                boxShadow: isDark
                  ? '0 4px 20px rgba(0, 0, 0, 0.22)'
                  : '0 6px 24px rgba(42, 24, 94, 0.055)',
              } as ViewStyle,
              default: {
                shadowColor: '#2A185E',
                shadowOpacity: isDark ? 0.2 : 0.06,
                shadowRadius: 14,
                shadowOffset: { width: 0, height: 4 },
                elevation: 2,
              },
            }),
          },
        ]}>
        {children}
      </View>
      {footer ? (
        <Text style={[styles.sectionFooter, { color: theme.inkTertiary }]}>
          {footer}
        </Text>
      ) : null}
    </View>
  );
}

export function SettingsRow({
  icon,
  iconBg,
  title,
  subtitle,
  value,
  trailing,
  showChevron = true,
  isLast = false,
  tone = 'default',
  disabled = false,
  onPress,
}: {
  icon: React.ReactNode;
  iconBg?: string;
  title: string;
  subtitle?: string;
  value?: string;
  trailing?: React.ReactNode;
  showChevron?: boolean;
  isLast?: boolean;
  tone?: 'default' | 'danger';
  disabled?: boolean;
  onPress?: () => void;
}) {
  const theme = useTheme();
  const resolvedIconBg =
    iconBg ?? (tone === 'danger' ? theme.crimsonSoft : theme.surfaceSubtle);
  const titleColor = tone === 'danger' ? theme.crimson : theme.ink;

  const content = (
    <View style={styles.rowInner}>
      <View style={[styles.rowIconBox, { backgroundColor: resolvedIconBg }]}>
        {icon}
      </View>
      <View style={styles.rowTextWrap}>
        <Text
          numberOfLines={1}
          style={[styles.rowTitle, { color: titleColor }]}>
          {title}
        </Text>
        {subtitle ? (
          <Text
            numberOfLines={1}
            style={[styles.rowSubtitle, { color: theme.inkSecondary }]}>
            {subtitle}
          </Text>
        ) : null}
      </View>
      <View style={styles.rowTrailing}>
        {value ? (
          <Text
            numberOfLines={1}
            style={[styles.rowValue, { color: theme.inkSecondary }]}>
            {value}
          </Text>
        ) : null}
        {trailing}
        {showChevron && onPress ? (
          <ChevronRight
            size={17}
            color={theme.inkTertiary}
            strokeWidth={1.9}
          />
        ) : null}
      </View>
    </View>
  );

  return (
    <View>
      {onPress ? (
        <Pressable
          onPress={onPress}
          disabled={disabled}
          accessibilityRole="button"
          style={({ pressed }) => [
            styles.rowPressable,
            {
              backgroundColor: pressed ? theme.surfaceWarm : 'transparent',
              opacity: disabled ? 0.5 : 1,
            },
          ]}>
          {content}
        </Pressable>
      ) : (
        <View style={styles.rowPressable}>{content}</View>
      )}
      {!isLast ? (
        <View
          style={[
            styles.rowDivider,
            { backgroundColor: theme.borderLight },
          ]}
        />
      ) : null}
    </View>
  );
}

export function AccountSheet({
  visible,
  title,
  subtitle,
  onClose,
  children,
}: {
  visible: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const theme = useTheme();
  const isDesktop = useIsDesktopWeb();
  const { isDark } = useThemePreference();

  return (
    <Modal
      visible={visible}
      transparent
      animationType={isDesktop ? 'fade' : 'slide'}
      onRequestClose={onClose}
      statusBarTranslucent>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={[
          styles.modalBackdrop,
          isDesktop ? styles.modalBackdropDesktop : styles.modalBackdropMobile,
          {
            backgroundColor: isDark
              ? 'rgba(8, 5, 18, 0.72)'
              : 'rgba(28, 16, 59, 0.44)',
          },
        ]}>
        <Pressable
          style={StyleSheet.absoluteFill}
          onPress={onClose}
          accessibilityLabel="Close sheet"
        />

        <View
          style={[
            styles.sheetContainer,
            isDesktop ? styles.sheetDesktop : styles.sheetMobile,
            {
              backgroundColor: theme.surface,
              borderColor: theme.border,
              ...Platform.select({
                web: {
                  boxShadow: isDark
                    ? '0 24px 64px rgba(0, 0, 0, 0.55)'
                    : '0 20px 60px rgba(28, 16, 59, 0.22)',
                } as ViewStyle,
                default: {
                  shadowColor: '#120C24',
                  shadowOpacity: 0.28,
                  shadowRadius: 24,
                  shadowOffset: { width: 0, height: -4 },
                  elevation: 14,
                },
              }),
            },
          ]}>
          {!isDesktop ? (
            <View style={styles.grabberRow}>
              <View
                style={[
                  styles.grabber,
                  { backgroundColor: theme.borderStrong },
                ]}
              />
            </View>
          ) : null}

          <View
            style={[
              styles.sheetHeader,
              { borderBottomColor: theme.borderLight },
            ]}>
            <View style={styles.sheetHeaderText}>
              <Text style={[styles.sheetTitle, { color: theme.ink }]}>
                {title}
              </Text>
              {subtitle ? (
                <Text
                  style={[
                    styles.sheetSubtitle,
                    { color: theme.inkSecondary },
                  ]}>
                  {subtitle}
                </Text>
              ) : null}
            </View>
            <Pressable
              onPress={onClose}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="Close"
              style={({ pressed }) => [
                styles.sheetCloseBtn,
                {
                  backgroundColor: theme.surfaceSubtle,
                  opacity: pressed ? 0.75 : 1,
                },
              ]}>
              <X size={16} color={theme.ink} strokeWidth={2.1} />
            </Pressable>
          </View>

          <ScrollView
            style={styles.sheetScroll}
            contentContainerStyle={styles.sheetBody}
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}>
            {children}
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  bloomWrap: {
    position: 'absolute',
    left: '50%',
  },
  avatarOuterRing: {
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  avatarCore: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarInitials: {
    fontWeight: '700',
    letterSpacing: -0.5,
    fontFamily: Fonts.sans,
  },
  avatarEditPip: {
    position: 'absolute',
    right: -2,
    bottom: -2,
    width: 28,
    height: 28,
    borderRadius: 14,
    borderWidth: 2.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sectionWrap: {
    gap: 8,
  },
  sectionLabel: {
    fontSize: 13,
    fontWeight: '600',
    paddingHorizontal: 14,
    letterSpacing: -0.1,
    fontFamily: Fonts.sans,
  },
  sectionFooter: {
    fontSize: 12,
    lineHeight: 17,
    paddingHorizontal: 14,
    fontFamily: Fonts.sans,
  },
  groupCard: {
    borderRadius: Radii.lg,
    borderWidth: 1,
    overflow: 'hidden',
  },
  rowPressable: {
    paddingHorizontal: 15,
    paddingVertical: 13,
    minHeight: 58,
    justifyContent: 'center',
  },
  rowInner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 13,
  },
  rowIconBox: {
    width: 36,
    height: 36,
    borderRadius: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rowTextWrap: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  rowTitle: {
    fontSize: 15,
    fontWeight: '600',
    letterSpacing: -0.15,
    fontFamily: Fonts.sans,
  },
  rowSubtitle: {
    fontSize: 12.5,
    lineHeight: 17,
    fontFamily: Fonts.sans,
  },
  rowTrailing: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexShrink: 0,
  },
  rowValue: {
    fontSize: 13.5,
    fontWeight: '500',
    maxWidth: 138,
    fontFamily: Fonts.sans,
  },
  rowDivider: {
    height: StyleSheet.hairlineWidth,
    marginLeft: 64,
  },
  modalBackdrop: {
    flex: 1,
    width: '100%',
  },
  modalBackdropMobile: {
    justifyContent: 'flex-end',
  },
  modalBackdropDesktop: {
    justifyContent: 'center',
    alignItems: 'center',
    padding: Spacing.four,
  },
  sheetContainer: {
    borderWidth: 1,
    overflow: 'hidden',
    maxHeight: '88%',
  },
  sheetMobile: {
    width: '100%',
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    borderBottomWidth: 0,
  },
  sheetDesktop: {
    width: '100%',
    maxWidth: 480,
    borderRadius: 26,
  },
  grabberRow: {
    alignItems: 'center',
    paddingTop: 10,
    paddingBottom: 2,
  },
  grabber: {
    width: 38,
    height: 4,
    borderRadius: 999,
  },
  sheetHeader: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: Spacing.two,
    paddingHorizontal: 20,
    paddingTop: 16,
    paddingBottom: 14,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  sheetHeaderText: {
    flex: 1,
    gap: 3,
  },
  sheetTitle: {
    fontSize: 18,
    fontWeight: '700',
    letterSpacing: -0.35,
    fontFamily: Fonts.sans,
  },
  sheetSubtitle: {
    fontSize: 13,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  sheetCloseBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sheetScroll: {
    maxHeight: 540,
  },
  sheetBody: {
    padding: 20,
    paddingBottom: 32,
    gap: Spacing.three,
  },
});
