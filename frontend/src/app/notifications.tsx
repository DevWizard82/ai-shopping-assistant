import { useFocusEffect, useRouter } from 'expo-router';
import { Bell, ExternalLink, Tag } from 'lucide-react-native';
import React, { useCallback, useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import {
  notificationsApi,
  type DealNotificationRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  Card,
  EmptyState,
  LoadingState,
  ScreenShell,
} from '@/components/ui/basic';
import { Fonts, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { formatMoney, formatShortDate, toNumber } from '@/lib/format';

function discountPercent(item: DealNotificationRead): number {
  const previous = toNumber(item.previous_price);
  const current = toNumber(item.current_price);
  if (previous === null || current === null || previous <= 0) return 0;
  return Math.max(0, Math.round(((previous - current) / previous) * 100));
}

export default function NotificationsScreen() {
  const theme = useTheme();
  const router = useRouter();
  const { isAuthenticated } = useApp();
  const [items, setItems] = useState<DealNotificationRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [markingRead, setMarkingRead] = useState(false);
  const [markingItemId, setMarkingItemId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadNotifications = useCallback(async () => {
    if (!isAuthenticated) {
      setItems([]);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const result = await notificationsApi.deals();
      setItems(result.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load deal alerts.');
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  const markAllRead = async () => {
    if (!isAuthenticated || markingRead) return;
    setMarkingRead(true);
    setError(null);
    try {
      await notificationsApi.markDealsRead();
      setItems((current) =>
        current.map((item) => ({ ...item, is_read: true })),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not mark deal alerts as read.',
      );
    } finally {
      setMarkingRead(false);
    }
  };

  const markOneRead = async (notificationId: string) => {
    if (!isAuthenticated || markingItemId) return;
    setMarkingItemId(notificationId);
    setError(null);
    try {
      await notificationsApi.markDealRead(notificationId);
      setItems((current) =>
        current.map((item) =>
          item.id === notificationId ? { ...item, is_read: true } : item,
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not mark deal alert as read.',
      );
    } finally {
      setMarkingItemId(null);
    }
  };

  useFocusEffect(
    useCallback(() => {
      void loadNotifications();
    }, [loadNotifications]),
  );

  return (
    <ScreenShell
      title="Deal notifications"
      subtitle="Price drops on products in the catalogue">
      {!isAuthenticated ? (
        <EmptyState
          icon={<Bell size={22} color={theme.primary} />}
          title="Sign in to see your deal alerts"
          description="Sign in to see deal alerts in your account inbox."
          action={
            <Button
              label="Open account"
              onPress={() => router.push('/account')}
            />
          }
        />
      ) : (
        <>
          {error ? <Banner message={error} /> : null}
          {items.some((item) => !item.is_read) ? (
            <Button
              label="Mark all read"
              size="sm"
              variant="secondary"
              loading={markingRead}
              onPress={() => void markAllRead()}
            />
          ) : null}
          {loading ? <LoadingState label="Loading deal alerts..." /> : null}
          {!loading && items.length === 0 ? (
            <EmptyState
              icon={<Tag size={22} color={theme.primary} />}
              title="No deal alerts yet"
              description="When a catalogue listing price drops, its deal will show up here."
              action={
                <Button
                  label="Explore deals"
                  variant="secondary"
                  onPress={() => router.push('/search')}
                />
              }
            />
          ) : null}
          {!loading
            ? items.map((item) => {
                const percent = discountPercent(item);
                return (
                  <Card key={item.id} variant="outlined" padding="md">
                    <View style={styles.cardHeader}>
                      <View style={styles.titleWrap}>
                        <Text style={[styles.productName, { color: theme.ink }]}>
                          {item.product_name}
                        </Text>
                        <Text
                          style={[styles.listingTitle, { color: theme.inkSecondary }]}
                          numberOfLines={2}>
                          {item.listing_title}
                          {item.retailer_name ? ` · ${item.retailer_name}` : ''}
                        </Text>
                      </View>
                      {percent > 0 ? (
                        <Badge label={`${percent}% off`} tone="success" />
                      ) : null}
                    </View>

                    <View style={styles.priceRow}>
                      <Text style={[styles.oldPrice, { color: theme.inkTertiary }]}>
                        {formatMoney(item.previous_price, item.currency)}
                      </Text>
                      <Text style={[styles.arrow, { color: theme.inkSecondary }]}>→</Text>
                      <Text style={[styles.currentPrice, { color: theme.emerald }]}>
                        {formatMoney(item.current_price, item.currency)}
                      </Text>
                    </View>

                    <View style={styles.footer}>
                      <Text style={[styles.date, { color: theme.inkSecondary }]}>
                        {formatShortDate(item.created_at)}
                        {item.is_read ? ' · Read' : ' · Unread'}
                      </Text>
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                        {!item.is_read ? (
                          <Button
                            label="Mark read"
                            size="sm"
                            variant="ghost"
                            loading={markingItemId === item.id}
                            onPress={() => void markOneRead(item.id)}
                          />
                        ) : null}
                        <Pressable
                          accessibilityRole="link"
                          accessibilityLabel={`Open offer for ${item.product_name}`}
                          onPress={() => void Linking.openURL(item.listing_url)}
                          style={({ pressed }) => [
                            styles.offerLink,
                            { opacity: pressed ? 0.7 : 1 },
                          ]}>
                          <Text style={[styles.offerLinkText, { color: theme.primary }]}>
                            View offer
                          </Text>
                          <ExternalLink size={14} color={theme.primary} />
                        </Pressable>
                      </View>
                    </View>
                  </Card>
                );
              })
            : null}
        </>
      )}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: Spacing.two,
  },
  titleWrap: {
    flex: 1,
    gap: 3,
  },
  productName: {
    fontSize: 16,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  listingTitle: {
    fontSize: 13,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  oldPrice: {
    fontSize: 14,
    textDecorationLine: 'line-through',
    fontFamily: Fonts.sans,
  },
  arrow: {
    fontSize: 15,
    fontFamily: Fonts.sans,
  },
  currentPrice: {
    fontSize: 18,
    fontWeight: '800',
    fontFamily: Fonts.sans,
  },
  footer: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
  },
  date: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  offerLink: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingVertical: 4,
  },
  offerLinkText: {
    fontSize: 13,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
});
