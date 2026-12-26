/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ORIGIN = 'http://localhost:8081';
const AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth?state=expo-state';

class CodedError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

interface FakeWindow {
  location: { href: string; origin: string; protocol: string; pathname: string; toString(): string };
  screen: { width: number; height: number };
  opener: FakeWindow | null;
  parent: FakeWindow | null;
  localStorage: ReturnType<typeof createStorage>;
  addEventListener(type: string, listener: (event: unknown) => void): void;
  removeEventListener(type: string, listener: (event: unknown) => void): void;
  dispatchMessage(event: unknown): void;
  postMessage(data: unknown, targetOrigin: string): void;
  open(url: string, name?: string, features?: string): FakeWindow | null;
  focus(): void;
  close(): void;
  closed: boolean;
  closeCount: number;
}

interface WebBrowserModule {
  openAuthSessionAsync: (
    url: string,
    redirectUrl?: string,
    options?: unknown,
  ) => Promise<{ type: string; url?: string }>;
  maybeCompleteAuthSession: (options?: unknown) => { type: string };
}

function createStorage() {
  const store = new Map<string, string>();
  return {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
    removeItem: (key: string) => {
      store.delete(key);
    },
  };
}

const expoSource = fs
  .readFileSync(
    path.resolve('node_modules/expo-web-browser/build/ExpoWebBrowser.web.js'),
    'utf8',
  )
  .replace(/^import .*;\s*$/gm, '')
  .replace('export default {', 'const __default = {')
  .replace(/^export /gm, '');

function loadExpoWebBrowser(win: FakeWindow, storage: ReturnType<typeof createStorage>): WebBrowserModule {
  const context = vm.createContext({
    window: win,
    localStorage: storage,
    CodedError,
    AppState: { addEventListener: () => ({ remove: () => {} }) },
    WebBrowserResultType: { CANCEL: 'cancel', DISMISS: 'dismiss', OPENED: 'opened' },
    URL,
    TextEncoder,
    btoa,
    crypto: {
      subtle: { digest: async () => new Uint8Array(32) },
      getRandomValues: (arr: Uint8Array) => arr.fill(1),
    },
    setInterval: () => 1,
    clearInterval: () => {},
    console,
  });
  const raw = vm.runInContext(`${expoSource}\n__default;`, context) as WebBrowserModule;
  return {
    openAuthSessionAsync: (url, redirectUrl, options = {}) =>
      raw.openAuthSessionAsync(url, redirectUrl, options),
    maybeCompleteAuthSession: (options = {}) => raw.maybeCompleteAuthSession(options),
  };
}

const helperSource = fs
  .readFileSync(path.resolve('src/lib/google-auth-web.ts'), 'utf8')
  .replace(/^import .*;\s*$/gm, '')
  .replace('export function completeWebAuthSession(): void', 'function completeWebAuthSession()');

function loadCompleteWebAuthSession(webBrowser: WebBrowserModule): () => void {
  return vm.runInNewContext(`${helperSource}\ncompleteWebAuthSession;`, {
    WebBrowser: webBrowser,
  }) as () => void;
}

function createEnvironment({ blockPopup = false } = {}) {
  const storage = createStorage();

  const makeWindow = (href: string, opener: FakeWindow | null = null): FakeWindow => {
    const listeners = new Map<string, Set<(event: unknown) => void>>();
    const win: FakeWindow = {
      location: {
        get href() {
          return href;
        },
        set href(next: string) {
          href = next;
        },
        origin: ORIGIN,
        protocol: 'http:',
        get pathname() {
          return new URL(href).pathname || '/';
        },
        toString: () => href,
      },
      screen: { width: 1400, height: 900 },
      opener,
      parent: opener,
      localStorage: storage,
      addEventListener(type: string, listener: (event: unknown) => void) {
        if (!listeners.has(type)) listeners.set(type, new Set());
        listeners.get(type)!.add(listener);
      },
      removeEventListener(type: string, listener: (event: unknown) => void) {
        listeners.get(type)?.delete(listener);
      },
      dispatchMessage(event: unknown) {
        for (const listener of [...(listeners.get('message') ?? [])]) listener(event);
      },
      postMessage(data: unknown, targetOrigin: string) {
        if (!targetOrigin.startsWith(ORIGIN)) {
          throw new Error('SecurityError: invalid target origin');
        }
        win.dispatchMessage({ data, origin: ORIGIN, isTrusted: true });
      },
      open: () => null,
      focus: () => {},
      close: () => {},
      closed: false,
      closeCount: 0,
    };
    return win;
  };

  const parent = makeWindow(`${ORIGIN}/sign-in`);
  parent.parent = parent;
  let popup: FakeWindow | null = null;
  parent.open = () => {
    if (blockPopup) return null;
    popup = makeWindow(AUTH_URL, parent);
    popup.close = () => {
      popup!.closeCount += 1;
      popup!.closed = true;
    };
    return popup;
  };

  return {
    parent,
    storage,
    getPopup: () => popup,
    makeWindow,
    parentBrowser: loadExpoWebBrowser(parent, storage),
    popupBrowser: () => (popup ? loadExpoWebBrowser(popup, storage) : null),
  };
}

const flush = () => new Promise<void>((resolve) => setImmediate(resolve));

test('successful popup redirect closes the popup and delivers the URL to the parent', async () => {
  const env = createEnvironment();
  const session = env.parentBrowser.openAuthSessionAsync(AUTH_URL, ORIGIN);
  await flush();
  const popup = env.getPopup()!;
  assert.ok(popup, 'popup should have been opened');
  const popupBrowser = env.popupBrowser()!;
  const completeWebAuthSession = loadCompleteWebAuthSession(popupBrowser);

  const callbackUrl = `${ORIGIN}/#id_token=google-id-token&state=expo-state`;
  popup.location.href = callbackUrl;
  assert.doesNotThrow(() => completeWebAuthSession());

  const result = await session;
  assert.equal(result.type, 'success');
  assert.equal(result.url, callbackUrl);
  assert.equal(popup.closed, true);
  assert.equal(popup.closeCount, 1);
  assert.equal(env.storage.getItem('ExpoWebBrowserRedirectHandle'), null);
});

test('cross-window messages from an untrusted origin, untrusted event or wrong handle are rejected', async () => {
  const env = createEnvironment();
  const session = env.parentBrowser.openAuthSessionAsync(AUTH_URL, ORIGIN);
  await flush();
  const popup = env.getPopup()!;
  const handle = env.storage.getItem('ExpoWebBrowserRedirectHandle');
  const callbackUrl = `${ORIGIN}/#id_token=google-id-token&state=expo-state`;
  let settled = false;
  void session.then(() => {
    settled = true;
  });

  for (const event of [
    { data: { url: callbackUrl, expoSender: handle }, origin: 'https://evil.example', isTrusted: true },
    { data: { url: callbackUrl, expoSender: handle }, origin: ORIGIN, isTrusted: false },
    { data: { url: callbackUrl, expoSender: 'not-the-handle' }, origin: ORIGIN, isTrusted: true },
  ]) {
    env.parent.dispatchMessage(event);
  }
  await flush();
  assert.equal(settled, false);
  assert.equal(popup.closed, false);

  popup.location.href = callbackUrl;
  loadCompleteWebAuthSession(env.popupBrowser()!)();
  const result = await session;
  assert.equal(result.type, 'success');
  assert.equal(popup.closed, true);
});

test('duplicate callbacks cannot complete twice or authenticate more than once', async () => {
  const env = createEnvironment();
  const session = env.parentBrowser.openAuthSessionAsync(AUTH_URL, ORIGIN);
  await flush();
  const popup = env.getPopup()!;
  const handle = env.storage.getItem('ExpoWebBrowserRedirectHandle');
  const callbackUrl = `${ORIGIN}/#id_token=google-id-token&state=expo-state`;

  popup.location.href = callbackUrl;
  const completeWebAuthSession = loadCompleteWebAuthSession(env.popupBrowser()!);
  completeWebAuthSession();
  completeWebAuthSession();
  env.parent.dispatchMessage({
    data: { url: callbackUrl, expoSender: handle },
    origin: ORIGIN,
    isTrusted: true,
  });
  await flush();

  const result = await session;
  assert.equal(result.type, 'success');
  assert.equal(popup.closeCount, 1);
  assert.equal(env.storage.getItem('ExpoWebBrowserRedirectHandle'), null);
});

test('blocked popup rejects gracefully', async () => {
  const env = createEnvironment({ blockPopup: true });
  await assert.rejects(
    env.parentBrowser.openAuthSessionAsync(AUTH_URL, ORIGIN),
    (error: CodedError) => error.code === 'ERR_WEB_BROWSER_BLOCKED',
  );
});

test('callback window with no opener does not crash', async () => {
  const env = createEnvironment();
  const session = env.parentBrowser.openAuthSessionAsync(AUTH_URL, ORIGIN);
  await flush();
  const detached = env.makeWindow(`${ORIGIN}/#id_token=google-id-token&state=expo-state`, null);
  const detachedBrowser = loadExpoWebBrowser(detached, env.storage);
  const completeWebAuthSession = loadCompleteWebAuthSession(detachedBrowser);

  assert.doesNotThrow(() => completeWebAuthSession());
  assert.throws(
    () => detachedBrowser.maybeCompleteAuthSession(),
    (error: CodedError) => error.code === 'ERR_WEB_BROWSER_REDIRECT',
  );
  assert.equal(env.getPopup()!.closed, false);
  void session;
});
