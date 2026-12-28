import { useLocalSearchParams, useRouter } from 'expo-router';
import {
  AlertTriangle,
  Calculator,
  Check,
  Compass,
  Fingerprint,
  Heart,
  KeyRound,
  Lock,
  LogOut,
  MapPin,
  Palette,
  Pencil,
  Plus,
  Search,
  Server,
  Shield,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  Trash2,
  User,
  Users,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
  type GestureResponderEvent,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';

import {
  landedCostApi,
  sessionsApi,
  shippingProfilesApi,
  usersApi,
  wishlistApi,
  type ShippingProfileRead,
  type UserRead,
} from '@/api';
import { DEFAULT_API_BASE_URL } from '@/api/client';
import {
  AccountSheet,
  MonogramAvatar,
  ProfileAmbientBloom,
  SettingsRow,
  SettingsSection,
} from '@/components/account/account-primitives';
import { AnimatedThemeToggler } from '@/components/ui/animated-theme-toggler';
import {
  Badge,
  Banner,
  Button,
  Divider,
  Field,
  LoadingState,
  MonoText,
  SegmentedControl,
  useIsDesktopWeb,
} from '@/components/ui/basic';
import { BottomTabInset, Fonts, Radii, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useGoogleSignIn } from '@/hooks/use-google-auth';
import { useTheme } from '@/hooks/use-theme';
import { apiOrigin, normalizeApiBaseUrl } from '@/lib/origin';
import {
  useThemePreference,
  type ThemePreference,
} from '@/lib/theme-preference';
import { runThemeTransition } from '@/lib/theme-transition';

type ActiveSheet =
  | null
  | 'profile'
  | 'delivery'
  | 'security'
  | 'server'
  | 'directory'
  | 'auth';

type AuthMode = 'login' | 'register';

const MOROCCAN_CITIES = [
  { city: 'Casablanca', postal: '20000' },
  { city: 'Rabat', postal: '10000' },
  { city: 'Marrakech', postal: '40000' },
  { city: 'Tangier', postal: '90000' },
  { city: 'Fes', postal: '30000' },
  { city: 'Agadir', postal: '80000' },
] as const;

const PROFILE_MAX_WIDTH = 560;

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

function getInitials(name?: string | null, email?: string | null): string {
  const source = (name || email || 'S').trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

function formatMemberSince(iso?: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return `Member since ${date.toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
  })}`;
}

export default function AccountScreen() {
  const theme = useTheme();
  const router = useRouter();
  const params = useLocalSearchParams<{ mode?: string }>();
  const isDesktop = useIsDesktopWeb();
  const {
    preference: themePreference,
    setPreference: setThemePreference,
    isDark,
  } = useThemePreference();

  const {
    apiBaseUrl,
    setApiBaseUrl,
    resetApiBaseUrl,
    trustedOrigin,
    health,
    checkHealth,
    isAuthenticated,
    isAdmin,
    canManageCatalogue,
    user,
    userId,
    login,
    register,
    loginAsDemo,
    completeOnboarding,
    logout,
    refreshUser,
    setUser,
    biometricAvailable,
    biometricEnrolled,
    biometricEnabled,
    biometricLabel,
    enableBiometrics,
    disableBiometrics,
  } = useApp();
  const { signInWithGoogle } = useGoogleSignIn();

  // Sheet navigation
  const [activeSheet, setActiveSheet] = useState<ActiveSheet>(null);

  // Guest quick auth sheet state
  const [authMode, setAuthMode] = useState<AuthMode>(
    params.mode === 'register' ? 'register' : 'login',
  );
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [authBusy, setAuthBusy] = useState(false);

  // Activity counters
  const [listCount, setListCount] = useState(0);
  const [estimateCount, setEstimateCount] = useState(0);
  const [briefCount, setBriefCount] = useState(0);
  const [refreshing, setRefreshing] = useState(false);

  // Profile edit
  const [editFullName, setEditFullName] = useState('');
  const [editEmail, setEditEmail] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);

  // Delivery / shipping profiles
  const [profiles, setProfiles] = useState<ShippingProfileRead[]>([]);
  const [loadingProfiles, setLoadingProfiles] = useState(false);
  const [showAddressForm, setShowAddressForm] = useState(false);
  const [editingProfileId, setEditingProfileId] = useState<string | null>(null);
  const [city, setCity] = useState('');
  const [countryCode, setCountryCode] = useState('MA');
  const [postalCode, setPostalCode] = useState('');
  const [preferredCurrency, setPreferredCurrency] = useState('MAD');
  const [showAdvancedAddress, setShowAdvancedAddress] = useState(false);
  const [savingShipping, setSavingShipping] = useState(false);

  // Security / account deletion
  const [deleteArmed, setDeleteArmed] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [biometricBusy, setBiometricBusy] = useState(false);
  const [biometricNotice, setBiometricNotice] = useState<string | null>(null);

  // Admin tools
  const [switchingRole, setSwitchingRole] = useState(false);
  const [directoryUsers, setDirectoryUsers] = useState<UserRead[]>([]);
  const [directoryQuery, setDirectoryQuery] = useState('');

  // Server connection
  const [urlInput, setUrlInput] = useState(apiBaseUrl);
  const [pendingUrl, setPendingUrl] = useState<string | null>(null);
  const [urlError, setUrlError] = useState<string | null>(null);

  // Toast / banner feedback
  const [feedback, setFeedback] = useState<{
    tone: 'success' | 'danger' | 'warning';
    message: string;
  } | null>(null);
  const [socialNotice, setSocialNotice] = useState<string | null>(null);

  useEffect(() => {
    if (params.mode === 'register' || params.mode === 'login') {
      setAuthMode(params.mode);
      if (!isAuthenticated) {
        setActiveSheet('auth');
      }
    }
  }, [params.mode, isAuthenticated]);

  useEffect(() => {
    setUrlInput(apiBaseUrl);
  }, [apiBaseUrl]);

  useEffect(() => {
    if (user) {
      setEditFullName(user.full_name ?? '');
      setEditEmail(user.email);
    }
  }, [user]);

  const handleThemePreferenceChange = (
    next: ThemePreference,
    event?: GestureResponderEvent,
  ) => {
    const nativeEvt = event?.nativeEvent as
      | { pageX?: number; pageY?: number; clientX?: number; clientY?: number }
      | undefined;
    const x = nativeEvt?.clientX ?? nativeEvt?.pageX;
    const y = nativeEvt?.clientY ?? nativeEvt?.pageY;
    const origin =
      typeof x === 'number' && typeof y === 'number' ? { x, y } : undefined;
    runThemeTransition(() => setThemePreference(next), origin);
  };

  const loadAccountData = useCallback(async () => {
    if (!isAuthenticated) {
      setProfiles([]);
      setListCount(0);
      setEstimateCount(0);
      setBriefCount(0);
      return;
    }
    setLoadingProfiles(true);
    try {
      const [shippingList, wl, ests, sess] = await Promise.all([
        shippingProfilesApi.list().catch(() => []),
        wishlistApi.list().catch(() => []),
        landedCostApi
          .list(0, 50)
          .catch(() => ({ items: [], total_returned: 0, skip: 0, limit: 50 })),
        sessionsApi.list(0, 50).catch(() => []),
      ]);
      setProfiles(shippingList);
      setListCount(wl.length);
      setEstimateCount(ests.items.length);
      setBriefCount(sess.length);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not load profile details',
      });
    } finally {
      setLoadingProfiles(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadAccountData();
  }, [loadAccountData, apiBaseUrl]);

  useEffect(() => {
    if (!isAuthenticated || !isAdmin) {
      setDirectoryUsers([]);
      return;
    }
    let active = true;
    void usersApi
      .list(0, 50)
      .then((list) => {
        if (active) setDirectoryUsers(list);
      })
      .catch(() => {
        if (active) setDirectoryUsers([]);
      });
    return () => {
      active = false;
    };
  }, [isAuthenticated, isAdmin, apiBaseUrl]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await Promise.all([refreshUser(), loadAccountData(), checkHealth()]);
    } finally {
      setRefreshing(false);
    }
  };

  const defaultProfile =
    profiles.find((p) => p.is_default) ?? profiles[0] ?? null;

  const memberSince = useMemo(
    () => formatMemberSince(user?.created_at),
    [user?.created_at],
  );

  const filteredDirectory = useMemo(() => {
    const q = directoryQuery.trim().toLowerCase();
    if (!q) return directoryUsers;
    return directoryUsers.filter(
      (acct) =>
        (acct.full_name ?? '').toLowerCase().includes(q) ||
        acct.email.toLowerCase().includes(q) ||
        acct.role.toLowerCase().includes(q),
    );
  }, [directoryUsers, directoryQuery]);

  const resetAddressForm = () => {
    setEditingProfileId(null);
    setCity('');
    setPostalCode('');
    setCountryCode('MA');
    setPreferredCurrency('MAD');
    setShowAdvancedAddress(false);
    setShowAddressForm(false);
  };

  const openEditAddress = (profile: ShippingProfileRead) => {
    setEditingProfileId(profile.id);
    setCity(profile.city);
    setPostalCode(profile.postal_code ?? '');
    setCountryCode(profile.country_code || 'MA');
    setPreferredCurrency(profile.preferred_currency || 'MAD');
    setShowAdvancedAddress(
      profile.country_code !== 'MA' || profile.preferred_currency !== 'MAD',
    );
    setShowAddressForm(true);
  };

  const handleAuthSubmit = async () => {
    if (!email.trim() || !password) {
      setFeedback({
        tone: 'danger',
        message: 'Enter both your email address and password.',
      });
      return;
    }
    if (authMode === 'register' && password.length < 8) {
      setFeedback({
        tone: 'danger',
        message: 'Choose a password of at least 8 characters.',
      });
      return;
    }
    setAuthBusy(true);
    setFeedback(null);
    try {
      if (authMode === 'login') {
        await login(email, password);
        setActiveSheet(null);
        setFeedback({ tone: 'success', message: 'Welcome back.' });
      } else {
        await register(email, password, fullName);
        setActiveSheet(null);
        setFeedback({
          tone: 'success',
          message: 'Account created. Welcome to ShopAI.',
        });
      }
      setPassword('');
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Authentication failed',
      });
    } finally {
      setAuthBusy(false);
    }
  };

  const handleUpdateProfile = async () => {
    if (!userId) return;
    setSavingProfile(true);
    setFeedback(null);
    try {
      const updated = await usersApi.update(userId, {
        email: editEmail.trim() || null,
        full_name: editFullName.trim() || null,
      });
      setUser(updated);
      setActiveSheet(null);
      setFeedback({ tone: 'success', message: 'Personal details updated.' });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not save profile',
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSaveShipping = async (
    override?: { city: string; postal: string },
  ) => {
    const nextCity = (override?.city ?? city).trim();
    const nextPostal = (override?.postal ?? postalCode).trim();
    if (nextCity.length < 2) {
      setFeedback({
        tone: 'danger',
        message: 'Enter a city name of at least 2 characters.',
      });
      return;
    }
    setSavingShipping(true);
    setFeedback(null);
    try {
      if (editingProfileId && !override) {
        await shippingProfilesApi.update(editingProfileId, {
          country_code: (countryCode.trim() || 'MA').toUpperCase(),
          city: nextCity,
          postal_code: nextPostal || null,
          preferred_currency: (preferredCurrency.trim() || 'MAD').toUpperCase(),
        });
        setFeedback({
          tone: 'success',
          message: `${nextCity} delivery details updated.`,
        });
      } else {
        await shippingProfilesApi.create({
          country_code: (countryCode.trim() || 'MA').toUpperCase(),
          city: nextCity,
          postal_code: nextPostal || null,
          preferred_currency: (preferredCurrency.trim() || 'MAD').toUpperCase(),
          is_default: profiles.length === 0,
        });
        setFeedback({
          tone: 'success',
          message: `${nextCity} added to your delivery destinations.`,
        });
      }
      resetAddressForm();
      await loadAccountData();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not save delivery address',
      });
    } finally {
      setSavingShipping(false);
    }
  };

  const handleSetDefaultShipping = async (profileId: string) => {
    setFeedback(null);
    try {
      await shippingProfilesApi.setDefault(profileId);
      setFeedback({
        tone: 'success',
        message: 'Default delivery city updated.',
      });
      await loadAccountData();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not update default city',
      });
    }
  };

  const handleDeleteShipping = async (profileId: string) => {
    setFeedback(null);
    try {
      await shippingProfilesApi.remove(profileId);
      if (editingProfileId === profileId) {
        resetAddressForm();
      }
      setFeedback({ tone: 'success', message: 'Delivery address removed.' });
      await loadAccountData();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not remove delivery address',
      });
    }
  };

  const handleToggleBiometrics = async () => {
    if (biometricBusy) return;
    setBiometricNotice(null);
    setBiometricBusy(true);
    try {
      if (biometricEnabled) {
        await disableBiometrics();
        setBiometricNotice(`${biometricLabel} unlock disabled.`);
      } else {
        await enableBiometrics();
        setBiometricNotice(`${biometricLabel} unlock enabled.`);
      }
    } catch (err) {
      setBiometricNotice(
        err instanceof Error ? err.message : 'Could not update biometric unlock.',
      );
    } finally {
      setBiometricBusy(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (!userId) return;
    if (!deleteArmed) {
      setDeleteArmed(true);
      return;
    }
    setDeletingAccount(true);
    setFeedback(null);
    try {
      await usersApi.remove(userId);
      setDeleteArmed(false);
      setActiveSheet(null);
      await logout();
      router.replace('/sign-in');
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not delete account',
      });
    } finally {
      setDeletingAccount(false);
    }
  };

  const handleSaveApiUrl = async () => {
    setUrlError(null);
    let normalized: string;
    try {
      normalized = normalizeApiBaseUrl(urlInput);
    } catch (err) {
      setPendingUrl(null);
      setUrlError(err instanceof Error ? err.message : 'Invalid API URL.');
      return;
    }

    const originChanging = apiOrigin(normalized) !== apiOrigin(apiBaseUrl);
    if (originChanging && pendingUrl !== normalized) {
      setPendingUrl(normalized);
      return;
    }

    await setApiBaseUrl(normalized);
    setPendingUrl(null);
    setUrlInput(normalized);
    await checkHealth(normalized);
    setFeedback({ tone: 'success', message: 'Server connection updated.' });
  };

  const handleSwitchRoleView = async (targetRole: 'user' | 'admin') => {
    setSwitchingRole(true);
    setFeedback(null);
    try {
      await loginAsDemo(targetRole);
      setFeedback({
        tone: 'success',
        message:
          targetRole === 'admin'
            ? 'Switched to Admin Studio view.'
            : 'Switched to Shopper view.',
      });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not switch view',
      });
    } finally {
      setSwitchingRole(false);
    }
  };

  const handleSocialSignIn = async (provider: 'Apple' | 'Google') => {
    if (provider === 'Apple') {
      const message =
        "Apple sign-in isn't enabled yet — continue with Google or use your email and password.";
      if (activeSheet === 'auth') {
        setSocialNotice(message);
      } else {
        setFeedback({ tone: 'warning', message });
      }
      return;
    }

    if (authBusy) return;
    setSocialNotice(null);
    setAuthBusy(true);
    try {
      await signInWithGoogle();
      completeOnboarding();
      setActiveSheet(null);
      setFeedback({ tone: 'success', message: 'Signed in with Google.' });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : 'Google sign-in failed.';
      if (activeSheet === 'auth') {
        setSocialNotice(message);
      } else {
        setFeedback({ tone: 'danger', message });
      }
    } finally {
      setAuthBusy(false);
    }
  };

  const handleSignOut = () => {
    void logout().then(() => {
      router.replace('/sign-in');
    });
  };

  const deliverySummaryValue = defaultProfile
    ? `${defaultProfile.city} · ${defaultProfile.preferred_currency}`
    : 'Set city';

  const appearanceLabel =
    themePreference === 'system'
      ? `System (${isDark ? 'Dark' : 'Light'})`
      : themePreference === 'dark'
        ? 'Dark'
        : 'Light';

  return (
    <SafeAreaView style={[styles.safe, { backgroundColor: theme.canvas }]}>
      <ScrollView
        style={[styles.scroll, { backgroundColor: theme.canvas }]}
        contentContainerStyle={[
          styles.scrollContent,
          Platform.OS === 'web' && !isDesktop && styles.mobileWebPad,
          isDesktop && styles.desktopWebPad,
        ]}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void handleRefresh()}
            tintColor={theme.ink}
          />
        }>
        <View style={[styles.column, { maxWidth: PROFILE_MAX_WIDTH }]}>
          {/* Minimal Mobile Top Bar */}
          <View style={styles.topBar}>
            <Text style={[styles.topBarTitle, { color: theme.ink }]}>
              Profile
            </Text>
            <View style={styles.topBarActions}>
              {isAuthenticated ? (
                <Pressable
                  onPress={() => setActiveSheet('profile')}
                  accessibilityRole="button"
                  accessibilityLabel="Edit profile"
                  style={({ pressed }) => [
                    styles.editPillBtn,
                    {
                      backgroundColor: theme.surfaceSubtle,
                      opacity: pressed ? 0.8 : 1,
                    },
                  ]}>
                  <Pencil size={13} color={theme.ink} strokeWidth={2} />
                  <Text style={[styles.editPillText, { color: theme.ink }]}>
                    Edit
                  </Text>
                </Pressable>
              ) : null}
              <AnimatedThemeToggler size={40} iconSize={18} strokeWidth={1.85} />
            </View>
          </View>

          {feedback ? (
            <Banner
              tone={feedback.tone}
              message={feedback.message}
              onDismiss={() => setFeedback(null)}
            />
          ) : null}

          {!isAuthenticated ? (
            /* ─── Signed-out Mobile Guest Profile ─── */
            <>
              <View style={styles.heroWrap}>
                <ProfileAmbientBloom size={300} />
                <View
                  style={[
                    styles.guestAvatarRing,
                    {
                      backgroundColor: theme.surface,
                      borderColor: theme.border,
                    },
                  ]}>
                  <View
                    style={[
                      styles.guestAvatarCore,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}>
                    <User size={34} color={theme.primary} strokeWidth={1.7} />
                  </View>
                </View>

                <Text style={[styles.heroName, { color: theme.ink }]}>
                  Your ShopAI profile
                </Text>
                <Text
                  style={[styles.guestSubtitle, { color: theme.inkSecondary }]}>
                  Sync your saved list, Moroccan delivery city, and landed-cost
                  MAD quotes across devices.
                </Text>

                <View style={styles.guestCtaStack}>
                  <Button
                    label="Sign in"
                    size="lg"
                    onPress={() => router.push('/sign-in')}
                    style={styles.fullWidthBtn}
                  />
                  <Button
                    label="Create account"
                    variant="secondary"
                    size="lg"
                    onPress={() => router.push('/sign-up')}
                    style={styles.fullWidthBtn}
                  />

                  <View style={styles.socialDividerRow}>
                    <View
                      style={[
                        styles.socialDividerRule,
                        { backgroundColor: theme.border },
                      ]}
                    />
                    <Text
                      style={[
                        styles.socialDividerLabel,
                        { color: theme.inkSecondary },
                      ]}>
                      or continue with
                    </Text>
                    <View
                      style={[
                        styles.socialDividerRule,
                        { backgroundColor: theme.border },
                      ]}
                    />
                  </View>

                  <View style={styles.socialBtnRow}>
                    <Pressable
                      onPress={() => handleSocialSignIn('Apple')}
                      accessibilityRole="button"
                      accessibilityLabel="Continue with Apple"
                      style={({ pressed }) => [
                        styles.socialBtn,
                        {
                          backgroundColor: theme.surface,
                          borderColor: theme.border,
                          opacity: pressed ? 0.78 : 1,
                        },
                      ]}>
                      <AppleLogo color={theme.ink} />
                      <Text
                        style={[styles.socialBtnText, { color: theme.ink }]}>
                        Apple
                      </Text>
                    </Pressable>

                    <Pressable
                      onPress={() => handleSocialSignIn('Google')}
                      accessibilityRole="button"
                      accessibilityLabel="Continue with Google"
                      style={({ pressed }) => [
                        styles.socialBtn,
                        {
                          backgroundColor: theme.surface,
                          borderColor: theme.border,
                          opacity: pressed ? 0.78 : 1,
                        },
                      ]}>
                      <GoogleLogo />
                      <Text
                        style={[styles.socialBtnText, { color: theme.ink }]}>
                        Google
                      </Text>
                    </Pressable>
                  </View>

                  <Pressable
                    onPress={() => void handleSwitchRoleView('user')}
                    disabled={switchingRole}
                    style={({ pressed }) => [
                      styles.demoLinkBtn,
                      { opacity: pressed || switchingRole ? 0.6 : 1 },
                    ]}>
                    <Sparkles
                      size={14}
                      color={theme.primary}
                      strokeWidth={1.9}
                    />
                    <Text
                      style={[styles.demoLinkText, { color: theme.primary }]}>
                      {switchingRole
                        ? 'Opening demo shopper...'
                        : 'Try demo shopper account'}
                    </Text>
                  </Pressable>
                </View>
              </View>

              <SettingsSection title="Preferences">
                <View style={styles.appearanceBlock}>
                  <View style={styles.appearanceTopRow}>
                    <View
                      style={[
                        styles.inlineIconBox,
                        { backgroundColor: theme.surfaceSubtle },
                      ]}>
                      <Palette
                        size={17}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    </View>
                    <View style={styles.appearanceTextWrap}>
                      <Text
                        style={[styles.appearanceTitle, { color: theme.ink }]}>
                        Appearance
                      </Text>
                      <Text
                        style={[
                          styles.appearanceSub,
                          { color: theme.inkSecondary },
                        ]}>
                        {appearanceLabel}
                      </Text>
                    </View>
                  </View>
                  <SegmentedControl<ThemePreference>
                    value={themePreference}
                    onChange={handleThemePreferenceChange}
                    options={[
                      { value: 'light', label: 'Light' },
                      { value: 'dark', label: 'Dark' },
                      { value: 'system', label: 'System' },
                    ]}
                  />
                </View>
                <View
                  style={[
                    styles.insetDivider,
                    { backgroundColor: theme.borderLight },
                  ]}
                />
                <SettingsRow
                  icon={
                    <Compass
                      size={17}
                      color={theme.primary}
                      strokeWidth={1.9}
                    />
                  }
                  title="App guide"
                  subtitle="Replay the introduction to ShopAI"
                  onPress={() => router.push('/welcome-carousel')}
                />
                <SettingsRow
                  icon={
                    <Server
                      size={17}
                      color={theme.primary}
                      strokeWidth={1.9}
                    />
                  }
                  title="Server connection"
                  trailing={
                    <Badge
                      dot
                      label={
                        health.status === 'online'
                          ? 'Online'
                          : health.status === 'offline'
                            ? 'Offline'
                            : 'Checking'
                      }
                      tone={
                        health.status === 'online'
                          ? 'success'
                          : health.status === 'offline'
                            ? 'danger'
                            : 'warning'
                      }
                    />
                  }
                  isLast
                  onPress={() => setActiveSheet('server')}
                />
              </SettingsSection>
            </>
          ) : (
            /* ─── Authenticated Aesthetic Mobile Profile ─── */
            <>
              {/* Centered Identity Hero */}
              <View style={styles.heroWrap}>
                <ProfileAmbientBloom size={320} />

                <MonogramAvatar
                  initials={getInitials(user?.full_name, user?.email)}
                  size={86}
                  onEditPress={() => setActiveSheet('profile')}
                />

                <View style={styles.heroTextStack}>
                  <Text style={[styles.heroName, { color: theme.ink }]}>
                    {user?.full_name || 'ShopAI Member'}
                  </Text>
                  <Text
                    style={[styles.heroEmail, { color: theme.inkSecondary }]}>
                    {user?.email ?? ''}
                  </Text>
                </View>

                <View style={styles.heroMetaRow}>
                  {canManageCatalogue ? (
                    <Badge
                      label={isAdmin ? 'Admin' : 'Curator'}
                      tone="accent"
                      icon={
                        <Shield
                          size={11}
                          color={theme.primary}
                          strokeWidth={2.1}
                        />
                      }
                    />
                  ) : null}
                  <Pressable
                    onPress={() => setActiveSheet('delivery')}
                    style={({ pressed }) => ({
                      opacity: pressed ? 0.78 : 1,
                    })}>
                    <Badge
                      label={
                        defaultProfile
                          ? `${defaultProfile.city} · ${defaultProfile.preferred_currency}`
                          : 'Set delivery city'
                      }
                      icon={
                        <MapPin
                          size={11}
                          color={theme.primary}
                          strokeWidth={2}
                        />
                      }
                    />
                  </Pressable>
                </View>

                {memberSince ? (
                  <Text
                    style={[
                      styles.memberSince,
                      { color: theme.inkTertiary },
                    ]}>
                    {memberSince}
                  </Text>
                ) : null}
              </View>

              {/* Floating 3-up Activity Bento Strip */}
              <View
                style={[
                  styles.activityStrip,
                  {
                    backgroundColor: theme.surface,
                    borderColor: isDark ? theme.border : theme.borderLight,
                    ...Platform.select({
                      web: {
                        boxShadow: isDark
                          ? '0 4px 20px rgba(0, 0, 0, 0.22)'
                          : '0 8px 28px rgba(42, 24, 94, 0.065)',
                      } as ViewStyle,
                      default: {
                        shadowColor: '#2A185E',
                        shadowOpacity: isDark ? 0.2 : 0.07,
                        shadowRadius: 16,
                        shadowOffset: { width: 0, height: 6 },
                        elevation: 2,
                      },
                    }),
                  },
                ]}>
                <Pressable
                  onPress={() => router.push('/wishlist')}
                  accessibilityRole="button"
                  style={({ pressed }) => [
                    styles.activityCell,
                    {
                      backgroundColor: pressed
                        ? theme.surfaceWarm
                        : 'transparent',
                    },
                  ]}>
                  <View
                    style={[
                      styles.activityIconPip,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}>
                    <Heart size={14} color={theme.primary} strokeWidth={2} />
                  </View>
                  <Text style={[styles.activityNumber, { color: theme.ink }]}>
                    {listCount}
                  </Text>
                  <Text
                    style={[
                      styles.activityLabel,
                      { color: theme.inkSecondary },
                    ]}>
                    My List
                  </Text>
                </Pressable>

                <View
                  style={[
                    styles.activityDivider,
                    { backgroundColor: theme.borderLight },
                  ]}
                />

                <Pressable
                  onPress={() => router.push('/catalog?tab=estimates')}
                  accessibilityRole="button"
                  style={({ pressed }) => [
                    styles.activityCell,
                    {
                      backgroundColor: pressed
                        ? theme.surfaceWarm
                        : 'transparent',
                    },
                  ]}>
                  <View
                    style={[
                      styles.activityIconPip,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}>
                    <Calculator
                      size={14}
                      color={theme.primary}
                      strokeWidth={2}
                    />
                  </View>
                  <Text style={[styles.activityNumber, { color: theme.ink }]}>
                    {estimateCount}
                  </Text>
                  <Text
                    style={[
                      styles.activityLabel,
                      { color: theme.inkSecondary },
                    ]}>
                    MAD Quotes
                  </Text>
                </Pressable>

                <View
                  style={[
                    styles.activityDivider,
                    { backgroundColor: theme.borderLight },
                  ]}
                />

                <Pressable
                  onPress={() => router.push('/sessions')}
                  accessibilityRole="button"
                  style={({ pressed }) => [
                    styles.activityCell,
                    {
                      backgroundColor: pressed
                        ? theme.surfaceWarm
                        : 'transparent',
                    },
                  ]}>
                  <View
                    style={[
                      styles.activityIconPip,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}>
                    <Sparkles
                      size={14}
                      color={theme.primary}
                      strokeWidth={2}
                    />
                  </View>
                  <Text style={[styles.activityNumber, { color: theme.ink }]}>
                    {briefCount}
                  </Text>
                  <Text
                    style={[
                      styles.activityLabel,
                      { color: theme.inkSecondary },
                    ]}>
                    AI Briefs
                  </Text>
                </Pressable>
              </View>

              {/* One-tap City Quick Picker when user has no saved delivery city yet */}
              {!loadingProfiles && profiles.length === 0 ? (
                <SettingsSection
                  title="Choose your city in Morocco"
                  footer="Sets your default destination for shipping and MAD landed-cost quotes.">
                  <View style={styles.quickCityWrap}>
                    {MOROCCAN_CITIES.map((preset) => (
                      <Pressable
                        key={preset.city}
                        disabled={savingShipping}
                        onPress={() => void handleSaveShipping(preset)}
                        style={({ pressed }) => [
                          styles.cityChip,
                          {
                            backgroundColor: theme.surfaceSubtle,
                            borderColor: theme.border,
                            opacity: pressed || savingShipping ? 0.7 : 1,
                          },
                        ]}>
                        <MapPin
                          size={12}
                          color={theme.primary}
                          strokeWidth={2}
                        />
                        <Text
                          style={[
                            styles.cityChipText,
                            { color: theme.inkBody },
                          ]}>
                          {preset.city}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                </SettingsSection>
              ) : null}

              {/* Grouped Account Section */}
              <SettingsSection title="Account">
                <SettingsRow
                  icon={<User size={17} color={theme.primary} strokeWidth={1.9} />}
                  title="Personal details"
                  subtitle="Name and email address"
                  value={user?.full_name || 'Add name'}
                  onPress={() => setActiveSheet('profile')}
                />
                <SettingsRow
                  icon={
                    <MapPin size={17} color={theme.primary} strokeWidth={1.9} />
                  }
                  title="Delivery & currency"
                  subtitle={
                    profiles.length > 1
                      ? `${profiles.length} saved destinations`
                      : 'Shipping city for MAD quotes'
                  }
                  value={deliverySummaryValue}
                  onPress={() => setActiveSheet('delivery')}
                />
                <SettingsRow
                  icon={<Lock size={17} color={theme.primary} strokeWidth={1.9} />}
                  title="Security & account"
                  subtitle="Password reset and account status"
                  value="Active"
                  isLast
                  onPress={() => {
                    setDeleteArmed(false);
                    setActiveSheet('security');
                  }}
                />
              </SettingsSection>

              {/* Grouped Preferences Section */}
              <SettingsSection title="Preferences">
                <View style={styles.appearanceBlock}>
                  <View style={styles.appearanceTopRow}>
                    <View
                      style={[
                        styles.inlineIconBox,
                        { backgroundColor: theme.surfaceSubtle },
                      ]}>
                      <Palette
                        size={17}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    </View>
                    <View style={styles.appearanceTextWrap}>
                      <Text
                        style={[styles.appearanceTitle, { color: theme.ink }]}>
                        Appearance
                      </Text>
                      <Text
                        style={[
                          styles.appearanceSub,
                          { color: theme.inkSecondary },
                        ]}>
                        {appearanceLabel}
                      </Text>
                    </View>
                  </View>
                  <SegmentedControl<ThemePreference>
                    value={themePreference}
                    onChange={handleThemePreferenceChange}
                    options={[
                      { value: 'light', label: 'Light' },
                      { value: 'dark', label: 'Dark' },
                      { value: 'system', label: 'System' },
                    ]}
                  />
                </View>
                <View
                  style={[
                    styles.insetDivider,
                    { backgroundColor: theme.borderLight },
                  ]}
                />
                <SettingsRow
                  icon={
                    <Compass
                      size={17}
                      color={theme.primary}
                      strokeWidth={1.9}
                    />
                  }
                  title="App guide"
                  subtitle="Replay the quick ShopAI walkthrough"
                  isLast
                  onPress={() => router.push('/welcome-carousel')}
                />
              </SettingsSection>

              {/* Admin / Curator Studio — strictly hidden from regular shoppers */}
              {canManageCatalogue ? (
                <SettingsSection
                  title={isAdmin ? 'Admin Studio' : 'Curator Studio'}>
                  <SettingsRow
                    icon={
                      <Store
                        size={17}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    }
                    title="Manage catalogue"
                    subtitle="Products, retailers, and ingestion"
                    onPress={() => router.push('/catalog')}
                  />
                  <SettingsRow
                    icon={
                      <ShoppingBag
                        size={17}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    }
                    title="Preview shopper view"
                    subtitle="Switch to the demo shopper account"
                    value={switchingRole ? 'Switching...' : undefined}
                    disabled={switchingRole}
                    onPress={() => void handleSwitchRoleView('user')}
                  />
                  {isAdmin ? (
                    <SettingsRow
                      icon={
                        <Users
                          size={17}
                          color={theme.primary}
                          strokeWidth={1.9}
                        />
                      }
                      title="Registered accounts"
                      subtitle="View members and roles"
                      value={String(directoryUsers.length)}
                      onPress={() => setActiveSheet('directory')}
                    />
                  ) : null}
                  <SettingsRow
                    icon={
                      <Server
                        size={17}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    }
                    title="Backend connection"
                    subtitle={apiOrigin(apiBaseUrl)}
                    trailing={
                      <Badge
                        dot
                        label={
                          health.status === 'online'
                            ? 'Online'
                            : health.status === 'offline'
                              ? 'Offline'
                              : 'Checking'
                        }
                        tone={
                          health.status === 'online'
                            ? 'success'
                            : health.status === 'offline'
                              ? 'danger'
                              : 'warning'
                        }
                      />
                    }
                    isLast
                    onPress={() => setActiveSheet('server')}
                  />
                </SettingsSection>
              ) : null}

              {/* Quiet Grouped Sign Out */}
              <SettingsSection>
                <SettingsRow
                  icon={
                    <LogOut
                      size={17}
                      color={theme.crimson}
                      strokeWidth={1.9}
                    />
                  }
                  title="Sign out"
                  tone="danger"
                  showChevron={false}
                  isLast
                  onPress={handleSignOut}
                />
              </SettingsSection>
            </>
          )}

          {/* Minimal Mobile Colophon */}
          <Text style={[styles.colophon, { color: theme.inkTertiary }]}>
            ShopAI · Morocco · v0.1.0
          </Text>
        </View>
      </ScrollView>

      {/* ─── Sheet: Edit Personal Details ─── */}
      <AccountSheet
        visible={activeSheet === 'profile'}
        title="Personal details"
        subtitle="Update how your name and email appear across ShopAI"
        onClose={() => setActiveSheet(null)}>
        <Field
          label="Full name"
          value={editFullName}
          onChangeText={setEditFullName}
          placeholder="Salma Benali"
        />
        <Field
          label="Email address"
          value={editEmail}
          onChangeText={setEditEmail}
          placeholder="you@example.com"
          autoCapitalize="none"
          keyboardType="email-address"
        />
        <View style={styles.sheetActions}>
          <Button
            label="Save changes"
            size="lg"
            loading={savingProfile}
            onPress={() => void handleUpdateProfile()}
            style={styles.fullWidthBtn}
          />
        </View>
      </AccountSheet>

      {/* ─── Sheet: Delivery & Currency ─── */}
      <AccountSheet
        visible={activeSheet === 'delivery'}
        title="Delivery & currency"
        subtitle="Choose your default city for local shipping and MAD landed-cost quotes"
        onClose={() => {
          resetAddressForm();
          setActiveSheet(null);
        }}>
        {loadingProfiles && profiles.length === 0 ? (
          <LoadingState label="Loading saved addresses..." />
        ) : profiles.length > 0 ? (
          <View style={styles.sheetList}>
            {profiles.map((profile) => (
              <View
                key={profile.id}
                style={[
                  styles.addressCard,
                  {
                    backgroundColor: profile.is_default
                      ? theme.surfaceWarm
                      : theme.surfaceSubtle,
                    borderColor: profile.is_default
                      ? theme.primary
                      : theme.border,
                  },
                ]}>
                <View style={styles.addressTopRow}>
                  <View style={styles.addressInfo}>
                    <View style={styles.inlineRow}>
                      <Text
                        style={[styles.addressCity, { color: theme.ink }]}>
                        {profile.city}
                      </Text>
                      {profile.is_default ? (
                        <Badge
                          label="Default"
                          tone="success"
                          icon={
                            <Check
                              size={11}
                              color={theme.emerald}
                              strokeWidth={2.2}
                            />
                          }
                        />
                      ) : null}
                    </View>
                    <Text
                      style={[
                        styles.metaCopy,
                        { color: theme.inkSecondary },
                      ]}>
                      {profile.country_code}
                      {profile.postal_code ? ` · ${profile.postal_code}` : ''} ·{' '}
                      {profile.preferred_currency}
                    </Text>
                  </View>

                  <View style={styles.addressBtns}>
                    <Pressable
                      onPress={() => openEditAddress(profile)}
                      accessibilityLabel={`Edit ${profile.city}`}
                      hitSlop={6}
                      style={({ pressed }) => [
                        styles.smallIconBtn,
                        {
                          backgroundColor: theme.surface,
                          opacity: pressed ? 0.75 : 1,
                        },
                      ]}>
                      <Pencil
                        size={13}
                        color={theme.ink}
                        strokeWidth={1.9}
                      />
                    </Pressable>
                    <Pressable
                      onPress={() => void handleDeleteShipping(profile.id)}
                      accessibilityLabel={`Remove ${profile.city}`}
                      hitSlop={6}
                      style={({ pressed }) => [
                        styles.smallIconBtn,
                        {
                          backgroundColor: theme.crimsonSoft,
                          opacity: pressed ? 0.75 : 1,
                        },
                      ]}>
                      <Trash2
                        size={13}
                        color={theme.crimson}
                        strokeWidth={1.9}
                      />
                    </Pressable>
                  </View>
                </View>

                {!profile.is_default ? (
                  <Pressable
                    onPress={() => void handleSetDefaultShipping(profile.id)}
                    style={({ pressed }) => [
                      styles.setDefaultPill,
                      {
                        backgroundColor: theme.surface,
                        borderColor: theme.border,
                        opacity: pressed ? 0.8 : 1,
                      },
                    ]}>
                    <Text
                      style={[styles.setDefaultText, { color: theme.ink }]}>
                      Set as default
                    </Text>
                  </Pressable>
                ) : null}
              </View>
            ))}
          </View>
        ) : null}

        {!showAddressForm ? (
          <Button
            label="Add delivery city"
            variant="secondary"
            size="md"
            icon={<Plus size={15} color={theme.ink} strokeWidth={2} />}
            onPress={() => {
              setEditingProfileId(null);
              setCity('');
              setPostalCode('');
              setCountryCode('MA');
              setPreferredCurrency('MAD');
              setShowAddressForm(true);
            }}
          />
        ) : (
          <View
            style={[
              styles.addressFormBox,
              {
                backgroundColor: theme.surfaceSubtle,
                borderColor: theme.border,
              },
            ]}>
            <View style={styles.rowBetween}>
              <Text style={[styles.formHeading, { color: theme.ink }]}>
                {editingProfileId ? 'Edit destination' : 'New destination'}
              </Text>
              <Pressable onPress={resetAddressForm}>
                <Text style={[styles.metaLink, { color: theme.inkSecondary }]}>
                  Cancel
                </Text>
              </Pressable>
            </View>

            <View style={styles.chipWrap}>
              {MOROCCAN_CITIES.map((preset) => {
                const selected = city === preset.city;
                return (
                  <Pressable
                    key={preset.city}
                    onPress={() => {
                      setCity(preset.city);
                      setPostalCode(preset.postal);
                      setCountryCode('MA');
                      setPreferredCurrency('MAD');
                    }}
                    style={[
                      styles.cityChip,
                      {
                        backgroundColor: selected
                          ? theme.ctaBg
                          : theme.surface,
                        borderColor: selected ? theme.ctaBg : theme.border,
                      },
                    ]}>
                    <Text
                      style={[
                        styles.cityChipText,
                        {
                          color: selected ? theme.ctaText : theme.inkBody,
                        },
                      ]}>
                      {preset.city}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <View style={styles.twoCol}>
              <View style={styles.flexOne}>
                <Field
                  label="City"
                  value={city}
                  onChangeText={setCity}
                  placeholder="Casablanca"
                />
              </View>
              <View style={styles.flexOne}>
                <Field
                  label="Postal code"
                  value={postalCode}
                  onChangeText={setPostalCode}
                  placeholder="20000"
                />
              </View>
            </View>

            <Pressable
              onPress={() => setShowAdvancedAddress((v) => !v)}
              style={styles.inlineToggle}>
              <Text style={[styles.metaLink, { color: theme.primary }]}>
                {showAdvancedAddress
                  ? 'Hide country & currency'
                  : 'Change country or currency (default: MA · MAD)'}
              </Text>
            </Pressable>

            {showAdvancedAddress ? (
              <View style={styles.twoCol}>
                <View style={styles.flexOne}>
                  <Field
                    label="Country code"
                    value={countryCode}
                    onChangeText={setCountryCode}
                    placeholder="MA"
                    maxLength={2}
                    autoCapitalize="characters"
                  />
                </View>
                <View style={styles.flexOne}>
                  <Field
                    label="Currency"
                    value={preferredCurrency}
                    onChangeText={setPreferredCurrency}
                    placeholder="MAD"
                    maxLength={3}
                    autoCapitalize="characters"
                  />
                </View>
              </View>
            ) : null}

            <Button
              label={
                editingProfileId ? 'Save destination' : 'Add destination'
              }
              size="md"
              loading={savingShipping}
              onPress={() => void handleSaveShipping()}
            />
          </View>
        )}
      </AccountSheet>

      {/* ─── Sheet: Security & Account ─── */}
      <AccountSheet
        visible={activeSheet === 'security'}
        title="Security & account"
        subtitle="Manage your password and account lifecycle"
        onClose={() => {
          setDeleteArmed(false);
          setBiometricNotice(null);
          setActiveSheet(null);
        }}>
        <View
          style={[
            styles.statusPanel,
            {
              backgroundColor: theme.surfaceSubtle,
              borderColor: theme.border,
            },
          ]}>
          <View style={styles.rowBetween}>
            <View style={styles.inlineRow}>
              <ShieldCheck
                size={18}
                color={theme.emerald}
                strokeWidth={2}
              />
              <Text style={[styles.formHeading, { color: theme.ink }]}>
                Account active
              </Text>
            </View>
            <Badge
              label={user?.role === 'admin' ? 'Admin' : user?.role === 'curator' ? 'Curator' : 'Shopper'}
              tone={canManageCatalogue ? 'accent' : 'neutral'}
            />
          </View>
          <Text style={[styles.metaCopy, { color: theme.inkSecondary }]}>
            Signed in as {user?.email ?? '—'}
            {memberSince ? ` · ${memberSince}` : ''}
          </Text>
        </View>

        <View
          style={[
            styles.statusPanel,
            {
              backgroundColor: theme.surfaceSubtle,
              borderColor: theme.border,
            },
          ]}>
          <View style={styles.rowBetween}>
            <View style={[styles.inlineRow, { flex: 1 }]}>
              <Fingerprint
                size={18}
                color={biometricEnabled ? theme.emerald : theme.inkSecondary}
                strokeWidth={1.9}
              />
              <View style={styles.biometricTextWrap}>
                <Text style={[styles.formHeading, { color: theme.ink }]}>
                  {biometricLabel} unlock
                </Text>
                <Text style={[styles.metaCopy, { color: theme.inkSecondary }]}>
                  {!biometricAvailable
                    ? 'Fingerprint / Face ID unlock is available on iOS and Android devices (native build or Expo Go).'
                    : biometricEnabled
                      ? `Use ${biometricLabel.toLowerCase()} to unlock your saved session.`
                      : biometricEnrolled
                        ? `Require ${biometricLabel.toLowerCase()} before restoring your session on this device.`
                        : `No ${biometricLabel.toLowerCase()} is enrolled on this device.`}
                </Text>
              </View>
            </View>
          </View>
          {biometricNotice ? (
            <Text style={[styles.metaCopy, { color: theme.inkSecondary }]}>
              {biometricNotice}
            </Text>
          ) : null}
          <Button
            label={
              biometricBusy
                ? 'Please wait...'
                : biometricEnabled
                  ? `Disable ${biometricLabel.toLowerCase()}`
                  : `Enable ${biometricLabel.toLowerCase()}`
            }
            variant={biometricEnabled ? 'secondary' : 'primary'}
            size="md"
            loading={biometricBusy}
            disabled={
              biometricBusy ||
              (!biometricEnabled &&
                (!biometricAvailable || !biometricEnrolled))
            }
            onPress={() => void handleToggleBiometrics()}
          />
        </View>

        <Button
          label="Reset password"
          variant="secondary"
          size="lg"
          icon={<KeyRound size={15} color={theme.ink} strokeWidth={1.9} />}
          onPress={() => {
            setActiveSheet(null);
            router.push({
              pathname: '/forgot-password',
              params: user?.email ? { email: user.email } : {},
            });
          }}
        />

        <Divider />

        <View style={styles.dangerZone}>
          <View style={styles.inlineRow}>
            <AlertTriangle
              size={15}
              color={theme.crimson}
              strokeWidth={2}
            />
            <Text style={[styles.formHeading, { color: theme.crimson }]}>
              Delete account
            </Text>
          </View>
          <Text style={[styles.metaCopy, { color: theme.inkSecondary }]}>
            Permanently removes your ShopAI account, saved list, delivery
            profiles, and shopping sessions. This cannot be undone.
          </Text>

          {deleteArmed ? (
            <View style={styles.dangerConfirmStack}>
              <Banner
                tone="danger"
                message="Press Permanently delete to confirm removing your account."
              />
              <View style={styles.dangerBtnRow}>
                <Button
                  label="Cancel"
                  variant="ghost"
                  size="sm"
                  onPress={() => setDeleteArmed(false)}
                />
                <Button
                  label="Permanently delete"
                  variant="danger"
                  size="sm"
                  loading={deletingAccount}
                  onPress={() => void handleDeleteAccount()}
                />
              </View>
            </View>
          ) : (
            <Button
              label="Delete my account"
              variant="danger"
              size="md"
              onPress={() => setDeleteArmed(true)}
            />
          )}
        </View>
      </AccountSheet>

      {/* ─── Sheet: Registered Accounts (Admin only) ─── */}
      <AccountSheet
        visible={activeSheet === 'directory' && isAdmin}
        title={`Registered accounts (${directoryUsers.length})`}
        subtitle="Members provisioned in the ShopAI backend"
        onClose={() => setActiveSheet(null)}>
        <Field
          value={directoryQuery}
          onChangeText={setDirectoryQuery}
          placeholder="Search by name, email, or role..."
          autoCapitalize="none"
          leadingIcon={
            <Search size={15} color={theme.inkTertiary} strokeWidth={1.8} />
          }
        />

        <View style={styles.sheetList}>
          {filteredDirectory.map((acct) => (
            <View
              key={acct.id}
              style={[
                styles.directoryCard,
                {
                  backgroundColor: theme.surfaceSubtle,
                  borderColor: theme.border,
                },
              ]}>
              <View
                style={[
                  styles.miniAvatar,
                  { backgroundColor: theme.surface },
                ]}>
                <Text
                  style={[styles.miniAvatarText, { color: theme.primary }]}>
                  {getInitials(acct.full_name, acct.email)}
                </Text>
              </View>
              <View style={styles.directoryInfo}>
                <Text
                  numberOfLines={1}
                  style={[styles.directoryName, { color: theme.ink }]}>
                  {acct.full_name || acct.email}
                </Text>
                <Text
                  numberOfLines={1}
                  style={[styles.metaCopy, { color: theme.inkSecondary }]}>
                  {acct.email}
                </Text>
              </View>
              <Badge
                label={
                  acct.role === 'admin'
                    ? 'Admin'
                    : acct.role === 'curator'
                      ? 'Curator'
                      : 'Shopper'
                }
                tone={
                  acct.role === 'admin' || acct.role === 'curator'
                    ? 'accent'
                    : 'neutral'
                }
              />
            </View>
          ))}
        </View>
      </AccountSheet>

      {/* ─── Sheet: Backend Server Connection ─── */}
      <AccountSheet
        visible={activeSheet === 'server'}
        title="Backend connection"
        subtitle="Configure the ShopAI API origin and check live health"
        onClose={() => {
          setPendingUrl(null);
          setUrlError(null);
          setActiveSheet(null);
        }}>
        <View style={styles.rowBetween}>
          <Text style={[styles.formHeading, { color: theme.ink }]}>
            Service status
          </Text>
          <Badge
            dot
            label={
              health.status === 'online'
                ? 'Online'
                : health.status === 'offline'
                  ? 'Offline'
                  : 'Checking'
            }
            tone={
              health.status === 'online'
                ? 'success'
                : health.status === 'offline'
                  ? 'danger'
                  : 'warning'
            }
          />
        </View>

        <Field
          label="API base URL"
          value={urlInput}
          onChangeText={setUrlInput}
          placeholder="http://localhost:8000/api/v1"
          autoCapitalize="none"
          autoCorrect={false}
          leadingIcon={
            <Server size={15} color={theme.inkTertiary} strokeWidth={1.6} />
          }
          helper="For Expo Go on a phone, use your computer's local Wi-Fi IP."
        />

        {urlError ? (
          <Text style={[styles.metaCopy, { color: theme.crimson }]}>
            {urlError}
          </Text>
        ) : null}

        {trustedOrigin === null ? (
          <Banner
            tone="warning"
            message={`Origin not trusted yet: ${apiOrigin(apiBaseUrl)}. Press Save & Ping to trust it.`}
          />
        ) : null}

        {pendingUrl ? (
          <Banner
            tone="warning"
            message={`Switch from ${apiOrigin(apiBaseUrl)} to ${apiOrigin(pendingUrl)}? You will be signed out. Press Trust & switch to continue.`}
          />
        ) : null}

        {health.data ? (
          <Text style={[styles.metaCopy, { color: theme.emerald }]}>
            {health.data.service}
          </Text>
        ) : health.error ? (
          <Text style={[styles.metaCopy, { color: theme.crimson }]}>
            {health.error}
          </Text>
        ) : null}

        <View style={styles.serverBtnRow}>
          <Button
            label={pendingUrl ? 'Trust & switch' : 'Save & Ping'}
            size="sm"
            onPress={() => void handleSaveApiUrl()}
          />
          {pendingUrl ? (
            <Button
              label="Cancel"
              variant="ghost"
              size="sm"
              onPress={() => setPendingUrl(null)}
            />
          ) : null}
          <Button
            label="Reset default"
            variant="ghost"
            size="sm"
            onPress={() => {
              void resetApiBaseUrl().then(() =>
                checkHealth(DEFAULT_API_BASE_URL),
              );
            }}
          />
        </View>

        {userId ? (
          <>
            <Divider />
            <View style={styles.monoBox}>
              <Text
                style={[styles.metaCopy, { color: theme.inkSecondary }]}>
                Account ID
              </Text>
              <MonoText>{userId}</MonoText>
            </View>
          </>
        ) : null}
      </AccountSheet>

      {/* ─── Sheet: Quick Sign In / Register (supports ?mode=login|register) ─── */}
      <AccountSheet
        visible={activeSheet === 'auth' && !isAuthenticated}
        title={authMode === 'login' ? 'Sign in' : 'Create account'}
        subtitle="Sync your saved list, delivery city, and MAD quotes"
        onClose={() => {
          setSocialNotice(null);
          setActiveSheet(null);
        }}>
        <SegmentedControl
          value={authMode}
          onChange={(next) => {
            setSocialNotice(null);
            setAuthMode(next);
          }}
          options={[
            { value: 'login', label: 'Sign in' },
            { value: 'register', label: 'Create account' },
          ]}
        />
        {socialNotice ? (
          <Banner
            tone="warning"
            message={socialNotice}
            onDismiss={() => setSocialNotice(null)}
          />
        ) : null}
        {authMode === 'register' ? (
          <Field
            label="Full name"
            value={fullName}
            onChangeText={setFullName}
            placeholder="Salma Benali"
          />
        ) : null}
        <Field
          label="Email"
          value={email}
          onChangeText={setEmail}
          placeholder="you@example.com"
          keyboardType="email-address"
          autoCapitalize="none"
        />
        <Field
          label="Password"
          value={password}
          onChangeText={setPassword}
          placeholder={
            authMode === 'register'
              ? 'At least 8 characters'
              : 'Enter your password'
          }
          secureTextEntry
          onSubmitEditing={() => void handleAuthSubmit()}
        />
        <Button
          label={authMode === 'login' ? 'Sign in' : 'Create account'}
          size="lg"
          loading={authBusy}
          onPress={() => void handleAuthSubmit()}
        />
        <View style={styles.socialDividerRow}>
          <View
            style={[
              styles.socialDividerRule,
              { backgroundColor: theme.border },
            ]}
          />
          <Text
            style={[
              styles.socialDividerLabel,
              { color: theme.inkSecondary },
            ]}>
            or continue with
          </Text>
          <View
            style={[
              styles.socialDividerRule,
              { backgroundColor: theme.border },
            ]}
          />
        </View>
        <View style={styles.socialBtnRow}>
          <Pressable
            onPress={() => handleSocialSignIn('Apple')}
            accessibilityRole="button"
            accessibilityLabel="Continue with Apple"
            style={({ pressed }) => [
              styles.socialBtn,
              {
                backgroundColor: theme.surfaceSubtle,
                borderColor: theme.border,
                opacity: pressed ? 0.78 : 1,
              },
            ]}>
            <AppleLogo color={theme.ink} />
            <Text style={[styles.socialBtnText, { color: theme.ink }]}>
              Apple
            </Text>
          </Pressable>
          <Pressable
            onPress={() => handleSocialSignIn('Google')}
            accessibilityRole="button"
            accessibilityLabel="Continue with Google"
            style={({ pressed }) => [
              styles.socialBtn,
              {
                backgroundColor: theme.surfaceSubtle,
                borderColor: theme.border,
                opacity: pressed ? 0.78 : 1,
              },
            ]}>
            <GoogleLogo />
            <Text style={[styles.socialBtnText, { color: theme.ink }]}>
              Google
            </Text>
          </Pressable>
        </View>
        {authMode === 'login' ? (
          <Pressable
            onPress={() => {
              setSocialNotice(null);
              setActiveSheet(null);
              router.push('/forgot-password');
            }}
            style={styles.forgotLink}>
            <Text style={[styles.metaLink, { color: theme.primary }]}>
              Forgot your password?
            </Text>
          </Pressable>
        ) : null}
      </AccountSheet>
    </SafeAreaView>
  );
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
    paddingTop: Spacing.two + 4,
    paddingBottom: BottomTabInset + Spacing.five,
    alignItems: 'center',
  },
  mobileWebPad: {
    paddingBottom: 128,
  },
  desktopWebPad: {
    paddingHorizontal: Spacing.five,
    paddingTop: Spacing.four,
    paddingBottom: 128,
  },
  column: {
    width: '100%',
    gap: 22,
  },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: 42,
  },
  topBarTitle: {
    fontSize: 24,
    fontWeight: '700',
    letterSpacing: -0.5,
    fontFamily: Fonts.sans,
  },
  topBarActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  editPillBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 13,
    height: 36,
    borderRadius: Radii.pill,
  },
  editPillText: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  heroWrap: {
    alignItems: 'center',
    paddingTop: 10,
    paddingBottom: 4,
    gap: 12,
    position: 'relative',
    overflow: 'visible',
  },
  heroTextStack: {
    alignItems: 'center',
    gap: 3,
  },
  heroName: {
    fontSize: 24,
    fontWeight: '700',
    letterSpacing: -0.5,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  heroEmail: {
    fontSize: 14,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  heroMetaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 2,
  },
  memberSince: {
    fontSize: 12,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  guestAvatarRing: {
    width: 92,
    height: 92,
    borderRadius: 46,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  guestAvatarCore: {
    width: 78,
    height: 78,
    borderRadius: 39,
    alignItems: 'center',
    justifyContent: 'center',
  },
  guestSubtitle: {
    fontSize: 14,
    lineHeight: 20,
    textAlign: 'center',
    maxWidth: 320,
    fontFamily: Fonts.sans,
  },
  guestCtaStack: {
    width: '100%',
    gap: 10,
    marginTop: 8,
  },
  fullWidthBtn: {
    width: '100%',
  },
  socialDividerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    marginTop: 4,
    marginBottom: 2,
  },
  socialDividerRule: {
    flex: 1,
    height: StyleSheet.hairlineWidth,
  },
  socialDividerLabel: {
    fontSize: 12.5,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  socialBtnRow: {
    flexDirection: 'row',
    gap: 10,
    width: '100%',
  },
  socialBtn: {
    flex: 1,
    height: 48,
    borderRadius: Radii.md,
    borderWidth: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 9,
  },
  socialBtnText: {
    fontSize: 14.5,
    fontWeight: '600',
    letterSpacing: -0.1,
    fontFamily: Fonts.sans,
  },
  demoLinkBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingVertical: 10,
  },
  demoLinkText: {
    fontSize: 13.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  activityStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: Radii.lg,
    borderWidth: 1,
    overflow: 'hidden',
  },
  activityCell: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 15,
    paddingHorizontal: 8,
    gap: 5,
  },
  activityIconPip: {
    width: 30,
    height: 30,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 1,
  },
  activityNumber: {
    fontSize: 20,
    fontWeight: '700',
    letterSpacing: -0.4,
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  activityLabel: {
    fontSize: 12,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  activityDivider: {
    width: StyleSheet.hairlineWidth,
    height: 44,
  },
  quickCityWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    padding: 15,
  },
  cityChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  cityChipText: {
    fontSize: 13,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  appearanceBlock: {
    paddingHorizontal: 15,
    paddingVertical: 14,
    gap: 12,
  },
  appearanceTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 13,
  },
  inlineIconBox: {
    width: 36,
    height: 36,
    borderRadius: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  appearanceTextWrap: {
    flex: 1,
    gap: 2,
  },
  appearanceTitle: {
    fontSize: 15,
    fontWeight: '600',
    letterSpacing: -0.15,
    fontFamily: Fonts.sans,
  },
  appearanceSub: {
    fontSize: 12.5,
    fontFamily: Fonts.sans,
  },
  insetDivider: {
    height: StyleSheet.hairlineWidth,
    marginLeft: 64,
  },
  colophon: {
    textAlign: 'center',
    fontSize: 12,
    fontWeight: '500',
    paddingTop: 4,
    paddingBottom: 8,
    fontFamily: Fonts.sans,
  },
  sheetActions: {
    paddingTop: 4,
  },
  sheetList: {
    gap: 10,
  },
  addressCard: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
    gap: 10,
  },
  addressTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  addressInfo: {
    flex: 1,
    gap: 3,
  },
  addressCity: {
    fontSize: 15.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  addressBtns: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  smallIconBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  setDefaultPill: {
    alignSelf: 'flex-start',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  setDefaultText: {
    fontSize: 12.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  addressFormBox: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
    gap: 12,
  },
  formHeading: {
    fontSize: 14.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  twoCol: {
    flexDirection: 'row',
    gap: 10,
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 140,
  },
  inlineToggle: {
    alignSelf: 'flex-start',
  },
  metaLink: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  metaCopy: {
    fontSize: 12.5,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  inlineRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  statusPanel: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
    gap: 8,
  },
  biometricTextWrap: {
    flex: 1,
    gap: 2,
  },
  dangerZone: {
    gap: 10,
  },
  dangerConfirmStack: {
    gap: 10,
  },
  dangerBtnRow: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 8,
  },
  directoryCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 12,
  },
  miniAvatar: {
    width: 38,
    height: 38,
    borderRadius: 19,
    alignItems: 'center',
    justifyContent: 'center',
  },
  miniAvatarText: {
    fontSize: 13,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  directoryInfo: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  directoryName: {
    fontSize: 14.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  serverBtnRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  monoBox: {
    gap: 4,
  },
  forgotLink: {
    alignSelf: 'center',
    paddingVertical: 4,
  },
});
