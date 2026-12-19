const memoryStore = new Map<string, string>();

function hasWebStorage(): boolean {
  try {
    return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined';
  } catch {
    return false;
  }
}

export const storage = {
  getItem(key: string): string | null {
    if (hasWebStorage()) {
      try {
        return window.localStorage.getItem(key);
      } catch {
        return memoryStore.get(key) ?? null;
      }
    }
    return memoryStore.get(key) ?? null;
  },

  setItem(key: string, value: string): void {
    memoryStore.set(key, value);
    if (hasWebStorage()) {
      try {
        window.localStorage.setItem(key, value);
      } catch {
        // Ignore storage quota / privacy mode errors
      }
    }
  },

  removeItem(key: string): void {
    memoryStore.delete(key);
    if (hasWebStorage()) {
      try {
        window.localStorage.removeItem(key);
      } catch {
        // Ignore storage errors
      }
    }
  },
};
