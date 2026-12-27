import { usePathname, useRouter, type Href } from 'expo-router';
import { Tabs, TabList, TabSlot, TabTrigger } from 'expo-router/ui';
import {
  CheckSquare,
  Home,
  ShoppingBag,
  Sparkles,
  User,
} from 'lucide-react-native';
import React, { useEffect, useMemo, useState, type CSSProperties, type MouseEvent } from 'react';
import { StyleSheet } from 'react-native';

import LiquidGlassTabBar, {
  type TabBarItem,
} from '@/components/ui/liquid-glass-notched-dock';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { useThemePreference } from '@/lib/theme-preference';

const HIDDEN_CHROME_ROUTES = new Set([
  '/search',
  '/welcome-carousel',
  '/sign-in',
  '/sign-up',
  '/forgot-password',
  '/reset-password',
  '/login',
]);

function resolveActiveId(pathname: string): string | undefined {
  if (pathname === '/' || pathname === '/index') return 'index';
  if (pathname.startsWith('/catalog') || pathname.startsWith('/search')) {
    return 'catalog';
  }
  if (pathname.startsWith('/sessions')) return 'sessions';
  if (pathname.startsWith('/wishlist')) return 'wishlist';
  if (pathname.startsWith('/account')) return 'account';
  return undefined;
}

export default function AppTabs() {
  const router = useRouter();
  const pathname = usePathname();
  const theme = useTheme();
  const { isDark } = useThemePreference();
  const { canManageCatalogue, health } = useApp();

  const hideBar = HIDDEN_CHROME_ROUTES.has(pathname);
  const activeId = resolveActiveId(pathname);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const items = useMemo<TabBarItem[]>(
    () => [
      {
        id: 'index',
        href: '/',
        label: 'Home',
        icon: <Home size={21} color="currentColor" strokeWidth={1.9} />,
      },
      {
        id: 'catalog',
        href: '/catalog',
        label: canManageCatalogue ? 'Catalogue' : 'Explore',
        icon: <ShoppingBag size={21} color="currentColor" strokeWidth={1.9} />,
      },
      {
        id: 'sessions',
        href: '/sessions',
        label: 'Ask AI',
        icon: <Sparkles size={21} color="currentColor" strokeWidth={1.9} />,
      },
      {
        id: 'wishlist',
        href: '/wishlist',
        label: 'My List',
        icon: <CheckSquare size={21} color="currentColor" strokeWidth={1.9} />,
      },
      {
        id: 'account',
        href: '/account',
        label: 'Profile',
        icon: <User size={21} color="currentColor" strokeWidth={1.9} />,
        badge:
          canManageCatalogue && health.status === 'offline'
            ? 'Backend API offline'
            : undefined,
      },
    ],
    [canManageCatalogue, health.status],
  );

  const handleNavigate = (
    item: TabBarItem,
    event: MouseEvent<HTMLAnchorElement>,
  ) => {
    event.preventDefault();
    router.push(item.href as Href);
  };

  const barStyle = useMemo(
    () =>
      ({
        '--lgd-card': theme.surface,
        '--lgd-ink': theme.ink,
        '--lgd-accent': theme.ctaBg,
        '--lgd-on-accent': theme.ctaText,
        '--lgd-focus': theme.primary,
        '--lgd-halo': isDark
          ? 'rgba(18, 12, 36, 0.88)'
          : 'rgba(242, 236, 255, 0.92)',
        fontFamily: 'var(--font-display)',
      }) as CSSProperties,
    [theme.surface, theme.ink, theme.ctaBg, theme.ctaText, theme.primary, isDark],
  );

  return (
    <Tabs style={[styles.root, { backgroundColor: theme.canvas }]}>
      <TabSlot style={[styles.slot, { backgroundColor: theme.canvas }]} />
      <TabList style={styles.hiddenTabList}>
        <TabTrigger name="index" href="/" />
        <TabTrigger name="catalog" href="/catalog" />
        <TabTrigger name="search" href="/search" />
        <TabTrigger name="sessions" href="/sessions" />
        <TabTrigger name="wishlist" href="/wishlist" />
        <TabTrigger name="account" href="/account" />
        <TabTrigger name="welcome-carousel" href="/welcome-carousel" />
        <TabTrigger name="sign-in" href="/sign-in" />
        <TabTrigger name="sign-up" href="/sign-up" />
        <TabTrigger name="forgot-password" href="/forgot-password" />
        <TabTrigger name="reset-password" href="/reset-password" />
        <TabTrigger name="login" href="/login" />
        <TabTrigger name="notifications" href="/notifications" />
      </TabList>
      {mounted && !hideBar ? (
        <LiquidGlassTabBar
          items={items}
          activeId={activeId}
          label="Primary navigation"
          placement="fixed"
          theme={isDark ? 'dark' : 'light'}
          accent={theme.ctaBg}
          notchDepth={1}
          glass={{
            blur: 5,
            opacity: isDark ? 0.26 : 0.32,
            saturation: 1.65,
            edge: 1,
            distortion: 22,
            tint: isDark ? '#1B1333' : '#FFFFFF',
          }}
          style={barStyle}
          onNavigate={handleNavigate}
        />
      ) : null}
    </Tabs>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    height: '100%',
  },
  slot: {
    flex: 1,
    height: '100%',
  },
  hiddenTabList: {
    display: 'none',
  },
});
