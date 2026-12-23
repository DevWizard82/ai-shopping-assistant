/** Token and configuration storage contracts, independent of React Native. */

export interface AuthRecord {
  token: string;
  origin: string;
}

export interface AsyncKeyValueStore {
  getItemAsync(key: string): Promise<string | null>;
  setItemAsync(key: string, value: string): Promise<void>;
  deleteItemAsync(key: string): Promise<void>;
}

function isAuthRecord(value: unknown): value is AuthRecord {
  if (!value || typeof value !== 'object') return false;
  const record = value as Partial<AuthRecord>;
  return (
    typeof record.token === 'string' &&
    record.token.length > 0 &&
    typeof record.origin === 'string' &&
    record.origin.length > 0
  );
}

/** Secure-store-backed authentication record (native). */
export class SecureAuthStorage {
  private readonly store: AsyncKeyValueStore;
  private readonly key: string;

  constructor(store: AsyncKeyValueStore, key = 'aisa_auth') {
    this.store = store;
    this.key = key;
  }

  async read(): Promise<AuthRecord | null> {
    try {
      const raw = await this.store.getItemAsync(this.key);
      if (!raw) return null;
      const parsed: unknown = JSON.parse(raw);
      return isAuthRecord(parsed) ? { ...parsed } : null;
    } catch {
      // Unreadable/corrupt secured data is treated as signed out.
      return null;
    }
  }

  async write(record: AuthRecord): Promise<void> {
    if (!isAuthRecord(record)) {
      throw new Error('Invalid authentication record.');
    }
    // No plaintext fallback: a secure-store failure propagates.
    await this.store.setItemAsync(
      this.key,
      JSON.stringify({ token: record.token, origin: record.origin }),
    );
  }

  async clear(): Promise<void> {
    await this.store.deleteItemAsync(this.key);
  }
}

/** In-memory authentication record (web): no JS-readable persistence. */
export class MemoryAuthStorage {
  private record: AuthRecord | null = null;

  async read(): Promise<AuthRecord | null> {
    return this.record ? { ...this.record } : null;
  }

  async write(record: AuthRecord): Promise<void> {
    if (!isAuthRecord(record)) {
      throw new Error('Invalid authentication record.');
    }
    this.record = { token: record.token, origin: record.origin };
  }

  async clear(): Promise<void> {
    this.record = null;
  }
}

/** Single string value (for the non-secret API URL). */
export class ValueStorage {
  private readonly store: AsyncKeyValueStore;
  private readonly key: string;

  constructor(store: AsyncKeyValueStore, key: string) {
    this.store = store;
    this.key = key;
  }

  async read(): Promise<string | null> {
    try {
      return await this.store.getItemAsync(this.key);
    } catch {
      return null;
    }
  }

  async write(value: string): Promise<void> {
    await this.store.setItemAsync(this.key, value);
  }

  async clear(): Promise<void> {
    await this.store.deleteItemAsync(this.key);
  }
}
