import {
  Tabs,
  TabList,
  TabTrigger,
  TabSlot,
  type TabTriggerSlotProps,
  type TabListProps,
} from 'expo-router/ui';
import {
  Heart,
  LayoutGrid,
  Search,
  ShoppingBag,
  Sparkles,
  User,
} from 'lucide-react-native';
import type { ComponentProps } from 'react';
import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Fonts, Radii, SidebarWidth, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useIsDesktopWeb } from '@/hooks/use-responsive';
import { useTheme } from '@/hooks/use-theme';

export default function AppTabs() {
  return (
    <Tabs>
      <TabSlot style={{ height: '100%' }} />
      <TabList asChild>
        <ResponsiveNavigation>
          <TabTrigger name="index" href="/" asChild>
            <NavItem label="Discover" icon="discover" />
          </TabTrigger>
          <TabTrigger name="catalog" href="/catalog" asChild>
            <NavItem label="Catalogue" icon="catalog" />
          </TabTrigger>
          <TabTrigger name="sessions" href="/sessions" asChild>
            <NavItem label="Sessions" icon="sessions" />
          </TabTrigger>
          <TabTrigger name="wishlist" href="/wishlist" asChild>
            <NavItem label="Wishlist" icon="wishlist" />
          </TabTrigger>
          <TabTrigger name="account" href="/account" asChild>
            <NavItem label="Account" icon="account" />
          </TabTrigger>
        </ResponsiveNavigation>
      </TabList>
    </Tabs>
  );
}

type NavIconKind = 'discover' | 'catalog' | 'sessions' | 'wishlist' | 'account';

type NavItemProps = Omit<TabTriggerSlotProps, 'ref'> &
  Pick<ComponentProps<typeof Pressable>, 'ref'> & {
    label: string;
    icon: NavIconKind;
  };

function renderNavIcon(kind: NavIconKind, color: string, size: number) {
  switch (kind) {
    case 'discover':
      return <Search size={size} color={color} strokeWidth={2} />;
    case 'catalog':
      return <LayoutGrid size={size} color={color} strokeWidth={2} />;
    case 'sessions':
      return <Sparkles size={size} color={color} strokeWidth={2} />;
    case 'wishlist':
      return <Heart size={size} color={color} strokeWidth={2} />;
    case 'account':
      return <User size={size} color={color} strokeWidth={2} />;
  }
}

export function NavItem({ label, icon, isFocused, ...props }: NavItemProps) {
  const theme = useTheme();
  const isDesktop = useIsDesktopWeb();
  const active = Boolean(isFocused);
  const fg = active ? theme.cobaltInk : theme.inkSecondary;

  return (
    <Pressable
      {...props}
      style={({ pressed }) => [
        isDesktop ? styles.sidebarNavItem : styles.mobileBottomItem,
        {
          backgroundColor:
            active && isDesktop ? theme.cobaltSoft : 'transparent',
          opacity: pressed ? 0.8 : 1,
        },
      ]}>
      {renderNavIcon(icon, active ? theme.cobalt : theme.inkSecondary, isDesktop ? 18 : 19)}
      <Text
        numberOfLines={1}
        style={[
          isDesktop ? styles.sidebarNavLabel : styles.mobileBottomLabel,
          {
            color: isDesktop ? fg : active ? theme.cobalt : theme.inkSecondary,
            fontWeight: active ? '700' : '500',
          },
        ]}>
        {label}
      </Text>
    </Pressable>
  );
}

export function ResponsiveNavigation(props: TabListProps) {
  const theme = useTheme();
  const isDesktop = useIsDesktopWeb();
  const { health, isAuthenticated, user } = useApp();

  const statusColor =
    health.status === 'online'
      ? theme.emerald
      : health.status === 'offline'
        ? theme.crimson
        : theme.amber;

  const statusLabel =
    health.status === 'online'
      ? 'API Online'
      : health.status === 'offline'
        ? 'API Offline'
        : 'Connecting';

  const initial = (user?.full_name || user?.email || 'G')[0].toUpperCase();

  if (isDesktop) {
    return (
      <View
        {...props}
        style={[
          styles.sidebar,
          {
            backgroundColor: theme.surface,
            borderRightColor: theme.border,
          },
        ]}>
        <View style={styles.brandBlock}>
          <View style={[styles.brandMark, { backgroundColor: theme.cobalt }]}>
            <ShoppingBag size={18} color="#FFFFFF" strokeWidth={2.2} />
          </View>
          <View style={styles.brandCopy}>
            <Text style={[styles.brandName, { color: theme.ink }]}>
              AI Shopping
            </Text>
            <Text style={[styles.brandSub, { color: theme.inkTertiary }]}>
              Morocco Price Intelligence
            </Text>
          </View>
        </View>

        <View style={styles.sidebarNavList}>{props.children}</View>

        <View style={[styles.sidebarFooter, { borderTopColor: theme.border }]}>
          <View
            style={[
              styles.statusPill,
              { backgroundColor: theme.surfaceSubtle },
            ]}>
            <View
              style={[styles.statusDot, { backgroundColor: statusColor }]}
            />
            <Text style={[styles.statusText, { color: theme.inkSecondary }]}>
              {statusLabel}
            </Text>
          </View>

          <View style={styles.userRow}>
            <View
              style={[
                styles.avatar,
                {
                  backgroundColor: isAuthenticated
                    ? theme.cobaltSoft
                    : theme.surfaceSubtle,
                },
              ]}>
              <Text
                style={[
                  styles.avatarText,
                  {
                    color: isAuthenticated
                      ? theme.cobaltInk
                      : theme.inkSecondary,
                  },
                ]}>
                {initial}
              </Text>
            </View>
            <View style={styles.userMeta}>
              <Text
                numberOfLines={1}
                style={[styles.userName, { color: theme.ink }]}>
                {isAuthenticated
                  ? user?.full_name || 'Signed in'
                  : 'Guest mode'}
              </Text>
              <Text
                numberOfLines={1}
                style={[styles.userEmail, { color: theme.inkTertiary }]}>
                {isAuthenticated
                  ? user?.email || 'Active session'
                  : 'Sign in for sessions'}
              </Text>
            </View>
          </View>
        </View>
      </View>
    );
  }

  return (
    <View
      {...props}
      style={[
        styles.mobileBottomBar,
        {
          backgroundColor: theme.surface,
          borderTopColor: theme.border,
        },
      ]}>
      {props.children}
    </View>
  );
}

const styles = StyleSheet.create({
  sidebar: {
    position: 'absolute',
    top: 0,
    left: 0,
    bottom: 0,
    width: SidebarWidth,
    borderRightWidth: 1,
    paddingHorizontal: Spacing.three,
    paddingVertical: Spacing.four,
    justifyContent: 'space-between',
    zIndex: 30,
  },
  brandBlock: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 6,
    marginBottom: Spacing.four,
  },
  brandMark: {
    width: 38,
    height: 38,
    borderRadius: 11,
    alignItems: 'center',
    justifyContent: 'center',
  },
  brandCopy: {
    flex: 1,
    gap: 1,
  },
  brandName: {
    fontSize: 16,
    fontWeight: '800',
    letterSpacing: -0.35,
    fontFamily: Fonts.sans,
  },
  brandSub: {
    fontSize: 11,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  sidebarNavList: {
    flex: 1,
    gap: 4,
  },
  sidebarNavItem: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 11,
    paddingVertical: 11,
    paddingHorizontal: 12,
    borderRadius: Radii.md,
  },
  sidebarNavLabel: {
    fontSize: 14,
    fontFamily: Fonts.sans,
  },
  sidebarFooter: {
    borderTopWidth: 1,
    paddingTop: Spacing.three,
    gap: Spacing.two + 4,
  },
  statusPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: Radii.sm + 2,
  },
  statusDot: {
    width: 7,
    height: 7,
    borderRadius: 999,
  },
  statusText: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  userRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 2,
  },
  avatar: {
    width: 34,
    height: 34,
    borderRadius: 999,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    fontSize: 13,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  userMeta: {
    flex: 1,
    gap: 1,
  },
  userName: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  userEmail: {
    fontSize: 11,
    fontFamily: Fonts.sans,
  },
  mobileBottomBar: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    borderTopWidth: 1,
    paddingHorizontal: 6,
    paddingTop: 8,
    paddingBottom: 10,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-around',
    zIndex: 30,
  },
  mobileBottomItem: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 3,
    paddingVertical: 4,
  },
  mobileBottomLabel: {
    fontSize: 11,
    fontFamily: Fonts.sans,
  },
});
