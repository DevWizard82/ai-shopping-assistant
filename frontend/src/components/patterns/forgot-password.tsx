import { LinearGradient } from 'expo-linear-gradient';
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  LifeBuoy,
  RotateCw,
} from 'lucide-react-native';
import React, {
  useEffect,
  useRef,
  useState,
  type ComponentRef,
  type ReactNode,
  type Ref,
} from 'react';
import {
  KeyboardAvoidingView,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type ViewStyle,
} from 'react-native';
import Animated, {
  Easing,
  Extrapolation,
  FadeIn,
  FadeInDown,
  ZoomIn,
  interpolate,
  interpolateColor,
  useAnimatedProps,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, {
  Circle,
  Defs,
  Path,
  RadialGradient,
  Rect,
  Stop,
} from 'react-native-svg';

import { Colors, Fonts, Radii } from '@/constants/theme';
import { useColorScheme } from '@/hooks/use-color-scheme';

// ─── Timing & helpers ───────────────────────────────────────────────────────

const RESEND_SECONDS = 60;
const OTP_MINUTES = 10;
const SPRING = { damping: 16, stiffness: 200, mass: 0.7 };
const TAP_SPRING = { damping: 18, stiffness: 260, mass: 0.7 };
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const TABULAR = { fontVariant: ['tabular-nums' as const] };

function maskEmail(email: string) {
  const [name = '', domain = ''] = email.trim().split('@');
  if (!domain) return email.trim();
  return `${name.slice(0, 1)}•••@${domain}`;
}

const clock = (s: number) =>
  `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

function messageOf(error: unknown): string {
  return error instanceof Error
    ? error.message
    : typeof error === 'string'
      ? error
      : 'Something went wrong. Try again.';
}

// ─── Contract ───────────────────────────────────────────────────────────────

export type ForgotPasswordResult = {
  expiresInMinutes?: number;
  resendAfterSeconds?: number;
};

export type ForgotPasswordVerifyResult = {
  resetToken: string;
  expiresInMinutes?: number;
};

export type ForgotPasswordData = {
  email?: string;
};

export type ForgotPasswordActions = {
  requestOtp?: (p: {
    email: string;
  }) => ForgotPasswordResult | void | Promise<ForgotPasswordResult | void>;
  verifyOtp?: (p: {
    email: string;
    otp: string;
  }) =>
    | ForgotPasswordVerifyResult
    | void
    | Promise<ForgotPasswordVerifyResult | void>;
  completeReset?: (p: {
    resetToken: string;
    newPassword: string;
  }) => void | Promise<void>;
  back?: () => void;
  openSignIn?: () => void;
  contactSupport?: () => void;
};

type Props = {
  data?: ForgotPasswordData;
  on?: ForgotPasswordActions;
};

// ─── Palette (ShopAI Monochrome Studio + Semantic Emerald) ──────────────────

function usePalette() {
  const dark = useColorScheme() === 'dark';
  const t = dark ? Colors.dark : Colors.light;
  return {
    dark,
    bg: t.canvas,
    fg: t.ink,
    muted: t.inkSecondary,
    faint: t.inkTertiary,
    field: t.surface,
    subtle: t.surfaceSubtle,
    border: t.border,
    accent: t.ctaBg,
    onAccent: t.ctaText,
    error: t.crimson,
    link: t.ink,
    ok: t.emerald,
    off: t.surfaceMuted,
    offText: t.inkTertiary,
    // Illustration tokens (Royal Violet & Soft Lavender)
    disc: dark ? '#261B47' : '#E6DDFC',
    ring: dark ? '#9E83F0' : '#6A44D4',
    shackle: dark ? '#CFC2F9' : '#5B38B8',
    lockGrad: dark
      ? (['#6A44D4', '#4B2A9E', '#301A6C'] as const)
      : (['#6A44D4', '#48289C', '#2A185E'] as const),
    glowColor: dark ? '#8B66EB' : '#9E83F0',
    glowOpacity: dark ? 0.3 : 0.22,
    ripple: t.emerald,
  };
}

// ─── Shake & Tap helpers ────────────────────────────────────────────────────

function useShake() {
  const x = useSharedValue(0);
  const style = useAnimatedStyle(() => ({
    transform: [{ translateX: x.value }],
  }));
  const shake = () => {
    x.value = withSequence(
      withTiming(-8, { duration: 50 }),
      withTiming(8, { duration: 60 }),
      withTiming(-5, { duration: 60 }),
      withTiming(5, { duration: 60 }),
      withTiming(0, { duration: 50 }),
    );
  };
  return { style, shake };
}

function Tap({
  children,
  label,
  onPress,
  to = 0.92,
  disabled,
  hitSlop = 6,
  style,
  testID,
}: {
  children: ReactNode;
  label: string;
  onPress?: () => void;
  to?: number;
  disabled?: boolean;
  hitSlop?: number;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}) {
  const scale = useSharedValue(1);
  const pressed = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Pressable
      role="button"
      aria-label={label}
      aria-disabled={disabled || undefined}
      disabled={disabled}
      onPress={onPress}
      hitSlop={hitSlop}
      onPressIn={() => {
        scale.value = withSpring(to, TAP_SPRING);
      }}
      onPressOut={() => {
        scale.value = withSpring(1, TAP_SPRING);
      }}
      style={style}
      testID={testID}>
      <Animated.View style={pressed}>{children}</Animated.View>
    </Pressable>
  );
}

// ─── Illustration: rocking padlock morphing into a sealed, ticked envelope ──

const AnimatedPath = Animated.createAnimatedComponent(Path);

const STAGE = 168;
const LOCK = { w: 66, h: 54, r: 17 };
const MAIL = { w: 94, h: 66, r: 15 };
const LOCK_DROP = 13;
const TICK_LEN = 14;
const GLOW = 360;
const DISC = 136;

function Halo({
  size,
  delay,
  opacity,
}: {
  size: number;
  delay: number;
  opacity: number;
}) {
  const c = usePalette();
  const t = useSharedValue(0);
  useEffect(() => {
    t.value = withDelay(
      delay,
      withRepeat(
        withTiming(1, { duration: 2400, easing: Easing.inOut(Easing.sin) }),
        -1,
        true,
      ),
    );
  }, [delay, t]);

  const style = useAnimatedStyle(() => ({
    opacity: interpolate(t.value, [0, 1], [opacity, opacity * 0.35]),
    transform: [{ scale: interpolate(t.value, [0, 1], [1, 1.07]) }],
  }));
  const offset = (STAGE - size) / 2;

  return (
    <Animated.View
      style={[
        styles.halo,
        {
          left: offset,
          top: offset,
          width: size,
          height: size,
          borderRadius: size / 2,
          borderColor: c.ring,
        },
        style,
      ]}
    />
  );
}

function Illustration({ sent, pulse }: { sent: boolean; pulse: number }) {
  const c = usePalette();
  const rock = useSharedValue(-1);
  const open = useSharedValue(0);
  const morph = useSharedValue(0);
  const badge = useSharedValue(0);
  const tick = useSharedValue(0);
  const ripple = useSharedValue(0);

  useEffect(() => {
    rock.value = withRepeat(
      withTiming(1, { duration: 1900, easing: Easing.inOut(Easing.sin) }),
      -1,
      true,
    );
  }, [rock]);

  useEffect(() => {
    if (sent) {
      open.value = withTiming(1, {
        duration: 200,
        easing: Easing.out(Easing.back(2.5)),
      });
      morph.value = withDelay(
        170,
        withTiming(1, { duration: 460, easing: Easing.inOut(Easing.cubic) }),
      );
      badge.value = withDelay(
        540,
        withTiming(1, { duration: 320, easing: Easing.out(Easing.back(2.2)) }),
      );
      tick.value = withDelay(
        740,
        withTiming(1, { duration: 300, easing: Easing.out(Easing.cubic) }),
      );
      ripple.value = 0;
      ripple.value = withDelay(
        480,
        withTiming(1, { duration: 900, easing: Easing.out(Easing.cubic) }),
      );
    } else {
      tick.value = withTiming(0, { duration: 120 });
      badge.value = withTiming(0, { duration: 160 });
      morph.value = withDelay(
        80,
        withTiming(0, { duration: 380, easing: Easing.inOut(Easing.cubic) }),
      );
      open.value = withDelay(
        400,
        withTiming(0, { duration: 220, easing: Easing.out(Easing.back(2)) }),
      );
    }
  }, [sent, open, morph, badge, tick, ripple]);

  useEffect(() => {
    if (!pulse) return;
    badge.value = withSequence(
      withTiming(0.8, { duration: 110 }),
      withTiming(1, { duration: 300, easing: Easing.out(Easing.back(3)) }),
    );
    tick.value = 0;
    tick.value = withDelay(
      140,
      withTiming(1, { duration: 300, easing: Easing.out(Easing.cubic) }),
    );
    ripple.value = 0;
    ripple.value = withTiming(1, {
      duration: 900,
      easing: Easing.out(Easing.cubic),
    });
  }, [pulse, badge, tick, ripple]);

  const sway = useAnimatedStyle(() => ({
    transform: [
      { translateY: rock.value * 2.5 * morph.value },
      { rotate: `${rock.value * 4 * (1 - morph.value)}deg` },
    ],
  }));
  const body = useAnimatedStyle(() => ({
    width: interpolate(morph.value, [0, 1], [LOCK.w, MAIL.w]),
    height: interpolate(morph.value, [0, 1], [LOCK.h, MAIL.h]),
    borderRadius: interpolate(morph.value, [0, 1], [LOCK.r, MAIL.r]),
    transform: [{ translateY: interpolate(morph.value, [0, 1], [LOCK_DROP, 0]) }],
  }));
  const face = useAnimatedStyle(() => ({
    borderRadius: interpolate(morph.value, [0, 1], [LOCK.r, MAIL.r]),
  }));
  const shackle = useAnimatedStyle(() => ({
    opacity: interpolate(morph.value, [0.35, 0.75], [1, 0], Extrapolation.CLAMP),
    transform: [{ translateY: -7 * open.value + 40 * morph.value }],
  }));
  const keyhole = useAnimatedStyle(() => ({
    opacity: interpolate(morph.value, [0, 0.4], [1, 0], Extrapolation.CLAMP),
    transform: [
      { scale: interpolate(morph.value, [0, 0.4], [1, 0.6], Extrapolation.CLAMP) },
    ],
  }));
  const flap = useAnimatedStyle(() => ({
    opacity: interpolate(morph.value, [0.55, 1], [0, 1], Extrapolation.CLAMP),
    transform: [
      {
        translateY: interpolate(
          morph.value,
          [0.55, 1],
          [-6, 0],
          Extrapolation.CLAMP,
        ),
      },
    ],
  }));
  const badgeStyle = useAnimatedStyle(() => ({
    opacity: interpolate(badge.value, [0, 0.3], [0, 1], Extrapolation.CLAMP),
    transform: [{ scale: badge.value }],
  }));
  const tickProps = useAnimatedProps(() => ({
    strokeDashoffset: TICK_LEN * (1 - tick.value),
  }));
  const rippleStyle = useAnimatedStyle(() => ({
    opacity: interpolate(ripple.value, [0, 0.15, 1], [0, 0.55, 0]),
    transform: [{ scale: interpolate(ripple.value, [0, 1], [0.8, 1.55]) }],
  }));

  return (
    <View
      role="img"
      aria-label={
        sent
          ? 'An envelope with a tick: the reset link is on its way'
          : 'A closed padlock'
      }
      style={styles.stage}>
      <View pointerEvents="none" style={styles.glow}>
        <Svg width={GLOW} height={GLOW}>
          <Defs>
            <RadialGradient id="shopai-forgot-glow" cx="50%" cy="50%" r="50%">
              <Stop
                offset="0"
                stopColor={c.glowColor}
                stopOpacity={c.glowOpacity}
              />
              <Stop offset="1" stopColor={c.glowColor} stopOpacity={0} />
            </RadialGradient>
          </Defs>
          <Rect width={GLOW} height={GLOW} fill="url(#shopai-forgot-glow)" />
        </Svg>
      </View>

      <Halo size={204} delay={500} opacity={c.dark ? 0.2 : 0.14} />
      <Halo size={170} delay={0} opacity={c.dark ? 0.34 : 0.24} />
      <Animated.View
        style={[styles.disc, styles.ripple, { borderColor: c.ripple }, rippleStyle]}
      />
      <View style={[styles.disc, { backgroundColor: c.disc }]} />

      <Animated.View style={[StyleSheet.absoluteFill, styles.center, sway]}>
        <Animated.View style={[styles.shackle, shackle]}>
          <Svg width={46} height={40}>
            <Path
              d="M9 40 V21 a14 14 0 0 1 28 0 V40"
              stroke={c.shackle}
              strokeWidth={8.5}
              strokeLinecap="round"
              fill="none"
            />
          </Svg>
        </Animated.View>

        <Animated.View
          style={[c.dark ? styles.bodyDark : styles.bodyLight, body]}>
          <Animated.View style={[StyleSheet.absoluteFill, styles.face, face]}>
            <LinearGradient
              colors={c.lockGrad}
              start={{ x: 0.1, y: 0 }}
              end={{ x: 0.9, y: 1 }}
              style={StyleSheet.absoluteFill}
            />
            <Animated.View
              style={[StyleSheet.absoluteFill, styles.center, keyhole]}>
              <View style={styles.keyholeTop} />
              <View style={styles.keyholeSlot} />
            </Animated.View>
            <Animated.View
              style={[StyleSheet.absoluteFill, styles.center, flap]}>
              <Svg width={MAIL.w} height={MAIL.h}>
                <Path
                  d="M7 59 L34 38 M87 59 L60 38"
                  stroke="#FFFFFF"
                  strokeOpacity={0.38}
                  strokeWidth={2.5}
                  strokeLinecap="round"
                  fill="none"
                />
                <Path
                  d="M6 11 L42 38 Q47 41.5 52 38 L88 11"
                  stroke="#FFFFFF"
                  strokeOpacity={0.95}
                  strokeWidth={3}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  fill="none"
                />
              </Svg>
            </Animated.View>
          </Animated.View>
        </Animated.View>

        <Animated.View
          style={[
            styles.badge,
            { backgroundColor: c.ok, borderColor: c.disc },
            badgeStyle,
          ]}>
          <Svg width={18} height={18} viewBox="0 0 16 16">
            <AnimatedPath
              d="M3.4 8.4 6.6 11.5 12.6 4.9"
              stroke="#FFFFFF"
              strokeWidth={2.2}
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeDasharray={`${TICK_LEN} ${TICK_LEN * 2}`}
              animatedProps={tickProps}
              fill="none"
            />
          </Svg>
        </Animated.View>
      </Animated.View>
    </View>
  );
}

// ─── Floating-label email field ─────────────────────────────────────────────

type FieldProps = {
  label: string;
  value: string;
  onChangeText: (v: string) => void;
  error?: string | null;
  nudge?: number;
  valid?: boolean;
  inputRef?: Ref<ComponentRef<typeof TextInput>>;
  onFocusChange?: (focused: boolean) => void;
} & Omit<TextInputProps, 'value' | 'onChangeText' | 'onFocus' | 'onBlur'>;

function FloatingField({
  label,
  value,
  onChangeText,
  error,
  nudge = 0,
  valid,
  inputRef,
  onFocusChange,
  ...input
}: FieldProps) {
  const c = usePalette();
  const [focused, setFocused] = useState(false);
  const lift = useSharedValue(value ? 1 : 0);
  const ring = useSharedValue(0);
  const { style: shakeStyle, shake } = useShake();

  useEffect(() => {
    lift.value = withTiming(focused || value ? 1 : 0, {
      duration: 180,
      easing: Easing.out(Easing.cubic),
    });
    ring.value = withTiming(focused ? 1 : 0, { duration: 180 });
  }, [focused, value, lift, ring]);

  useEffect(() => {
    if (error) shake();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [error, nudge]);

  const labelStyle = useAnimatedStyle(() => ({
    transform: [
      { translateY: interpolate(lift.value, [0, 1], [0, -11]) },
      { scale: interpolate(lift.value, [0, 1], [1, 0.8]) },
    ],
  }));
  const boxStyle = useAnimatedStyle(() => ({
    borderColor: error
      ? c.error
      : interpolateColor(ring.value, [0, 1], [c.border, c.fg]),
    shadowOpacity: ring.value * 0.14,
  }));

  const setFocus = (next: boolean) => {
    setFocused(next);
    onFocusChange?.(next);
  };

  return (
    <Animated.View style={shakeStyle}>
      <Animated.View
        style={[
          styles.field,
          { backgroundColor: c.field, shadowColor: c.fg },
          boxStyle,
        ]}>
        <View style={styles.fieldBody}>
          <Animated.Text
            pointerEvents="none"
            style={[
              styles.fieldLabel,
              { color: error ? c.error : focused ? c.fg : c.muted },
              labelStyle,
            ]}>
            {label}
          </Animated.Text>
          <TextInput
            ref={inputRef}
            {...input}
            value={value}
            onChangeText={onChangeText}
            onFocus={() => setFocus(true)}
            onBlur={() => setFocus(false)}
            aria-label={label}
            aria-invalid={!!error}
            placeholderTextColor={c.faint}
            selectionColor={c.fg}
            style={[
              styles.fieldInput,
              { color: c.fg },
              Platform.OS === 'web' ? ({ outlineStyle: 'none' } as object) : null,
            ]}
          />
        </View>
        {valid ? (
          <Animated.View
            entering={ZoomIn.duration(220)}
            style={[styles.validTick, { backgroundColor: c.ok }]}>
            <Check size={13} color="#FFFFFF" strokeWidth={3} />
          </Animated.View>
        ) : null}
      </Animated.View>
      {error ? (
        <Animated.Text
          entering={FadeInDown.duration(180)}
          role="alert"
          style={[styles.fieldError, { color: c.error }]}>
          {error}
        </Animated.Text>
      ) : null}
    </Animated.View>
  );
}

// ─── Primary button: locked, ready, spinning ────────────────────────────────

function Spinner({ color }: { color: string }) {
  const r = useSharedValue(0);
  useEffect(() => {
    r.value = withRepeat(
      withTiming(360, { duration: 800, easing: Easing.linear }),
      -1,
    );
  }, [r]);
  const style = useAnimatedStyle(() => ({
    transform: [{ rotate: `${r.value}deg` }],
  }));
  return (
    <Animated.View
      style={[
        styles.spinner,
        {
          borderColor:
            color === '#FFFFFF'
              ? 'rgba(255,255,255,0.3)'
              : 'rgba(26,15,56,0.28)',
          borderTopColor: color,
        },
        style,
      ]}
    />
  );
}

function PrimaryButton({
  label,
  icon,
  busy = false,
  ready = true,
  onPress,
  testID,
}: {
  label: string;
  icon: ReactNode;
  busy?: boolean;
  ready?: boolean;
  onPress?: () => void;
  testID?: string;
}) {
  const c = usePalette();
  const on = useSharedValue(ready ? 1 : 0);
  const scale = useSharedValue(1);
  const first = useRef(true);

  useEffect(() => {
    on.value = withTiming(ready ? 1 : 0, {
      duration: 320,
      easing: Easing.out(Easing.cubic),
    });
    if (first.current) {
      first.current = false;
      return;
    }
    if (ready) {
      scale.value = withSequence(
        withTiming(1.035, { duration: 150, easing: Easing.out(Easing.quad) }),
        withTiming(1, { duration: 280, easing: Easing.out(Easing.back(2)) }),
      );
    }
  }, [ready, on, scale]);

  const box = useAnimatedStyle(() => ({
    backgroundColor: interpolateColor(on.value, [0, 1], [c.off, c.accent]),
    shadowOpacity: 0.24 * on.value,
    transform: [{ scale: scale.value }],
  }));
  const text = useAnimatedStyle(() => ({
    color: interpolateColor(on.value, [0, 1], [c.offText, c.onAccent]),
  }));
  const arrow = useAnimatedStyle(() => ({
    width: on.value * 26,
    opacity: on.value,
  }));

  return (
    <Pressable
      role="button"
      aria-label={label}
      aria-busy={busy}
      disabled={busy}
      onPress={onPress}
      testID={testID}
      onPressIn={() => {
        if (ready) scale.value = withSpring(0.97, SPRING);
      }}
      onPressOut={() => {
        if (ready) scale.value = withSpring(1, SPRING);
      }}>
      <Animated.View style={[styles.primary, box]}>
        {busy ? (
          <Spinner color={c.onAccent} />
        ) : (
          <Animated.View
            entering={FadeIn.duration(150)}
            style={styles.primaryContent}>
            <Animated.Text style={[styles.primaryLabel, text]}>
              {label}
            </Animated.Text>
            <Animated.View style={[styles.primaryArrow, arrow]}>
              {icon}
            </Animated.View>
          </Animated.View>
        )}
      </Animated.View>
    </Pressable>
  );
}

// ─── Resend countdown: draining SVG dial -> tappable link -> "Sent again" ───

const AnimatedCircle = Animated.createAnimatedComponent(Circle);
const DIAL = 18;
const DIAL_R = 7;
const DIAL_LEN = 2 * Math.PI * DIAL_R;

function Dial({ left, total }: { left: number; total: number }) {
  const c = usePalette();
  const t = useSharedValue(total > 0 ? left / total : 0);
  useEffect(() => {
    t.value = withTiming(0, { duration: left * 1000, easing: Easing.linear });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const arc = useAnimatedProps(() => ({
    strokeDashoffset: DIAL_LEN * (1 - t.value),
  }));
  return (
    <Svg width={DIAL} height={DIAL} style={styles.dial}>
      <Circle
        cx={DIAL / 2}
        cy={DIAL / 2}
        r={DIAL_R}
        stroke={c.border}
        strokeWidth={2}
        fill="none"
      />
      <AnimatedCircle
        cx={DIAL / 2}
        cy={DIAL / 2}
        r={DIAL_R}
        stroke={c.fg}
        strokeWidth={2}
        strokeLinecap="round"
        strokeDasharray={`${DIAL_LEN} ${DIAL_LEN * 2}`}
        animatedProps={arc}
        fill="none"
      />
    </Svg>
  );
}

function ResendRow({
  left,
  total,
  again,
  onResend,
}: {
  left: number;
  total: number;
  again: boolean;
  onResend: () => void;
}) {
  const c = usePalette();
  return (
    <View aria-live="polite" style={styles.resend}>
      {again ? (
        <Animated.View
          key="again"
          entering={FadeIn.duration(200)}
          style={styles.resendRow}>
          <Animated.View
            entering={ZoomIn.duration(260)}
            style={[styles.resendTick, { backgroundColor: c.ok }]}>
            <Check size={11} color="#FFFFFF" strokeWidth={3.5} />
          </Animated.View>
          <Text style={[styles.resendAction, { color: c.ok }]}>Sent again</Text>
        </Animated.View>
      ) : left > 0 ? (
        <Animated.View
          key="wait"
          entering={FadeIn.duration(200)}
          style={styles.resendRow}>
          <Dial left={left} total={total} />
          <Text style={[styles.resendWait, { color: c.muted }]}>
            Resend in{' '}
            <Text style={[styles.strong, { color: c.fg }, TABULAR]}>
              {clock(left)}
            </Text>
          </Text>
        </Animated.View>
      ) : (
        <Animated.View key="ready" entering={FadeIn.duration(200)}>
          <Tap label="Resend code" to={0.96} onPress={onResend}>
            <View style={[styles.resendRow, styles.resendButton]}>
              <RotateCw size={15} color={c.fg} strokeWidth={2.4} />
              <Text style={[styles.resendAction, { color: c.fg }]}>
                Resend code
              </Text>
            </View>
          </Tap>
        </Animated.View>
      )}
    </View>
  );
}

// ─── Screen ─────────────────────────────────────────────────────────────────

type Step = 'request' | 'otp' | 'password' | 'done';

const STEP_ORDER: Record<Step, number> = {
  request: 0,
  otp: 1,
  password: 2,
  done: 3,
};

export default function ForgotPasswordScreen({ data, on = {} }: Props) {
  const c = usePalette();
  const insets = useSafeAreaInsets();
  const [email, setEmail] = useState(data?.email ?? '');
  const [otp, setOtp] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [resetToken, setResetToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nudge, setNudge] = useState(0);
  const [busy, setBusy] = useState(false);
  const [art, setArt] = useState<Step>('request');
  const [step, setStep] = useState<Step>('request');
  const [left, setLeft] = useState(RESEND_SECONDS);
  const [resendTotal, setResendTotal] = useState(RESEND_SECONDS);
  const [again, setAgain] = useState(false);
  const [pulse, setPulse] = useState(0);
  const [resendError, setResendError] = useState<string | null>(null);
  const [expiresMinutes, setExpiresMinutes] = useState(OTP_MINUTES);
  const inputRef = useRef<ComponentRef<typeof TextInput>>(null);
  const otpRef = useRef<ComponentRef<typeof TextInput>>(null);
  const passwordRef = useRef<ComponentRef<typeof TextInput>>(null);
  const confirmRef = useRef<ComponentRef<typeof TextInput>>(null);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const fade = useSharedValue(1);
  const shift = useSharedValue(0);
  const swap = useAnimatedStyle(() => ({
    opacity: fade.value,
    transform: [{ translateX: shift.value }],
  }));

  const later = (fn: () => void, ms: number) =>
    timers.current.push(setTimeout(fn, ms));
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  useEffect(() => {
    if (step !== 'otp' || left <= 0) return;
    const id = setTimeout(() => setLeft((l) => l - 1), 1000);
    return () => clearTimeout(id);
  }, [step, left]);

  const emailValid = EMAIL_RE.test(email.trim());
  const otpValid = /^\d{6}$/.test(otp.trim());

  const go = (next: Step, countdown?: number) => {
    const dir = STEP_ORDER[next] >= STEP_ORDER[step] ? 1 : -1;
    setArt(next);
    fade.value = withTiming(0, { duration: 160 });
    shift.value = withTiming(-18 * dir, {
      duration: 160,
      easing: Easing.in(Easing.quad),
    });
    later(() => {
      setStep(next);
      setBusy(false);
      setAgain(false);
      setResendError(null);
      setError(null);
      if (countdown !== undefined) {
        setResendTotal(Math.max(countdown, 1));
        setLeft(countdown);
      }
      shift.value = 18 * dir;
      shift.value = withTiming(0, {
        duration: 360,
        easing: Easing.out(Easing.cubic),
      });
      fade.value = withTiming(1, { duration: 300 });
      later(() => {
        if (next === 'request') inputRef.current?.focus();
        if (next === 'otp') otpRef.current?.focus();
        if (next === 'password') passwordRef.current?.focus();
      }, 380);
    }, 170);
  };

  const applyResult = (res: ForgotPasswordResult | void) => {
    if (res?.expiresInMinutes) setExpiresMinutes(res.expiresInMinutes);
  };

  const submitEmail = () => {
    if (!emailValid) {
      setError(
        email.trim()
          ? 'Enter a valid email, like name@example.com.'
          : 'Enter your email address.',
      );
      setNudge((n) => n + 1);
      return;
    }
    setError(null);
    setBusy(true);
    inputRef.current?.blur();
    Promise.resolve(on.requestOtp?.({ email: email.trim() })).then(
      (res) => {
        applyResult(res);
        go('otp', res?.resendAfterSeconds ?? RESEND_SECONDS);
      },
      (e) => {
        setBusy(false);
        setError(messageOf(e));
        setNudge((n) => n + 1);
      },
    );
  };

  const submitOtp = () => {
    if (!otpValid) {
      setError('Enter the 6-digit code from your email.');
      return;
    }
    setError(null);
    setBusy(true);
    otpRef.current?.blur();
    Promise.resolve(
      on.verifyOtp?.({ email: email.trim(), otp: otp.trim() }),
    ).then(
      (res) => {
        if (!res?.resetToken) {
          setBusy(false);
          setError(
            'Could not verify that code. Request a new code and try again.',
          );
          return;
        }
        setResetToken(res.resetToken);
        if (res.expiresInMinutes) setExpiresMinutes(res.expiresInMinutes);
        go('password');
      },
      (e) => {
        setBusy(false);
        setError(messageOf(e));
      },
    );
  };

  const submitPassword = () => {
    if (!resetToken) {
      setError('Verify your reset code again before choosing a password.');
      return;
    }
    if (password.length < 8) {
      setError('Choose a new password with at least 8 characters.');
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    setError(null);
    setBusy(true);
    confirmRef.current?.blur();
    Promise.resolve(
      on.completeReset?.({ resetToken, newPassword: password }),
    ).then(
      () => {
        setPassword('');
        setConfirm('');
        go('done');
      },
      (e) => {
        setBusy(false);
        setError(messageOf(e));
      },
    );
  };

  const resend = () => {
    if (busy) return;
    setResendError(null);
    Promise.resolve(on.requestOtp?.({ email: email.trim() })).then(
      (res) => {
        applyResult(res);
        const next = res?.resendAfterSeconds ?? RESEND_SECONDS;
        setResendTotal(Math.max(next, 1));
        setLeft(next);
        setOtp('');
        setError(null);
        setAgain(true);
        setPulse((p) => p + 1);
        later(() => setAgain(false), 2200);
      },
      (e) => setResendError(messageOf(e)),
    );
  };

  const handleBack = () => {
    if (step === 'request') {
      on.back?.();
      return;
    }
    if (step === 'otp') {
      setOtp('');
      setError(null);
      go('request');
      return;
    }
    if (step === 'password') {
      setPassword('');
      setConfirm('');
      setError(null);
      go('otp', left);
      return;
    }
    on.openSignIn?.();
  };

  const handleContactSupport = () => {
    if (on.contactSupport) {
      on.contactSupport();
    } else {
      void Linking.openURL(
        'mailto:support@shopai.ma?subject=ShopAI%20Password%20Reset%20Help',
      ).catch(() => {});
    }
  };

  const enter = (i: number) => FadeInDown.delay(40 + i * 60).duration(420);

  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={[styles.screen, { backgroundColor: c.bg }]}>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        contentContainerStyle={[
          styles.scrollContent,
          {
            paddingTop: insets.top + 8,
            paddingBottom: insets.bottom + 14,
          },
        ]}>
        <View style={styles.column}>
          <Animated.View entering={FadeIn.duration(420)} style={styles.art}>
            <Illustration sent={art !== 'request'} pulse={pulse} />
          </Animated.View>

          <Animated.View entering={enter(0)} style={styles.backSlot}>
            <Tap label="Back" to={0.9} onPress={handleBack} testID="back">
              <View
                style={[
                  styles.back,
                  { backgroundColor: c.field, borderColor: c.border },
                ]}>
                <ChevronLeft
                  size={22}
                  color={c.fg}
                  strokeWidth={2.2}
                  style={styles.backIcon}
                />
              </View>
            </Tap>
          </Animated.View>

          <Animated.View entering={enter(1)} style={styles.body}>
            <Animated.View style={swap}>
              {step === 'request' ? (
                <View>
                  <Text role="heading" style={[styles.title, { color: c.fg }]}>
                    Forgot your password?
                  </Text>
                  <Text style={[styles.subtitle, { color: c.muted }]}>
                    Enter your email and we&apos;ll send a 6-digit reset code.
                  </Text>

                  <View style={styles.fieldSlot}>
                    <FloatingField
                      inputRef={inputRef}
                      label="Email"
                      value={email}
                      onChangeText={(v) => {
                        setEmail(v);
                        if (error) setError(null);
                      }}
                      onFocusChange={(focused) =>
                        !focused &&
                        !busy &&
                        setError(
                          email.trim() && !emailValid
                            ? 'Enter a valid email, like name@example.com.'
                            : null,
                        )
                      }
                      valid={emailValid}
                      error={error}
                      nudge={nudge}
                      keyboardType="email-address"
                      autoCapitalize="none"
                      autoCorrect={false}
                      autoComplete="email"
                      textContentType="emailAddress"
                      returnKeyType="send"
                      onSubmitEditing={submitEmail}
                    />
                  </View>

                  <View style={styles.sendSlot}>
                    <PrimaryButton
                      label="Send reset code"
                      icon={
                        <ArrowRight
                          size={18}
                          color={c.onAccent}
                          strokeWidth={2.4}
                        />
                      }
                      busy={busy}
                      ready={emailValid}
                      onPress={submitEmail}
                      testID="sendOtp"
                    />
                  </View>
                </View>
              ) : step === 'otp' ? (
                <View>
                  <Text role="heading" style={[styles.title, { color: c.fg }]}>
                    Check your inbox
                  </Text>
                  <Text style={[styles.subtitle, { color: c.muted }]}>
                    We sent a 6-digit code to{' '}
                    <Text style={[styles.strong, { color: c.fg }]}>
                      {maskEmail(email)}
                    </Text>
                    {`\nIt expires in ${expiresMinutes} minutes.`}
                  </Text>

                  <View style={styles.fieldSlot}>
                    <FloatingField
                      inputRef={otpRef}
                      label="6-digit code"
                      value={otp}
                      onChangeText={(v) => {
                        setOtp(v.replace(/\D/g, '').slice(0, 6));
                        if (error) setError(null);
                      }}
                      valid={otpValid}
                      keyboardType="number-pad"
                      autoComplete="one-time-code"
                      textContentType="oneTimeCode"
                      returnKeyType="done"
                      maxLength={6}
                      onSubmitEditing={submitOtp}
                    />
                  </View>

                  {error ? (
                    <Animated.Text
                      entering={FadeInDown.duration(180)}
                      role="alert"
                      style={[
                        styles.resendError,
                        styles.formError,
                        { color: c.error },
                      ]}>
                      {error}
                    </Animated.Text>
                  ) : null}

                  <View style={styles.sendSlot}>
                    <PrimaryButton
                      label="Verify code"
                      icon={
                        <ArrowRight
                          size={18}
                          color={c.onAccent}
                          strokeWidth={2.4}
                        />
                      }
                      busy={busy}
                      ready={otpValid}
                      onPress={submitOtp}
                      testID="verifyOtp"
                    />
                  </View>

                  <View style={styles.resendSlot}>
                    <ResendRow
                      left={left}
                      total={resendTotal}
                      again={again}
                      onResend={resend}
                    />
                    {resendError ? (
                      <Animated.Text
                        entering={FadeInDown.duration(180)}
                        role="alert"
                        style={[styles.resendError, { color: c.error }]}>
                        {resendError}
                      </Animated.Text>
                    ) : null}
                  </View>

                  <Pressable
                    role="button"
                    aria-label="Use a different email"
                    onPress={() => {
                      setOtp('');
                      setError(null);
                      go('request');
                    }}
                    hitSlop={4}
                    style={styles.differentEmail}>
                    <Text style={[styles.resendAction, { color: c.fg }]}>
                      Use a different email
                    </Text>
                  </Pressable>
                </View>
              ) : step === 'password' ? (
                <View>
                  <Text role="heading" style={[styles.title, { color: c.fg }]}>
                    Set a new password
                  </Text>
                  <Text style={[styles.subtitle, { color: c.muted }]}>
                    Choose a strong password of at least 8 characters for your
                    ShopAI account.
                  </Text>

                  <View style={styles.fieldSlot}>
                    <FloatingField
                      inputRef={passwordRef}
                      label="New password"
                      value={password}
                      onChangeText={(v) => {
                        setPassword(v);
                        if (error) setError(null);
                      }}
                      valid={password.length >= 8}
                      secureTextEntry
                      autoCapitalize="none"
                      autoCorrect={false}
                      autoComplete="new-password"
                      textContentType="newPassword"
                      returnKeyType="next"
                      onSubmitEditing={() => confirmRef.current?.focus()}
                    />
                  </View>

                  <View style={styles.passwordFieldSlot}>
                    <FloatingField
                      inputRef={confirmRef}
                      label="Confirm password"
                      value={confirm}
                      onChangeText={(v) => {
                        setConfirm(v);
                        if (error) setError(null);
                      }}
                      valid={confirm.length > 0 && confirm === password}
                      secureTextEntry
                      autoCapitalize="none"
                      autoCorrect={false}
                      autoComplete="new-password"
                      textContentType="newPassword"
                      returnKeyType="done"
                      onSubmitEditing={submitPassword}
                    />
                  </View>

                  {error ? (
                    <Animated.Text
                      entering={FadeInDown.duration(180)}
                      role="alert"
                      style={[
                        styles.resendError,
                        styles.formError,
                        { color: c.error },
                      ]}>
                      {error}
                    </Animated.Text>
                  ) : null}

                  <View style={styles.sendSlot}>
                    <PrimaryButton
                      label="Update password"
                      icon={
                        <ArrowRight
                          size={18}
                          color={c.onAccent}
                          strokeWidth={2.4}
                        />
                      }
                      busy={busy}
                      ready={password.length >= 8 && password === confirm}
                      onPress={submitPassword}
                      testID="submitPassword"
                    />
                  </View>

                  <Pressable
                    role="button"
                    aria-label="Use a different code"
                    onPress={() => {
                      setPassword('');
                      setConfirm('');
                      setError(null);
                      go('otp', left);
                    }}
                    hitSlop={4}
                    style={styles.differentEmail}>
                    <Text style={[styles.resendAction, { color: c.fg }]}>
                      Use a different code
                    </Text>
                  </Pressable>
                </View>
              ) : (
                <View>
                  <Text role="heading" style={[styles.title, { color: c.fg }]}>
                    Password updated
                  </Text>
                  <Text style={[styles.subtitle, { color: c.muted }]}>
                    Your ShopAI password has been reset. You can now sign in
                    with your new password.
                  </Text>

                  <View style={styles.openSlot}>
                    <PrimaryButton
                      label="Continue to sign in"
                      icon={
                        <ArrowRight
                          size={18}
                          color={c.onAccent}
                          strokeWidth={2.4}
                        />
                      }
                      onPress={on.openSignIn}
                      testID="continueToSignIn"
                    />
                  </View>
                </View>
              )}
            </Animated.View>
          </Animated.View>

          <View style={styles.spacer} />

          <Animated.View entering={enter(2)}>
            <Tap
              label="Contact support"
              to={0.98}
              onPress={handleContactSupport}>
              <View
                style={[
                  styles.support,
                  { borderColor: c.border, backgroundColor: c.field },
                ]}>
                <View style={[styles.supportIcon, { backgroundColor: c.disc }]}>
                  <LifeBuoy size={17} color={c.fg} strokeWidth={2.2} />
                </View>
                <Text style={[styles.supportHint, { color: c.muted }]}>
                  Still stuck?
                </Text>
                <Text style={[styles.resendAction, { color: c.fg }]}>
                  Contact support
                </Text>
                <ChevronRight
                  size={16}
                  color={c.faint}
                  strokeWidth={2.4}
                  style={styles.supportChevron}
                />
              </View>
            </Tap>

            <Pressable
              role="link"
              aria-label="Back to sign in"
              onPress={on.openSignIn}
              hitSlop={4}
              style={styles.signIn}
              testID="openSignIn">
              <ArrowLeft size={16} color={c.fg} strokeWidth={2.4} />
              <Text style={[styles.signInLabel, { color: c.fg }]}>
                Back to sign in
              </Text>
            </Pressable>
          </Animated.View>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

// ─── Styles ─────────────────────────────────────────────────────────────────

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: {
    flexGrow: 1,
    alignItems: 'center',
    paddingHorizontal: 24,
  },
  column: {
    width: '100%',
    maxWidth: 500,
    flexGrow: 1,
    position: 'relative',
  },
  art: { marginTop: 44 + 34 },
  backSlot: {
    position: 'absolute',
    left: 0,
    top: 0,
    height: 44,
    justifyContent: 'center',
  },
  back: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  backIcon: { marginLeft: -2 },
  body: { marginTop: 32 },
  title: {
    fontSize: 28,
    lineHeight: 34,
    fontWeight: '700',
    letterSpacing: -0.7,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  subtitle: {
    marginTop: 8,
    fontSize: 15.5,
    lineHeight: 22,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  strong: { fontWeight: '600', fontFamily: Fonts.sans },
  fieldSlot: { marginTop: 28 },
  passwordFieldSlot: { marginTop: 12 },
  formError: { marginTop: 12 },
  sendSlot: { marginTop: 14 },
  openSlot: { marginTop: 26 },
  resendSlot: { marginTop: 12 },
  differentEmail: {
    alignSelf: 'center',
    height: 40,
    paddingHorizontal: 10,
    justifyContent: 'center',
  },
  spacer: { flex: 1, minHeight: 24 },

  // Illustration
  stage: { width: STAGE, height: STAGE, alignSelf: 'center' },
  glow: {
    position: 'absolute',
    left: (STAGE - GLOW) / 2,
    top: (STAGE - GLOW) / 2,
  },
  halo: { position: 'absolute', borderWidth: 1.5 },
  disc: {
    position: 'absolute',
    left: (STAGE - DISC) / 2,
    top: (STAGE - DISC) / 2,
    width: DISC,
    height: DISC,
    borderRadius: DISC / 2,
  },
  ripple: { borderWidth: 2 },
  center: { alignItems: 'center', justifyContent: 'center' },
  shackle: { position: 'absolute', left: (STAGE - 46) / 2, top: 41 },
  bodyLight: {
    backgroundColor: '#2A185E',
    ...Platform.select({
      ios: {
        shadowColor: '#2A185E',
        shadowOpacity: 0.28,
        shadowRadius: 18,
        shadowOffset: { width: 0, height: 10 },
      },
      android: { elevation: 7 },
      web: { boxShadow: '0 10px 24px rgba(42,24,94,0.26)' } as ViewStyle,
      default: {},
    }),
  },
  bodyDark: {
    backgroundColor: '#3B247C',
    ...Platform.select({
      ios: {
        shadowColor: '#120C24',
        shadowOpacity: 0.55,
        shadowRadius: 18,
        shadowOffset: { width: 0, height: 10 },
      },
      android: { elevation: 7 },
      web: { boxShadow: '0 10px 28px rgba(18,12,36,0.55)' } as ViewStyle,
      default: {},
    }),
  },
  face: {
    overflow: 'hidden',
    borderTopWidth: 1,
    borderTopColor: 'rgba(255,255,255,0.22)',
  },
  keyholeTop: {
    width: 13,
    height: 13,
    borderRadius: 6.5,
    backgroundColor: '#FFFFFF',
  },
  keyholeSlot: {
    width: 5,
    height: 11,
    borderRadius: 2.5,
    backgroundColor: '#FFFFFF',
    marginTop: -3,
  },
  badge: {
    position: 'absolute',
    left: 107,
    top: 93,
    width: 38,
    height: 38,
    borderRadius: 19,
    borderWidth: 3.5,
    alignItems: 'center',
    justifyContent: 'center',
  },

  // Field
  field: {
    height: 58,
    borderRadius: Radii.md,
    borderWidth: 1.5,
    paddingHorizontal: 16,
    flexDirection: 'row',
    alignItems: 'center',
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 0 },
  },
  fieldBody: { flex: 1, height: '100%', justifyContent: 'center' },
  fieldLabel: {
    position: 'absolute',
    left: 0,
    fontSize: 16,
    fontFamily: Fonts.sans,
    transformOrigin: 'left center',
  },
  fieldInput: {
    paddingTop: 18,
    height: '100%',
    fontSize: 16,
    fontFamily: Fonts.sans,
  },
  validTick: {
    width: 22,
    height: 22,
    borderRadius: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  fieldError: {
    fontSize: 13,
    marginTop: 6,
    marginLeft: 4,
    fontFamily: Fonts.sans,
  },

  // Primary button
  spinner: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 2.5,
  },
  primary: {
    height: 56,
    borderRadius: Radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    shadowColor: '#2A185E',
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 8 },
  },
  primaryContent: { flexDirection: 'row', alignItems: 'center' },
  primaryLabel: { fontSize: 16, fontWeight: '600', fontFamily: Fonts.sans },
  primaryArrow: { height: 18, overflow: 'hidden', alignItems: 'flex-end' },

  // Resend
  dial: { transform: [{ rotate: '-90deg' }] },
  resend: { height: 40, alignItems: 'center', justifyContent: 'center' },
  resendRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  resendButton: { height: 40, paddingHorizontal: 10 },
  resendTick: {
    width: 18,
    height: 18,
    borderRadius: 9,
    alignItems: 'center',
    justifyContent: 'center',
  },
  resendAction: { fontSize: 15, fontWeight: '600', fontFamily: Fonts.sans },
  resendWait: { fontSize: 15, fontFamily: Fonts.sans },
  resendError: { fontSize: 13, textAlign: 'center', fontFamily: Fonts.sans },

  // Quiet exits
  support: {
    height: 54,
    borderRadius: Radii.md,
    borderWidth: 1,
    flexDirection: 'row',
    alignItems: 'center',
    paddingLeft: 12,
    paddingRight: 14,
    gap: 12,
  },
  supportIcon: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  supportHint: { flex: 1, fontSize: 15, fontFamily: Fonts.sans },
  supportChevron: { marginLeft: -6 },
  signIn: {
    alignSelf: 'center',
    marginTop: 6,
    height: 44,
    paddingHorizontal: 10,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  signInLabel: { fontSize: 15, fontWeight: '700', fontFamily: Fonts.sans },
});
