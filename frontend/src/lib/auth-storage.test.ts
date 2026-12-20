/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  MemoryAuthStorage,
  SecureAuthStorage,
  ValueStorage,
} = require('./auth-storage.ts');

class FakeStore {
  values: Map<string, string>;
  failRead: boolean;
  failWrite: boolean;
  failDelete: boolean;

  constructor() {
    this.values = new Map();
    this.failRead = false;
    this.failWrite = false;
    this.failDelete = false;
  }

  async getItemAsync(key: string) {
    if (this.failRead) throw new Error('read failed');
    return this.values.has(key) ? this.values.get(key) : null;
  }

  async setItemAsync(key: string, value: string) {
    if (this.failWrite) throw new Error('write failed');
    this.values.set(key, value);
  }

  async deleteItemAsync(key: string) {
    if (this.failDelete) throw new Error('delete failed');
    this.values.delete(key);
  }
}

test('secure storage saves, reads and deletes the token record', async () => {
  const store = new FakeStore();
  const storage = new SecureAuthStorage(store);
  const record = { token: 'token-value', origin: 'https://api.example.com' };

  await storage.write(record);
  assert.deepEqual(await storage.read(), record);

  await storage.clear();
  assert.equal(await storage.read(), null);
});

test('corrupt or unreadable secure data is treated as signed out', async () => {
  const store = new FakeStore();
  const storage = new SecureAuthStorage(store);

  await store.setItemAsync('aisa_auth', 'not-json');
  assert.equal(await storage.read(), null);

  await store.setItemAsync('aisa_auth', JSON.stringify({ token: 'only' }));
  assert.equal(await storage.read(), null);

  store.failRead = true;
  assert.equal(await storage.read(), null);
});

test('secure write and delete failures propagate without a plaintext fallback', async () => {
  const store = new FakeStore();
  const storage = new SecureAuthStorage(store);
  const record = { token: 'token-value', origin: 'https://api.example.com' };

  store.failWrite = true;
  await assert.rejects(() => storage.write(record), /write failed/);

  store.failWrite = false;
  await storage.write(record);
  store.failDelete = true;
  await assert.rejects(() => storage.clear(), /delete failed/);
});

test('memory storage keeps the token only for this instance', async () => {
  const storage = new MemoryAuthStorage();
  const record = { token: 'token-value', origin: 'https://api.example.com' };

  await storage.write(record);
  const read = await storage.read();
  assert.deepEqual(read, record);
  read.token = 'mutated';
  assert.equal((await storage.read()).token, 'token-value');

  await storage.clear();
  assert.equal(await storage.read(), null);

  // A fresh instance represents a new browser session: nothing persisted.
  assert.equal(await new MemoryAuthStorage().read(), null);
});

test('value storage is a thin string store', async () => {
  const store = new FakeStore();
  const storage = new ValueStorage(store, 'url');

  await storage.write('https://example.com/api/v1');
  assert.equal(await storage.read(), 'https://example.com/api/v1');
  await storage.clear();
  assert.equal(await storage.read(), null);
});
