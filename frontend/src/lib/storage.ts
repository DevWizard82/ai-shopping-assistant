import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import {
  type AsyncKeyValueStore,
  MemoryAuthStorage,
  SecureAuthStorage,
  ValueStorage,
} from '@/lib/auth-storage';

const secureStore: AsyncKeyValueStore = {
  getItemAsync: (key) => SecureStore.getItemAsync(key),
  setItemAsync: (key, value) => SecureStore.setItemAsync(key, value),
  deleteItemAsync: (key) => SecureStore.deleteItemAsync(key),
};

// The API URL is not a secret; on web it may persist so the user keeps their
// chosen backend after a reload. The token never uses this store on web.
const webUrlStore: AsyncKeyValueStore = {
  async getItemAsync(key) {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return null;
    }
  },
  async setItemAsync(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch {
      // Storage can be unavailable in private modes; the URL is best-effort.
    }
  },
  async deleteItemAsync(key) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      // Ignore storage errors.
    }
  },
};

/**
 * Native: the token lives in expo-secure-store.
 * Web: the token lives in memory only; a reload requires signing in again.
 */
export const authStorage =
  Platform.OS === 'web'
    ? new MemoryAuthStorage()
    : new SecureAuthStorage(secureStore);

export const apiUrlStorage = new ValueStorage(
  Platform.OS === 'web' ? webUrlStore : secureStore,
  'aisa_api_base_url',
);

const biometricPreferenceStore: AsyncKeyValueStore = {
  getItemAsync: (key) =>
    Platform.OS === 'web' ? Promise.resolve(null) : secureStore.getItemAsync(key),
  setItemAsync: (key, value) =>
    Platform.OS === 'web'
      ? Promise.reject(new Error('Biometric preferences require a native device.'))
      : secureStore.setItemAsync(key, value),
  deleteItemAsync: (key) =>
    Platform.OS === 'web' ? Promise.resolve() : secureStore.deleteItemAsync(key),
};

export const biometricPreferenceStorage = new ValueStorage(
  biometricPreferenceStore,
  'aisa_biometric_enabled',
);

const memoryPrefs = new Map<string, string>();

/**
 * Synchronous storage strictly for non-secret UI preferences (theme mode,
 * onboarding dismissal). Authentication tokens MUST use `authStorage`.
 */
export const storage = {
  getItem(key: string): string | null {
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      try {
        return window.localStorage.getItem(key);
      } catch {
        return memoryPrefs.get(key) ?? null;
      }
    }
    return memoryPrefs.get(key) ?? null;
  },
  setItem(key: string, value: string): void {
    memoryPrefs.set(key, value);
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      try {
        window.localStorage.setItem(key, value);
      } catch {
        // Storage unavailable in private mode; memory fallback already updated.
      }
    }
  },
  removeItem(key: string): void {
    memoryPrefs.delete(key);
    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      try {
        window.localStorage.removeItem(key);
      } catch {
        // Ignore storage errors.
      }
    }
  },
};
