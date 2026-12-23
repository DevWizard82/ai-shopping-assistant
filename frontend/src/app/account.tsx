import { useLocalSearchParams, useRouter } from 'expo-router';
import {
  Check,
  Compass,
  LogOut,
  MapPin,
  RefreshCw,
  Server,
  Shield,
  ShieldCheck,
  ShoppingBag,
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
  shippingProfilesApi,
  usersApi,
  type ShippingProfileRead,
  type UserRead,
  type UserRole,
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
import { apiOrigin, normalizeApiBaseUrl } from '@/lib/origin';
import { useTheme } from '@/hooks/use-theme';
import {
  getResolvedColorScheme,
  resolveThemePreference,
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

export default function AccountScreen() {
  const theme = useTheme();
  const { preference: themePreference, isDark, setPreference: setThemePreference } =
    useThemePreference();

  const handleThemePreferenceChange = useCallback(
    (next: ThemePreference, event?: GestureResponderEvent) => {
      let origin: { x: number; y: number } | undefined;
      const target = event?.currentTarget as unknown as {
        getBoundingClientRect?: () => DOMRect;
      } | null;
      if (target && typeof target.getBoundingClientRect === 'function') {
        const rect = target.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          origin = {
            x: rect.left + rect.width / 2,
            y: rect.top + rect.height / 2,
          };
        }
      }
      if (!origin) {
        const native = event?.nativeEvent as
          | { clientX?: number; clientY?: number; pageX?: number; pageY?: number }
          | undefined;
        const x = native?.clientX ?? native?.pageX;
        const y = native?.clientY ?? native?.pageY;
        if (typeof x === 'number' && typeof y === 'number') {
          origin = { x, y };
        }
      }

      if (getResolvedColorScheme() === resolveThemePreference(next)) {
        setThemePreference(next);
        return;
      }

      void runThemeTransition(() => {
        setThemePreference(next);
      }, origin);
    },
    [setThemePreference],
  );
  const router = useRouter();
  const params = useLocalSearchParams<{ mode?: string }>();
  const isDesktop = useIsDesktopWeb();
  const {
    apiBaseUrl,
    setApiBaseUrl,
    resetApiBaseUrl,
    trustedOrigin,
    health,
    checkHealth,
    isAuthenticated,
    isAdmin,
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
  const [switchingRole, setSwitchingRole] = useState(false);

  // Admin user directory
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

  // API settings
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

  const loadProfiles = useCallback(async () => {
    if (!isAuthenticated) {
      setProfiles([]);
      return;
    }
    setLoadingProfiles(true);
    try {
      const list = await shippingProfilesApi.list();
      setProfiles(list);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not load shipping profiles',
      });
    } finally {
      setLoadingProfiles(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadProfiles();
  }, [loadProfiles, apiBaseUrl]);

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
        setFeedback({ tone: 'success', message: 'Signed in.' });
      } else {
        await register(email, password, fullName);
        setFeedback({
          tone: 'success',
          message: 'Shopper account created and signed in.',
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
      setFeedback({ tone: 'success', message: 'Profile saved.' });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not save profile',
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleCreateShipping = async () => {
    if (city.trim().length < 2) {
      setFeedback({
        tone: 'danger',
        message: 'City name must be at least 2 characters.',
      });
      return;
    }
    setSavingShipping(true);
    setFeedback(null);
    try {
      await shippingProfilesApi.create({
        country_code: (countryCode.trim() || 'MA').toUpperCase(),
        city: city.trim(),
        postal_code: postalCode.trim() || null,
        preferred_currency: (preferredCurrency.trim() || 'MAD').toUpperCase(),
        is_default: profiles.length === 0,
      });
      setCity('');
      setPostalCode('');
      setFeedback({ tone: 'success', message: 'Shipping profile added.' });
      await loadProfiles();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not create shipping profile',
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
        message: 'Default shipping destination updated.',
      });
      await loadProfiles();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not update default profile',
      });
    }
  };

  const handleDeleteShipping = async (profileId: string) => {
    setFeedback(null);
    try {
      await shippingProfilesApi.remove(profileId);
      setFeedback({ tone: 'success', message: 'Shipping profile removed.' });
      await loadProfiles();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error
            ? err.message
            : 'Could not remove shipping profile',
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
            ? 'Switched to Admin view (Full CRUD).'
            : 'Switched to Shopper view.',
      });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not switch role view',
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

  return (
    <ScreenShell
      eyebrow="MEMBER ATELIER"
      title="Account"
      subtitle="Manage authentication, shipping destinations in Morocco, and API connection">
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
                title={authMode === 'login' ? 'Sign In' : 'Create Account'}
                subtitle="JWT authentication protects your shopping sessions, wishlist, and shipping profiles"
                ornament
                right={
                  <ShieldCheck
                    size={18}
                    color={theme.primary}
                    strokeWidth={1.7}
                  />
                }
              />
              <SegmentedControl
                value={authMode}
                onChange={setAuthMode}
                options={[
                  { value: 'login', label: 'Sign In' },
                  { value: 'register', label: 'Register' },
                ]}
              />
              {authMode === 'register' ? (
                <Field
                  label="Full name"
                  value={fullName}
                  onChangeText={setFullName}
                  placeholder="Youssef Benali"
                />
              ) : null}
              <Field
                label="Email address"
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
                    ? 'Minimum 8 characters'
                    : 'Enter your password'
                }
                secureTextEntry
                onSubmitEditing={() => void handleAuthSubmit()}
              />
              <Button
                label={authMode === 'login' ? 'Sign In' : 'Create Account'}
                size="lg"
                loading={authBusy}
                onPress={() => void handleAuthSubmit()}
              />
            </Card>
          ) : (
            <>
              <Card padding="md">
                <SectionTitle
                  title="Profile Details"
                  ornament
                  right={
                    <View style={styles.actionRow}>
                      <Badge
                        label={
                          isAdmin
                            ? 'Admin · Full CRUD'
                            : role === 'curator'
                              ? 'Curator · Catalogue'
                              : 'Shopper'
                        }
                        tone={isAdmin || role === 'curator' ? 'accent' : 'success'}
                        icon={
                          isAdmin || role === 'curator' ? (
                            <Shield
                              size={11}
                              color={theme.primary}
                              strokeWidth={2}
                            />
                          ) : (
                            <ShoppingBag
                              size={11}
                              color={theme.emerald}
                              strokeWidth={2}
                            />
                          )
                        }
                      />
                      <Button
                        label="Sign Out"
                        variant="danger"
                        size="sm"
                        icon={
                          <LogOut
                            size={12}
                            color={theme.crimson}
                            strokeWidth={1.8}
                          />
                        }
                        onPress={handleSignOut}
                      />
                    </View>
                  }
                />
                {userId ? <MonoText>Account ID: {userId}</MonoText> : null}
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
                      label="Email address"
                      value={editEmail}
                      onChangeText={setEditEmail}
                      autoCapitalize="none"
                      keyboardType="email-address"
                    />
                  </View>
                </View>
                <View style={styles.endRow}>
                  <Button
                    label="Save Changes"
                    loading={savingProfile}
                    onPress={() => void handleUpdateProfile()}
                  />
                </View>
              </Card>

              <Card padding="md">
                <SectionTitle
                  title={`Shipping Address (${profiles.length})`}
                  subtitle="Used for landed-cost and delivery estimates across Morocco"
                  ornament
                  right={
                    <MapPin size={17} color={theme.primary} strokeWidth={1.7} />
                  }
                />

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
                          backgroundColor: theme.surfaceSubtle,
                          borderColor: theme.borderLight,
                        },
                      ]}>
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

                <View style={styles.twoCol}>
                  <View style={styles.flexOne}>
                    <Field
                      label="City"
                      value={city}
                      onChangeText={setCity}
                      placeholder="Casablanca"
                    />
                  </View>
                  <View style={styles.smallCol}>
                    <Field
                      label="Country"
                      value={countryCode}
                      onChangeText={setCountryCode}
                      placeholder="MA"
                      maxLength={2}
                      autoCapitalize="characters"
                    />
                  </View>
                </View>

                <View style={styles.twoCol}>
                  <View style={styles.flexOne}>
                    <Field
                      label="Postal code"
                      value={postalCode}
                      onChangeText={setPostalCode}
                      placeholder="20000"
                    />
                  </View>
                  <View style={styles.smallCol}>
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

                <View style={styles.endRow}>
                  <Button
                    label="Add Destination"
                    variant="secondary"
                    loading={savingShipping}
                    onPress={() => void handleCreateShipping()}
                  />
                </View>

                <Divider />

                {loadingProfiles && profiles.length === 0 ? (
                  <LoadingState label="Loading shipping profiles..." />
                ) : profiles.length === 0 ? (
                  <EmptyState
                    icon={
                      <MapPin size={20} color={theme.primary} strokeWidth={1.6} />
                    }
                    title="No shipping destinations yet"
                    description="Tap any Moroccan city preset above and add your default shipping address."
                  />
                ) : (
                  <View style={styles.profileList}>
                    {profiles.map((profile) => (
                      <View
                        key={profile.id}
                        style={[
                          styles.profileRow,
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
                            <Text
                              style={[styles.itemTitle, { color: theme.ink }]}>
                              {profile.city}, {profile.country_code}
                              {profile.postal_code
                                ? ` ${profile.postal_code}`
                                : ''}
                            </Text>
                            <View style={styles.tagRow}>
                              <Badge
                                label={profile.preferred_currency}
                                variant="border"
                              />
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
                          </View>

                          <View style={styles.actionRow}>
                            {!profile.is_default ? (
                              <Button
                                label="Make Default"
                                variant="secondary"
                                size="sm"
                                onPress={() =>
                                  void handleSetDefaultShipping(profile.id)
                                }
                              />
                            ) : null}
                            <Button
                              label="Delete"
                              variant="danger"
                              size="sm"
                              icon={
                                <Trash2
                                  size={12}
                                  color={theme.crimson}
                                  strokeWidth={1.8}
                                />
                              }
                              onPress={() =>
                                void handleDeleteShipping(profile.id)
                              }
                            />
                          </View>
                        </View>
                      </View>
                    ))}
                  </View>
                )}
              </Card>
            </>
          )}
        </View>

        {/* Secondary Column: Appearance, Role Preview, Admin Directory & API Connection */}
        <View style={isDesktop ? styles.sideCol : styles.fullCol}>
          <Card variant="elevated" padding="md">
            <SectionTitle
              title="Appearance"
              subtitle={
                isDark
                  ? 'Dark purple canvas with light purple actions'
                  : 'Light lavender canvas with dark purple actions'
              }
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

          <Card variant="elevated" padding="md">
            <SectionTitle
              title="Role & View Preview"
              subtitle={
                isAdmin
                  ? 'Currently signed in with full Admin CRUD access'
                  : 'Currently browsing the clean Shopper experience'
              }
              right={
                <RefreshCw size={16} color={theme.primary} strokeWidth={1.7} />
              }
            />
            <View style={styles.actionRow}>
              <Button
                label={
                  isAdmin ? 'Switch to Shopper View' : 'Switch to Admin View'
                }
                size="sm"
                loading={switchingRole}
                icon={
                  isAdmin ? (
                    <ShoppingBag
                      size={13}
                      color={theme.ctaText}
                      strokeWidth={1.9}
                    />
                  ) : (
                    <Shield size={13} color={theme.ctaText} strokeWidth={1.9} />
                  )
                }
                onPress={() =>
                  void handleSwitchRoleView(isAdmin ? 'user' : 'admin')
                }
              />
              <Button
                label="Welcome Tour"
                variant="secondary"
                size="sm"
                icon={<Compass size={13} color={theme.ink} strokeWidth={1.8} />}
                onPress={() => router.push('/welcome-carousel')}
              />
            </View>
          </Card>

          {isAdmin && directoryUsers.length > 0 ? (
            <Card padding="md">
              <SectionTitle
                title={`Registered Accounts (${directoryUsers.length})`}
                subtitle="Visible to admins only"
                right={
                  <Users size={16} color={theme.primary} strokeWidth={1.7} />
                }
              />
              <View style={styles.profileList}>
                {directoryUsers.map((acct) => (
                  <View
                    key={acct.id}
                    style={[
                      styles.profileRow,
                      {
                        borderColor: theme.border,
                        backgroundColor: theme.surfaceSubtle,
                      },
                    ]}>
                    <View style={styles.rowBetween}>
                      <View style={styles.titleBlock}>
                        <Text style={[styles.itemTitle, { color: theme.ink }]}>
                          {acct.full_name || acct.email}
                        </Text>
                        <Text
                          style={[
                            styles.healthCopy,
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
                          acct.role === 'admin' || acct.role === 'curator'
                            ? 'accent'
                            : 'neutral'
                        }
                      />
                    </View>
                  </View>
                ))}
              </View>
            </Card>
          ) : null}

          <Card variant="warm" padding="md">
            <SectionTitle
              title="Backend Connection"
              right={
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
            />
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
              helper="When testing on a phone via Expo Go, replace localhost with your computer's local IP."
            />
            {urlError ? (
              <Text style={[styles.healthCopy, { color: theme.crimson }]}>
                {urlError}
              </Text>
            ) : null}
            {trustedOrigin === null ? (
              <Banner
                tone="warning"
                message={`This API origin is not trusted yet: ${apiOrigin(apiBaseUrl)}. Press Save & ping to review and trust it.`}
              />
            ) : null}
            {pendingUrl ? (
              <Banner
                tone="warning"
                message={`Switch from ${apiOrigin(apiBaseUrl)} to ${apiOrigin(pendingUrl)}? You will be signed out and must sign in again. Press Trust & switch to continue, or Cancel.`}
              />
            ) : null}
            {health.data ? (
              <Text style={[styles.healthCopy, { color: theme.emerald }]}>
                {health.data.service}
              </Text>
            ) : health.error ? (
              <Text style={[styles.healthCopy, { color: theme.crimson }]}>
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
          </Card>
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
    flex: 1.65,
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
  twoCol: {
    flexDirection: 'row',
    gap: Spacing.two + 4,
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 160,
  },
  smallCol: {
    width: 100,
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
    paddingHorizontal: 13,
    paddingVertical: 7,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  cityChipText: {
    fontSize: 12,
    letterSpacing: 0.4,
    fontFamily: Fonts.sans,
  },
  profileList: {
    gap: 10,
  },
  profileRow: {
    borderWidth: 1,
    borderRadius: Radii.none,
    padding: 14,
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
    minWidth: 160,
    gap: 6,
  },
  itemTitle: {
    fontSize: 15,
    letterSpacing: 0.4,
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
  healthCopy: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
});
