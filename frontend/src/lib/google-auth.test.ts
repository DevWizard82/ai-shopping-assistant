/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  GoogleAuthCancelledError,
  GoogleAuthConfigError,
  GoogleAuthError,
  completeGoogleLogin,
  createGoogleNonce,
  extractGoogleIdToken,
  getGoogleClientId,
  runGoogleSignIn,
} = require('./google-auth.ts');

const TOKEN = 'eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJnLTEifQ.signature-not-real';
const NONCE = '0123456789abcdef0123456789abcdef';

test('createGoogleNonce produces distinct nonces for distinct random bytes', () => {
  const first = createGoogleNonce(new Uint8Array(16).fill(0x11));
  const second = createGoogleNonce(new Uint8Array(16).fill(0x22));
  assert.notEqual(first, second);
  assert.equal(first.length, 32);
  assert.equal(second.length, 32);
});

test('getGoogleClientId selects and trims the platform client ID', () => {
  const env = {
    web: ' web-client ',
    ios: 'ios-client',
    android: 'android-client',
  };
  assert.equal(getGoogleClientId('web', env), 'web-client');
  assert.equal(getGoogleClientId('ios', env), 'ios-client');
  assert.equal(getGoogleClientId('android', env), 'android-client');
});

test('getGoogleClientId rejects missing platform configuration', () => {
  assert.throws(
    () => getGoogleClientId('web', {}),
    (error: Error) =>
      error instanceof GoogleAuthConfigError &&
      /EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID/.test(error.message),
  );
  assert.throws(
    () => getGoogleClientId('ios', { ios: '   ' }),
    (error: Error) =>
      error instanceof GoogleAuthConfigError &&
      /EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID/.test(error.message),
  );
  assert.throws(
    () => getGoogleClientId('android', {}),
    (error: Error) =>
      error instanceof GoogleAuthConfigError &&
      /EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID/.test(error.message),
  );
  assert.throws(
    () => getGoogleClientId('windows', { web: 'web-client' }),
    GoogleAuthConfigError,
  );
});

test('createGoogleNonce hex-encodes random bytes and validates length', () => {
  const nonce = createGoogleNonce(new Uint8Array(16).fill(0xab));
  assert.equal(nonce, 'ab'.repeat(16));
  assert.equal(createGoogleNonce(new Uint8Array(8)).length, 16);
  assert.throws(() => createGoogleNonce(new Uint8Array(7)), GoogleAuthError);
  assert.throws(() => createGoogleNonce(new Uint8Array(65)), GoogleAuthError);
});

test('extractGoogleIdToken returns the ID token on success', () => {
  const result = {
    type: 'success',
    params: { id_token: TOKEN, access_token: 'ya29.not-used' },
  };
  assert.equal(extractGoogleIdToken(result), TOKEN);
});

test('extractGoogleIdToken rejects missing, cancelled, locked, and errored responses', () => {
  assert.throws(() => extractGoogleIdToken(null), GoogleAuthError);
  assert.throws(
    () => extractGoogleIdToken({ type: 'cancel' }),
    GoogleAuthCancelledError,
  );
  assert.throws(
    () => extractGoogleIdToken({ type: 'dismiss' }),
    GoogleAuthCancelledError,
  );
  assert.throws(
    () => extractGoogleIdToken({ type: 'locked' }),
    (error: Error) =>
      error instanceof GoogleAuthError &&
      /already in progress/.test(error.message),
  );
  assert.throws(
    () => extractGoogleIdToken({ type: 'opened' }),
    GoogleAuthError,
  );
  assert.throws(
    () =>
      extractGoogleIdToken({
        type: 'error',
        params: {
          error: 'access_denied',
          error_description: 'The user denied access',
        },
      }),
    (error: Error) =>
      error instanceof GoogleAuthError &&
      error.message === 'The user denied access',
  );
  assert.throws(
    () => extractGoogleIdToken({ type: 'success', params: {} }),
    (error: Error) =>
      error instanceof GoogleAuthError && /ID token/.test(error.message),
  );
  assert.throws(
    () => extractGoogleIdToken({ type: 'success', params: { access_token: 'ya29.no-id' } }),
    (error: Error) =>
      error instanceof GoogleAuthError && /ID token/.test(error.message),
  );
});

test('runGoogleSignIn rejects missing configuration before opening the provider', async () => {
  let prompted = false;
  await assert.rejects(
    runGoogleSignIn({
      configError: new GoogleAuthConfigError('Google Sign-In is not configured for web.'),
      requestReady: true,
      nonce: NONCE,
      prompt: async () => {
        prompted = true;
        return null;
      },
      authenticate: async () => {},
    }),
    GoogleAuthConfigError,
  );
  assert.equal(prompted, false);
});

test('runGoogleSignIn waits for a loaded request', async () => {
  let prompted = false;
  await assert.rejects(
    runGoogleSignIn({
      configError: null,
      requestReady: false,
      nonce: NONCE,
      prompt: async () => {
        prompted = true;
        return null;
      },
      authenticate: async () => {},
    }),
    /still loading/,
  );
  assert.equal(prompted, false);
});

test('runGoogleSignIn initiates once and sends the ID token and nonce', async () => {
  const events: string[] = [];
  let prompts = 0;
  await runGoogleSignIn({
    configError: null,
    requestReady: true,
    nonce: NONCE,
    prompt: async () => {
      prompts += 1;
      events.push('prompt');
      return { type: 'success', params: { id_token: TOKEN } };
    },
    authenticate: async (idToken: string, nonce: string) => {
      events.push(`authenticate:${idToken}:${nonce}`);
    },
  });
  assert.equal(prompts, 1);
  assert.deepEqual(events, ['prompt', `authenticate:${TOKEN}:${NONCE}`]);
});

test('runGoogleSignIn handles cancellation without authenticating', async () => {
  let authenticated = false;
  await assert.rejects(
    runGoogleSignIn({
      configError: null,
      requestReady: true,
      nonce: NONCE,
      prompt: async () => ({ type: 'cancel' }),
      authenticate: async () => {
        authenticated = true;
      },
    }),
    (error: Error) =>
      error instanceof GoogleAuthCancelledError &&
      error.message === 'Google Sign-In was cancelled.',
  );
  assert.equal(authenticated, false);
});

test('runGoogleSignIn handles blocked popups and state mismatch without authenticating', async () => {
  let authenticated = false;
  const authenticate = async () => {
    authenticated = true;
  };
  await assert.rejects(
    runGoogleSignIn({
      configError: null,
      requestReady: true,
      nonce: NONCE,
      prompt: async () => {
        throw Object.assign(new Error('Popup window was blocked by the browser.'), {
          code: 'ERR_WEB_BROWSER_BLOCKED',
        });
      },
      authenticate,
    }),
    /Popup window was blocked/,
  );
  await assert.rejects(
    runGoogleSignIn({
      configError: null,
      requestReady: true,
      nonce: NONCE,
      prompt: async () => ({
        type: 'error',
        error: Object.assign(new Error('Cross-Site request verification failed.'), {
          code: 'state_mismatch',
        }),
        params: { error: 'state_mismatch', state: 'wrong' },
      }),
      authenticate,
    }),
    /Cross-Site request verification failed/,
  );
  assert.equal(authenticated, false);
});

test('runGoogleSignIn surfaces backend rejection and network failure', async () => {
  const prompt = async () => ({ type: 'success', params: { id_token: TOKEN } });
  for (const message of [
    'An account with this email already exists. Sign in with your password; Google Sign-In does not link automatically.',
    'Network request failed',
  ]) {
    await assert.rejects(
      runGoogleSignIn({
        configError: null,
        requestReady: true,
        nonce: NONCE,
        prompt,
        authenticate: async () => {
          throw new Error(message);
        },
      }),
      (error: Error) => error.message === message,
    );
  }
});

test('completeGoogleLogin sends token/nonce, stores first, then updates the session', async () => {
  const events: string[] = [];
  let apiPayload: unknown = null;
  await completeGoogleLogin(TOKEN, NONCE, {
    origin: 'http://localhost:8000',
    api: async (payload: { id_token: string; nonce: string }) => {
      apiPayload = payload;
      events.push('api');
      return { access_token: 'app-jwt-token' };
    },
    storage: {
      write: async (record: { token: string; origin: string }) => {
        events.push(`storage:${record.token}:${record.origin}`);
      },
    },
    configure: (config: { token: string; tokenOrigin: string }) => {
      events.push(`configure:${config.token}:${config.tokenOrigin}`);
    },
    setSession: (token: string, origin: string) => {
      events.push(`session:${token}:${origin}`);
    },
    decodeSubject: () => 'user-1',
    loadProfile: async (userId: string) => {
      events.push(`profile:${userId}`);
    },
  });
  assert.deepEqual(apiPayload, { id_token: TOKEN, nonce: NONCE });
  assert.deepEqual(events, [
    'api',
    'storage:app-jwt-token:http://localhost:8000',
    'configure:app-jwt-token:http://localhost:8000',
    'session:app-jwt-token:http://localhost:8000',
    'profile:user-1',
  ]);
});

test('completeGoogleLogin does not update storage or session on API rejection', async () => {
  for (const rejectError of [
    Object.assign(new Error('An account with this email already exists.'), {
      status: 409,
    }),
    Object.assign(new Error('Network request failed'), { status: 0 }),
  ]) {
    let wrote = false;
    let configured = false;
    let sessionUpdated = false;
    await assert.rejects(
      completeGoogleLogin(TOKEN, NONCE, {
        origin: 'http://localhost:8000',
        api: async () => {
          throw rejectError;
        },
        storage: {
          write: async () => {
            wrote = true;
          },
        },
        configure: () => {
          configured = true;
        },
        setSession: () => {
          sessionUpdated = true;
        },
        decodeSubject: () => 'user-1',
      }),
      (error: Error) => error.message === rejectError.message,
    );
    assert.equal(wrote, false);
    assert.equal(configured, false);
    assert.equal(sessionUpdated, false);
  }
});

test('completeGoogleLogin aborts session adoption when secure storage fails', async () => {
  let configured = false;
  let sessionUpdated = false;
  await assert.rejects(
    completeGoogleLogin(TOKEN, NONCE, {
      origin: 'http://localhost:8000',
      api: async () => ({ access_token: 'app-jwt-token' }),
      storage: {
        write: async () => {
          throw new Error('Secure storage unavailable');
        },
      },
      configure: () => {
        configured = true;
      },
      setSession: () => {
        sessionUpdated = true;
      },
      decodeSubject: () => 'user-1',
    }),
    /Secure storage unavailable/,
  );
  assert.equal(configured, false);
  assert.equal(sessionUpdated, false);
});
