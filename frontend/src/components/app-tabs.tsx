import { usePathname } from 'expo-router';
import {
  Tabs,
  TabList,
  TabTrigger,
  TabSlot,
  type TabTriggerSlotProps,
  type TabListProps,
} from 'expo-router/ui';
import {
  CheckSquare,
  Home,
  ShoppingBag,
  Sparkles,
  User,
} from 'lucide-react-native';
import React, { type ComponentProps } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Fonts } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';

type TabKind = 'index' | 'catalog' | 'sessions' | 'wishlist' | 'account';

function renderTabIcon(kind: TabKind, color: string, active: boolean) {
  const strokeWidth = active ? 2.15 : 1.75;
  switch (kind) {
    case 'index':
      return <Home size={19} color={color} strokeWidth={strokeWidth} />;
    case 'catalog':
      return <ShoppingBag size={19} color={color} strokeWidth={strokeWidth} />;
    case 'sessions':
      return <Sparkles size={19} color={color} strokeWidth={strokeWidth} />;
    case 'wishlist':
      return <CheckSquare size={19} color={color} strokeWidth={strokeWidth} />;
    case 'account':
      return <User size={19} color={color} strokeWidth={strokeWidth} />;
  }
}

type DockItemProps = Omit<TabTriggerSlotProps, 'ref'> &
  Pick<ComponentProps<typeof Pressable>, 'ref'> & {
    kind: TabKind;
    label: string;
    isCenterAccent?: boolean;
  };

function DockItem({
  kind,
  label,
  isCenterAccent = false,
  isFocused,
  ...props
}: DockItemProps) {
  const theme = useTheme();
  const active = Boolean(isFocused);
  const iconColor = active ? theme.ctaText : theme.inkBody;
  const labelColor = active ? theme.ctaText : theme.inkSecondary;

  return (
    <Pressable
      {...props}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => [
        styles.dockItem,
        active && { backgroundColor: theme.ctaBg },
        !active &&
          isCenterAccent && {
            backgroundColor: theme.surfaceSubtle,
          },
        {
          opacity: pressed ? 0.85 : 1,
          transform: [{ scale: pressed ? 0.96 : 1 }],
        },
      ]}>
      {renderTabIcon(kind, iconColor, active)}
      <Text
        numberOfLines={1}
        style={[
          styles.dockLabel,
          { color: labelColor, fontWeight: active ? '700' : '500' },
        ]}>
        {label}
      </Text>
    </Pressable>
  );
}

const HIDDEN_CHROME_ROUTES = new Set([
  '/search',
  '/welcome-carousel',
  '/sign-in',
  '/sign-up',
  '/forgot-password',
  '/reset-password',
  '/login',
]);

function FloatingDock(props: TabListProps) {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const pathname = usePathname();

  if (HIDDEN_CHROME_ROUTES.has(pathname)) {
    return null;
  }

  return (
    <View
      pointerEvents="box-none"
      style={[
        styles.dockOuter,
        { paddingBottom: Math.max(insets.bottom, 12) },
      ]}>
      <View
        {...props}
        style={[
          styles.dockPill,
          {
            backgroundColor: theme.surface,
            borderColor: theme.borderLight,
          },
        ]}>
        {props.children}
      </View>
    </View>
  );
}

export default function AppTabs() {
  const { canManageCatalogue } = useApp();

  return (
    <Tabs style={styles.root}>
      <TabSlot style={styles.slot} />
      <TabList asChild>
        <FloatingDock>
          <TabTrigger name="index" href="/" asChild>
            <DockItem kind="index" label="Home" />
          </TabTrigger>
          <TabTrigger name="catalog" href="/catalog" asChild>
            <DockItem
              kind="catalog"
              label={canManageCatalogue ? 'Catalogue' : 'Explore'}
            />
          </TabTrigger>
          <TabTrigger name="sessions" href="/sessions" asChild>
            <DockItem kind="sessions" label="Ask AI" isCenterAccent />
          </TabTrigger>
          <TabTrigger name="wishlist" href="/wishlist" asChild>
            <DockItem kind="wishlist" label="My List" />
          </TabTrigger>
          <TabTrigger name="account" href="/account" asChild>
            <DockItem kind="account" label="Profile" />
          </TabTrigger>
        </FloatingDock>
      </TabList>
      <TabList style={styles.hiddenTabList}>
        <TabTrigger name="search" href="/search" />
        <TabTrigger name="welcome-carousel" href="/welcome-carousel" />
        <TabTrigger name="sign-in" href="/sign-in" />
        <TabTrigger name="sign-up" href="/sign-up" />
        <TabTrigger name="forgot-password" href="/forgot-password" />
        <TabTrigger name="reset-password" href="/reset-password" />
        <TabTrigger name="login" href="/login" />
        <TabTrigger name="notifications" href="/notifications" />
      </TabList>
    </Tabs>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
  },
  slot: {
    flex: 1,
  },
  dockOuter: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    alignItems: 'center',
    paddingHorizontal: 14,
  },
  dockPill: {
    width: '100%',
    maxWidth: 430,
    height: 68,
    borderRadius: 34,
    borderWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 6,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 4,
    ...Platform.select({
      ios: {
        shadowColor: '#2A185E',
        shadowOpacity: 0.14,
        shadowRadius: 20,
        shadowOffset: { width: 0, height: 8 },
      },
      android: {
        elevation: 8,
      },
      default: {},
    }),
  },
  dockItem: {
    flex: 1,
    height: 54,
    borderRadius: 27,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 3,
    paddingHorizontal: 4,
  },
  dockLabel: {
    fontSize: 10.5,
    fontFamily: Fonts.sans,
  },
  hiddenTabList: {
    display: 'none',
  },
});
