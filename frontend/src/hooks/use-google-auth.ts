import * as Crypto from 'expo-crypto';
import { useIdTokenAuthRequest } from 'expo-auth-session/providers/google';
import type { AuthSessionResult } from 'expo-auth-session';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Platform } from 'react-native';

import { useApp } from '@/context/AppContext';
import {
  createGoogleNonce,
  getGoogleClientId,
  GoogleAuthError,
  runGoogleSignIn,
} from '@/lib/google-auth';

// Static references so Expo can inline EXPO_PUBLIC_* values at build time.
const GOOGLE_CLIENT_ID_ENV = {
  web: process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID,
  ios: process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID,
  android: process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID,
};

interface PendingGoogleSignIn {
  resolve: () => void;
  reject: (error: unknown) => void;
  previousResult: AuthSessionResult | null;
}

export function useGoogleSignIn() {
  const { loginWithGoogle } = useApp();
  const [nonce, setNonce] = useState(() =>
    createGoogleNonce(Crypto.getRandomBytes(16)),
  );
  const rotateNonce = useCallback(() => {
    setNonce(createGoogleNonce(Crypto.getRandomBytes(16)));
  }, []);
  const config = useMemo(() => {
    try {
      return {
        clientId: getGoogleClientId(Platform.OS, GOOGLE_CLIENT_ID_ENV),
        error: null as Error | null,
      };
    } catch (error) {
      return {
        clientId: 'google-sign-in-not-configured',
        error:
          error instanceof Error
            ? error
            : new Error('Google Sign-In is not configured.'),
      };
    }
  }, []);
  const extraParams = useMemo(() => ({ nonce }), [nonce]);
  const [request, authResult, promptAsync] = useIdTokenAuthRequest({
    webClientId: GOOGLE_CLIENT_ID_ENV.web,
    iosClientId: GOOGLE_CLIENT_ID_ENV.ios,
    androidClientId: GOOGLE_CLIENT_ID_ENV.android,
    clientId: config.clientId,
    extraParams,
  });
  const pendingRef = useRef<PendingGoogleSignIn | null>(null);

  const settle = useCallback(
    async (result: AuthSessionResult | null) => {
      const pending = pendingRef.current;
      if (!pending) return;
      pendingRef.current = null;
      try {
        await runGoogleSignIn({
          configError: config.error,
          requestReady: Boolean(request),
          nonce,
          prompt: async () => result,
          authenticate: loginWithGoogle,
        });
        pending.resolve();
      } catch (error) {
        pending.reject(error);
      } finally {
        rotateNonce();
      }
    },
    [config.error, loginWithGoogle, nonce, request, rotateNonce],
  );

  useEffect(() => {
    const pending = pendingRef.current;
    if (!pending || !authResult || authResult === pending.previousResult) {
      return;
    }
    // Native code-flow responses complete here after Expo exchanges the code.
    if (authResult.type === 'success' && !authResult.params?.id_token) {
      return;
    }
    void settle(authResult);
  }, [authResult, settle]);

  const signInWithGoogle = useCallback(async () => {
    if (config.error) throw config.error;
    if (!request) {
      throw new GoogleAuthError(
        'Google Sign-In is still loading. Try again in a moment.',
      );
    }
    if (pendingRef.current) {
      throw new GoogleAuthError('Google Sign-In is already in progress.');
    }
    await new Promise<void>((resolve, reject) => {
      const pending: PendingGoogleSignIn = {
        resolve,
        reject,
        previousResult: authResult,
      };
      pendingRef.current = pending;
      promptAsync().then(
        (raw) => {
          // Web implicit responses already contain the ID token. Native code
          // responses complete via the authResult effect after code exchange.
          if (!raw || raw.type !== 'success' || raw.params?.id_token) {
            void settle(raw);
          }
        },
        (error) => {
          if (pendingRef.current === pending) {
            pendingRef.current = null;
            rotateNonce();
            reject(error);
          }
        },
      );
    });
  }, [authResult, config.error, promptAsync, request, rotateNonce, settle]);

  return {
    signInWithGoogle,
    isConfigured: !config.error,
  };
}
