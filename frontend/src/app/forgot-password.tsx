import { useLocalSearchParams, useRouter } from 'expo-router';
import React from 'react';

import { authApi } from '@/api';
import ForgotPasswordScreen from '@/components/patterns/forgot-password';

function extractTokenFromResetUrl(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.searchParams.get('token');
  } catch {
    const match = /[?&]token=([^&]+)/.exec(url);
    return match ? decodeURIComponent(match[1]) : null;
  }
}

export default function ForgotPasswordRoute() {
  const router = useRouter();
  const params = useLocalSearchParams<{ email?: string }>();

  return (
    <ForgotPasswordScreen
      data={{ email: params.email ?? '' }}
      on={{
        sendLink: async ({ email }) => {
          const res = await authApi.forgotPassword({ email });
          return {
            expiresInMinutes: res.expires_in_minutes,
            delivery: res.delivery,
            devResetUrl: res.dev_reset_url,
          };
        },
        openResetUrl: (url: string) => {
          const token = extractTokenFromResetUrl(url);
          router.push({
            pathname: '/reset-password',
            params: token ? { token } : {},
          });
        },
        back: () => {
          if (router.canGoBack()) {
            router.back();
          } else {
            router.replace('/sign-in');
          }
        },
        openSignIn: () => {
          router.replace('/sign-in');
        },
      }}
    />
  );
}
