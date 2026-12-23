import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect } from 'react';

import SignInRoute from './sign-in';

/** Compatibility alias so `/login` redirects to `/sign-up` (when `mode=register`) or renders Sign In. */
export default function LoginAliasRoute() {
  const router = useRouter();
  const params = useLocalSearchParams<{ mode?: string }>();

  useEffect(() => {
    if (params.mode === 'register') {
      router.replace('/sign-up');
    }
  }, [params.mode, router]);

  return <SignInRoute />;
}
