import { useRouter } from 'expo-router';
import { Heart, Lock, Plus, Trash2 } from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  listingsApi,
  productsApi,
  wishlistApi,
  type ListingRead,
  type ProductRead,
  type WishlistItemRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  Card,
  EmptyState,
  LoadingState,
  MonoText,
  PriceText,
  ScreenShell,
  SectionTitle,
  useIsDesktopWeb,
} from '@/components/ui/basic';
import { Fonts, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { formatMoney, formatShortDate, toNumber } from '@/lib/format';

export default function WishlistScreen() {
  const theme = useTheme();
  const router = useRouter();
  const isDesktop = useIsDesktopWeb();
  const { isAuthenticated, apiBaseUrl } = useApp();

  const [items, setItems] = useState<WishlistItemRead[]>([]);
  const [products, setProducts] = useState<ProductRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: 'success' | 'danger';
    message: string;
  } | null>(null);

  const productMap = useMemo(
    () => new Map(products.map((p) => [p.id, p])),
    [products],
  );
  const offersByProduct = useMemo(() => {
    const map = new Map<string, ListingRead[]>();
    for (const l of listings) {
      const arr = map.get(l.product_id) ?? [];
      arr.push(l);
      map.set(l.product_id, arr);
    }
    for (const arr of map.values()) {
      arr.sort((a, b) => (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0));
    }
    return map;
  }, [listings]);

  const savedProductIds = useMemo(
    () => new Set(items.map((item) => item.product_id)),
    [items],
  );
  const unsavedProducts = useMemo(
    () => products.filter((p) => !savedProductIds.has(p.id)),
    [products, savedProductIds],
  );

  const loadWishlist = useCallback(async () => {
    if (!isAuthenticated) {
      setItems([]);
      return;
    }
    setLoading(true);
    try {
      const [wl, prods, lists] = await Promise.all([
        wishlistApi.list(),
        productsApi.list(0, 100).catch(() => []),
        listingsApi.list(0, 100).catch(() => []),
      ]);
      setItems(wl);
      setProducts(prods);
      setListings(lists);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not load wishlist',
      });
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadWishlist();
  }, [loadWishlist, apiBaseUrl]);

  const handleRemove = async (itemId: string) => {
    setFeedback(null);
    try {
      await wishlistApi.remove(itemId);
      setFeedback({ tone: 'success', message: 'Removed from wishlist.' });
      await loadWishlist();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not remove item',
      });
    }
  };

  const handleQuickAdd = async (productId: string) => {
    setFeedback(null);
    try {
      await wishlistApi.add({ product_id: productId });
      setFeedback({ tone: 'success', message: 'Saved product to wishlist.' });
      await loadWishlist();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not save product',
      });
    }
  };

  if (!isAuthenticated) {
    return (
      <ScreenShell
        eyebrow="SAVED CURATION"
        title="Wishlist"
        subtitle="Track your shortlisted products and watch their lowest MAD offers">
        <EmptyState
          icon={<Lock size={22} color={theme.primary} strokeWidth={1.6} />}
          title="Sign in to view your wishlist"
          description="Your saved shortlist syncs to your account so you can monitor price drops across retailers."
          action={
            <Button
              label="Sign In on Account"
              onPress={() => router.push('/account')}
            />
          }
        />
      </ScreenShell>
    );
  }

  return (
    <ScreenShell
      eyebrow="SAVED CURATION"
      title="Wishlist"
      subtitle="Shortlisted products paired with their current lowest tracked offer"
      refreshing={loading}
      onRefresh={() => void loadWishlist()}
      rightAction={
        <Button
          label="Browse Catalogue"
          variant="secondary"
          size="sm"
          onPress={() => router.push('/catalog')}
        />
      }>
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}

      {loading && items.length === 0 ? (
        <LoadingState label="Loading saved items..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Heart size={22} color={theme.secondary} strokeWidth={1.6} />}
          title="Your shortlist is empty"
          description="Save products from Discover or Catalogue to keep an eye on their best available prices."
          action={
            <Button
              label="Explore Catalogue"
              onPress={() => router.push('/catalog')}
            />
          }
        />
      ) : (
        <View style={isDesktop ? styles.gridTwo : styles.listGap}>
          {items.map((item) => {
            const product = productMap.get(item.product_id);
            const offers = offersByProduct.get(item.product_id) ?? [];
            const lowest = offers[0] ?? null;
            const monogram = (product?.brand || product?.name || 'OF')
              .slice(0, 2)
              .toUpperCase();

            return (
              <Card
                key={item.id}
                padding="md"
                style={isDesktop ? styles.gridCard : undefined}>
                <View style={styles.cardTop}>
                  <View
                    style={[
                      styles.miniSwatch,
                      {
                        backgroundColor: theme.surfaceWarm,
                        borderColor: theme.border,
                      },
                    ]}>
                    <Text
                      style={[styles.miniMonogram, { color: theme.primary }]}>
                      {monogram}
                    </Text>
                  </View>

                  <View style={styles.titleBlock}>
                    {product?.brand ? (
                      <Text style={[styles.brandText, { color: theme.ink }]}>
                        {product.brand}
                      </Text>
                    ) : null}
                    <Text style={[styles.itemTitle, { color: theme.inkBody }]}>
                      {product?.name ?? 'Saved product'}
                    </Text>
                    <View style={styles.tagRow}>
                      {product?.category ? (
                        <Badge label={product.category} variant="border" />
                      ) : null}
                      {lowest ? (
                        <PriceText size="md">
                          {formatMoney(lowest.price, lowest.currency)}
                        </PriceText>
                      ) : (
                        <Badge label="No offers" />
                      )}
                    </View>
                    {lowest ? (
                      <Text
                        style={[
                          styles.priceCaption,
                          { color: theme.inkTertiary },
                        ]}>
                        Lowest of {offers.length}{' '}
                        {offers.length === 1 ? 'offer' : 'offers'}
                      </Text>
                    ) : null}
                  </View>
                </View>

                <View
                  style={[styles.footerRow, { borderTopColor: theme.border }]}>
                  <MonoText>Saved {formatShortDate(item.created_at)}</MonoText>
                  <Button
                    label="Remove"
                    variant="danger"
                    size="sm"
                    icon={
                      <Trash2
                        size={12}
                        color={theme.crimson}
                        strokeWidth={1.8}
                      />
                    }
                    onPress={() => void handleRemove(item.id)}
                  />
                </View>
              </Card>
            );
          })}
        </View>
      )}

      {unsavedProducts.length > 0 ? (
        <Card variant="warm" padding="md">
          <SectionTitle
            title="Quick Add from Catalogue"
            subtitle="One tap to shortlist any tracked product"
            ornament
          />
          <View style={styles.chipWrap}>
            {unsavedProducts.slice(0, 8).map((p) => (
              <Button
                key={p.id}
                label={p.name}
                variant="ghost"
                size="sm"
                icon={<Plus size={12} color={theme.ink} strokeWidth={1.8} />}
                onPress={() => void handleQuickAdd(p.id)}
              />
            ))}
          </View>
        </Card>
      ) : null}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  gridTwo: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: Spacing.three,
  },
  gridCard: {
    width: '48.5%',
    minWidth: 320,
    flexGrow: 1,
    justifyContent: 'space-between',
  },
  listGap: {
    gap: Spacing.three,
  },
  cardTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: Spacing.three,
  },
  miniSwatch: {
    width: 78,
    height: 98,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  miniMonogram: {
    fontSize: 24,
    fontStyle: 'italic',
    fontWeight: '700',
    letterSpacing: 2,
    fontFamily: Fonts.editorial,
  },
  titleBlock: {
    flex: 1,
    gap: 5,
  },
  priceCaption: {
    fontSize: 11,
    letterSpacing: 0.4,
    fontFamily: Fonts.sans,
  },
  itemTitle: {
    fontSize: 15,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
  brandText: {
    fontSize: 12,
    letterSpacing: 2.2,
    textTransform: 'uppercase',
    fontFamily: Fonts.sans,
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    alignItems: 'center',
    marginTop: 2,
  },
  footerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
    paddingTop: Spacing.two + 4,
    borderTopWidth: 1,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
});
