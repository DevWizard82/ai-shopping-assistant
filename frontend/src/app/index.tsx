import { useRouter } from 'expo-router';
import {
  Database,
  ExternalLink,
  Heart,
  RefreshCw,
  Search,
  Sparkles,
  Store,
  Tag,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Linking,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextStyle,
} from 'react-native';

import {
  listingsApi,
  priceHistoryApi,
  productsApi,
  retailersApi,
  sessionsApi,
  wishlistApi,
  type ListingRead,
  type ProductRead,
  type RetailerRead,
  type WishlistItemRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  Card,
  Divider,
  EmptyState,
  LoadingState,
  PriceText,
  ScreenShell,
  SectionTitle,
  useIsDesktopWeb,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { formatMoney, toNumber } from '@/lib/format';

type CommandMode = 'search' | 'session';

const BUDGET_PRESETS = [
  { label: 'Under 500 MAD', min: '', max: '500' },
  { label: '500 to 2,000 MAD', min: '500', max: '2000' },
  { label: '2,000 to 5,000 MAD', min: '2000', max: '5000' },
] as const;

export default function DiscoverScreen() {
  const theme = useTheme();
  const router = useRouter();
  const isDesktop = useIsDesktopWeb();
  const { apiBaseUrl, health, checkHealth, isAuthenticated, user, canManageCatalogue } = useApp();

  const [products, setProducts] = useState<ProductRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [wishlist, setWishlist] = useState<WishlistItemRead[]>([]);
  const [sessionCount, setSessionCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);

  const [mode, setMode] = useState<CommandMode>('search');
  const [queryText, setQueryText] = useState('');
  const [budgetMin, setBudgetMin] = useState('');
  const [budgetMax, setBudgetMax] = useState('');
  const [searchResults, setSearchResults] = useState<ListingRead[] | null>(null);
  const [commandBusy, setCommandBusy] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [seedArmed, setSeedArmed] = useState(false);

  const [feedback, setFeedback] = useState<{
    tone: 'success' | 'danger' | 'warning';
    message: string;
  } | null>(null);

  const retailerMap = useMemo(
    () => new Map(retailers.map((r) => [r.id, r])),
    [retailers],
  );
  const wishlistByProduct = useMemo(
    () => new Map(wishlist.map((w) => [w.product_id, w])),
    [wishlist],
  );

  const loadMarket = useCallback(async () => {
    setLoading(true);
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
        const [wl, sess] = await Promise.all([
          wishlistApi.list().catch(() => []),
          sessionsApi.list(0, 100).catch(() => null),
        ]);
        setWishlist(wl);
        setSessionCount(sess ? sess.length : null);
      } else {
        setWishlist([]);
        setSessionCount(null);
      }
    } catch {
      // Offline state is surfaced by health badge
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadMarket();
  }, [loadMarket, apiBaseUrl]);

  // Group listings by product and sort offers lowest-to-highest MAD
  const comparedProducts = useMemo(() => {
    const byProduct = new Map<string, ListingRead[]>();
    for (const listing of listings) {
      const arr = byProduct.get(listing.product_id) ?? [];
      arr.push(listing);
      byProduct.set(listing.product_id, arr);
    }

    return products
      .map((product) => {
        const offers = (byProduct.get(product.id) ?? []).slice().sort((a, b) => {
          return (toNumber(a.price) ?? 0) - (toNumber(b.price) ?? 0);
        });
        const lowest = offers[0] ?? null;
        const highest = offers[offers.length - 1] ?? null;
        const lowestNum = toNumber(lowest?.price);
        const highestNum = toNumber(highest?.price);
        const savings =
          lowestNum !== null && highestNum !== null && highestNum > lowestNum
            ? highestNum - lowestNum
            : 0;
        return { product, offers, lowest, savings };
      })
      .sort((a, b) => b.offers.length - a.offers.length);
  }, [products, listings]);

  const handleRunCommand = async () => {
    const q = queryText.trim();
    if (!q) {
      if (mode === 'search') setSearchResults(null);
      return;
    }

    setCommandBusy(true);
    setFeedback(null);
    try {
      if (mode === 'search') {
        const found = await listingsApi.search(q, 30);
        setSearchResults(found);
      } else {
        if (!isAuthenticated) {
          setFeedback({
            tone: 'warning',
            message: 'Sign in on the Account tab to save an AI shopping session.',
          });
          return;
        }
        if (q.length < 3) {
          setFeedback({
            tone: 'danger',
            message: 'Describe what you are looking for in at least 3 characters.',
          });
          return;
        }
        await sessionsApi.create({
          query: q,
          budget_min: budgetMin.trim() || null,
          budget_max: budgetMax.trim() || null,
          currency: 'MAD',
          preferences: {},
        });
        setQueryText('');
        setBudgetMin('');
        setBudgetMax('');
        setFeedback({
          tone: 'success',
          message: 'Shopping session created. Opening your sessions workspace.',
        });
        await loadMarket();
        router.push('/sessions');
      }
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Request failed',
      });
    } finally {
      setCommandBusy(false);
    }
  };

  const handleToggleWishlist = async (productId: string) => {
    if (!isAuthenticated) {
      setFeedback({
        tone: 'warning',
        message: 'Sign in on the Account tab to save products to your wishlist.',
      });
      return;
    }
    const existing = wishlistByProduct.get(productId);
    try {
      if (existing) {
        await wishlistApi.remove(existing.id);
      } else {
        await wishlistApi.add({ product_id: productId });
      }
      const wl = await wishlistApi.list();
      setWishlist(wl);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not update wishlist',
      });
    }
  };

  const handleSeedMoroccanMarket = async () => {
    if (!canManageCatalogue) {
      setFeedback({
        tone: 'danger',
        message: 'Curator or admin access is required to seed demo data.',
      });
      return;
    }
    if (!seedArmed) {
      setSeedArmed(true);
      return;
    }

    setSeedArmed(false);
    setSeeding(true);
    setFeedback(null);
    try {
      const tag = Date.now().toString().slice(-3);

      const [r1, r2, r3] = await Promise.all([
        retailersApi.create({
          name: `Atlas Electro ${tag}`,
          website_url: 'https://atlaselectro.example.ma',
          country_code: 'MA',
          is_active: true,
        }),
        retailersApi.create({
          name: `CasaTech Direct ${tag}`,
          website_url: 'https://casatech.example.ma',
          country_code: 'MA',
          is_active: true,
        }),
        retailersApi.create({
          name: `Rabat Digital ${tag}`,
          website_url: 'https://rabatdigital.example.ma',
          country_code: 'MA',
          is_active: true,
        }),
      ]);

      const [p1, p2, p3] = await Promise.all([
        productsApi.create({
          name: 'Sony WH-1000XM5 Wireless Headphones',
          brand: 'Sony',
          model_number: 'WH1000XM5',
          category: 'Audio',
          description: 'Flagship active noise-cancelling over-ear headphones with 30-hour battery.',
          attributes: { color: 'Midnight Black', warranty: '12 months MA' },
        }),
        productsApi.create({
          name: 'Logitech MX Master 3S Mouse',
          brand: 'Logitech',
          model_number: '910-006556',
          category: 'Accessories',
          description: 'Quiet-click ergonomic wireless mouse with 8K DPI optical sensor.',
          attributes: { connectivity: 'Bluetooth + Bolt', color: 'Graphite' },
        }),
        productsApi.create({
          name: 'LG UltraFine 27" 4K USB-C Monitor',
          brand: 'LG',
          model_number: '27UP850N',
          category: 'Monitors',
          description: '27-inch IPS 4K UHD display with 90W USB-C power delivery.',
          attributes: { panel: 'IPS 4K', power_delivery: '90W' },
        }),
      ]);

      const createdListings = await Promise.all([
        listingsApi.create({
          product_id: p1.id,
          retailer_id: r1.id,
          external_id: `AE-XM5-${tag}`,
          title: 'Sony WH-1000XM5 Black — Official Warranty',
          url: 'https://atlaselectro.example.ma/sony-wh1000xm5',
          price: '3390.00',
          currency: 'MAD',
          seller_name: r1.name,
          availability: 'in_stock',
          condition: 'new',
        }),
        listingsApi.create({
          product_id: p1.id,
          retailer_id: r2.id,
          external_id: `CT-XM5-${tag}`,
          title: 'Sony WH-1000XM5 ANC Headphones',
          url: 'https://casatech.example.ma/sony-xm5',
          price: '3750.00',
          currency: 'MAD',
          seller_name: r2.name,
          availability: 'in_stock',
          condition: 'new',
        }),
        listingsApi.create({
          product_id: p1.id,
          retailer_id: r3.id,
          external_id: `RD-XM5-${tag}`,
          title: 'Sony WH-1000XM5 Wireless Studio',
          url: 'https://rabatdigital.example.ma/wh-1000xm5',
          price: '3590.00',
          currency: 'MAD',
          seller_name: r3.name,
          availability: 'limited',
          condition: 'new',
        }),
        listingsApi.create({
          product_id: p2.id,
          retailer_id: r2.id,
          external_id: `CT-MX3S-${tag}`,
          title: 'Logitech MX Master 3S Graphite',
          url: 'https://casatech.example.ma/mx-master-3s',
          price: '1049.00',
          currency: 'MAD',
          seller_name: r2.name,
          availability: 'in_stock',
          condition: 'new',
        }),
        listingsApi.create({
          product_id: p2.id,
          retailer_id: r1.id,
          external_id: `AE-MX3S-${tag}`,
          title: 'Logitech MX Master 3S Wireless',
          url: 'https://atlaselectro.example.ma/mx3s',
          price: '1190.00',
          currency: 'MAD',
          seller_name: r1.name,
          availability: 'in_stock',
          condition: 'new',
        }),
        listingsApi.create({
          product_id: p3.id,
          retailer_id: r3.id,
          external_id: `RD-LG27-${tag}`,
          title: 'LG 27UP850N 4K IPS USB-C 90W',
          url: 'https://rabatdigital.example.ma/lg-27up850n',
          price: '4890.00',
          currency: 'MAD',
          seller_name: r3.name,
          availability: 'in_stock',
          condition: 'new',
        }),
      ]);

      // Record realistic multi-point price drops on the lead offer
      const leadOffer = createdListings[0];
      await priceHistoryApi.create({
        listing_id: leadOffer.id,
        price: '3890.00',
        currency: 'MAD',
      });
      await priceHistoryApi.create({
        listing_id: leadOffer.id,
        price: '3650.00',
        currency: 'MAD',
      });
      await priceHistoryApi.create({
        listing_id: leadOffer.id,
        price: '3490.00',
        currency: 'MAD',
      });
      await priceHistoryApi.create({
        listing_id: leadOffer.id,
        price: '3390.00',
        currency: 'MAD',
      });

      setFeedback({
        tone: 'success',
        message:
          'Populated 3 Moroccan retailers, 3 products, 6 competing offers, and 4 price history snapshots.',
      });
      await loadMarket();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Failed to populate demo market',
      });
    } finally {
      setSeeding(false);
    }
  };

  return (
    <ScreenShell
      refreshing={loading}
      onRefresh={async () => {
        await checkHealth();
        await loadMarket();
      }}>
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}
      {seedArmed ? (
        <Banner
          tone="warning"
          message={`Demo data only: this writes sample retailers, products, offers and price history to ${apiBaseUrl}. Press the seed button again to confirm, or dismiss to cancel.`}
          onDismiss={() => setSeedArmed(false)}
        />
      ) : null}

      {/* Hero Command Center — the single bold centerpiece */}
      <Card variant="elevated" padding="lg" style={styles.heroCard}>
        <View style={styles.heroHeader}>
          <Text style={[styles.heroHeadline, { color: theme.ink }]}>
            Compare offers across Morocco
          </Text>
          <Text style={[styles.heroLead, { color: theme.inkSecondary }]}>
            Search tracked retail listings in MAD or brief an AI shopping session with your target budget.
          </Text>
        </View>

        <View style={styles.modeTabsRow}>
          <Pressable
            onPress={() => setMode('search')}
            style={[
              styles.modePill,
              {
                backgroundColor:
                  mode === 'search' ? theme.cobaltSoft : theme.surfaceSubtle,
              },
            ]}>
            <Search
              size={14}
              color={mode === 'search' ? theme.cobaltInk : theme.inkSecondary}
              strokeWidth={2.2}
            />
            <Text
              style={[
                styles.modePillText,
                {
                  color:
                    mode === 'search' ? theme.cobaltInk : theme.inkSecondary,
                  fontWeight: mode === 'search' ? '700' : '500',
                },
              ]}>
              Search listings
            </Text>
          </Pressable>

          <Pressable
            onPress={() => setMode('session')}
            style={[
              styles.modePill,
              {
                backgroundColor:
                  mode === 'session' ? theme.cobaltSoft : theme.surfaceSubtle,
              },
            ]}>
            <Sparkles
              size={14}
              color={mode === 'session' ? theme.cobaltInk : theme.inkSecondary}
              strokeWidth={2.2}
            />
            <Text
              style={[
                styles.modePillText,
                {
                  color:
                    mode === 'session' ? theme.cobaltInk : theme.inkSecondary,
                  fontWeight: mode === 'session' ? '700' : '500',
                },
              ]}>
              Start AI shopping brief
            </Text>
          </Pressable>
        </View>

        <View
          style={[
            styles.commandBar,
            {
              backgroundColor: theme.canvas,
              borderColor: theme.borderStrong,
            },
          ]}>
          {mode === 'search' ? (
            <Search size={18} color={theme.inkTertiary} strokeWidth={2} />
          ) : (
            <Sparkles size={18} color={theme.cobalt} strokeWidth={2} />
          )}
          <TextInput
            value={queryText}
            onChangeText={setQueryText}
            onSubmitEditing={() => void handleRunCommand()}
            returnKeyType="search"
            placeholderTextColor={theme.inkTertiary}
            placeholder={
              mode === 'search'
                ? 'Search product title or retailer (Sony, Logitech, LG)...'
                : 'Describe what you want to buy and your priorities...'
            }
            style={[styles.commandInput, { color: theme.ink }]}
          />
          <Button
            label={mode === 'search' ? 'Search' : 'Launch'}
            loading={commandBusy}
            onPress={() => void handleRunCommand()}
          />
        </View>

        {mode === 'session' ? (
          <View style={styles.presetsRow}>
            {BUDGET_PRESETS.map((preset) => {
              const selected =
                budgetMin === preset.min && budgetMax === preset.max;
              return (
                <Pressable
                  key={preset.label}
                  onPress={() => {
                    setBudgetMin(preset.min);
                    setBudgetMax(preset.max);
                  }}
                  style={[
                    styles.budgetChip,
                    {
                      backgroundColor: selected
                        ? theme.cobalt
                        : theme.surfaceSubtle,
                    },
                  ]}>
                  <Text
                    style={[
                      styles.budgetChipText,
                      { color: selected ? '#FFFFFF' : theme.inkSecondary },
                    ]}>
                    {preset.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        ) : null}

        {searchResults !== null ? (
          <View style={styles.searchResultsWrap}>
            <Divider />
            <SectionTitle
              title={`Search matches (${searchResults.length})`}
              right={
                <Button
                  label="Clear"
                  variant="ghost"
                  size="sm"
                  onPress={() => {
                    setSearchResults(null);
                    setQueryText('');
                  }}
                />
              }
            />
            {searchResults.length === 0 ? (
              <Text style={[styles.subtleCopy, { color: theme.inkSecondary }]}>
                No listings matched "{queryText}". Try populating demo offers or adding listings in Catalogue.
              </Text>
            ) : (
              <View style={styles.offerList}>
                {searchResults.map((item, idx) => (
                  <View
                    key={item.id}
                    style={[
                      styles.offerRow,
                      {
                        borderColor: theme.border,
                        backgroundColor: theme.canvas,
                      },
                    ]}>
                    <View style={styles.offerMain}>
                      <Text style={[styles.offerTitle, { color: theme.ink }]}>
                        {item.title}
                      </Text>
                      <View style={styles.metaRow}>
                        <Text
                          style={[
                            styles.retailerLabel,
                            { color: theme.inkSecondary },
                          ]}>
                          {retailerMap.get(item.retailer_id)?.name ??
                            item.seller_name ??
                            'Retailer'}
                        </Text>
                        <Badge
                          label={
                            item.availability === 'in_stock'
                              ? 'In stock'
                              : item.availability
                          }
                          tone={
                            item.availability === 'in_stock'
                              ? 'success'
                              : 'neutral'
                          }
                        />
                        {idx === 0 ? (
                          <Badge label="Top match" tone="accent" />
                        ) : null}
                      </View>
                    </View>
                    <View style={styles.offerRight}>
                      <PriceText tone={idx === 0 ? 'emerald' : 'default'}>
                        {formatMoney(item.price, item.currency)}
                      </PriceText>
                      <Button
                        label="Visit"
                        variant="ghost"
                        size="sm"
                        icon={
                          <ExternalLink
                            size={13}
                            color={theme.ink}
                            strokeWidth={2}
                          />
                        }
                        onPress={() => void Linking.openURL(item.url)}
                      />
                    </View>
                  </View>
                ))}
              </View>
            )}
          </View>
        ) : null}
      </Card>

      {/* Asymmetric two-column desktop workspace */}
      <View style={isDesktop ? styles.desktopColumns : styles.stackedColumns}>
        {/* Primary Feed: Live Price Comparison */}
        <View style={isDesktop ? styles.primaryCol : styles.fullCol}>
          <SectionTitle
            title="Live price comparison"
            subtitle="Competing offers grouped by product and ranked lowest to highest"
            right={
              <Button
                label="View catalogue"
                variant="secondary"
                size="sm"
                onPress={() => router.push('/catalog')}
              />
            }
          />

          {loading && products.length === 0 ? (
            <LoadingState label="Loading tracked offers..." />
          ) : comparedProducts.length === 0 ? (
            <EmptyState
              icon={<Tag size={22} color={theme.cobalt} strokeWidth={2} />}
              title="No tracked products yet"
              description="Populate sample Moroccan retailers, competing offers, and price history in one click to explore the full interface."
              action={
                canManageCatalogue ? (
                  <Button
                    label="Populate demo market (developer)"
                    icon={<Database size={15} color="#FFFFFF" strokeWidth={2} />}
                    loading={seeding}
                    onPress={() => void handleSeedMoroccanMarket()}
                  />
                ) : undefined
              }
            />
          ) : (
            <View style={styles.feedGap}>
              {comparedProducts.map(({ product, offers, lowest, savings }) => {
                const isSaved = wishlistByProduct.has(product.id);
                return (
                  <Card key={product.id} padding="md">
                    <View style={styles.productTopRow}>
                      <View style={styles.productTitleCol}>
                        <Text
                          style={[styles.productName, { color: theme.ink }]}>
                          {product.name}
                        </Text>
                        <View style={styles.metaRow}>
                          {product.brand ? (
                            <Text
                              style={[
                                styles.brandTag,
                                { color: theme.inkSecondary },
                              ]}>
                              {product.brand}
                            </Text>
                          ) : null}
                          {product.category ? (
                            <Badge label={product.category} />
                          ) : null}
                          {savings > 0 && lowest ? (
                            <Badge
                              label={`Save ${formatMoney(savings, lowest.currency)}`}
                              tone="success"
                            />
                          ) : null}
                        </View>
                      </View>

                      <View style={styles.productPriceCol}>
                        {lowest ? (
                          <>
                            <Text
                              style={[
                                styles.fromLabel,
                                { color: theme.inkTertiary },
                              ]}>
                              Best offer
                            </Text>
                            <PriceText size="lg" tone="emerald">
                              {formatMoney(lowest.price, lowest.currency)}
                            </PriceText>
                          </>
                        ) : (
                          <Badge label="No offers" />
                        )}
                      </View>
                    </View>

                    {offers.length > 0 ? (
                      <View
                        style={[
                          styles.comparisonTable,
                          { borderColor: theme.border },
                        ]}>
                        {offers.slice(0, 3).map((offer, idx) => {
                          const retailer = retailerMap.get(offer.retailer_id);
                          const isBest = idx === 0;
                          return (
                            <View
                              key={offer.id}
                              style={[
                                styles.compareRow,
                                idx > 0 && {
                                  borderTopWidth: 1,
                                  borderTopColor: theme.border,
                                },
                                isBest && {
                                  backgroundColor: theme.emeraldSoft,
                                },
                              ]}>
                              <View style={styles.compareLeft}>
                                <Store
                                  size={14}
                                  color={
                                    isBest ? theme.emerald : theme.inkTertiary
                                  }
                                  strokeWidth={2}
                                />
                                <Text
                                  numberOfLines={1}
                                  style={[
                                    styles.compareStore,
                                    {
                                      color: isBest ? theme.emerald : theme.ink,
                                      fontWeight: isBest ? '700' : '500',
                                    },
                                  ]}>
                                  {retailer?.name ?? offer.seller_name ?? 'Store'}
                                </Text>
                                {isBest ? (
                                  <Badge label="Lowest" tone="success" />
                                ) : null}
                              </View>
                              <View style={styles.compareRight}>
                                <PriceText
                                  size="sm"
                                  tone={isBest ? 'emerald' : 'default'}>
                                  {formatMoney(offer.price, offer.currency)}
                                </PriceText>
                                <Pressable
                                  onPress={() => void Linking.openURL(offer.url)}
                                  hitSlop={6}
                                  accessibilityLabel="Open offer">
                                  <ExternalLink
                                    size={14}
                                    color={theme.inkSecondary}
                                    strokeWidth={2}
                                  />
                                </Pressable>
                              </View>
                            </View>
                          );
                        })}
                      </View>
                    ) : null}

                    <View style={styles.cardFooterRow}>
                      <Text
                        style={[
                          styles.subtleCopy,
                          { color: theme.inkTertiary },
                        ]}>
                        {offers.length === 1
                          ? '1 tracked offer'
                          : `${offers.length} tracked offers`}
                      </Text>
                      <View style={styles.footerActions}>
                        <Button
                          label={isSaved ? 'Saved' : 'Save'}
                          size="sm"
                          variant={isSaved ? 'primary' : 'ghost'}
                          icon={
                            <Heart
                              size={13}
                              color={isSaved ? '#FFFFFF' : theme.ink}
                              strokeWidth={2}
                            />
                          }
                          onPress={() => void handleToggleWishlist(product.id)}
                        />
                        <Button
                          label="Inspect history"
                          size="sm"
                          variant="secondary"
                          onPress={() => router.push('/catalog')}
                        />
                      </View>
                    </View>
                  </Card>
                );
              })}
            </View>
          )}
        </View>

        {/* Side Rail: Market Ledger & Actions */}
        <View style={isDesktop ? styles.sideCol : styles.fullCol}>
          <Card padding="md">
            <SectionTitle
              title="Market ledger"
              right={
                <Pressable
                  onPress={() => {
                    void checkHealth();
                    void loadMarket();
                  }}
                  hitSlop={8}>
                  <RefreshCw
                    size={15}
                    color={theme.inkSecondary}
                    strokeWidth={2}
                  />
                </Pressable>
              }
            />

            <View style={styles.ledgerList}>
              <LedgerRow
                label="Tracked products"
                value={String(products.length)}
                onPress={() => router.push('/catalog')}
              />
              <LedgerRow
                label="Retailers"
                value={String(retailers.length)}
                onPress={() => router.push('/catalog')}
              />
              <LedgerRow
                label="Live offers"
                value={String(listings.length)}
                onPress={() => router.push('/catalog')}
              />
              <LedgerRow
                label="Shopping sessions"
                value={
                  isAuthenticated
                    ? String(sessionCount ?? 0)
                    : 'Sign in'
                }
                onPress={() => router.push('/sessions')}
              />
              <LedgerRow
                label="Saved wishlist"
                value={isAuthenticated ? String(wishlist.length) : 'Sign in'}
                onPress={() => router.push('/wishlist')}
                last
              />
            </View>

            <Divider />

            {canManageCatalogue ? (
              <Button
                label="Populate Moroccan demo market (developer)"
                variant="secondary"
                loading={seeding}
                icon={<Database size={15} color={theme.ink} strokeWidth={2} />}
                onPress={() => void handleSeedMoroccanMarket()}
              />
            ) : null}
          </Card>

          <Card variant="subtle" padding="md">
            <SectionTitle
              title="Session & API"
              right={
                <Badge
                  dot
                  label={health.status === 'online' ? 'Online' : 'Offline'}
                  tone={health.status === 'online' ? 'success' : 'danger'}
                />
              }
            />
            <Text style={[styles.subtleCopy, { color: theme.inkSecondary }]}>
              {isAuthenticated
                ? `Active account: ${user?.full_name || user?.email}`
                : 'Browsing as guest. Sign in to create AI shopping sessions, wishlists, and Moroccan shipping profiles.'}
            </Text>
            <Button
              label={isAuthenticated ? 'Manage account' : 'Sign in or register'}
              variant={isAuthenticated ? 'ghost' : 'primary'}
              size="sm"
              onPress={() => router.push('/account')}
            />
          </Card>
        </View>
      </View>
    </ScreenShell>
  );
}

function LedgerRow({
  label,
  value,
  onPress,
  last = false,
}: {
  label: string;
  value: string;
  onPress: () => void;
  last?: boolean;
}) {
  const theme = useTheme();
  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [
        styles.ledgerRow,
        !last && { borderBottomWidth: 1, borderBottomColor: theme.border },
        { opacity: pressed ? 0.7 : 1 },
      ]}>
      <Text style={[styles.ledgerLabel, { color: theme.inkSecondary }]}>
        {label}
      </Text>
      <Text style={[styles.ledgerValue, { color: theme.ink }]}>{value}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  heroCard: {
    gap: Spacing.three,
  },
  heroHeader: {
    gap: 6,
  },
  heroHeadline: {
    fontSize: 32,
    fontWeight: '800',
    letterSpacing: -0.9,
    lineHeight: 38,
    fontFamily: Fonts.sans,
  },
  heroLead: {
    fontSize: 15,
    lineHeight: 22,
    maxWidth: 620,
    fontFamily: Fonts.sans,
  },
  modeTabsRow: {
    flexDirection: 'row',
    gap: 8,
    flexWrap: 'wrap',
  },
  modePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: Radii.pill,
  },
  modePillText: {
    fontSize: 13,
    fontFamily: Fonts.sans,
  },
  commandBar: {
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderRadius: Radii.md + 2,
    paddingLeft: 14,
    paddingRight: 6,
    paddingVertical: 6,
    gap: 10,
  },
  commandInput: {
    flex: 1,
    minWidth: 0,
    fontSize: 15,
    paddingVertical: 8,
    fontFamily: Fonts.sans,
  },
  presetsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  budgetChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: Radii.pill,
  },
  budgetChipText: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  searchResultsWrap: {
    gap: Spacing.two + 4,
  },
  offerList: {
    gap: 8,
  },
  offerRow: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  offerMain: {
    flex: 1,
    minWidth: 200,
    gap: 6,
  },
  offerTitle: {
    fontSize: 14,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  offerRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  desktopColumns: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: Spacing.four,
  },
  stackedColumns: {
    gap: Spacing.four,
  },
  primaryCol: {
    flex: 1.75,
    gap: Spacing.three,
  },
  sideCol: {
    flex: 1,
    gap: Spacing.three,
  },
  fullCol: {
    width: '100%',
    gap: Spacing.three,
  },
  feedGap: {
    gap: Spacing.three,
  },
  productTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  productTitleCol: {
    flex: 1,
    minWidth: 200,
    gap: 6,
  },
  productName: {
    fontSize: 17,
    fontWeight: '700',
    letterSpacing: -0.3,
    fontFamily: Fonts.sans,
  },
  brandTag: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  productPriceCol: {
    alignItems: 'flex-end',
    gap: 2,
  },
  fromLabel: {
    fontSize: 11,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 8,
  },
  retailerLabel: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  comparisonTable: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: 'hidden',
  },
  compareRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: Spacing.two,
    flexWrap: 'wrap',
  },
  compareLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    flex: 1,
    minWidth: 140,
  },
  compareStore: {
    fontSize: 13,
    fontFamily: Fonts.sans,
    flexShrink: 1,
  },
  compareRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  cardFooterRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
    flexWrap: 'wrap',
  },
  footerActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  subtleCopy: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  ledgerList: {
    gap: 2,
  },
  ledgerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 10,
  },
  ledgerLabel: {
    fontSize: 13,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  ledgerValue: {
    fontSize: 14,
    fontWeight: '700',
    fontFamily: Fonts.mono,
    fontVariant: ['tabular-nums'],
  },
});
