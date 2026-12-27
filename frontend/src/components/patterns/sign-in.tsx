import {
  ArrowRight,
  Check,
  Compass,
  Eye,
  EyeOff,
  Fingerprint,
  KeyRound,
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
  FadeIn,
  FadeInDown,
  ZoomIn,
  interpolate,
  interpolateColor,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Defs, Path, RadialGradient, Rect, Stop } from 'react-native-svg';

import { Colors, Fonts, Radii } from '@/constants/theme';
import { useColorScheme } from '@/hooks/use-color-scheme';
import { AnimatedThemeToggler } from '@/components/ui/animated-theme-toggler';

// ─── Brand (ShopAI Monochrome Studio + Semantic tokens) ─────────────────────

const SPRING = { damping: 16, stiffness: 200, mass: 0.7 };
const TAP_SPRING = { damping: 18, stiffness: 260, mass: 0.7 };
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function usePalette() {
  const dark = useColorScheme() === 'dark';
  const t = dark ? Colors.dark : Colors.light;
  return {
    dark,
    bg: t.canvas,
    fg: t.ink,
    sub: t.inkSecondary,
    muted: t.inkSecondary,
    faint: t.inkTertiary,
    field: t.surface,
    subtle: t.surfaceSubtle,
    border: t.border,
    accent: t.ctaBg,
    onAccent: t.ctaText,
    success: t.emerald,
    error: t.crimson,
    bloomPrimary: dark ? '#6E46D9' : '#B59AF8',
    bloomSecondary: dark ? '#9A7BEF' : '#D4C2FC',
  };
}

// ─── Contract ───────────────────────────────────────────────────────────────

export type SignInData = {
  email?: string;
};

export type SignInActions = {
  signIn?: (p: { email: string; password: string }) => void | Promise<void>;
  forgotPassword?: (email: string) => void;
  signUp?: () => void;
  openTour?: () => void;
  socialSignIn?: (
    provider: 'Apple' | 'Google' | 'Passkey',
  ) => void | Promise<void>;
  biometricUnlock?: () => void | Promise<void>;
};

type Props = {
  data?: SignInData;
  on?: SignInActions;
  biometricLabel?: string;
  canBiometricUnlock?: boolean;
  biometricAvailable?: boolean;
  biometricEnrolled?: boolean;
};

function messageOf(error: unknown): string {
  return error instanceof Error
    ? error.message
    : typeof error === 'string'
      ? error
      : 'Something went wrong. Try again.';
}

// ─── Background: two soft studio blooms drifting behind the brand mark ──────

function Bloom({
  id,
  color,
  size,
  from,
  to,
  duration,
  opacity,
}: {
  id: string;
  color: string;
  size: number;
  from: [number, number];
  to: [number, number];
  duration: number;
  opacity: number;
}) {
  const t = useSharedValue(0);
  useEffect(() => {
    t.value = withRepeat(
      withTiming(1, { duration, easing: Easing.inOut(Easing.sin) }),
      -1,
      true,
    );
  }, [duration, t]);

  const style = useAnimatedStyle(() => ({
    transform: [
      { translateX: interpolate(t.value, [0, 1], [from[0], to[0]]) },
      { translateY: interpolate(t.value, [0, 1], [from[1], to[1]]) },
      { scale: interpolate(t.value, [0, 1], [1, 1.15]) },
    ],
  }));

  return (
    <Animated.View
      pointerEvents="none"
      style={[styles.bloom, { width: size, height: size }, style]}>
      <Svg width={size} height={size}>
        <Defs>
          <RadialGradient id={id} cx="50%" cy="50%" r="50%">
            <Stop offset="0" stopColor={color} stopOpacity={opacity} />
            <Stop offset="1" stopColor={color} stopOpacity={0} />
          </RadialGradient>
        </Defs>
        <Rect width={size} height={size} fill={`url(#${id})`} />
      </Svg>
    </Animated.View>
  );
}

// ─── Brand logos ────────────────────────────────────────────────────────────

function ShopAiStar({ color, size = 24 }: { color: string; size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path
        fill={color}
        d="M12 0c.9 6.6 4.5 10.2 12 12-7.5 1.8-11.1 5.4-12 12-.9-6.6-4.5-10.2-12-12C7.5 10.2 11.1 6.6 12 0Z"
      />
    </Svg>
  );
}

function AppleLogo({ color }: { color: string }) {
  return (
    <Svg width={17} height={17} viewBox="0 0 24 24">
      <Path
        fill={color}
        d="M16.37 12.73c-.03-2.67 2.18-3.95 2.28-4.02-1.24-1.82-3.18-2.07-3.87-2.1-1.65-.17-3.21.97-4.05.97-.84 0-2.12-.95-3.49-.92-1.8.03-3.45 1.04-4.38 2.65-1.87 3.24-.48 8.03 1.34 10.66.89 1.29 1.95 2.73 3.34 2.68 1.34-.05 1.85-.87 3.47-.87 1.62 0 2.08.87 3.49.84 1.44-.02 2.35-1.31 3.23-2.6 1.02-1.49 1.44-2.94 1.46-3.01-.03-.01-2.8-1.08-2.82-4.28ZM13.71 4.89c.74-.9 1.24-2.14 1.1-3.39-1.07.04-2.36.71-3.12 1.6-.69.79-1.29 2.06-1.13 3.28 1.19.09 2.41-.6 3.15-1.49Z"
      />
    </Svg>
  );
}

function GoogleLogo() {
  return (
    <Svg width={17} height={17} viewBox="0 0 24 24">
      <Path
        fill="#4285F4"
        d="M23.52 12.27c0-.85-.08-1.67-.22-2.45H12v4.64h6.46a5.52 5.52 0 0 1-2.4 3.62v3h3.88c2.27-2.09 3.58-5.17 3.58-8.81Z"
      />
      <Path
        fill="#34A853"
        d="M12 24c3.24 0 5.96-1.07 7.94-2.91l-3.88-3.01c-1.08.72-2.45 1.15-4.06 1.15-3.12 0-5.77-2.11-6.71-4.95H1.28v3.11A12 12 0 0 0 12 24Z"
      />
      <Path
        fill="#FBBC05"
        d="M5.29 14.28A7.2 7.2 0 0 1 4.91 12c0-.79.14-1.56.38-2.28V6.61H1.28a12 12 0 0 0 0 10.78l4.01-3.11Z"
      />
      <Path
        fill="#EA4335"
        d="M12 4.77c1.76 0 3.34.61 4.59 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.61l4.01 3.11C6.23 6.88 8.88 4.77 12 4.77Z"
      />
    </Svg>
  );
}

// ─── Floating-label field ───────────────────────────────────────────────────

type FieldProps = {
  label: string;
  value: string;
  onChangeText: (v: string) => void;
  error?: string | null;
  valid?: boolean;
  trailing?: ReactNode;
  inputRef?: Ref<ComponentRef<typeof TextInput>>;
} & Omit<TextInputProps, 'value' | 'onChangeText'>;

function FloatingField({
  label,
  value,
  onChangeText,
  error,
  valid,
  trailing,
  inputRef,
  ...input
}: FieldProps) {
  const c = usePalette();
  const [focused, setFocused] = useState(false);
  const lift = useSharedValue(value ? 1 : 0);
  const ring = useSharedValue(0);

  useEffect(() => {
    lift.value = withTiming(focused || value ? 1 : 0, {
      duration: 180,
      easing: Easing.out(Easing.cubic),
    });
    ring.value = withTiming(focused ? 1 : 0, { duration: 180 });
  }, [focused, value, lift, ring]);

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

  return (
    <View>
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
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            aria-label={label}
            placeholderTextColor={c.faint}
            selectionColor={c.fg}
            style={[
              styles.fieldInput,
              { color: c.fg },
              Platform.OS === 'web' ? ({ outlineStyle: 'none' } as object) : null,
            ]}
          />
        </View>
        {valid && !trailing ? (
          <Animated.View
            entering={ZoomIn.springify().damping(16).stiffness(100).mass(1)}
            style={[styles.validTick, { backgroundColor: c.success }]}>
            <Check size={13} color="#FFFFFF" strokeWidth={3} />
          </Animated.View>
        ) : null}
        {trailing}
      </Animated.View>
      {error ? (
        <Animated.Text
          entering={FadeInDown.duration(180)}
          role="alert"
          style={[styles.fieldError, { color: c.error }]}>
          {error}
        </Animated.Text>
      ) : null}
    </View>
  );
}

// ─── Spring tap wrapper ─────────────────────────────────────────────────────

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

// ─── Submit button: press, spin, confirm ────────────────────────────────────

type Status = 'idle' | 'loading' | 'done';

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

function SubmitButton({
  status,
  onPress,
}: {
  status: Status;
  onPress: () => void;
}) {
  const c = usePalette();
  const scale = useSharedValue(1);
  const style = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Pressable
      role="button"
      aria-label="Sign in"
      aria-busy={status === 'loading'}
      disabled={status !== 'idle'}
      onPress={onPress}
      testID="signIn"
      onPressIn={() => {
        scale.value = withSpring(0.97, SPRING);
      }}
      onPressOut={() => {
        scale.value = withSpring(1, SPRING);
      }}>
      <Animated.View
        style={[
          styles.submit,
          status === 'done'
            ? [styles.submitDone, { backgroundColor: c.success }]
            : [styles.submitIdle, { backgroundColor: c.accent }],
          style,
        ]}>
        {status === 'idle' ? (
          <Animated.View
            entering={FadeIn.duration(150)}
            style={styles.submitContent}>
            <Text style={[styles.submitLabel, { color: c.onAccent }]}>
              Sign in
            </Text>
            <ArrowRight size={18} color={c.onAccent} strokeWidth={2.4} />
          </Animated.View>
        ) : null}
        {status === 'loading' ? <Spinner color={c.onAccent} /> : null}
        {status === 'done' ? (
          <Animated.View
            entering={ZoomIn.springify().damping(16).stiffness(100).mass(1)}
            style={styles.submitContent}>
            <Check size={20} color="#FFFFFF" strokeWidth={3} />
            <Text style={[styles.submitLabel, { color: '#FFFFFF' }]}>
              Signed in
            </Text>
          </Animated.View>
        ) : null}
      </Animated.View>
    </Pressable>
  );
}

// ─── Screen ─────────────────────────────────────────────────────────────────

export default function SignInScreen({
  data,
  on = {},
  biometricLabel = 'Fingerprint / Face ID',
  canBiometricUnlock = false,
  biometricAvailable = false,
  biometricEnrolled = false,
}: Props) {
  const c = usePalette();
  const insets = useSafeAreaInsets();
  const [email, setEmail] = useState(data?.email ?? '');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [error, setError] = useState<{
    field: 'email' | 'password';
    message: string;
  } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [socialBusy, setSocialBusy] = useState(false);
  const [biometricBusy, setBiometricBusy] = useState(false);
  const [status, setStatus] = useState<Status>('idle');
  const passwordRef = useRef<ComponentRef<typeof TextInput>>(null);
  const shake = useSharedValue(0);
  const shakeStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: shake.value }],
  }));
  const emailValid = EMAIL_RE.test(email.trim());

  const refuse = (next: { field: 'email' | 'password'; message: string }) => {
    setError(next);
    shake.value = withSequence(
      withTiming(-9, { duration: 50 }),
      withTiming(9, { duration: 60 }),
      withTiming(-6, { duration: 60 }),
      withTiming(6, { duration: 60 }),
      withTiming(0, { duration: 50 }),
    );
  };

  const submit = () => {
    if (!emailValid || password.length < 6) {
      refuse(
        !emailValid
          ? { field: 'email', message: 'Enter a valid email address.' }
          : {
              field: 'password',
              message: 'Your password has at least 6 characters.',
            },
      );
      return;
    }
    setError(null);
    setNotice(null);
    setStatus('loading');
    Promise.resolve(
      on.signIn?.({ email: email.trim(), password }),
    ).then(
      () => setStatus('done'),
      (e) => {
        setStatus('idle');
        const message = messageOf(e);
        refuse({
          field: /email/i.test(message) ? 'email' : 'password',
          message,
        });
      },
    );
  };

  const handleSocial = (provider: 'Apple' | 'Google' | 'Passkey') => {
    if (!on.socialSignIn) {
      setNotice(
        `${provider} sign-in isn't enabled on this local server yet — use your email and password above.`,
      );
      return;
    }
    if (provider !== 'Google') {
      setNotice(
        `${provider} sign-in isn't enabled yet — continue with Google or use your email and password.`,
      );
      return;
    }
    if (socialBusy) return;
    setNotice(null);
    setSocialBusy(true);
    Promise.resolve()
      .then(() => on.socialSignIn?.(provider))
      .catch((e: unknown) => setNotice(messageOf(e)))
      .finally(() => setSocialBusy(false));
  };

  const handleBiometricUnlock = () => {
    if (!on.biometricUnlock || biometricBusy) return;
    setNotice(null);
    setBiometricBusy(true);
    Promise.resolve()
      .then(() => on.biometricUnlock?.())
      .catch((e: unknown) => {
        const message = messageOf(e);
        // Cancellation is not actionable; only show real errors.
        if (!/cancel/i.test(message)) {
          setNotice(message);
        }
      })
      .finally(() => setBiometricBusy(false));
  };

  const enter = (i: number) =>
    FadeInDown.delay(70 + i * 55)
      .duration(460)
      .easing(Easing.out(Easing.cubic));

  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={[styles.screen, { backgroundColor: c.bg }]}>
      {/* Soft blooms drifting edge-to-edge under the status bar */}
      <View pointerEvents="none" style={styles.blooms}>
        <Bloom
          id="signin-bloom-1"
          color={c.bloomPrimary}
          size={360}
          from={[-120, -140]}
          to={[-60, -90]}
          duration={7000}
          opacity={c.dark ? 0.34 : 0.42}
        />
        <Bloom
          id="signin-bloom-2"
          color={c.bloomSecondary}
          size={320}
          from={[170, -120]}
          to={[120, -60]}
          duration={9000}
          opacity={c.dark ? 0.24 : 0.28}
        />
      </View>

      <ScrollView
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        contentContainerStyle={[
          styles.scrollContent,
          {
            paddingTop: insets.top + 36,
            paddingBottom: insets.bottom + 24,
          },
        ]}>
        <View style={styles.column}>
          {/* Brand mark + Replay Tour button */}
          <Animated.View entering={enter(0)} style={styles.topRow}>
            <View style={styles.brandGroup}>
              <View style={[styles.brand, { backgroundColor: c.accent }]}>
                <ShopAiStar color={c.onAccent} size={24} />
              </View>
              <View style={styles.wordmarkRow}>
                <Text style={[styles.wordmark, { color: c.fg }]}>ShopAI</Text>
                <Text style={[styles.wordmarkReg, { color: c.fg }]}>®</Text>
              </View>
            </View>
            <View style={styles.topActions}>
              <AnimatedThemeToggler
                size={40}
                iconSize={18}
                strokeWidth={2}
                backgroundColor={c.field}
                borderColor={c.border}
                iconColor={c.fg}
              />
              {on.openTour ? (
                <Tap label="Welcome tour" to={0.94} onPress={on.openTour}>
                  <View
                    style={[
                      styles.tourPill,
                      { backgroundColor: c.field, borderColor: c.border },
                    ]}>
                    <Compass size={14} color={c.fg} strokeWidth={2} />
                    <Text style={[styles.tourText, { color: c.fg }]}>Tour</Text>
                  </View>
                </Tap>
              ) : null}
            </View>
          </Animated.View>

          <Animated.View entering={enter(1)} style={styles.heading}>
            <Text style={[styles.title, { color: c.fg }]}>Welcome back</Text>
            <Text style={[styles.subtitle, { color: c.sub }]}>
              Sign in to compare live Moroccan deals and manage your shopping
              briefs.
            </Text>
          </Animated.View>

          {notice ? (
            <Animated.View
              entering={FadeInDown.duration(200)}
              style={[
                styles.notice,
                { backgroundColor: c.subtle, borderColor: c.border },
              ]}>
              <Text style={[styles.noticeText, { color: c.fg }]}>{notice}</Text>
            </Animated.View>
          ) : null}

          {/* Form */}
          <Animated.View entering={enter(2)} style={[styles.form, shakeStyle]}>
            <FloatingField
              label="Email"
              value={email}
              onChangeText={(v) => {
                setEmail(v);
                if (error) setError(null);
              }}
              valid={emailValid}
              error={error?.field === 'email' ? error.message : null}
              keyboardType="email-address"
              autoCapitalize="none"
              autoComplete="email"
              textContentType="emailAddress"
              returnKeyType="next"
              onSubmitEditing={() => passwordRef.current?.focus()}
            />
            <FloatingField
              inputRef={passwordRef}
              label="Password"
              value={password}
              onChangeText={(v) => {
                setPassword(v);
                if (error) setError(null);
              }}
              error={error?.field === 'password' ? error.message : null}
              secureTextEntry={!show}
              autoComplete="password"
              textContentType="password"
              returnKeyType="go"
              onSubmitEditing={submit}
              trailing={
                <Pressable
                  role="button"
                  aria-label={show ? 'Hide password' : 'Show password'}
                  onPress={() => setShow((s) => !s)}
                  hitSlop={10}>
                  <Animated.View
                    key={show ? 'on' : 'off'}
                    entering={ZoomIn.duration(160)}>
                    {show ? (
                      <EyeOff size={20} color={c.muted} />
                    ) : (
                      <Eye size={20} color={c.muted} />
                    )}
                  </Animated.View>
                </Pressable>
              }
            />
            <Pressable
              role="link"
              aria-label="Forgot password"
              onPress={() => on.forgotPassword?.(email.trim())}
              style={styles.forgot}
              testID="forgotPassword">
              <Text style={[styles.forgotLabel, { color: c.fg }]}>
                Forgot password?
              </Text>
            </Pressable>
          </Animated.View>

          <Animated.View entering={enter(3)} style={styles.submitSlot}>
            <SubmitButton status={status} onPress={submit} />
          </Animated.View>

          {on.biometricUnlock ? (
            <Animated.View entering={enter(3)} style={styles.biometricSlot}>
              <Tap
                label={`Unlock with ${biometricLabel}`}
                onPress={handleBiometricUnlock}
                to={0.96}
                hitSlop={0}
                disabled={
                  !canBiometricUnlock || biometricBusy || status !== 'idle'
                }>
                <View
                  style={[
                    styles.biometricBtn,
                    {
                      borderColor: c.border,
                      backgroundColor: c.field,
                      opacity:
                        !canBiometricUnlock || biometricBusy ? 0.55 : 1,
                    },
                  ]}>
                  <Fingerprint size={20} color={c.fg} strokeWidth={1.8} />
                  <Text style={[styles.biometricLabel, { color: c.fg }]}>
                    {biometricBusy
                      ? 'Verifying…'
                      : `Unlock with ${biometricLabel}`}
                  </Text>
                </View>
              </Tap>
              {!canBiometricUnlock ? (
                <Text
                  style={[
                    styles.biometricHint,
                    { color: c.muted },
                  ]}>
                  {!biometricAvailable
                    ? 'Fingerprint / Face ID unlock is available in the native iOS / Android app.'
                    : !biometricEnrolled
                      ? 'Enroll a fingerprint or Face ID in your device settings, then enable it in Account → Security.'
                      : 'Sign in once and enable biometric unlock in Account → Security.'}
                </Text>
              ) : null}
            </Animated.View>
          ) : null}

          {/* Social & Passkey alternatives */}
          <Animated.View entering={enter(4)} style={styles.dividerRow}>
            <View style={[styles.rule, { backgroundColor: c.border }]} />
            <Text style={[styles.dividerLabel, { color: c.muted }]}>
              or continue with
            </Text>
            <View style={[styles.rule, { backgroundColor: c.border }]} />
          </Animated.View>

          <Animated.View entering={enter(6)} style={styles.socialRow}>
            <Tap
              label="Continue with Apple"
              onPress={() => handleSocial('Apple')}
              to={0.96}
              hitSlop={0}
              style={styles.socialSlot}>
              <View
                style={[
                  styles.social,
                  { borderColor: c.border, backgroundColor: c.field },
                ]}>
                <AppleLogo color={c.fg} />
                <Text style={[styles.altLabel, { color: c.fg }]}>Apple</Text>
              </View>
            </Tap>
            <Tap
              label="Continue with Google"
              onPress={() => handleSocial('Google')}
              to={0.96}
              hitSlop={0}
              style={styles.socialSlot}>
              <View
                style={[
                  styles.social,
                  { borderColor: c.border, backgroundColor: c.field },
                ]}>
                <GoogleLogo />
                <Text style={[styles.altLabel, { color: c.fg }]}>Google</Text>
              </View>
            </Tap>
          </Animated.View>

          <Animated.View entering={enter(7)}>
            <Pressable
              role="button"
              aria-label="Sign in with a passkey"
              onPress={() => handleSocial('Passkey')}
              style={({ pressed }) => [
                styles.passkey,
                { opacity: pressed ? 0.65 : 1 },
              ]}>
              <KeyRound size={17} color={c.fg} />
              <Text style={[styles.altLabel, { color: c.fg }]}>
                Use a passkey
              </Text>
            </Pressable>
          </Animated.View>

          <View style={styles.spacer} />

          <Animated.View entering={enter(8)} style={styles.footer}>
            <Text style={[styles.footerText, { color: c.muted }]}>
              New here?
            </Text>
            <Pressable
              role="link"
              aria-label="Create an account"
              onPress={() => on.signUp?.()}
              hitSlop={8}
              testID="signUp">
              <Text style={[styles.footerLink, { color: c.fg }]}>
                Create an account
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
  blooms: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    height: 420,
    overflow: 'hidden',
  },
  bloom: { position: 'absolute' },
  scrollContent: {
    flexGrow: 1,
    alignItems: 'center',
    paddingHorizontal: 24,
  },
  column: {
    width: '100%',
    maxWidth: 500,
    flexGrow: 1,
  },

  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  topActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  themeBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  brandGroup: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  brand: {
    width: 52,
    height: 52,
    borderRadius: 17,
    alignItems: 'center',
    justifyContent: 'center',
    ...Platform.select({
      ios: {
        shadowColor: '#2A185E',
        shadowOpacity: 0.24,
        shadowRadius: 18,
        shadowOffset: { width: 0, height: 8 },
      },
      android: { elevation: 6 },
      web: { boxShadow: '0 8px 20px rgba(42,24,94,0.22)' } as ViewStyle,
      default: {},
    }),
  },
  wordmarkRow: { flexDirection: 'row', alignItems: 'flex-start' },
  wordmark: {
    fontSize: 22,
    fontWeight: '800',
    letterSpacing: -0.7,
    fontFamily: Fonts.sans,
  },
  wordmarkReg: {
    fontSize: 10,
    fontWeight: '700',
    marginTop: 3,
    marginLeft: 1,
    fontFamily: Fonts.sans,
  },
  tourPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    height: 36,
    paddingHorizontal: 13,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  tourText: { fontSize: 13, fontWeight: '600', fontFamily: Fonts.sans },

  heading: { marginTop: 26 },
  title: {
    fontSize: 34,
    fontWeight: '700',
    letterSpacing: -1,
    fontFamily: Fonts.sans,
  },
  subtitle: {
    marginTop: 8,
    fontSize: 15.5,
    lineHeight: 22,
    fontFamily: Fonts.sans,
  },
  notice: {
    marginTop: 16,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: Radii.sm,
    borderWidth: 1,
  },
  noticeText: { fontSize: 13, lineHeight: 19, fontFamily: Fonts.sans },

  form: { marginTop: 28, gap: 14 },
  field: {
    height: 60,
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
  fieldError: {
    fontSize: 13,
    marginTop: 6,
    marginLeft: 4,
    fontFamily: Fonts.sans,
  },
  validTick: {
    width: 22,
    height: 22,
    borderRadius: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  forgot: { alignSelf: 'flex-end', paddingVertical: 2 },
  forgotLabel: { fontSize: 14, fontWeight: '600', fontFamily: Fonts.sans },

  submitSlot: { marginTop: 20 },
  biometricSlot: { marginTop: 12 },
  biometricBtn: {
    height: 52,
    borderRadius: Radii.md,
    borderWidth: 1.5,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
  },
  biometricLabel: { fontSize: 15, fontWeight: '600', fontFamily: Fonts.sans },
  biometricHint: {
    marginTop: 8,
    fontSize: 12.5,
    lineHeight: 18,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  submit: {
    height: 58,
    borderRadius: Radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    gap: 8,
  },
  submitIdle: {
    ...Platform.select({
      ios: {
        shadowColor: '#2A185E',
        shadowOpacity: 0.24,
        shadowRadius: 16,
        shadowOffset: { width: 0, height: 8 },
      },
      android: { elevation: 5 },
      web: { boxShadow: '0 8px 20px rgba(42,24,94,0.22)' } as ViewStyle,
      default: {},
    }),
  },
  submitDone: {
    ...Platform.select({
      ios: {
        shadowColor: '#15803D',
        shadowOpacity: 0.3,
        shadowRadius: 16,
        shadowOffset: { width: 0, height: 8 },
      },
      android: { elevation: 5 },
      web: { boxShadow: '0 8px 20px rgba(21,128,61,0.28)' } as ViewStyle,
      default: {},
    }),
  },
  submitContent: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  submitLabel: { fontSize: 16, fontWeight: '600', fontFamily: Fonts.sans },
  spinner: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 2.5,
  },

  dividerRow: {
    marginTop: 22,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  rule: { flex: 1, height: 1 },
  dividerLabel: { fontSize: 13, fontFamily: Fonts.sans },
  socialRow: { marginTop: 14, flexDirection: 'row', gap: 12 },
  socialSlot: { flex: 1 },
  social: {
    height: 52,
    borderRadius: Radii.md,
    borderWidth: 1.5,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 9,
  },
  altLabel: { fontSize: 15, fontWeight: '600', fontFamily: Fonts.sans },
  passkey: {
    marginTop: 10,
    height: 48,
    borderRadius: Radii.md,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },

  spacer: { flex: 1, minHeight: 20 },
  footer: { flexDirection: 'row', justifyContent: 'center', gap: 5 },
  footerText: { fontSize: 15, fontFamily: Fonts.sans },
  footerLink: { fontSize: 15, fontWeight: '700', fontFamily: Fonts.sans },
});
