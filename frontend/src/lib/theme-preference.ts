import { useEffect, useSyncExternalStore } from 'react';
import { Appearance, Platform } from 'react-native';

import { storage } from '@/lib/storage';

export type ThemePreference = 'system' | 'light' | 'dark';
export type ResolvedColorScheme = 'light' | 'dark';

const STORAGE_THEME_KEY = 'aisa_theme_mode';
const THEME_EVENT_NAME = 'aisa:theme-change';
const GLOBAL_STORE_KEY = Symbol.for('aisa.themePreferenceStore.v1');

interface ThemeStore {
  currentPreference: ThemePreference;
  listeners: Set<() => void>;
  hydrated: boolean;
}

function readStoredPreference(): ThemePreference {
  const saved = storage.getItem(STORAGE_THEME_KEY);
  if (saved === 'light' || saved === 'dark' || saved === 'system') {
    return saved;
  }
  return 'system';
}

function getSystemScheme(): ResolvedColorScheme {
  return Appearance.getColorScheme() === 'dark' ? 'dark' : 'light';
}

function getStore(): ThemeStore {
  const g = globalThis as Record<PropertyKey, unknown>;
  const existing = g[GLOBAL_STORE_KEY] as ThemeStore | undefined;
  if (existing) {
    return existing;
  }
  const isWeb = Platform.OS === 'web';
  const created: ThemeStore = {
    currentPreference: isWeb ? 'light' : readStoredPreference(),
    listeners: new Set<() => void>(),
    hydrated: !isWeb,
  };
  g[GLOBAL_STORE_KEY] = created;
  return created;
}

const store = getStore();

export function resolveThemePreference(
  preference: ThemePreference,
): ResolvedColorScheme {
  if (preference === 'light' || preference === 'dark') {
    return preference;
  }
  return getSystemScheme();
}

function syncDocumentColorScheme(resolved: ResolvedColorScheme) {
  if (typeof document === 'undefined' || !document.documentElement) return;
  const canvas = resolved === 'dark' ? '#120C24' : '#F2ECFF';
  document.documentElement.style.colorScheme = resolved;
  document.documentElement.classList.toggle('dark', resolved === 'dark');
  document.documentElement.style.backgroundColor = canvas;
  if (document.body) {
    document.body.style.backgroundColor = canvas;
  }
}

function hydrateThemeStore() {
  if (store.hydrated) return;
  store.hydrated = true;
  const saved = readStoredPreference();
  store.currentPreference = saved;
  notify();
}

function notify() {
  const resolved = getResolvedColorScheme();
  syncDocumentColorScheme(resolved);
  // Copy before iterating so listeners that unsubscribe during flush are safe
  Array.from(store.listeners).forEach((listener) => listener());
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
    try {
      window.dispatchEvent(
        new CustomEvent(THEME_EVENT_NAME, {
          detail: { preference: store.currentPreference, resolved },
        }),
      );
    } catch {
      // Ignore environments without CustomEvent constructor
    }
  }
}

export function getThemePreference(): ThemePreference {
  return store.currentPreference;
}

export function getResolvedColorScheme(): ResolvedColorScheme {
  if (!store.hydrated) {
    return 'light';
  }
  return resolveThemePreference(store.currentPreference);
}

export function setThemePreference(next: ThemePreference): void {
  store.hydrated = true;
  if (store.currentPreference === next) {
    syncDocumentColorScheme(getResolvedColorScheme());
    return;
  }
  store.currentPreference = next;
  if (next === 'system') {
    storage.removeItem(STORAGE_THEME_KEY);
  } else {
    storage.setItem(STORAGE_THEME_KEY, next);
  }
  notify();
}

export function toggleColorScheme(): ResolvedColorScheme {
  const next: ResolvedColorScheme =
    getResolvedColorScheme() === 'dark' ? 'light' : 'dark';
  setThemePreference(next);
  return next;
}

function subscribe(onStoreChange: () => void) {
  store.listeners.add(onStoreChange);

  const subscription = Appearance.addChangeListener(() => {
    if (store.currentPreference === 'system') {
      syncDocumentColorScheme(getSystemScheme());
      onStoreChange();
    }
  });

  const handleStorage = (event: StorageEvent) => {
    if (event.key !== STORAGE_THEME_KEY) return;
    const next = readStoredPreference();
    if (next !== store.currentPreference) {
      store.currentPreference = next;
      syncDocumentColorScheme(getResolvedColorScheme());
      onStoreChange();
    }
  };

  if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
    window.addEventListener('storage', handleStorage);
  }

  return () => {
    store.listeners.delete(onStoreChange);
    subscription.remove();
    if (typeof window !== 'undefined' && typeof window.removeEventListener === 'function') {
      window.removeEventListener('storage', handleStorage);
    }
  };
}

export function useResolvedColorScheme(): ResolvedColorScheme {
  useEffect(() => {
    hydrateThemeStore();
  }, []);

  return useSyncExternalStore(
    subscribe,
    getResolvedColorScheme,
    () => 'light',
  );
}

export function useThemePreference(): {
  preference: ThemePreference;
  resolved: ResolvedColorScheme;
  isDark: boolean;
  setPreference: (next: ThemePreference) => void;
  toggle: () => void;
} {
  useEffect(() => {
    hydrateThemeStore();
  }, []);

  const preference = useSyncExternalStore<ThemePreference>(
    subscribe,
    getThemePreference,
    () => 'light',
  );
  const resolved = useResolvedColorScheme();

  return {
    preference,
    resolved,
    isDark: resolved === 'dark',
    setPreference: setThemePreference,
    toggle: () => {
      toggleColorScheme();
    },
  };
}
