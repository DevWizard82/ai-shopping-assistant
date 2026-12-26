import type { AuthSessionResult } from 'expo-auth-session';

export type GooglePlatform = 'web' | 'ios' | 'android';

export type GoogleClientIdEnv = {
  web?: string;
  ios?: string;
  android?: string;
};

const GOOGLE_CLIENT_ID_VARS: Record<GooglePlatform, string> = {
  web: 'EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID',
  ios: 'EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID',
  android: 'EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID',
};

export class GoogleAuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'GoogleAuthError';
  }
}

export class GoogleAuthConfigError extends GoogleAuthError {
  constructor(message: string) {
    super(message);
    this.name = 'GoogleAuthConfigError';
  }
}

export class GoogleAuthCancelledError extends GoogleAuthError {
  constructor(message = 'Google Sign-In was cancelled.') {
    super(message);
    this.name = 'GoogleAuthCancelledError';
  }
}

/** Returns the Google OAuth client ID configured for the current platform. */
export function getGoogleClientId(
  platform: string,
  env: GoogleClientIdEnv,
): string {
  if (platform !== 'web' && platform !== 'ios' && platform !== 'android') {
    throw new GoogleAuthConfigError(
      `Google Sign-In is not supported on platform "${platform}".`,
    );
  }
  const value = env[platform]?.trim();
  if (!value) {
    throw new GoogleAuthConfigError(
      `Google Sign-In is not configured for ${platform}. Set ${GOOGLE_CLIENT_ID_VARS[platform]}.`,
    );
  }
  return value;
}

/** Hex-encodes 8-64 random bytes into a nonce accepted by the backend (16-128 chars). */
export function createGoogleNonce(bytes: Uint8Array): string {
  if (!(bytes instanceof Uint8Array) || bytes.length < 8 || bytes.length > 64) {
    throw new GoogleAuthError('Unable to generate a secure Google Sign-In nonce.');
  }
  let nonce = '';
  for (let i = 0; i < bytes.length; i += 1) {
    nonce += bytes[i].toString(16).padStart(2, '0');
  }
  return nonce;
}

/** Extracts the Google ID token from an AuthSession result; never returns access tokens. */
export function extractGoogleIdToken(
  result: AuthSessionResult | null | undefined,
): string {
  if (!result) {
    throw new GoogleAuthError('Google Sign-In did not return a response.');
  }
  if (result.type === 'cancel' || result.type === 'dismiss') {
    throw new GoogleAuthCancelledError();
  }
  if (result.type === 'locked') {
    throw new GoogleAuthError('Google Sign-In is already in progress.');
  }
  if (result.type === 'opened') {
    throw new GoogleAuthError('Google Sign-In did not complete.');
  }
  if (result.type === 'error') {
    const parameters = result.params ?? {};
    const description =
      (typeof parameters.error_description === 'string' &&
        parameters.error_description) ||
      (typeof result.error?.message === 'string' && result.error.message) ||
      (typeof parameters.error === 'string' && parameters.error) ||
      '';
    throw new GoogleAuthError(description || 'Google Sign-In failed.');
  }
  if (result.type !== 'success') {
    throw new GoogleAuthError('Google Sign-In did not complete.');
  }
  const idToken = result.params?.id_token;
  if (typeof idToken !== 'string' || !idToken.trim()) {
    throw new GoogleAuthError('Google did not return an ID token.');
  }
  return idToken;
}

export interface GoogleSignInFlowDeps {
  configError: Error | null;
  requestReady: boolean;
  nonce: string;
  prompt: () => Promise<AuthSessionResult | null>;
  authenticate: (idToken: string, nonce: string) => Promise<void>;
}

/**
 * Runs one Google Sign-In attempt: checks configuration, opens the provider,
 * validates the returned ID token, and hands it to the backend session flow.
 */
export async function runGoogleSignIn({
  configError,
  requestReady,
  nonce,
  prompt,
  authenticate,
}: GoogleSignInFlowDeps): Promise<void> {
  if (configError) {
    throw configError;
  }
  if (!requestReady) {
    throw new GoogleAuthError(
      'Google Sign-In is still loading. Try again in a moment.',
    );
  }
  const result = await prompt();
  const idToken = extractGoogleIdToken(result);
  await authenticate(idToken, nonce);
}

export interface GoogleLoginDeps {
  origin: string;
  api: (payload: {
    id_token: string;
    nonce: string;
  }) => Promise<{ access_token: string }>;
  storage: {
    write(record: { token: string; origin: string }): Promise<void>;
  };
  configure: (config: { token: string; tokenOrigin: string }) => void;
  setSession: (token: string, origin: string) => void;
  decodeSubject: (token: string) => string | null;
  loadProfile?: (userId: string) => Promise<void>;
}

/**
 * Sends the Google ID token to the backend, then persists and applies the
 * returned application JWT through the existing auth storage/session path.
 */
export async function completeGoogleLogin(
  idToken: string,
  nonce: string,
  {
    origin,
    api,
    storage,
    configure,
    setSession,
    decodeSubject,
    loadProfile,
  }: GoogleLoginDeps,
): Promise<void> {
  const response = await api({ id_token: idToken, nonce });
  await storage.write({ token: response.access_token, origin });
  configure({ token: response.access_token, tokenOrigin: origin });
  setSession(response.access_token, origin);
  const userId = decodeSubject(response.access_token);
  if (userId && loadProfile) {
    await loadProfile(userId);
  }
}
