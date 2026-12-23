import {
  DarkTheme,
  DefaultTheme,
  ThemeProvider,
  usePathname,
  useRouter,
} from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import React, { useEffect } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import AppTabs from '@/components/app-tabs';
import { Colors } from '@/constants/theme';
import { AppProvider, useApp } from '@/context/AppContext';
import { useColorScheme } from '@/hooks/use-color-scheme';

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

function OnboardingGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { storageReady, hasSeenOnboarding, isAuthenticated } = useApp();

  useEffect(() => {
    if (!storageReady) return;
    const isPublicAuthRoute = PUBLIC_AUTH_ROUTES.has(pathname);

    if (!hasSeenOnboarding && !isAuthenticated) {
      if (!isPublicAuthRoute) {
        router.replace('/welcome-carousel');
      }
      return;
    }

    if (!isAuthenticated && !isPublicAuthRoute) {
      router.replace('/sign-up');
    }
  }, [storageReady, hasSeenOnboarding, isAuthenticated, pathname, router]);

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
          <OnboardingGate>
            <AppTabs />
          </OnboardingGate>
        </AppProvider>
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
