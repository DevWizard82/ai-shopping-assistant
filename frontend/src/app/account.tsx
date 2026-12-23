import { useLocalSearchParams, useRouter } from 'expo-router';
import {
  Calculator,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Compass,
  LogOut,
  MapPin,
  Pencil,
  RefreshCw,
  Server,
  Shield,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useState } from 'react';
import {
  Pressable,
  StyleSheet,
  Text,
  View,
  type GestureResponderEvent,
} from 'react-native';

import {
  landedCostApi,
  sessionsApi,
  shippingProfilesApi,
  usersApi,
  wishlistApi,
  type ShippingProfileRead,
  type UserRead,
} from '@/api';
import { AnimatedThemeToggler } from '@/components/ui/animated-theme-toggler';
import {
  Badge,
  Banner,
  Button,
  Card,
  Divider,
  EmptyState,
  Field,
  LoadingState,
  MonoText,
  ScreenShell,
  SectionTitle,
  SegmentedControl,
  useIsDesktopWeb,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { apiOrigin, normalizeApiBaseUrl } from '@/lib/origin';
import {
  useThemePreference,
  type ThemePreference,
} from '@/lib/theme-preference';
import { runThemeTransition } from '@/lib/theme-transition';

type AuthMode = 'login' | 'register';

const MOROCCAN_CITIES = [
  { city: 'Casablanca', postal: '20000' },
  { city: 'Rabat', postal: '10000' },
  { city: 'Marrakech', postal: '40000' },
  { city: 'Tangier', postal: '90000' },
  { city: 'Fes', postal: '30000' },
  { city: 'Agadir', postal: '80000' },
] as const;

function getInitials(name?: string | null, email?: string | null): string {
  const source = (name || email || 'S').trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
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
    role,
    user,
    userId,
    login,
    register,
    loginAsDemo,
    logout,
    setUser,
  } = useApp();

  // Auth form
  const [authMode, setAuthMode] = useState<AuthMode>(
    params.mode === 'register' ? 'register' : 'login',
  );
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [authBusy, setAuthBusy] = useState(false);

  // Consumer profile UI state
  const [showEditProfile, setShowEditProfile] = useState(false);
  const [showAddAddress, setShowAddAddress] = useState(false);
  const [showAdvancedAddress, setShowAdvancedAddress] = useState(false);
  const [showGuestServer, setShowGuestServer] = useState(false);
  const [showAdminTools, setShowAdminTools] = useState(true);

  // Quick shopper counters
  const [listCount, setListCount] = useState(0);
  const [estimateCount, setEstimateCount] = useState(0);
  const [briefCount, setBriefCount] = useState(0);

  // Admin tools
  const [switchingRole, setSwitchingRole] = useState(false);
  const [directoryUsers, setDirectoryUsers] = useState<UserRead[]>([]);

  // Profile edit
  const [editFullName, setEditFullName] = useState('');
  const [editEmail, setEditEmail] = useState('');
  const [savingProfile, setSavingProfile] = useState(false);

  // Shipping profiles
  const [profiles, setProfiles] = useState<ShippingProfileRead[]>([]);
  const [loadingProfiles, setLoadingProfiles] = useState(false);
  const [city, setCity] = useState('');
  const [countryCode, setCountryCode] = useState('MA');
  const [postalCode, setPostalCode] = useState('');
  const [preferredCurrency, setPreferredCurrency] = useState('MAD');
  const [savingShipping, setSavingShipping] = useState(false);

  // API settings (Admin / Developer only)
  const [urlInput, setUrlInput] = useState(apiBaseUrl);
  const [pendingUrl, setPendingUrl] = useState<string | null>(null);
  const [urlError, setUrlError] = useState<string | null>(null);

  const [feedback, setFeedback] = useState<{
    tone: 'success' | 'danger';
    message: string;
  } | null>(null);

  useEffect(() => {
    if (params.mode === 'register' || params.mode === 'login') {
      setAuthMode(params.mode);
    }
  }, [params.mode]);

  useEffect(() => {
    setUrlInput(apiBaseUrl);
  }, [apiBaseUrl]);

  useEffect(() => {
    if (user) {
      setEditFullName(user.full_name ?? '');
      setEditEmail(user.email);
    }
  }, [user]);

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
        landedCostApi.list(0, 50).catch(() => ({ items: [], total_returned: 0, skip: 0, limit: 50 })),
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

  const defaultProfile =
    profiles.find((p) => p.is_default) ?? profiles[0] ?? null;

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
        setFeedback({ tone: 'success', message: 'Welcome back.' });
      } else {
        await register(email, password, fullName);
        setFeedback({
          tone: 'success',
          message: 'Account created. Welcome to ShopAI.',
        });
        router.replace('/');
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
      setShowEditProfile(false);
      setFeedback({ tone: 'success', message: 'Profile updated.' });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not save profile',
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleCreateShipping = async (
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
      await shippingProfilesApi.create({
        country_code: (countryCode.trim() || 'MA').toUpperCase(),
        city: nextCity,
        postal_code: nextPostal || null,
        preferred_currency: (preferredCurrency.trim() || 'MAD').toUpperCase(),
        is_default: profiles.length === 0,
      });
      setCity('');
      setPostalCode('');
      setShowAddAddress(false);
      setFeedback({
        tone: 'success',
        message: `${nextCity} added to your delivery destinations.`,
      });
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

  const handleSignOut = () => {
    void logout().then(() => {
      router.replace('/sign-in');
    });
  };

  const renderServerControls = () => (
    <View style={styles.serverStack}>
      <View style={styles.rowBetween}>
        <Text style={[styles.subSectionTitle, { color: theme.ink }]}>
          Backend connection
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
      <View style={styles.actionRow}>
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
          label="Reset Default"
          variant="ghost"
          size="sm"
          onPress={() => {
            void resetApiBaseUrl().then(() =>
              checkHealth('http://localhost:8000/api/v1'),
            );
          }}
        />
      </View>
    </View>
  );

  return (
    <ScreenShell
      title={isAuthenticated ? 'Profile' : 'Welcome'}
      subtitle={
        isAuthenticated
          ? 'Your preferences, Moroccan delivery city, and saved shopping activity'
          : 'Sign in to sync your shopping list, AI briefs, and MAD estimates'
      }>
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}

      <View style={isDesktop ? styles.desktopCols : styles.stackedCols}>
        {/* Primary Column */}
        <View style={isDesktop ? styles.primaryCol : styles.fullCol}>
          {!isAuthenticated ? (
            <Card variant="elevated" padding="lg">
              <SectionTitle
                title={authMode === 'login' ? 'Sign in' : 'Create your account'}
                subtitle="Keep your shopping list, delivery city, and landed-cost quotes in sync"
                right={
                  <ShieldCheck
                    size={18}
                    color={theme.primary}
                    strokeWidth={1.8}
                  />
                }
              />
              <SegmentedControl
                value={authMode}
                onChange={setAuthMode}
                options={[
                  { value: 'login', label: 'Sign in' },
                  { value: 'register', label: 'Create account' },
                ]}
              />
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
              {authMode === 'login' ? (
                <Pressable
                  onPress={() => router.push('/forgot-password')}
                  style={styles.forgotLink}>
                  <Text style={[styles.forgotText, { color: theme.primary }]}>
                    Forgot your password?
                  </Text>
                </Pressable>
              ) : null}
            </Card>
          ) : (
            <>
              {/* Consumer Profile Hero Card */}
              <Card variant="elevated" padding="lg">
                <View style={styles.heroRow}>
                  <View
                    style={[
                      styles.avatarCircle,
                      {
                        backgroundColor: theme.surfaceSubtle,
                        borderColor: theme.borderStrong,
                      },
                    ]}>
                    <Text
                      style={[styles.avatarText, { color: theme.primary }]}>
                      {getInitials(user?.full_name, user?.email)}
                    </Text>
                  </View>
                  <View style={styles.heroInfo}>
                    <View style={styles.heroNameRow}>
                      <Text style={[styles.heroName, { color: theme.ink }]}>
                        {user?.full_name || 'ShopAI Member'}
                      </Text>
                      {canManageCatalogue ? (
                        <Badge
                          label={isAdmin ? 'Admin' : 'Curator'}
                          tone="accent"
                          icon={
                            <Shield
                              size={11}
                              color={theme.primary}
                              strokeWidth={2}
                            />
                          }
                        />
                      ) : null}
                    </View>
                    <Text
                      style={[
                        styles.heroEmail,
                        { color: theme.inkSecondary },
                      ]}>
                      {user?.email ?? ''}
                    </Text>
                    <View style={styles.tagRow}>
                      <Badge
                        label={
                          defaultProfile
                            ? `${defaultProfile.city} · ${defaultProfile.preferred_currency}`
                            : 'Morocco · MAD'
                        }
                        icon={
                          <MapPin
                            size={11}
                            color={theme.primary}
                            strokeWidth={2}
                          />
                        }
                      />
                    </View>
                  </View>
                </View>

                {/* Quick activity stats — tappable shortcuts */}
                <View
                  style={[
                    styles.statsStrip,
                    { backgroundColor: theme.surfaceSubtle },
                  ]}>
                  <Pressable
                    onPress={() => router.push('/wishlist')}
                    style={({ pressed }) => [
                      styles.statCell,
                      { opacity: pressed ? 0.75 : 1 },
                    ]}>
                    <Text style={[styles.statNumber, { color: theme.ink }]}>
                      {listCount}
                    </Text>
                    <Text
                      style={[styles.statLabel, { color: theme.inkSecondary }]}>
                      My List
                    </Text>
                  </Pressable>

                  <View
                    style={[
                      styles.statDivider,
                      { backgroundColor: theme.border },
                    ]}
                  />

                  <Pressable
                    onPress={() => router.push('/catalog?tab=estimates')}
                    style={({ pressed }) => [
                      styles.statCell,
                      { opacity: pressed ? 0.75 : 1 },
                    ]}>
                    <Text style={[styles.statNumber, { color: theme.ink }]}>
                      {estimateCount}
                    </Text>
                    <Text
                      style={[styles.statLabel, { color: theme.inkSecondary }]}>
                      MAD Quotes
                    </Text>
                  </Pressable>

                  <View
                    style={[
                      styles.statDivider,
                      { backgroundColor: theme.border },
                    ]}
                  />

                  <Pressable
                    onPress={() => router.push('/sessions')}
                    style={({ pressed }) => [
                      styles.statCell,
                      { opacity: pressed ? 0.75 : 1 },
                    ]}>
                    <Text style={[styles.statNumber, { color: theme.ink }]}>
                      {briefCount}
                    </Text>
                    <Text
                      style={[styles.statLabel, { color: theme.inkSecondary }]}>
                      AI Requests
                    </Text>
                  </Pressable>
                </View>
              </Card>

              {/* Delivery Destinations Card */}
              <Card padding="md">
                <SectionTitle
                  title="Delivery in Morocco"
                  subtitle="Used for local shipping and MAD landed-cost quotes"
                  right={
                    <Button
                      label={showAddAddress ? 'Close' : 'Add city'}
                      variant="secondary"
                      size="sm"
                      onPress={() => setShowAddAddress((v) => !v)}
                    />
                  }
                />

                {loadingProfiles && profiles.length === 0 ? (
                  <LoadingState label="Loading saved addresses..." />
                ) : profiles.length === 0 ? (
                  <View style={styles.emptyAddressWrap}>
                    <Text
                      style={[
                        styles.metaCopy,
                        { color: theme.inkSecondary },
                      ]}>
                      Tap your city to set a default delivery destination:
                    </Text>
                    <View style={styles.chipWrap}>
                      {MOROCCAN_CITIES.map((preset) => (
                        <Pressable
                          key={preset.city}
                          disabled={savingShipping}
                          onPress={() => void handleCreateShipping(preset)}
                          style={({ pressed }) => [
                            styles.cityChip,
                            {
                              backgroundColor: theme.surfaceSubtle,
                              borderColor: theme.border,
                              opacity: pressed ? 0.8 : 1,
                            },
                          ]}>
                          <MapPin
                            size={12}
                            color={theme.primary}
                            strokeWidth={1.9}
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
                  </View>
                ) : (
                  <View style={styles.profileList}>
                    {profiles.map((profile) => (
                      <View
                        key={profile.id}
                        style={[
                          styles.addressRow,
                          {
                            borderColor: profile.is_default
                              ? theme.primary
                              : theme.border,
                            backgroundColor: profile.is_default
                              ? theme.surfaceWarm
                              : theme.surfaceSubtle,
                          },
                        ]}>
                        <View style={styles.rowBetween}>
                          <View style={styles.titleBlock}>
                            <View style={styles.tagRow}>
                              <Text
                                style={[
                                  styles.itemTitle,
                                  { color: theme.ink },
                                ]}>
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
                              {profile.postal_code
                                ? ` · ${profile.postal_code}`
                                : ''}{' '}
                              · {profile.preferred_currency}
                            </Text>
                          </View>

                          <View style={styles.actionRow}>
                            {!profile.is_default ? (
                              <Button
                                label="Set default"
                                variant="secondary"
                                size="sm"
                                onPress={() =>
                                  void handleSetDefaultShipping(profile.id)
                                }
                              />
                            ) : null}
                            <Pressable
                              onPress={() =>
                                void handleDeleteShipping(profile.id)
                              }
                              accessibilityLabel="Remove address"
                              hitSlop={8}
                              style={[
                                styles.iconDangerBtn,
                                { backgroundColor: theme.crimsonSoft },
                              ]}>
                              <Trash2
                                size={14}
                                color={theme.crimson}
                                strokeWidth={1.9}
                              />
                            </Pressable>
                          </View>
                        </View>
                      </View>
                    ))}
                  </View>
                )}

                {showAddAddress ? (
                  <View
                    style={[
                      styles.addDrawer,
                      {
                        borderTopColor: theme.border,
                      },
                    ]}>
                    <View style={styles.chipWrap}>
                      {MOROCCAN_CITIES.map((preset) => (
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
                              backgroundColor:
                                city === preset.city
                                  ? theme.ctaBg
                                  : theme.surfaceSubtle,
                              borderColor:
                                city === preset.city
                                  ? theme.ctaBg
                                  : theme.borderLight,
                            },
                          ]}>
                          <Text
                            style={[
                              styles.cityChipText,
                              {
                                color:
                                  city === preset.city
                                    ? theme.ctaText
                                    : theme.inkBody,
                              },
                            ]}>
                            {preset.city}
                          </Text>
                        </Pressable>
                      ))}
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
                          label="Postal code (optional)"
                          value={postalCode}
                          onChangeText={setPostalCode}
                          placeholder="20000"
                        />
                      </View>
                    </View>

                    <Pressable
                      onPress={() => setShowAdvancedAddress((v) => !v)}
                      style={styles.inlineToggle}>
                      <Text
                        style={[
                          styles.metaCopy,
                          { color: theme.primary, fontWeight: '600' },
                        ]}>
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

                    <View style={styles.endRow}>
                      <Button
                        label="Save destination"
                        loading={savingShipping}
                        onPress={() => void handleCreateShipping()}
                      />
                    </View>
                  </View>
                ) : null}
              </Card>

              {/* Grouped Settings Rows */}
              <Card padding="md">
                <SectionTitle title="Account & preferences" />

                <View style={styles.settingsGroup}>
                  <Pressable
                    onPress={() => setShowEditProfile((v) => !v)}
                    style={({ pressed }) => [
                      styles.settingRow,
                      {
                        backgroundColor: theme.surfaceSubtle,
                        opacity: pressed ? 0.85 : 1,
                      },
                    ]}>
                    <View
                      style={[
                        styles.settingIconBox,
                        { backgroundColor: theme.surface },
                      ]}>
                      <Pencil
                        size={15}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    </View>
                    <View style={styles.settingTextCol}>
                      <Text
                        style={[styles.settingTitle, { color: theme.ink }]}>
                        Personal information
                      </Text>
                      <Text
                        style={[
                          styles.metaCopy,
                          { color: theme.inkSecondary },
                        ]}>
                        Update your display name or email
                      </Text>
                    </View>
                    {showEditProfile ? (
                      <ChevronUp
                        size={17}
                        color={theme.inkSecondary}
                        strokeWidth={1.8}
                      />
                    ) : (
                      <ChevronDown
                        size={17}
                        color={theme.inkSecondary}
                        strokeWidth={1.8}
                      />
                    )}
                  </Pressable>

                  {showEditProfile ? (
                    <View
                      style={[
                        styles.inlineEditPanel,
                        {
                          backgroundColor: theme.surfaceWarm,
                          borderColor: theme.border,
                        },
                      ]}>
                      <View style={styles.twoCol}>
                        <View style={styles.flexOne}>
                          <Field
                            label="Full name"
                            value={editFullName}
                            onChangeText={setEditFullName}
                            placeholder="Your name"
                          />
                        </View>
                        <View style={styles.flexOne}>
                          <Field
                            label="Email"
                            value={editEmail}
                            onChangeText={setEditEmail}
                            autoCapitalize="none"
                            keyboardType="email-address"
                          />
                        </View>
                      </View>
                      <View style={styles.endRow}>
                        <Button
                          label="Save changes"
                          size="sm"
                          loading={savingProfile}
                          onPress={() => void handleUpdateProfile()}
                        />
                      </View>
                    </View>
                  ) : null}

                  <Pressable
                    onPress={() => router.push('/catalog?tab=estimates')}
                    style={({ pressed }) => [
                      styles.settingRow,
                      {
                        backgroundColor: theme.surfaceSubtle,
                        opacity: pressed ? 0.85 : 1,
                      },
                    ]}>
                    <View
                      style={[
                        styles.settingIconBox,
                        { backgroundColor: theme.surface },
                      ]}>
                      <Calculator
                        size={15}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    </View>
                    <View style={styles.settingTextCol}>
                      <Text
                        style={[styles.settingTitle, { color: theme.ink }]}>
                        Saved landed-cost estimates
                      </Text>
                      <Text
                        style={[
                          styles.metaCopy,
                          { color: theme.inkSecondary },
                        ]}>
                        View your saved customs, shipping & FX snapshots in MAD
                      </Text>
                    </View>
                    <ChevronRight
                      size={17}
                      color={theme.inkSecondary}
                      strokeWidth={1.8}
                    />
                  </Pressable>

                  <Pressable
                    onPress={() => router.push('/sessions')}
                    style={({ pressed }) => [
                      styles.settingRow,
                      {
                        backgroundColor: theme.surfaceSubtle,
                        opacity: pressed ? 0.85 : 1,
                      },
                    ]}>
                    <View
                      style={[
                        styles.settingIconBox,
                        { backgroundColor: theme.surface },
                      ]}>
                      <Sparkles
                        size={15}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    </View>
                    <View style={styles.settingTextCol}>
                      <Text
                        style={[styles.settingTitle, { color: theme.ink }]}>
                        AI shopping requests
                      </Text>
                      <Text
                        style={[
                          styles.metaCopy,
                          { color: theme.inkSecondary },
                        ]}>
                        Review your active budgets and curated matches
                      </Text>
                    </View>
                    <ChevronRight
                      size={17}
                      color={theme.inkSecondary}
                      strokeWidth={1.8}
                    />
                  </Pressable>

                  <Pressable
                    onPress={() => router.push('/welcome-carousel')}
                    style={({ pressed }) => [
                      styles.settingRow,
                      {
                        backgroundColor: theme.surfaceSubtle,
                        opacity: pressed ? 0.85 : 1,
                      },
                    ]}>
                    <View
                      style={[
                        styles.settingIconBox,
                        { backgroundColor: theme.surface },
                      ]}>
                      <Compass
                        size={15}
                        color={theme.primary}
                        strokeWidth={1.9}
                      />
                    </View>
                    <View style={styles.settingTextCol}>
                      <Text
                        style={[styles.settingTitle, { color: theme.ink }]}>
                        App guide
                      </Text>
                      <Text
                        style={[
                          styles.metaCopy,
                          { color: theme.inkSecondary },
                        ]}>
                        Replay the quick introduction to ShopAI
                      </Text>
                    </View>
                    <ChevronRight
                      size={17}
                      color={theme.inkSecondary}
                      strokeWidth={1.8}
                    />
                  </Pressable>
                </View>
              </Card>
            </>
          )}
        </View>

        {/* Secondary Column: Appearance (+ Admin Studio strictly for admins/curators) */}
        <View style={isDesktop ? styles.sideCol : styles.fullCol}>
          <Card variant="elevated" padding="md">
            <SectionTitle
              title="Appearance"
              subtitle={isDark ? 'Midnight Violet dark mode' : 'Soft Lavender light mode'}
              right={
                <AnimatedThemeToggler
                  size={34}
                  iconSize={16}
                  strokeWidth={1.8}
                  iconColor={theme.primary}
                />
              }
            />
            <SegmentedControl<ThemePreference>
              value={themePreference}
              onChange={handleThemePreferenceChange}
              options={[
                { value: 'light', label: 'Light' },
                { value: 'dark', label: 'Dark' },
                { value: 'system', label: 'System' },
              ]}
            />
          </Card>

          {isAuthenticated ? (
            <Button
              label="Sign out"
              variant="danger"
              size="lg"
              icon={<LogOut size={15} color={theme.crimson} strokeWidth={1.9} />}
              onPress={handleSignOut}
            />
          ) : (
            <Card padding="md">
              <Pressable
                onPress={() => setShowGuestServer((v) => !v)}
                style={styles.rowBetween}>
                <Text style={[styles.metaCopy, { color: theme.inkSecondary }]}>
                  Server connection settings
                </Text>
                {showGuestServer ? (
                  <ChevronUp
                    size={16}
                    color={theme.inkSecondary}
                    strokeWidth={1.8}
                  />
                ) : (
                  <ChevronDown
                    size={16}
                    color={theme.inkSecondary}
                    strokeWidth={1.8}
                  />
                )}
              </Pressable>
              {showGuestServer ? renderServerControls() : null}
            </Card>
          )}

          {/* Admin & Curator Studio — NEVER shown to regular shoppers */}
          {canManageCatalogue ? (
            <Card variant="warm" padding="md">
              <Pressable
                onPress={() => setShowAdminTools((v) => !v)}
                style={styles.rowBetween}>
                <View style={styles.tagRow}>
                  <Shield size={16} color={theme.primary} strokeWidth={2} />
                  <Text style={[styles.subSectionTitle, { color: theme.ink }]}>
                    {isAdmin ? 'Admin Studio' : 'Curator Studio'}
                  </Text>
                </View>
                {showAdminTools ? (
                  <ChevronUp
                    size={17}
                    color={theme.inkSecondary}
                    strokeWidth={1.8}
                  />
                ) : (
                  <ChevronDown
                    size={17}
                    color={theme.inkSecondary}
                    strokeWidth={1.8}
                  />
                )}
              </Pressable>

              {showAdminTools ? (
                <View style={styles.adminBody}>
                  {userId ? <MonoText>ID: {userId}</MonoText> : null}

                  <View style={styles.actionRow}>
                    <Button
                      label="Preview Shopper View"
                      variant="secondary"
                      size="sm"
                      loading={switchingRole}
                      icon={
                        <ShoppingBag
                          size={13}
                          color={theme.ink}
                          strokeWidth={1.9}
                        />
                      }
                      onPress={() => void handleSwitchRoleView('user')}
                    />
                    <Button
                      label="Manage Catalogue"
                      size="sm"
                      icon={
                        <RefreshCw
                          size={13}
                          color={theme.ctaText}
                          strokeWidth={1.9}
                        />
                      }
                      onPress={() => router.push('/catalog')}
                    />
                  </View>

                  {isAdmin && directoryUsers.length > 0 ? (
                    <>
                      <Divider />
                      <View style={styles.rowBetween}>
                        <Text
                          style={[
                            styles.subSectionTitle,
                            { color: theme.ink },
                          ]}>
                          Registered accounts ({directoryUsers.length})
                        </Text>
                        <Users
                          size={15}
                          color={theme.primary}
                          strokeWidth={1.8}
                        />
                      </View>
                      <View style={styles.profileList}>
                        {directoryUsers.map((acct) => (
                          <View
                            key={acct.id}
                            style={[
                              styles.addressRow,
                              {
                                borderColor: theme.border,
                                backgroundColor: theme.surface,
                              },
                            ]}>
                            <View style={styles.rowBetween}>
                              <View style={styles.titleBlock}>
                                <Text
                                  style={[
                                    styles.itemTitle,
                                    { color: theme.ink },
                                  ]}>
                                  {acct.full_name || acct.email}
                                </Text>
                                <Text
                                  style={[
                                    styles.metaCopy,
                                    { color: theme.inkSecondary },
                                  ]}>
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
                                  acct.role === 'admin' ||
                                  acct.role === 'curator'
                                    ? 'accent'
                                    : 'neutral'
                                }
                              />
                            </View>
                          </View>
                        ))}
                      </View>
                    </>
                  ) : null}

                  <Divider />
                  {renderServerControls()}
                </View>
              ) : null}
            </Card>
          ) : null}
        </View>
      </View>
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  desktopCols: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: Spacing.four,
  },
  stackedCols: {
    gap: Spacing.four,
  },
  primaryCol: {
    flex: 1.55,
    gap: Spacing.four,
  },
  sideCol: {
    flex: 1,
    gap: Spacing.three,
  },
  fullCol: {
    width: '100%',
    gap: Spacing.three,
  },
  heroRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.three,
  },
  avatarCircle: {
    width: 64,
    height: 64,
    borderRadius: 999,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: 22,
    fontWeight: '700',
    letterSpacing: -0.4,
    fontFamily: Fonts.sans,
  },
  heroInfo: {
    flex: 1,
    gap: 4,
  },
  heroNameRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
  },
  heroName: {
    fontSize: 20,
    fontWeight: '700',
    letterSpacing: -0.4,
    fontFamily: Fonts.sans,
  },
  heroEmail: {
    fontSize: 13.5,
    fontFamily: Fonts.sans,
  },
  statsStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: Radii.md,
    paddingVertical: 14,
    paddingHorizontal: 8,
  },
  statCell: {
    flex: 1,
    alignItems: 'center',
    gap: 2,
  },
  statNumber: {
    fontSize: 19,
    fontWeight: '700',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  statLabel: {
    fontSize: 12,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  statDivider: {
    width: 1,
    height: 28,
  },
  emptyAddressWrap: {
    gap: 10,
  },
  addDrawer: {
    borderTopWidth: 1,
    paddingTop: Spacing.three,
    gap: Spacing.three,
  },
  inlineToggle: {
    alignSelf: 'flex-start',
  },
  settingsGroup: {
    gap: 10,
  },
  settingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 13,
    borderRadius: Radii.md,
  },
  settingIconBox: {
    width: 36,
    height: 36,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  settingTextCol: {
    flex: 1,
    gap: 2,
  },
  settingTitle: {
    fontSize: 14.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  inlineEditPanel: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
    gap: Spacing.three,
  },
  forgotLink: {
    alignSelf: 'center',
    paddingVertical: 4,
  },
  forgotText: {
    fontSize: 13.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  twoCol: {
    flexDirection: 'row',
    gap: Spacing.two + 4,
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 160,
  },
  endRow: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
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
    fontSize: 12.5,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  profileList: {
    gap: 10,
  },
  addressRow: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
  },
  iconDangerBtn: {
    width: 34,
    height: 34,
    borderRadius: Radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
    flexWrap: 'wrap',
  },
  titleBlock: {
    flex: 1,
    minWidth: 150,
    gap: 3,
  },
  itemTitle: {
    fontSize: 15,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  subSectionTitle: {
    fontSize: 15,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  tagRow: {
    flexDirection: 'row',
    gap: 8,
    alignItems: 'center',
    flexWrap: 'wrap',
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  metaCopy: {
    fontSize: 12.5,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  adminBody: {
    gap: Spacing.three,
  },
  serverStack: {
    gap: Spacing.two + 4,
  },
});
