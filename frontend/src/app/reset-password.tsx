import { useLocalSearchParams, useRouter } from 'expo-router';
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronLeft,
  Eye,
  EyeOff,
  KeyRound,
} from 'lucide-react-native';
import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import Animated, { FadeInDown, ZoomIn } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { authApi } from '@/api';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

export default function ResetPasswordScreen() {
  const theme = useTheme();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ token?: string }>();

  const [token, setToken] = useState(params.token ?? '');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit =
    token.trim().length > 10 && password.length >= 8 && password === confirm;

  const handleSubmit = async () => {
    if (!token.trim()) {
      setError('Reset token is missing. Open the link from your email again.');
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

    setBusy(true);
    setError(null);
    try {
      await authApi.resetPassword({
        token: token.trim(),
        new_password: password,
      });
      setDone(true);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'This reset link is invalid or has expired.',
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={[styles.screen, { backgroundColor: theme.canvas }]}>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={[
          styles.scrollContent,
          {
            paddingTop: insets.top + 16,
            paddingBottom: insets.bottom + 24,
          },
        ]}>
        <View style={styles.column}>
          <Pressable
            onPress={() => router.replace('/sign-in')}
            style={[
              styles.backBtn,
              { backgroundColor: theme.surface, borderColor: theme.border },
            ]}>
            <ChevronLeft size={21} color={theme.ink} strokeWidth={2.2} />
          </Pressable>

          <View style={styles.iconWrap}>
            <View
              style={[
                styles.iconCircle,
                {
                  backgroundColor: done ? theme.emerald : theme.ctaBg,
                },
              ]}>
              {done ? (
                <Animated.View entering={ZoomIn.duration(260)}>
                  <Check size={28} color="#FFFFFF" strokeWidth={2.8} />
                </Animated.View>
              ) : (
                <KeyRound size={26} color={theme.ctaText} strokeWidth={2} />
              )}
            </View>
          </View>

          {done ? (
            <Animated.View entering={FadeInDown.duration(260)} style={styles.doneBox}>
              <Text style={[styles.title, { color: theme.ink }]}>
                Password updated
              </Text>
              <Text style={[styles.subtitle, { color: theme.inkSecondary }]}>
                Your ShopAI password has been reset. You can now sign in with
                your new password.
              </Text>
              <Pressable
                onPress={() => router.replace('/sign-in')}
                style={[styles.cta, { backgroundColor: theme.ctaBg }]}>
                <Text style={[styles.ctaText, { color: theme.ctaText }]}>
                  Continue to sign in
                </Text>
                <ArrowRight size={18} color={theme.ctaText} strokeWidth={2.4} />
              </Pressable>
            </Animated.View>
          ) : (
            <View style={styles.formWrap}>
              <Text style={[styles.title, { color: theme.ink }]}>
                Set a new password
              </Text>
              <Text style={[styles.subtitle, { color: theme.inkSecondary }]}>
                Choose a strong password of at least 8 characters for your
                ShopAI account.
              </Text>

              {!params.token ? (
                <View style={styles.fieldGroup}>
                  <Text style={[styles.label, { color: theme.inkSecondary }]}>
                    Reset token
                  </Text>
                  <TextInput
                    value={token}
                    onChangeText={setToken}
                    placeholder="Paste token from reset email"
                    placeholderTextColor={theme.inkTertiary}
                    autoCapitalize="none"
                    style={[
                      styles.input,
                      {
                        backgroundColor: theme.surface,
                        borderColor: theme.border,
                        color: theme.ink,
                      },
                    ]}
                  />
                </View>
              ) : null}

              <View style={styles.fieldGroup}>
                <Text style={[styles.label, { color: theme.inkSecondary }]}>
                  New password
                </Text>
                <View
                  style={[
                    styles.inputRow,
                    {
                      backgroundColor: theme.surface,
                      borderColor: theme.border,
                    },
                  ]}>
                  <TextInput
                    value={password}
                    onChangeText={(v) => {
                      setPassword(v);
                      if (error) setError(null);
                    }}
                    placeholder="Minimum 8 characters"
                    placeholderTextColor={theme.inkTertiary}
                    secureTextEntry={!show}
                    autoCapitalize="none"
                    style={[
                      styles.inputFlex,
                      { color: theme.ink },
                      Platform.OS === 'web'
                        ? ({ outlineStyle: 'none' } as object)
                        : null,
                    ]}
                  />
                  <Pressable onPress={() => setShow((s) => !s)} hitSlop={10}>
                    {show ? (
                      <EyeOff size={19} color={theme.inkSecondary} />
                    ) : (
                      <Eye size={19} color={theme.inkSecondary} />
                    )}
                  </Pressable>
                </View>
              </View>

              <View style={styles.fieldGroup}>
                <Text style={[styles.label, { color: theme.inkSecondary }]}>
                  Confirm password
                </Text>
                <TextInput
                  value={confirm}
                  onChangeText={(v) => {
                    setConfirm(v);
                    if (error) setError(null);
                  }}
                  placeholder="Re-enter your new password"
                  placeholderTextColor={theme.inkTertiary}
                  secureTextEntry={!show}
                  autoCapitalize="none"
                  onSubmitEditing={() => void handleSubmit()}
                  style={[
                    styles.input,
                    {
                      backgroundColor: theme.surface,
                      borderColor: theme.border,
                      color: theme.ink,
                    },
                    Platform.OS === 'web'
                      ? ({ outlineStyle: 'none' } as object)
                      : null,
                  ]}
                />
              </View>

              {error ? (
                <Text style={[styles.errorText, { color: theme.crimson }]}>
                  {error}
                </Text>
              ) : null}

              <Pressable
                disabled={busy}
                onPress={() => void handleSubmit()}
                style={({ pressed }) => [
                  styles.cta,
                  {
                    backgroundColor: canSubmit
                      ? theme.ctaBg
                      : theme.surfaceMuted,
                    opacity: pressed || busy ? 0.8 : 1,
                  },
                ]}>
                <Text
                  style={[
                    styles.ctaText,
                    {
                      color: canSubmit ? theme.ctaText : theme.inkTertiary,
                    },
                  ]}>
                  {busy ? 'Updating password...' : 'Update password'}
                </Text>
                {!busy ? (
                  <ArrowRight
                    size={18}
                    color={canSubmit ? theme.ctaText : theme.inkTertiary}
                    strokeWidth={2.4}
                  />
                ) : null}
              </Pressable>

              <Pressable
                onPress={() => router.replace('/sign-in')}
                style={styles.backLink}>
                <ArrowLeft size={16} color={theme.ink} strokeWidth={2.2} />
                <Text style={[styles.backLinkText, { color: theme.ink }]}>
                  Back to sign in
                </Text>
              </Pressable>
            </View>
          )}
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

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
  },
  backBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconWrap: { alignItems: 'center', marginTop: 32, marginBottom: 20 },
  iconCircle: {
    width: 68,
    height: 68,
    borderRadius: 24,
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: {
    fontSize: 28,
    fontWeight: '700',
    letterSpacing: -0.7,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  subtitle: {
    marginTop: 8,
    fontSize: 15,
    lineHeight: 22,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  doneBox: { gap: Spacing.three, marginTop: 6 },
  formWrap: { gap: 14, marginTop: 6 },
  fieldGroup: { gap: 6 },
  label: { fontSize: 13, fontWeight: '600', fontFamily: Fonts.sans },
  input: {
    height: 56,
    borderRadius: Radii.md,
    borderWidth: 1.5,
    paddingHorizontal: 16,
    fontSize: 16,
    fontFamily: Fonts.sans,
  },
  inputRow: {
    height: 56,
    borderRadius: Radii.md,
    borderWidth: 1.5,
    paddingHorizontal: 16,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  inputFlex: {
    flex: 1,
    height: '100%',
    fontSize: 16,
    fontFamily: Fonts.sans,
  },
  errorText: { fontSize: 13, fontFamily: Fonts.sans },
  cta: {
    marginTop: 8,
    height: 56,
    borderRadius: Radii.md,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  ctaText: { fontSize: 16, fontWeight: '600', fontFamily: Fonts.sans },
  backLink: {
    alignSelf: 'center',
    marginTop: 8,
    height: 44,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  backLinkText: { fontSize: 15, fontWeight: '700', fontFamily: Fonts.sans },
});
