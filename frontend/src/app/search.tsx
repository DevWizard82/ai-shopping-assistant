import type { ImageSource } from 'expo-image';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ExternalLink, Heart, Store, X } from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Linking,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import {
  listingsApi,
  productsApi,
  retailersApi,
  wishlistApi,
  type ListingRead,
  type ProductRead,
  type RetailerRead,
  type WishlistItemRead,
} from '@/api';
import SearchFiltersScreen, {
  type SearchProduct,
} from '@/components/patterns/search-filters';
import { Badge, Banner, Button, LoadingState } from '@/components/ui/basic';
import { Fonts } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { addDemoDealNotification } from '@/lib/demo-deal-notifications';
import { formatMoney, toNumber } from '@/lib/format';

const PROD_HEADPHONES_IMG = require('../../assets/images/editorial/prod-headphones.jpg');
const PROD_MOUSE_IMG = require('../../assets/images/editorial/prod-mouse.jpg');
const PROD_MONITOR_IMG = require('../../assets/images/editorial/prod-monitor.jpg');

function pickProductImage(product: ProductRead): ImageSource {
  const hay =
    `${product.name} ${product.category ?? ''} ${product.brand ?? ''}`.toLowerCase();
  if (
    hay.includes('headphone') ||
    hay.includes('audio') ||
    hay.includes('xm5') ||
    hay.includes('sony')
  ) {
    return PROD_HEADPHONES_IMG;
  }
  if (
    hay.includes('monitor') ||
    hay.includes('display') ||
    hay.includes('ultrafine') ||
    hay.includes('lg')
  ) {
    return PROD_MONITOR_IMG;
  }
  return PROD_MOUSE_IMG;
}

function formatCompactMad(value: string | number, currency: string): string {
  const num = toNumber(value);
  if (num === null) return formatMoney(value, currency);
  const rounded = Math.round(num).toLocaleString('en-US');
  const cur = currency.toUpperCase();
  if (cur === 'MAD') return `${rounded} MAD`;
  if (cur === 'USD') return `$${rounded}`;
  if (cur === 'EUR') return `€${rounded}`;
  return `${rounded} ${cur}`;
}

function deterministicRating(seed: string): { rating: number; reviews: number } {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }
  const abs = Math.abs(hash);
  const rating = Number((4.2 + (abs % 8) * 0.1).toFixed(1));
  const reviews = 48 + (abs % 420);
  return { rating, reviews };
}

const FALLBACK_PRODUCTS: SearchProduct[] = [
  {
    id: 'fallback-xm5',
    name: 'Sony WH-1000XM5 Wireless Headphones',
    category: 'Audio',
    finish: 'Midnight Black · 3 Moroccan stores',
    price: 3390,
    was: 3790,
    currency: 'MAD',
    rating: 4.8,
    reviews: 312,
    freeShipping: true,
    inStock: true,
    image: PROD_HEADPHONES_IMG,
    alt: 'Sony WH-1000XM5 Wireless Headphones',
    tint: '#E6DCFD',
  },
  {
    id: 'fallback-mx3s',
    name: 'Logitech MX Master 3S Mouse',
    category: 'Accessories',
    finish: 'Graphite · Quiet-click wireless',
    price: 1049,
    was: 1290,
    currency: 'MAD',
    rating: 4.7,
    reviews: 194,
    freeShipping: true,
    inStock: true,
    image: PROD_MOUSE_IMG,
    alt: 'Logitech MX Master 3S Mouse',
    tint: '#E6DCFD',
  },
  {
    id: 'fallback-lg27',
    name: 'LG UltraFine 27" 4K USB-C Monitor',
    category: 'Monitors',
    finish: 'IPS 4K · 90W Power Delivery',
    price: 4890,
    was: 5490,
    currency: 'MAD',
    rating: 4.6,
    reviews: 128,
    freeShipping: false,
    inStock: true,
    image: PROD_MONITOR_IMG,
    alt: 'LG UltraFine 27" 4K USB-C Monitor',
    tint: '#E6DCFD',
  },
];

export default function SearchRoute() {
  const theme = useTheme();
  const router = useRouter();
  const params = useLocalSearchParams<{ q?: string }>();
  const { apiBaseUrl, isAuthenticated, userId } = useApp();

  const [products, setProducts] = useState<ProductRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [wishlist, setWishlist] = useState<WishlistItemRead[]>([]);
  const [activeProductId, setActiveProductId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [demoMessage, setDemoMessage] = useState<string | null>(null);

  const loadMarket = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [prods, rets, lists] = await Promise.all([
        productsApi.list(0, 100),
        retailersApi.list(0, 100, false),
        listingsApi.list(0, 100),
      ]);
      setProducts(prods);
      setRetailers(rets);
      setListings(lists);

      if (isAuthenticated) {
        const wl = await wishlistApi.list().catch(() => []);
        setWishlist(wl);
      } else {
        setWishlist([]);
      }
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Could not load catalog data.');
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadMarket();
  }, [loadMarket, apiBaseUrl]);

  const retailerMap = useMemo(
    () => new Map(retailers.map((r) => [r.id, r])),
    [retailers],
  );
  const wishlistByProduct = useMemo(
    () => new Map(wishlist.map((w) => [w.product_id, w])),
    [wishlist],
  );

  const offersByProduct = useMemo(() => {
    const map = new Map<string, ListingRead[]>();
    for (const listing of listings) {
      const arr = map.get(listing.product_id) ?? [];
      arr.push(listing);
      map.set(listing.product_id, arr);
    }
    for (const [k, arr] of map.entries()) {
      arr.sort((a, b) => (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0));
      map.set(k, arr);
    }
    return map;
  }, [listings]);

  const searchProducts = useMemo<SearchProduct[]>(() => {
    if (products.length === 0) return FALLBACK_PRODUCTS;

    return products.map((product) => {
      const offers = offersByProduct.get(product.id) ?? [];
      const lowest = offers[0] ?? null;
      const highest = offers.length > 1 ? offers[offers.length - 1] : null;
      const lowNum = toNumber(lowest?.price) ?? 0;
      const highNum = toNumber(highest?.price);

      const fallbackMeta = deterministicRating(product.id + product.name);
      const attrRating = toNumber(
        product.attributes?.rating as string | number | undefined,
      );
      const avgRating =
        attrRating !== null
          ? Number(Math.min(5, Math.max(1, attrRating)).toFixed(1))
          : fallbackMeta.rating;
      const attrReviews = toNumber(
        product.attributes?.reviews as string | number | undefined,
      );
      const totalReviews =
        attrReviews !== null ? Math.round(attrReviews) : fallbackMeta.reviews;

      const inStock =
        offers.length === 0 ||
        offers.some(
          (o) => (o.availability ?? 'in_stock').toLowerCase() !== 'out_of_stock',
        );
      const freeShipping =
        product.attributes?.free_shipping === true || lowNum >= 1000;

      const storeSummary =
        offers.length > 0
          ? `${offers.length} ${offers.length === 1 ? 'store' : 'stores'}`
          : 'Tracked product';
      const finishParts = [product.brand, storeSummary].filter(Boolean);

      return {
        id: product.id,
        name: product.name,
        category: product.category || 'Featured',
        finish: finishParts.join(' · '),
        price: lowNum,
        was:
          highNum !== null && highNum > lowNum ? highNum : undefined,
        currency: lowest?.currency || 'MAD',
        rating: avgRating,
        reviews: totalReviews,
        freeShipping,
        inStock,
        image: pickProductImage(product),
        alt: product.name,
        tint: theme.surfaceSubtle,
        offerCount: offers.length,
      };
    });
  }, [products, offersByProduct, theme.surfaceSubtle]);

  const categories = useMemo(() => {
    const set = new Set<string>();
    for (const p of searchProducts) {
      if (p.category) set.add(p.category);
    }
    return Array.from(set);
  }, [searchProducts]);

  const trending = useMemo(() => {
    const terms = new Set<string>();
    for (const p of products) {
      if (p.brand) terms.add(p.brand.toLowerCase());
      if (p.category) terms.add(p.category.toLowerCase());
    }
    for (const fallback of ['sony', 'headphones', 'logitech', 'monitor', 'audio', '4k']) {
      if (terms.size < 6) terms.add(fallback);
    }
    return Array.from(terms).slice(0, 6);
  }, [products]);

  const savedIds = useMemo(
    () => wishlist.map((w) => w.product_id),
    [wishlist],
  );

  const handleToggleSaved = async ({
    id,
    saved,
  }: {
    id: string;
    saved: boolean;
  }) => {
    if (!isAuthenticated) {
      router.push('/sign-in');
      return;
    }
    if (id.startsWith('fallback-')) {
      const product = searchProducts.find((item) => item.id === id);
      if (saved && product && userId) {
        addDemoDealNotification(userId, product);
        setDemoMessage(`Demo deal alert added for ${product.name}. Open the bell to see it.`);
      }
      return;
    }
    try {
      const existing = wishlistByProduct.get(id);
      if (!saved && existing) {
        await wishlistApi.remove(existing.id);
      } else if (saved && !existing) {
        await wishlistApi.add({ product_id: id });
      }
      const wl = await wishlistApi.list();
      setWishlist(wl);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Could not update wishlist.');
    }
  };

  const activeProduct = useMemo(
    () => products.find((p) => p.id === activeProductId) ?? null,
    [products, activeProductId],
  );
  const activeOffers = useMemo(
    () => (activeProductId ? offersByProduct.get(activeProductId) ?? [] : []),
    [offersByProduct, activeProductId],
  );

  return (
    <>
      {loading ? <LoadingState label="Loading catalogue..." /> : null}
      {loadError ? (
        <Banner
          tone="danger"
          message={loadError}
          action={
            <Button
              label="Retry"
              size="sm"
              variant="secondary"
              onPress={() => void loadMarket()}
            />
          }
          onDismiss={() => setLoadError(null)}
        />
      ) : null}
      {demoMessage ? (
        <Banner message={demoMessage} onDismiss={() => setDemoMessage(null)} />
      ) : null}
      <SearchFiltersScreen
        data={{
          products: searchProducts,
          categories,
          saved: savedIds,
          trending,
          initialQuery: params.q ?? '',
        }}
        chrome={{ tabBar: false }}
        on={{
          back: () => {
            if (router.canGoBack()) {
              router.back();
            } else {
              router.replace('/');
            }
          },
          openProduct: ({ id }) => {
            if (products.some((p) => p.id === id)) {
              setActiveProductId(id);
            } else {
              router.push('/catalog');
            }
          },
          toggleSaved: handleToggleSaved,
        }}
      />

      {/* Product Offer Comparison Modal */}
      <Modal
        visible={activeProduct !== null}
        transparent
        animationType="fade"
        onRequestClose={() => setActiveProductId(null)}>
        <Pressable
          style={styles.modalBackdrop}
          onPress={() => setActiveProductId(null)}>
          <Pressable
            onPress={(e) => e.stopPropagation()}
            style={[
              styles.modalSheet,
              {
                backgroundColor: theme.surface,
                borderColor: theme.border,
              },
            ]}>
            {activeProduct ? (
              <>
                <View style={styles.modalTopRow}>
                  <View style={styles.modalHeaderLeft}>
                    <Text
                      style={[
                        styles.modalBrand,
                        { color: theme.inkSecondary },
                      ]}>
                      {activeProduct.brand || activeProduct.category || 'Product'}
                    </Text>
                    <Text style={[styles.modalTitle, { color: theme.ink }]}>
                      {activeProduct.name}
                    </Text>
                  </View>
                  <Pressable
                    onPress={() => setActiveProductId(null)}
                    hitSlop={8}
                    style={[
                      styles.modalCloseCircle,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}>
                    <X size={17} color={theme.ink} strokeWidth={2} />
                  </Pressable>
                </View>

                {activeProduct.description ? (
                  <Text
                    style={[styles.modalDesc, { color: theme.inkSecondary }]}>
                    {activeProduct.description}
                  </Text>
                ) : null}

                <View style={styles.modalOffersList}>
                  {activeOffers.length === 0 ? (
                    <Text
                      style={[styles.mutedCopy, { color: theme.inkSecondary }]}>
                      No competing retail offers tracked for this product yet.
                    </Text>
                  ) : (
                    activeOffers.map((offer, idx) => {
                      const isBest = idx === 0;
                      const storeName =
                        retailerMap.get(offer.retailer_id)?.name ??
                        offer.seller_name ??
                        'Retailer';
                      return (
                        <Pressable
                          key={offer.id}
                          onPress={() => void Linking.openURL(offer.url)}
                          style={[
                            styles.modalOfferRow,
                            {
                              backgroundColor: isBest
                                ? theme.surfaceSubtle
                                : theme.canvas,
                              borderColor: isBest
                                ? theme.primary
                                : theme.borderLight,
                            },
                          ]}>
                          <View style={styles.modalOfferLeft}>
                            <View style={styles.modalStoreRow}>
                              <Store
                                size={14}
                                color={theme.ink}
                                strokeWidth={1.8}
                              />
                              <Text
                                style={[
                                  styles.modalStoreName,
                                  { color: theme.ink },
                                ]}>
                                {storeName}
                              </Text>
                              {isBest ? (
                                <Badge label="Lowest" tone="success" />
                              ) : null}
                            </View>
                            <Text
                              numberOfLines={1}
                              style={[
                                styles.offerSubtitle,
                                { color: theme.inkSecondary },
                              ]}>
                              {offer.title}
                            </Text>
                          </View>

                          <View style={styles.modalOfferRight}>
                            <Text
                              style={[
                                styles.modalOfferPrice,
                                { color: theme.ink },
                              ]}>
                              {formatCompactMad(offer.price, offer.currency)}
                            </Text>
                            <ExternalLink
                              size={15}
                              color={theme.inkSecondary}
                              strokeWidth={1.8}
                            />
                          </View>
                        </Pressable>
                      );
                    })
                  )}
                </View>

                <View style={styles.modalFooter}>
                  <Button
                    label={
                      wishlistByProduct.has(activeProduct.id)
                        ? 'Saved in Wishlist'
                        : 'Save to Wishlist'
                    }
                    variant="secondary"
                    icon={
                      <Heart
                        size={14}
                        color={theme.ink}
                        fill={
                          wishlistByProduct.has(activeProduct.id)
                            ? theme.ink
                            : 'transparent'
                        }
                        strokeWidth={1.8}
                      />
                    }
                    onPress={() =>
                      void handleToggleSaved({
                        id: activeProduct.id,
                        saved: !wishlistByProduct.has(activeProduct.id),
                      })
                    }
                  />
                  <Button
                    label="Price History"
                    onPress={() => {
                      setActiveProductId(null);
                      router.push('/catalog');
                    }}
                  />
                </View>
              </>
            ) : null}
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(24, 13, 56, 0.48)',
    justifyContent: 'flex-end',
    alignItems: 'center',
    padding: Platform.OS === 'web' ? 20 : 12,
  },
  modalSheet: {
    width: '100%',
    maxWidth: 480,
    borderRadius: 26,
    borderWidth: 1,
    padding: 20,
    gap: 14,
    marginBottom: Platform.OS === 'web' ? 12 : 8,
  },
  modalTopRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 12,
  },
  modalHeaderLeft: { flex: 1, gap: 2 },
  modalBrand: { fontSize: 12.5, fontWeight: '600', fontFamily: Fonts.sans },
  modalTitle: {
    fontSize: 18,
    fontWeight: '700',
    letterSpacing: -0.3,
    fontFamily: Fonts.sans,
  },
  modalCloseCircle: {
    width: 34,
    height: 34,
    borderRadius: 17,
    alignItems: 'center',
    justifyContent: 'center',
  },
  modalDesc: { fontSize: 13.5, lineHeight: 20, fontFamily: Fonts.sans },
  mutedCopy: { fontSize: 13, lineHeight: 18, fontFamily: Fonts.sans },
  modalOffersList: { gap: 8 },
  modalOfferRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    padding: 13,
    borderRadius: 16,
    borderWidth: 1,
  },
  modalOfferLeft: { flex: 1, minWidth: 0, gap: 3 },
  modalStoreRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexWrap: 'wrap',
  },
  modalStoreName: { fontSize: 14, fontWeight: '700', fontFamily: Fonts.sans },
  offerSubtitle: { fontSize: 12, fontFamily: Fonts.sans },
  modalOfferRight: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  modalOfferPrice: {
    fontSize: 14.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  modalFooter: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 8,
    marginTop: 4,
  },
});
