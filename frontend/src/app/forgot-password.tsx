import { useLocalSearchParams, useRouter } from 'expo-router';
import React from 'react';

import { authApi } from '@/api';
import ForgotPasswordScreen from '@/components/patterns/forgot-password';

export default function ForgotPasswordRoute() {
  const router = useRouter();
  const params = useLocalSearchParams<{ email?: string }>();

  return (
    <ForgotPasswordScreen
      data={{ email: params.email ?? '' }}
      on={{
        requestOtp: async ({ email }) => {
          const res = await authApi.requestPasswordResetOtp({ email });
          return {
            expiresInMinutes: res.expires_in_minutes,
            resendAfterSeconds: res.resend_after_seconds,
          };
        },
        verifyOtp: async ({ email, otp }) => {
          const res = await authApi.verifyPasswordResetOtp({ email, otp });
          return {
            resetToken: res.reset_token,
            expiresInMinutes: res.expires_in_minutes,
          };
        },
        completeReset: async ({ resetToken, newPassword }) => {
          await authApi.completePasswordReset({
            reset_token: resetToken,
            new_password: newPassword,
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
