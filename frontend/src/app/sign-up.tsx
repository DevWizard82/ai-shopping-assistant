import { useRouter } from 'expo-router';
import React, { useEffect } from 'react';

import SignUpScreen from '@/components/patterns/sign-up';
import { useApp } from '@/context/AppContext';
import { useGoogleSignIn } from '@/hooks/use-google-auth';

export default function SignUpRoute() {
  const router = useRouter();
  const { isAuthenticated, register, completeOnboarding } = useApp();
  const { signInWithGoogle } = useGoogleSignIn();

  useEffect(() => {
    if (isAuthenticated) {
      const timer = setTimeout(() => {
        router.replace('/');
      }, 500);
      return () => clearTimeout(timer);
    }
  }, [isAuthenticated, router]);

  return (
    <SignUpScreen
      data={{ name: '', email: '', password: '', agreed: false }}
      on={{
        signUp: async ({ name, email, password }) => {
          completeOnboarding();
          await register(email, password, name);
        },
        signIn: () => {
          router.push('/sign-in');
        },
        socialSignUp: async (provider) => {
          if (provider !== 'Google') return;
          await signInWithGoogle();
          completeOnboarding();
        },
      }}
    />
  );
}
