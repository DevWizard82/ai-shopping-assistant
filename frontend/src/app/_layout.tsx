import {
  DarkTheme,
  DefaultTheme,
  ThemeProvider,
  usePathname,
  useRouter,
} from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import React, { useEffect } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import AppTabs from '@/components/app-tabs';
import { Colors } from '@/constants/theme';
import { AppProvider, useApp } from '@/context/AppContext';
import { useColorScheme } from '@/hooks/use-color-scheme';
import { completeWebAuthSession } from '@/lib/google-auth-web';

void SplashScreen.preventAutoHideAsync();

const StudioLightTheme = {
  ...DefaultTheme,
  colors: {
    ...DefaultTheme.colors,
    primary: Colors.light.primary,
    background: Colors.light.canvas,
    card: Colors.light.surface,
    text: Colors.light.ink,
    border: Colors.light.border,
    notification: Colors.light.crimson,
  },
};

const StudioDarkTheme = {
  ...DarkTheme,
  colors: {
    ...DarkTheme.colors,
    primary: Colors.dark.primary,
    background: Colors.dark.canvas,
    card: Colors.dark.surface,
    text: Colors.dark.ink,
    border: Colors.dark.border,
    notification: Colors.dark.crimson,
  },
};

const PUBLIC_AUTH_ROUTES = new Set([
  '/welcome-carousel',
  '/sign-up',
  '/sign-in',
  '/forgot-password',
  '/reset-password',
  '/login',
]);

// Mounted before OnboardingGate so the popup completes the Expo auth redirect
// before any route redirect changes the URL that Expo verifies.
function WebBrowserAuthCompletion() {
  useEffect(() => {
    completeWebAuthSession();
  }, []);
  return null;
}

function OnboardingGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const {
    storageReady,
    isBootstrapping,
    hasSeenOnboarding,
    isAuthenticated,
    biometricRestorePending,
  } = useApp();

  useEffect(() => {
    if (!storageReady || isBootstrapping) return;
    const isPublicAuthRoute = PUBLIC_AUTH_ROUTES.has(pathname);

    if (biometricRestorePending && pathname !== '/sign-in') {
      router.replace('/sign-in');
      return;
    }

    if (!hasSeenOnboarding && !isAuthenticated && !isPublicAuthRoute) {
      router.replace('/welcome-carousel');
    }
  }, [
    storageReady,
    isBootstrapping,
    hasSeenOnboarding,
    isAuthenticated,
    biometricRestorePending,
    pathname,
    router,
  ]);

  if (!storageReady || isBootstrapping) {
    return (
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator size="large" color={Colors.light.primary} />
      </View>
    );
  }

  return <>{children}</>;
}

export default function RootLayout() {
  const colorScheme = useColorScheme();

  useEffect(() => {
    void SplashScreen.hideAsync();
  }, []);

  return (
    <SafeAreaProvider>
      <ThemeProvider
        value={colorScheme === 'dark' ? StudioDarkTheme : StudioLightTheme}>
        <AppProvider>
          <WebBrowserAuthCompletion />
          <OnboardingGate>
            <AppTabs />
          </OnboardingGate>
        </AppProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
