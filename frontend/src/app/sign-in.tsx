import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect } from 'react';

import SignInScreen from '@/components/patterns/sign-in';
import { useApp } from '@/context/AppContext';
import { useGoogleSignIn } from '@/hooks/use-google-auth';

export default function SignInRoute() {
  const router = useRouter();
  const params = useLocalSearchParams<{ email?: string }>();
  const {
    isAuthenticated,
    login,
    completeOnboarding,
    biometricLabel,
    biometricAvailable,
    biometricEnrolled,
    canBiometricUnlock,
    unlockWithBiometrics,
  } = useApp();
  const { signInWithGoogle } = useGoogleSignIn();

  useEffect(() => {
    if (isAuthenticated) {
      const timer = setTimeout(() => {
        router.replace('/');
      }, 450);
      return () => clearTimeout(timer);
    }
  }, [isAuthenticated, router]);

  return (
    <SignInScreen
      data={{ email: params.email ?? '' }}
      biometricLabel={biometricLabel}
      canBiometricUnlock={canBiometricUnlock}
      biometricAvailable={biometricAvailable}
      biometricEnrolled={biometricEnrolled}
      on={{
        signIn: async ({ email, password }) => {
          completeOnboarding();
          await login(email, password);
        },
        forgotPassword: (email: string) => {
          router.push({
            pathname: '/forgot-password',
            params: email ? { email } : {},
          });
        },
        signUp: () => {
          router.replace('/sign-up');
        },
        socialSignIn: async (provider) => {
          if (provider !== 'Google') return;
          await signInWithGoogle();
          completeOnboarding();
        },
        biometricUnlock: async () => {
          await unlockWithBiometrics();
          completeOnboarding();
        },
      }}
    />
  );
}
