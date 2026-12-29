import { useRouter } from 'expo-router';
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { Platform } from 'react-native';

import {
  ApiError,
  DEFAULT_API_BASE_URL,
  authApi,
  configureApiClient,
  healthApi,
  usersApi,
  type HealthResponse,
  type UserRead,
  type UserRole,
} from '@/api';
import {
  authenticateBiometric,
  getBiometricSupport,
} from '@/lib/biometric-auth';
import { completeGoogleLogin } from '@/lib/google-auth';
import { decodeJwtPayload, isTokenExpired } from '@/lib/jwt';
import {
  biometricFailureMessage,
  canBiometricallyUnlock,
  shouldRequireBiometricUnlock,
} from '@/lib/biometric-session';
import { apiOrigin, normalizeApiBaseUrl } from '@/lib/origin';
import { canManageCatalogue } from '@/lib/roles';
import {
  apiUrlStorage,
  authStorage,
  biometricPreferenceStorage,
  storage,
} from '@/lib/storage';
import type { AuthRecord } from '@/lib/auth-storage';

const STORAGE_ONBOARDING_KEY = 'aisa_onboarding_seen';
const STORAGE_NEEDS_TOUR_KEY = 'aisa_needs_tour';
export interface HealthState {
  status: 'idle' | 'checking' | 'online' | 'offline';
  data: HealthResponse | null;
  error: string | null;
}

interface AppContextValue {
  apiBaseUrl: string;
  trustedOrigin: string | null;
  setApiBaseUrl: (nextUrl: string) => Promise<void>;
  resetApiBaseUrl: () => Promise<void>;
  token: string | null;
  userId: string | null;
  user: UserRead | null;
  role: UserRole | null;
  isAdmin: boolean;
  isShopper: boolean;
  isAuthenticated: boolean;
  canManageCatalogue: boolean;
  isBootstrapping: boolean;
  storageReady: boolean;
  hasSeenOnboarding: boolean;
  needsTour: boolean;
  completeOnboarding: () => void;
  resetOnboarding: () => void;
  health: HealthState;
  checkHealth: (overrideUrl?: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  loginWithGoogle: (idToken: string, nonce: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    fullName?: string,
  ) => Promise<void>;
  loginAsDemo: (role: 'user' | 'admin') => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setUser: (user: UserRead | null) => void;
  biometricAvailable: boolean;
  biometricEnrolled: boolean;
  biometricEnabled: boolean;
  biometricRestorePending: boolean;
  biometricLabel: string;
  canBiometricUnlock: boolean;
  enableBiometrics: () => Promise<void>;
  disableBiometrics: () => Promise<void>;
  unlockWithBiometrics: () => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [apiBaseUrl, setApiBaseUrlState] = useState<string>(DEFAULT_API_BASE_URL);
  const [trustedOrigin, setTrustedOrigin] = useState<string | null>(
    apiOrigin(DEFAULT_API_BASE_URL),
  );
  const [token, setToken] = useState<string | null>(null);
  const [tokenOrigin, setTokenOrigin] = useState<string | null>(null);
  const [sessionOrigin, setSessionOrigin] = useState<string | null>(null);
  const [storageReady, setStorageReady] = useState<boolean>(false);
  const [hasSeenOnboarding, setHasSeenOnboarding] = useState<boolean>(false);
  const [needsTour, setNeedsTour] = useState<boolean>(false);
  const [user, setUser] = useState<UserRead | null>(null);
  const [isBootstrapping, setIsBootstrapping] = useState<boolean>(true);
  const [health, setHealth] = useState<HealthState>({
    status: 'idle',
    data: null,
    error: null,
  });
  const [biometricAvailable, setBiometricAvailable] = useState<boolean>(false);
  const [biometricEnrolled, setBiometricEnrolled] = useState<boolean>(false);
  const [biometricEnabled, setBiometricEnabled] = useState<boolean>(false);
  const [biometricRestorePending, setBiometricRestorePending] =
    useState<boolean>(false);
  const [biometricLabel, setBiometricLabel] = useState<string>('Fingerprint / Face ID');
  const pendingBiometricRecord = useRef<AuthRecord | null>(null);
  const [canBiometricUnlock, setCanBiometricUnlock] = useState<boolean>(false);
  const bootstrapped = useRef(false);

  const decodedToken = useMemo(() => {
    if (!token) return null;
    return decodeJwtPayload(token);
  }, [token]);

  const userId = decodedToken?.sub ?? user?.id ?? null;

  const isAuthenticated =
    Boolean(
      (token && tokenOrigin === apiOrigin(apiBaseUrl)) ||
        (Platform.OS === 'web' && user && sessionOrigin === apiOrigin(apiBaseUrl)),
    );

  const role: UserRole | null = useMemo(() => {
    if (!isAuthenticated) return null;
    return user?.role ?? decodedToken?.role ?? 'user';
  }, [isAuthenticated, user, decodedToken]);

  const isAdmin = role === 'admin';
  const isShopper = role === 'user';
  const hasCatalogueAccess = canManageCatalogue(role);

  const clearAuth = useCallback(async () => {
    try {
      await authStorage.clear();
    } catch {
      // Secure deletion failed; memory is still cleared and no plaintext
      // fallback is used.
    }
    if (Platform.OS === 'web') {
      try {
        await authApi.logout();
      } catch {
        // Best-effort cookie clear; local state is always cleared.
      }
    }
    storage.removeItem(STORAGE_NEEDS_TOUR_KEY);
    pendingBiometricRecord.current = null;
    setCanBiometricUnlock(false);
    setBiometricRestorePending(false);
    configureApiClient({ token: null, tokenOrigin: null });
    setToken(null);
    setTokenOrigin(null);
    setSessionOrigin(null);
    setUser(null);
    setNeedsTour(false);
  }, []);

  const logout = useCallback(async () => {
    await clearAuth();
  }, [clearAuth]);

  const completeOnboarding = useCallback(() => {
    storage.setItem(STORAGE_ONBOARDING_KEY, '1');
    storage.removeItem(STORAGE_NEEDS_TOUR_KEY);
    setHasSeenOnboarding(true);
    setNeedsTour(false);
  }, []);

  const resetOnboarding = useCallback(() => {
    storage.removeItem(STORAGE_ONBOARDING_KEY);
    setHasSeenOnboarding(false);
  }, []);

  const disableBiometrics = useCallback(async () => {
    await biometricPreferenceStorage.clear();
    setBiometricEnabled(false);
  }, []);

  const enableBiometrics = useCallback(async () => {
    const support = await getBiometricSupport();
    setBiometricAvailable(support.available);
    setBiometricEnrolled(support.enrolled);
    setBiometricLabel(support.label);

    if (!support.available || !support.enrolled) {
      throw new Error(
        !support.available
          ? 'Biometric authentication is not available on this device.'
          : `No ${support.label.toLowerCase()} is enrolled on this device. Add one in your device settings first.`,
      );
    }

    const result = await authenticateBiometric(`Confirm your ${support.label.toLowerCase()} to enable unlock`);
    const failureMessage = biometricFailureMessage(result, 'confirm');
    if (failureMessage) {
      throw new Error(failureMessage);
    }

    await biometricPreferenceStorage.write('1');
    setBiometricEnabled(true);
  }, []);

  const restoreAuthRecord = useCallback(async (record: AuthRecord) => {
    configureApiClient({
      token: record.token,
      tokenOrigin: record.origin,
    });
    setToken(record.token);
    setTokenOrigin(record.origin);

    const decoded = decodeJwtPayload(record.token);
    if (decoded?.sub) {
      try {
        const profile = await usersApi.get(decoded.sub);
        setUser(profile);
      } catch {
        // Token is valid even if profile fetch momentarily fails.
      }
    }
  }, []);

  const unlockWithBiometrics = useCallback(async () => {
    const record = pendingBiometricRecord.current;
    if (!record) {
      throw new Error('No saved session to unlock. Sign in with your password first.');
    }

    const support = await getBiometricSupport();
    const label = support.label || biometricLabel;
    const result = await authenticateBiometric(`Unlock ShopAI with your ${label.toLowerCase()}`);
    const failureMessage = biometricFailureMessage(result, 'unlock');
    if (failureMessage) {
      throw new Error(failureMessage);
    }

    pendingBiometricRecord.current = null;
    setCanBiometricUnlock(false);
    setBiometricRestorePending(false);
    const pendingTour = storage.getItem(STORAGE_NEEDS_TOUR_KEY) === '1';
    setNeedsTour(pendingTour);
    await restoreAuthRecord(record);
  }, [biometricLabel, restoreAuthRecord]);

  const checkHealth = useCallback(
    async (overrideUrl?: string) => {
      const targetUrl = (overrideUrl ?? apiBaseUrl).trim().replace(/\/+$/, '');
      setHealth((prev) => ({ ...prev, status: 'checking', error: null }));
      try {
        const data = await healthApi.check(targetUrl);
        setHealth({ status: 'online', data, error: null });
      } catch (err) {
        const message =
          err instanceof Error ? err.message : 'Unable to reach backend';
        setHealth({ status: 'offline', data: null, error: message });
      }
    },
    [apiBaseUrl],
  );

  const refreshUser = useCallback(async () => {
    if (!isAuthenticated || !userId) {
      setUser(null);
      return;
    }
    try {
      const profile = token ? await usersApi.get(userId) : await authApi.me();
      setUser(profile);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await logout();
      }
    }
  }, [isAuthenticated, token, userId, logout]);

  useEffect(() => {
    if (bootstrapped.current) return;
    bootstrapped.current = true;
    let active = true;

    const bootstrap = async () => {
      const onboardingSeen = storage.getItem(STORAGE_ONBOARDING_KEY) === '1';
      const pendingTour = storage.getItem(STORAGE_NEEDS_TOUR_KEY) === '1';
      let biometricPrefEnabled = false;
      try {
        biometricPrefEnabled =
          (await biometricPreferenceStorage.read()) === '1';
      } catch {
        biometricPrefEnabled = true;
      }
      if (active) {
        setHasSeenOnboarding(onboardingSeen);
        setBiometricEnabled(biometricPrefEnabled);
      }

      const biometricSupport = await getBiometricSupport();
      if (active) {
        setBiometricAvailable(biometricSupport.available);
        setBiometricEnrolled(biometricSupport.enrolled);
        setBiometricLabel(biometricSupport.label);
      }

      let savedUrl: string | null = null;
      try {
        savedUrl = await apiUrlStorage.read();
      } catch {
        savedUrl = null;
      }

      let nextUrl = DEFAULT_API_BASE_URL;
      if (savedUrl) {
        try {
          nextUrl = normalizeApiBaseUrl(savedUrl);
        } catch {
          nextUrl = DEFAULT_API_BASE_URL;
        }
      }

      const nextOrigin = apiOrigin(nextUrl);
      // A previously persisted URL is not automatically trusted unless it is
      // the built-in local default.
      const isTrusted = nextOrigin === apiOrigin(DEFAULT_API_BASE_URL);

      if (active) {
        setApiBaseUrlState(nextUrl);
        setTrustedOrigin(isTrusted ? nextOrigin : null);
      }

      configureApiClient({
        baseUrl: nextUrl,
        token: null,
        tokenOrigin: null,
        onUnauthorized: () => {
          void logout();
          router.replace('/sign-in');
        },
      });

      await checkHealth(nextUrl);

      if (isTrusted) {
        const record = await authStorage.read();
        const hasTrustedValidSession = Boolean(
          record &&
            record.origin === nextOrigin &&
            !isTokenExpired(record.token),
        );
        if (
          record &&
          shouldRequireBiometricUnlock(
            biometricPrefEnabled,
            hasTrustedValidSession,
          )
        ) {
          pendingBiometricRecord.current = record;
          if (active) {
            setCanBiometricUnlock(
              canBiometricallyUnlock(
                biometricPrefEnabled,
                hasTrustedValidSession,
                biometricSupport.available,
                biometricSupport.enrolled,
              ),
            );
            setBiometricRestorePending(true);
            router.replace('/sign-in');
          }
        } else if (record && hasTrustedValidSession) {
          configureApiClient({
            token: record.token,
            tokenOrigin: record.origin,
          });
          if (active) {
            setToken(record.token);
            setTokenOrigin(record.origin);
            setNeedsTour(pendingTour);
          }

          const decoded = decodeJwtPayload(record.token);
          if (decoded?.sub) {
            try {
              const profile = await usersApi.get(decoded.sub);
              if (active) setUser(profile);
            } catch {
              // Profile can be retried; the token stays valid.
            }
          }
        } else if (record) {
          await authStorage.clear().catch(() => undefined);
        } else if (Platform.OS === 'web') {
          try {
            configureApiClient({ token: null, tokenOrigin: nextOrigin });
            const session = await authApi.session();
            if (active && session.authenticated && session.user) {
              setSessionOrigin(nextOrigin);
              setUser(session.user);
              setNeedsTour(pendingTour);
            } else {
              configureApiClient({ token: null, tokenOrigin: null });
              if (active) {
                setSessionOrigin(null);
                setUser(null);
              }
            }
          } catch {
            configureApiClient({ token: null, tokenOrigin: null });
            if (active) {
              setSessionOrigin(null);
              setUser(null);
            }
          }
        }
      }

      if (active) {
        setStorageReady(true);
        setIsBootstrapping(false);
      }
    };

    void bootstrap();
    return () => {
      active = false;
    };
  }, [checkHealth, logout, router]);

  const setApiBaseUrl = useCallback(
    async (nextUrl: string) => {
      const cleaned = normalizeApiBaseUrl(nextUrl);
      const nextOrigin = apiOrigin(cleaned);
      const originChanged = nextOrigin !== apiOrigin(apiBaseUrl);

      if (originChanged) {
        await clearAuth();
      }

      await apiUrlStorage.write(cleaned);
      configureApiClient(
        originChanged
          ? { baseUrl: cleaned, token: null, tokenOrigin: null }
          : { baseUrl: cleaned },
      );
      setApiBaseUrlState(cleaned);
      setTrustedOrigin(nextOrigin);
    },
    [apiBaseUrl, clearAuth],
  );

  const resetApiBaseUrl = useCallback(async () => {
    const defaultUrl = DEFAULT_API_BASE_URL;
    const defaultOrigin = apiOrigin(defaultUrl);
    const originChanged = defaultOrigin !== apiOrigin(apiBaseUrl);

    if (originChanged) {
      await clearAuth();
    }

    await apiUrlStorage.clear();
    configureApiClient(
      originChanged
        ? { baseUrl: defaultUrl, token: null, tokenOrigin: null }
        : { baseUrl: defaultUrl },
    );
    setApiBaseUrlState(defaultUrl);
    setTrustedOrigin(defaultOrigin);
  }, [apiBaseUrl, clearAuth]);

  const login = useCallback(
    async (email: string, password: string) => {
      const origin = apiOrigin(apiBaseUrl);
      if (trustedOrigin !== origin) {
        throw new Error('Trust this API origin before signing in.');
      }

      const response = await authApi.login({
        email: email.trim(),
        password,
      });
      await authStorage.write({ token: response.access_token, origin });

      storage.removeItem(STORAGE_NEEDS_TOUR_KEY);
      setNeedsTour(false);
      pendingBiometricRecord.current = null;
      setCanBiometricUnlock(false);
      setBiometricRestorePending(false);
      configureApiClient({
        token: response.access_token,
        tokenOrigin: origin,
      });
      setToken(response.access_token);
      setTokenOrigin(origin);
      setSessionOrigin(origin);

      const decoded = decodeJwtPayload(response.access_token);
      if (decoded?.sub) {
        try {
          const profile = await usersApi.get(decoded.sub);
          setUser(profile);
        } catch {
          // Token is valid even if profile fetch momentarily fails.
        }
      }
    },
    [apiBaseUrl, trustedOrigin],
  );

  const loginWithGoogle = useCallback(
    async (idToken: string, nonce: string) => {
      const origin = apiOrigin(apiBaseUrl);
      if (trustedOrigin !== origin) {
        throw new Error('Trust this API origin before signing in.');
      }

      await completeGoogleLogin(idToken, nonce, {
        origin,
        api: (payload) => authApi.google(payload),
        storage: authStorage,
        configure: (config) => configureApiClient(config),
        setSession: (nextToken, nextTokenOrigin) => {
          pendingBiometricRecord.current = null;
          setCanBiometricUnlock(false);
          setBiometricRestorePending(false);
          setToken(nextToken);
          setTokenOrigin(nextTokenOrigin);
          setSessionOrigin(nextTokenOrigin);
        },
        decodeSubject: (nextToken) =>
          decodeJwtPayload(nextToken)?.sub ?? null,
        loadProfile: async (userId) => {
          try {
            setUser(await usersApi.get(userId));
          } catch {
            // Token is valid even if profile fetch momentarily fails.
          }
        },
      });

      storage.removeItem(STORAGE_NEEDS_TOUR_KEY);
      setNeedsTour(false);
    },
    [apiBaseUrl, trustedOrigin],
  );

  const register = useCallback(
    async (email: string, password: string, fullName?: string) => {
      const origin = apiOrigin(apiBaseUrl);
      if (trustedOrigin !== origin) {
        throw new Error('Trust this API origin before creating an account.');
      }

      const created = await authApi.register({
        email: email.trim(),
        password,
        full_name: fullName?.trim() || null,
      });
      const response = await authApi.login({
        email: email.trim(),
        password,
      });
      await authStorage.write({ token: response.access_token, origin });

      storage.removeItem(STORAGE_NEEDS_TOUR_KEY);
      storage.setItem(STORAGE_ONBOARDING_KEY, '1');
      setNeedsTour(false);
      setHasSeenOnboarding(true);
      pendingBiometricRecord.current = null;
      setCanBiometricUnlock(false);
      setBiometricRestorePending(false);
      configureApiClient({
        token: response.access_token,
        tokenOrigin: origin,
      });
      setToken(response.access_token);
      setTokenOrigin(origin);
      setSessionOrigin(origin);
      setUser(created);
    },
    [apiBaseUrl, trustedOrigin],
  );

  const loginAsDemo = useCallback(
    async (desiredRole: 'user' | 'admin') => {
      const email =
        desiredRole === 'admin' ? 'admin@shopai.ma' : 'shopper@shopai.ma';
      const password = 'ShopAI2026!';
      const name = desiredRole === 'admin' ? 'Studio Admin' : 'Salma Benali';
      try {
        await login(email, password);
        completeOnboarding();
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          if (desiredRole === 'admin') {
            throw new Error(
              'Demo admin account is not provisioned yet. Provision an admin or curator role on the backend database first.',
            );
          }
          await register(email, password, name);
          completeOnboarding();
        } else {
          throw err;
        }
      }
    },
    [login, register, completeOnboarding],
  );

  const value = useMemo<AppContextValue>(
    () => ({
      apiBaseUrl,
      trustedOrigin,
      setApiBaseUrl,
      resetApiBaseUrl,
      token,
      userId,
      user,
      role,
      isAdmin,
      isShopper,
      isAuthenticated,
      canManageCatalogue: hasCatalogueAccess,
      isBootstrapping,
      storageReady,
      hasSeenOnboarding,
      needsTour,
      completeOnboarding,
      resetOnboarding,
      health,
      checkHealth,
      login,
      loginWithGoogle,
      register,
      loginAsDemo,
      logout,
      refreshUser,
      setUser,
      biometricAvailable,
      biometricEnrolled,
      biometricEnabled,
      biometricRestorePending,
      biometricLabel,
      canBiometricUnlock,
      enableBiometrics,
      disableBiometrics,
      unlockWithBiometrics,
    }),
    [
      apiBaseUrl,
      trustedOrigin,
      setApiBaseUrl,
      resetApiBaseUrl,
      token,
      userId,
      user,
      role,
      isAdmin,
      isShopper,
      isAuthenticated,
      hasCatalogueAccess,
      isBootstrapping,
      storageReady,
      hasSeenOnboarding,
      needsTour,
      completeOnboarding,
      resetOnboarding,
      health,
      checkHealth,
      login,
      loginWithGoogle,
      register,
      loginAsDemo,
      logout,
      refreshUser,
      biometricAvailable,
      biometricEnrolled,
      biometricEnabled,
      biometricRestorePending,
      biometricLabel,
      canBiometricUnlock,
      enableBiometrics,
      disableBiometrics,
      unlockWithBiometrics,
    ],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useApp must be used inside AppProvider');
  }
  return ctx;
}
