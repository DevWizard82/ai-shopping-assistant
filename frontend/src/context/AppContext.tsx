import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';

import {
  ApiError,
  DEFAULT_API_BASE_URL,
  authApi,
  configureApiClient,
  healthApi,
  usersApi,
  type HealthResponse,
  type UserRead,
} from '@/api';
import { decodeJwtPayload, isTokenExpired } from '@/lib/jwt';
import { storage } from '@/lib/storage';

const STORAGE_TOKEN_KEY = 'aisa_access_token';
const STORAGE_API_URL_KEY = 'aisa_api_base_url';

export interface HealthState {
  status: 'idle' | 'checking' | 'online' | 'offline';
  data: HealthResponse | null;
  error: string | null;
}

interface AppContextValue {
  apiBaseUrl: string;
  setApiBaseUrl: (nextUrl: string) => void;
  resetApiBaseUrl: () => void;
  token: string | null;
  userId: string | null;
  user: UserRead | null;
  isAuthenticated: boolean;
  isBootstrapping: boolean;
  health: HealthState;
  checkHealth: (overrideUrl?: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    fullName?: string,
  ) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
  setUser: (user: UserRead | null) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [apiBaseUrl, setApiBaseUrlState] = useState<string>(DEFAULT_API_BASE_URL);
  const [token, setToken] = useState<string | null>(null);
  const [storageReady, setStorageReady] = useState<boolean>(false);

  const [user, setUser] = useState<UserRead | null>(null);
  const [isBootstrapping, setIsBootstrapping] = useState<boolean>(true);
  const [health, setHealth] = useState<HealthState>({
    status: 'idle',
    data: null,
    error: null,
  });

  const userId = useMemo(() => {
    if (!token) return null;
    return decodeJwtPayload(token)?.sub ?? null;
  }, [token]);

  const logout = useCallback(() => {
    storage.removeItem(STORAGE_TOKEN_KEY);
    configureApiClient({ token: null });
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    configureApiClient({
      baseUrl: apiBaseUrl,
      token,
      onUnauthorized: logout,
    });
  }, [apiBaseUrl, token, logout]);

  const setApiBaseUrl = useCallback((nextUrl: string) => {
    const cleaned = nextUrl.trim().replace(/\/+$/, '');
    if (!cleaned) return;
    storage.setItem(STORAGE_API_URL_KEY, cleaned);
    configureApiClient({ baseUrl: cleaned });
    setApiBaseUrlState(cleaned);
  }, []);

  const resetApiBaseUrl = useCallback(() => {
    storage.removeItem(STORAGE_API_URL_KEY);
    configureApiClient({ baseUrl: DEFAULT_API_BASE_URL });
    setApiBaseUrlState(DEFAULT_API_BASE_URL);
  }, []);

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
    if (!token || !userId) {
      setUser(null);
      return;
    }
    try {
      const profile = await usersApi.get(userId);
      setUser(profile);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
      }
    }
  }, [token, userId, logout]);

  useEffect(() => {
    const savedUrl = storage.getItem(STORAGE_API_URL_KEY);
    if (savedUrl?.trim()) {
      const cleaned = savedUrl.trim().replace(/\/+$/, '');
      configureApiClient({ baseUrl: cleaned });
      setApiBaseUrlState(cleaned);
    }

    const savedToken = storage.getItem(STORAGE_TOKEN_KEY);
    if (savedToken) {
      if (isTokenExpired(savedToken)) {
        storage.removeItem(STORAGE_TOKEN_KEY);
      } else {
        configureApiClient({ token: savedToken });
        setToken(savedToken);
      }
    }
    setStorageReady(true);
  }, []);

  useEffect(() => {
    if (!storageReady) return;
    let active = true;
    async function bootstrap() {
      configureApiClient({
        baseUrl: apiBaseUrl,
        token,
        onUnauthorized: logout,
      });
      await checkHealth(apiBaseUrl);
      if (token && userId) {
        try {
          const profile = await usersApi.get(userId);
          if (active) setUser(profile);
        } catch {
          // Ignore bootstrap profile failure (e.g. backend offline)
        }
      }
      if (active) setIsBootstrapping(false);
    }
    void bootstrap();
    return () => {
      active = false;
    };
  }, [storageReady, apiBaseUrl, token, userId, checkHealth, logout]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await authApi.login({
      email: email.trim(),
      password,
    });
    storage.setItem(STORAGE_TOKEN_KEY, res.access_token);
    configureApiClient({ token: res.access_token });
    setToken(res.access_token);

    const decoded = decodeJwtPayload(res.access_token);
    if (decoded?.sub) {
      try {
        const profile = await usersApi.get(decoded.sub);
        setUser(profile);
      } catch {
        // Token is valid even if profile fetch momentarily fails
      }
    }
  }, []);

  const register = useCallback(
    async (email: string, password: string, fullName?: string) => {
      const created = await authApi.register({
        email: email.trim(),
        password,
        full_name: fullName?.trim() || null,
      });
      await login(email, password);
      setUser(created);
    },
    [login],
  );

  const value = useMemo<AppContextValue>(
    () => ({
      apiBaseUrl,
      setApiBaseUrl,
      resetApiBaseUrl,
      token,
      userId,
      user,
      isAuthenticated: Boolean(token),
      isBootstrapping,
      health,
      checkHealth,
      login,
      register,
      logout,
      refreshUser,
      setUser,
    }),
    [
      apiBaseUrl,
      setApiBaseUrl,
      resetApiBaseUrl,
      token,
      userId,
      user,
      isBootstrapping,
      health,
      checkHealth,
      login,
      register,
      logout,
      refreshUser,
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
