import { usePathname } from 'expo-router';
import {
  Tabs,
  TabList,
  TabTrigger,
  TabSlot,
  type TabTriggerSlotProps,
  type TabListProps,
} from 'expo-router/ui';
import { Heart, Home, Plus, ShoppingBag, User } from 'lucide-react-native';
import React, { type ComponentProps } from 'react';
import { Platform, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useTheme } from '@/hooks/use-theme';

type TabKind = 'index' | 'catalog' | 'sessions' | 'wishlist' | 'account';

function renderTabIcon(kind: TabKind, color: string, active: boolean) {
  const strokeWidth = active ? 2.1 : 1.7;
  switch (kind) {
    case 'index':
      return (
        <Home
          size={20}
          color={color}
          fill={active ? color : 'transparent'}
          strokeWidth={strokeWidth}
        />
      );
    case 'catalog':
      return <ShoppingBag size={20} color={color} strokeWidth={strokeWidth} />;
    case 'sessions':
      return <Plus size={20} color={color} strokeWidth={2.1} />;
    case 'wishlist':
      return (
        <Heart
          size={20}
          color={color}
          fill={active ? color : 'transparent'}
          strokeWidth={strokeWidth}
        />
      );
    case 'account':
      return <User size={20} color={color} strokeWidth={strokeWidth} />;
  }
}

type DockItemProps = Omit<TabTriggerSlotProps, 'ref'> &
  Pick<ComponentProps<typeof Pressable>, 'ref'> & {
    kind: TabKind;
    label: string;
    isCenterPlus?: boolean;
  };

function DockItem({
  kind,
  label,
  isCenterPlus = false,
  isFocused,
  ...props
}: DockItemProps) {
  const theme = useTheme();
  const active = Boolean(isFocused);
  const iconColor = active ? theme.ctaText : theme.inkBody;

  return (
    <Pressable
      {...props}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => [
        styles.dockItem,
        active && [
          styles.dockActiveCapsule,
          { backgroundColor: theme.ctaBg },
        ],
        !active &&
          isCenterPlus && [
            styles.centerPlusCircle,
            { backgroundColor: theme.surfaceSubtle },
          ],
        { opacity: pressed ? 0.8 : 1 },
      ]}>
      {renderTabIcon(kind, iconColor, active)}
    </Pressable>
  );
}

const HIDDEN_CHROME_ROUTES = new Set([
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
  return (
    <Tabs style={styles.root}>
      <TabSlot style={styles.slot} />
      <TabList asChild>
        <FloatingDock>
          <TabTrigger name="index" href="/" asChild>
            <DockItem kind="index" label="Home" />
          </TabTrigger>
          <TabTrigger name="catalog" href="/catalog" asChild>
            <DockItem kind="catalog" label="Catalogue" />
          </TabTrigger>
          <TabTrigger name="sessions" href="/sessions" asChild>
            <DockItem kind="sessions" label="New Brief" isCenterPlus />
          </TabTrigger>
          <TabTrigger name="wishlist" href="/wishlist" asChild>
            <DockItem kind="wishlist" label="Wishlist" />
          </TabTrigger>
          <TabTrigger name="account" href="/account" asChild>
            <DockItem kind="account" label="Account" />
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
    paddingHorizontal: 18,
  },
  dockPill: {
    width: '100%',
    maxWidth: 420,
    height: 64,
    borderRadius: 32,
    borderWidth: 1,
    paddingHorizontal: 10,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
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
    width: 56,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dockActiveCapsule: {
    width: 60,
    height: 44,
    borderRadius: 22,
  },
  centerPlusCircle: {
    width: 44,
    height: 44,
    borderRadius: 22,
  },
  hiddenTabList: {
    display: 'none',
  },
});
