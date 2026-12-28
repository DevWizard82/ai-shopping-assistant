import { Image, type ImageSource } from 'expo-image';
import { LinearGradient } from 'expo-linear-gradient';
import { useFocusEffect, useRouter } from 'expo-router';
import {
  Activity,
  ArrowUpRight,
  Bell,
  ChevronRight,
  Database,
  ExternalLink,
  Heart,
  Search,
  Sparkles,
  Store,
  X,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Linking,
  Modal,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  useWindowDimensions,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import {
  listingsApi,
  notificationsApi,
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
import { AnimatedThemeToggler } from '@/components/ui/animated-theme-toggler';
import {
  Badge,
  Banner,
  Button,
  LoadingState,
  useIsDesktopWeb,
} from '@/components/ui/basic';
import {
  BottomTabInset,
  Fonts,
  MaxContentWidth,
  Radii,
  Spacing,
} from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { getUnreadDemoDealCount } from '@/lib/demo-deal-notifications';
import { formatMoney, toNumber } from '@/lib/format';
import {
  EDITORIAL_IMAGES,
  getCategoryImage,
  getProductImage,
  getShortModelName,
} from '@/lib/product-media';

function formatCompactMad(value: string | number, currency: string): string {
  const num = toNumber(value);
  if (num === null) return formatMoney(value, currency);
  const rounded = Math.round(num).toLocaleString('en-US');
  if (currency.toUpperCase() === 'MAD') return `${rounded} MAD`;
  if (currency.toUpperCase() === 'USD') return `$${rounded}`;
  if (currency.toUpperCase() === 'EUR') return `€${rounded}`;
  return `${rounded} ${currency}`;
}

function formatBareNumber(value: string | number): string {
  const num = toNumber(value);
  if (num === null) return String(value);
  return Math.round(num).toLocaleString('en-US');
}

type ComparedProduct = {
  product: ProductRead;
  offers: ListingRead[];
  lowest: ListingRead | null;
  highest: ListingRead | null;
  discountPct: number;
};

type CategoryCardData = {
  name: string;
  itemCount: number;
  offerCount: number;
  image: ImageSource;
};

const FALLBACK_CATEGORIES: CategoryCardData[] = [
  { name: 'Audio', itemCount: 0, offerCount: 0, image: EDITORIAL_IMAGES.catAudio },
  {
    name: 'Accessories',
    itemCount: 0,
    offerCount: 0,
    image: EDITORIAL_IMAGES.catAccessories,
  },
  {
    name: 'Monitors',
    itemCount: 0,
    offerCount: 0,
    image: EDITORIAL_IMAGES.catMonitors,
  },
];

export default function HomeScreen() {
  const theme = useTheme();
  const router = useRouter();
  const isDesktop = useIsDesktopWeb();
  const { width: windowWidth } = useWindowDimensions();
  const {
    apiBaseUrl,
    health,
    checkHealth,
    isAuthenticated,
    userId,
    isAdmin,
    canManageCatalogue,
    user,
  } = useApp();

  const [products, setProducts] = useState<ProductRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [wishlist, setWishlist] = useState<WishlistItemRead[]>([]);
  const [unreadDealCount, setUnreadDealCount] = useState(0);
  const [loading, setLoading] = useState(false);

  // Filters & drawers
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [selectedBrand, setSelectedBrand] = useState<string | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [activeProductId, setActiveProductId] = useState<string | null>(null);

  // Search & AI quick brief state
  const [searchMode, setSearchMode] = useState<'search' | 'session'>('search');
  const [queryText, setQueryText] = useState('');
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
        const wl = await wishlistApi.list().catch(() => []);
        setWishlist(wl);
      } else {
        setWishlist([]);
      }
    } catch {
      // Offline state is surfaced in the alerts drawer
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadMarket();
  }, [loadMarket, apiBaseUrl]);

  useFocusEffect(
    useCallback(() => {
      if (!isAuthenticated) {
        setUnreadDealCount(0);
        return undefined;
      }

      let active = true;
      const refreshUnreadCount = async () => {
        try {
          const result = await notificationsApi.unreadDealCount();
          if (active) {
            setUnreadDealCount(
              result.unread_count +
                (userId ? getUnreadDemoDealCount(userId) : 0),
            );
          }
        } catch {
          if (active) {
            setUnreadDealCount(userId ? getUnreadDemoDealCount(userId) : 0);
          }
        }
      };

      void refreshUnreadCount();
      const interval = setInterval(() => void refreshUnreadCount(), 30_000);
      return () => {
        active = false;
        clearInterval(interval);
      };
    }, [isAuthenticated, userId]),
  );

  const comparedAll = useMemo<ComparedProduct[]>(() => {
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
        const highest = offers.length > 1 ? offers[offers.length - 1] : null;
        const lowNum = toNumber(lowest?.price);
        const highNum = toNumber(highest?.price);
        const discountPct =
          lowNum !== null && highNum !== null && highNum > lowNum
            ? Math.round(((highNum - lowNum) / highNum) * 100)
            : 0;
        return { product, offers, lowest, highest, discountPct };
      })
      .sort((a, b) => b.offers.length - a.offers.length);
  }, [products, listings]);

  // Categories derived from real products (with clean fallback when DB is empty)
  const categoryCards = useMemo<CategoryCardData[]>(() => {
    if (products.length === 0) return FALLBACK_CATEGORIES;
    const map = new Map<string, { items: number; offers: number }>();
    for (const item of comparedAll) {
      const cat = item.product.category || 'Featured';
      const prev = map.get(cat) ?? { items: 0, offers: 0 };
      prev.items += 1;
      prev.offers += item.offers.length;
      map.set(cat, prev);
    }
    return Array.from(map.entries()).map(([name, counts]) => ({
      name,
      itemCount: counts.items,
      offerCount: counts.offers,
      image: getCategoryImage(name),
    }));
  }, [products, comparedAll]);

  // Filtered "New in" products
  const visibleNewIn = useMemo(() => {
    return comparedAll.filter((entry) => {
      if (selectedCategory && (entry.product.category || 'Featured') !== selectedCategory) {
        return false;
      }
      if (
        selectedBrand &&
        (entry.product.brand || '').toLowerCase() !== selectedBrand.toLowerCase()
      ) {
        return false;
      }
      return true;
    });
  }, [comparedAll, selectedCategory, selectedBrand]);

  // Unique brands from catalogue (padded with clean defaults if DB is empty)
  const brandsList = useMemo(() => {
    const counts = new Map<string, number>();
    for (const p of products) {
      if (p.brand) {
        counts.set(p.brand, (counts.get(p.brand) ?? 0) + 1);
      }
    }
    if (counts.size === 0) {
      return ['Sony', 'Logitech', 'LG', 'Apple'];
    }
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .map(([name]) => name);
  }, [products]);

  const activeCompared = useMemo(
    () => comparedAll.find((c) => c.product.id === activeProductId) ?? null,
    [comparedAll, activeProductId],
  );

  // Responsive card dimensions matching the exact 2-up ratio on phones
  const contentWidth = isDesktop
    ? Math.min(windowWidth - Spacing.five * 2, MaxContentWidth)
    : windowWidth - Spacing.three * 2;
  const catCardWidth = isDesktop
    ? Math.max(240, Math.floor((contentWidth - 28) / Math.min(Math.max(categoryCards.length, 2), 3)))
    : Math.max(156, Math.floor((contentWidth - 12) / 2));
  const catCardHeight = isDesktop ? 256 : 216;
  const prodCardWidth = isDesktop ? 210 : 158;
  const prodImgHeight = isDesktop ? 196 : 156;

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

  const handleRunCommand = async () => {
    const q = queryText.trim();
    if (!q) {
      if (searchMode === 'search') setSearchResults(null);
      return;
    }
    setCommandBusy(true);
    setFeedback(null);
    try {
      if (searchMode === 'search') {
        const found = await listingsApi.search(q, 25);
        setSearchResults(found);
      } else {
        if (!isAuthenticated) {
          setFeedback({
            tone: 'warning',
            message: 'Sign in on the Account tab to launch an AI shopping brief.',
          });
          return;
        }
        if (q.length < 3) {
          setFeedback({
            tone: 'danger',
            message: 'Enter at least 3 characters to start a shopping brief.',
          });
          return;
        }
        await sessionsApi.create({
          query: q,
          budget_min: null,
          budget_max: null,
          currency: 'MAD',
          preferences: {},
        });
        setQueryText('');
        setSearchOpen(false);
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
          description:
            'Flagship active noise-cancelling over-ear headphones with 30-hour battery.',
          attributes: { color: 'Midnight Black', warranty: '12 months MA' },
        }),
        productsApi.create({
          name: 'Logitech MX Master 3S Mouse',
          brand: 'Logitech',
          model_number: '910-006556',
          category: 'Accessories',
          description:
            'Quiet-click ergonomic wireless mouse with 8K DPI optical sensor.',
          attributes: { connectivity: 'Bluetooth + Bolt', color: 'Graphite' },
        }),
        productsApi.create({
          name: 'LG UltraFine 27" 4K USB-C Monitor',
          brand: 'LG',
          model_number: '27UP850N',
          category: 'Monitors',
          description:
            '27-inch IPS 4K UHD display with 90W USB-C power delivery.',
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
          price: '1290.00',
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
        listingsApi.create({
          product_id: p3.id,
          retailer_id: r1.id,
          external_id: `AE-LG27-${tag}`,
          title: 'LG UltraFine 27" 4K Display',
          url: 'https://atlaselectro.example.ma/lg-27up850n',
          price: '5490.00',
          currency: 'MAD',
          seller_name: r1.name,
          availability: 'in_stock',
          condition: 'new',
        }),
      ]);

      await Promise.all([
        priceHistoryApi.create({
          listing_id: createdListings[0].id,
          price: '3790.00',
          currency: 'MAD',
        }),
        priceHistoryApi.create({
          listing_id: createdListings[0].id,
          price: '3390.00',
          currency: 'MAD',
        }),
      ]);

      setFeedback({
        tone: 'success',
        message: 'Sample Moroccan retailers and competing offers added.',
      });
      setAlertsOpen(false);
      await loadMarket();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Failed to populate market',
      });
    } finally {
      setSeeding(false);
    }
  };

  return (
    <SafeAreaView
      style={[
        styles.safe,
        { backgroundColor: theme.canvas },
      ]}>
      <ScrollView
        style={[styles.scroll, { backgroundColor: theme.canvas }]}
        contentContainerStyle={[
          styles.scrollContent,
          { minHeight: '100%' },
          isDesktop && styles.desktopPad,
        ]}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={loading}
            onRefresh={async () => {
              await checkHealth();
              await loadMarket();
            }}
            tintColor={theme.ink}
          />
        }>
        <View style={[styles.container, { maxWidth: MaxContentWidth }]}>
          {/* 1. HEADER: Brand wordmark + subtitle on left, app actions on right */}
          <View style={styles.topHeader}>
            <View style={styles.brandStack}>
              <View style={styles.brandWordmarkRow}>
                <Text style={[styles.brandTitle, { color: theme.ink }]}>
                  ShopAI
                </Text>
                <Text style={[styles.brandRegMark, { color: theme.ink }]}>
                  ®
                </Text>
              </View>
              <Text style={[styles.brandSubtitle, { color: theme.inkSecondary }]}>
                {isAdmin
                  ? 'Admin Studio · Full CRUD'
                  : user?.full_name
                    ? `Welcome back, ${user.full_name.split(' ')[0]}`
                    : 'Smart price comparison'}
              </Text>
            </View>

            <View style={styles.headerActions}>
              <AnimatedThemeToggler size={44} iconSize={19} strokeWidth={1.8} />

              <Pressable
                onPress={() => {
                  setAlertsOpen(false);
                  router.push('/search');
                }}
                accessibilityLabel="Search offers with filters"
                style={({ pressed }) => [
                  styles.iconCircle,
                  {
                    backgroundColor: theme.surfaceSubtle,
                    opacity: pressed ? 0.8 : 1,
                  },
                ]}>
                <Search size={19} color={theme.ink} strokeWidth={1.8} />
              </Pressable>

              <Pressable
                onPress={() => {
                  setAlertsOpen((v) => !v);
                  setSearchOpen(false);
                }}
                accessibilityLabel="Market overview"
                style={({ pressed }) => [
                  styles.iconCircle,
                  {
                    backgroundColor: alertsOpen
                      ? theme.ctaBg
                      : theme.surfaceSubtle,
                    opacity: pressed ? 0.8 : 1,
                  },
                ]}>
                <Activity
                  size={19}
                  color={alertsOpen ? theme.ctaText : theme.ink}
                  strokeWidth={1.8}
                />
              </Pressable>

              {isAuthenticated ? (
                <Pressable
                  onPress={() => {
                    setAlertsOpen(false);
                    setSearchOpen(false);
                    router.push('/notifications');
                  }}
                  accessibilityLabel={
                    unreadDealCount > 0
                      ? `Deal notifications, ${unreadDealCount} unread`
                      : 'Deal notifications'
                  }
                  style={({ pressed }) => [
                    styles.iconCircle,
                    {
                      backgroundColor: theme.surfaceSubtle,
                      opacity: pressed ? 0.8 : 1,
                    },
                  ]}>
                  <Bell size={19} color={theme.ink} strokeWidth={1.8} />
                  {unreadDealCount > 0 ? (
                    <View style={styles.notifBadge}>
                      <Text style={styles.notifBadgeText}>
                        {unreadDealCount > 9 ? '9+' : unreadDealCount}
                      </Text>
                    </View>
                  ) : null}
                </Pressable>
              ) : null}
            </View>
          </View>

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

          {/* Expandable Search & AI Brief Drawer */}
          {searchOpen ? (
            <View
              style={[
                styles.inlineDrawer,
                {
                  backgroundColor: theme.surface,
                  borderColor: theme.border,
                },
              ]}>
              <View style={styles.drawerModeRow}>
                <Pressable
                  onPress={() => setSearchMode('search')}
                  style={[
                    styles.modeChip,
                    {
                      backgroundColor:
                        searchMode === 'search'
                          ? theme.ctaBg
                          : theme.surfaceSubtle,
                    },
                  ]}>
                  <Search
                    size={13}
                    color={
                      searchMode === 'search' ? theme.ctaText : theme.inkSecondary
                    }
                    strokeWidth={2}
                  />
                  <Text
                    style={[
                      styles.modeChipLabel,
                      {
                        color:
                          searchMode === 'search'
                            ? theme.ctaText
                            : theme.inkSecondary,
                      },
                    ]}>
                    Search offers
                  </Text>
                </Pressable>

                <Pressable
                  onPress={() => setSearchMode('session')}
                  style={[
                    styles.modeChip,
                    {
                      backgroundColor:
                        searchMode === 'session'
                          ? theme.ctaBg
                          : theme.surfaceSubtle,
                    },
                  ]}>
                  <Sparkles
                    size={13}
                    color={
                      searchMode === 'session'
                        ? theme.ctaText
                        : theme.inkSecondary
                    }
                    strokeWidth={2}
                  />
                  <Text
                    style={[
                      styles.modeChipLabel,
                      {
                        color:
                          searchMode === 'session'
                            ? theme.ctaText
                            : theme.inkSecondary,
                      },
                    ]}>
                    AI shopping brief
                  </Text>
                </Pressable>
              </View>

              <View
                style={[
                  styles.searchInputBar,
                  { backgroundColor: theme.surfaceSubtle },
                ]}>
                <Search size={17} color={theme.inkTertiary} strokeWidth={1.8} />
                <TextInput
                  value={queryText}
                  onChangeText={setQueryText}
                  onSubmitEditing={() => void handleRunCommand()}
                  returnKeyType="search"
                  autoFocus
                  placeholderTextColor={theme.inkTertiary}
                  placeholder={
                    searchMode === 'search'
                      ? 'Search Sony, Logitech, LG...'
                      : 'What are you looking to buy?'
                  }
                  style={[styles.searchInput, { color: theme.ink }]}
                />
                {queryText.length > 0 ? (
                  <Pressable
                    onPress={() => {
                      setQueryText('');
                      setSearchResults(null);
                    }}
                    hitSlop={8}>
                    <X size={16} color={theme.inkTertiary} strokeWidth={2} />
                  </Pressable>
                ) : null}
                <Button
                  label={searchMode === 'search' ? 'Go' : 'Start'}
                  size="sm"
                  loading={commandBusy}
                  onPress={() => void handleRunCommand()}
                />
              </View>

              {searchResults !== null ? (
                <View style={styles.searchMatches}>
                  {searchResults.length === 0 ? (
                    <Text
                      style={[
                        styles.mutedCopy,
                        { color: theme.inkSecondary },
                      ]}>
                      No matching offers for &ldquo;{queryText}&rdquo;.
                    </Text>
                  ) : (
                    searchResults.slice(0, 5).map((item) => (
                      <Pressable
                        key={item.id}
                        onPress={() => void Linking.openURL(item.url)}
                        style={[
                          styles.searchMatchRow,
                          { borderTopColor: theme.borderLight },
                        ]}>
                        <View style={styles.searchMatchLeft}>
                          <Text
                            numberOfLines={1}
                            style={[styles.searchMatchTitle, { color: theme.ink }]}>
                            {item.title}
                          </Text>
                          <Text
                            style={[
                              styles.searchMatchStore,
                              { color: theme.inkSecondary },
                            ]}>
                            {retailerMap.get(item.retailer_id)?.name ??
                              item.seller_name ??
                              'Retailer'}
                          </Text>
                        </View>
                        <Text style={[styles.searchMatchPrice, { color: theme.ink }]}>
                          {formatCompactMad(item.price, item.currency)}
                        </Text>
                      </Pressable>
                    ))
                  )}
                </View>
              ) : null}
            </View>
          ) : null}

          {/* Expandable Market Status & Quick Actions Drawer */}
          {alertsOpen ? (
            <View
              style={[
                styles.inlineDrawer,
                {
                  backgroundColor: theme.surface,
                  borderColor: theme.border,
                },
              ]}>
              <View style={styles.alertsTopRow}>
                <View style={styles.alertsTitleWrap}>
                  <Text style={[styles.alertsTitle, { color: theme.ink }]}>
                    Market overview
                  </Text>
                  <Text style={[styles.mutedCopy, { color: theme.inkSecondary }]}>
                    {products.length} products · {listings.length} live offers ·{' '}
                    {retailers.length} retailers
                  </Text>
                </View>
                <Badge
                  dot
                  label={health.status === 'online' ? 'API Online' : 'Offline'}
                  tone={health.status === 'online' ? 'success' : 'danger'}
                />
              </View>

              <View style={styles.alertsActionsRow}>
                {canManageCatalogue ? (
                  <Button
                    label={
                      seedArmed
                        ? 'Confirm demo market seed'
                        : 'Populate demo market'
                    }
                    variant="secondary"
                    size="sm"
                    loading={seeding}
                    icon={
                      <Database size={14} color={theme.ink} strokeWidth={1.8} />
                    }
                    onPress={() => void handleSeedMoroccanMarket()}
                  />
                ) : (
                  <Button
                    label="AI Shopping Briefs"
                    variant="secondary"
                    size="sm"
                    icon={
                      <Sparkles size={14} color={theme.ink} strokeWidth={1.8} />
                    }
                    onPress={() => {
                      setAlertsOpen(false);
                      router.push('/sessions');
                    }}
                  />
                )}
                <Button
                  label={isAuthenticated ? user?.full_name || 'Account' : 'Sign in'}
                  size="sm"
                  onPress={() => {
                    setAlertsOpen(false);
                    router.push('/account');
                  }}
                />
              </View>
            </View>
          ) : null}

          {/* 2. CATEGORIES: Large 2-up rounded monochrome photo cards with white label + ↗ pill */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.categoryScroll}>
            {categoryCards.map((cat) => {
              const isSelected = selectedCategory === cat.name;
              const subtitle =
                cat.offerCount > 0
                  ? `${cat.offerCount} ${cat.offerCount === 1 ? 'offer' : 'offers'}`
                  : cat.itemCount > 0
                    ? `${cat.itemCount} ${cat.itemCount === 1 ? 'item' : 'items'}`
                    : 'Coming soon';

              return (
                <Pressable
                  key={cat.name}
                  onPress={() =>
                    setSelectedCategory((prev) =>
                      prev === cat.name ? null : cat.name,
                    )
                  }
                  style={({ pressed }) => [
                    styles.categoryCard,
                    {
                      width: catCardWidth,
                      height: catCardHeight,
                      borderColor: isSelected ? theme.ink : 'transparent',
                      borderWidth: isSelected ? 2 : 0,
                      opacity: pressed ? 0.92 : 1,
                    },
                  ]}>
                  <Image
                    source={cat.image}
                    style={styles.categoryImg}
                    contentFit="cover"
                  />
                  {/* Smooth violet gradient scrim at lower half for crisp white text */}
                  <LinearGradient
                    pointerEvents="none"
                    colors={[
                      'transparent',
                      'rgba(32, 16, 76, 0.32)',
                      'rgba(22, 11, 56, 0.84)',
                    ]}
                    locations={[0, 0.48, 1]}
                    style={styles.categoryScrim}
                  />

                  <View style={styles.categoryOverlay}>
                    <View style={styles.categoryTextCol}>
                      <Text numberOfLines={1} style={styles.categoryTitle}>
                        {cat.name}
                      </Text>
                      <Text numberOfLines={1} style={styles.categoryCount}>
                        {subtitle}
                      </Text>
                    </View>

                    <View style={styles.categoryArrowCircle}>
                      <ArrowUpRight size={17} color="#2A185E" strokeWidth={2} />
                    </View>
                  </View>
                </Pressable>
              );
            })}
          </ScrollView>

          {/* 3. NEW IN: Section header ("New in" + count >) & Horizontal product carousel */}
          <View style={styles.sectionBlock}>
            <View style={styles.sectionHeaderRow}>
              <View style={styles.sectionTitleGroup}>
                <Text style={[styles.sectionHeading, { color: theme.ink }]}>
                  New in
                </Text>
                {selectedCategory || selectedBrand ? (
                  <Pressable
                    onPress={() => {
                      setSelectedCategory(null);
                      setSelectedBrand(null);
                    }}
                    style={[
                      styles.activeFilterChip,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}>
                    <Text
                      style={[
                        styles.activeFilterText,
                        { color: theme.ink },
                      ]}>
                      {selectedCategory ?? selectedBrand}
                    </Text>
                    <X size={12} color={theme.inkSecondary} strokeWidth={2.2} />
                  </Pressable>
                ) : null}
              </View>

              <Pressable
                onPress={() => router.push('/catalog')}
                hitSlop={8}
                style={({ pressed }) => [
                  styles.sectionLinkBtn,
                  { opacity: pressed ? 0.6 : 1 },
                ]}>
                <Text
                  style={[styles.sectionLinkText, { color: theme.inkSecondary }]}>
                  {visibleNewIn.length || 'All'}
                </Text>
                <ChevronRight
                  size={16}
                  color={theme.inkSecondary}
                  strokeWidth={1.8}
                />
              </Pressable>
            </View>

            {loading && products.length === 0 ? (
              <LoadingState label="Loading latest offers..." />
            ) : visibleNewIn.length === 0 ? (
              <View
                style={[
                  styles.emptyInline,
                  { backgroundColor: theme.surface, borderColor: theme.borderLight },
                ]}>
                <Store size={24} color={theme.inkSecondary} strokeWidth={1.8} />
                <Text style={[styles.emptyInlineTitle, { color: theme.ink }]}>
                  {products.length === 0
                    ? 'No products tracked yet'
                    : 'No items match this filter'}
                </Text>
                <Text
                  style={[styles.mutedCopy, { color: theme.inkSecondary }]}>
                  {products.length === 0
                    ? canManageCatalogue
                      ? 'Populate sample Moroccan retailers and competing offers to browse live prices.'
                      : 'New curated deals will appear here once retailers publish live offers.'
                    : 'Clear the selected category or brand filter to view all items.'}
                </Text>
                {products.length === 0 ? (
                  canManageCatalogue ? (
                    <Button
                      label={
                        seedArmed
                          ? 'Confirm demo market seed'
                          : 'Populate demo market'
                      }
                      size="sm"
                      loading={seeding}
                      onPress={() => void handleSeedMoroccanMarket()}
                    />
                  ) : (
                    <Button
                      label="Start an AI brief"
                      variant="secondary"
                      size="sm"
                      onPress={() => router.push('/sessions')}
                    />
                  )
                ) : (
                  <Button
                    label="Show all"
                    variant="secondary"
                    size="sm"
                    onPress={() => {
                      setSelectedCategory(null);
                      setSelectedBrand(null);
                    }}
                  />
                )}
              </View>
            ) : (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.productScroll}>
                {visibleNewIn.map(({ product, offers, lowest, highest, discountPct }) => {
                  const isSaved = wishlistByProduct.has(product.id);
                  const shortName = getShortModelName(product);

                  return (
                    <Pressable
                      key={product.id}
                      onPress={() => setActiveProductId(product.id)}
                      style={({ pressed }) => [
                        styles.productCard,
                        {
                          width: prodCardWidth,
                          opacity: pressed ? 0.9 : 1,
                        },
                      ]}>
                      {/* Soft gray rounded image card with floating heart */}
                      <View
                        style={[
                          styles.productImgBox,
                          {
                            height: prodImgHeight,
                            backgroundColor: theme.surfaceSubtle,
                          },
                        ]}>
                        <Image
                          source={getProductImage(product)}
                          style={styles.productImg}
                          contentFit="cover"
                        />
                        <Pressable
                          onPress={(e) => {
                            e.stopPropagation();
                            void handleToggleWishlist(product.id);
                          }}
                          hitSlop={10}
                          accessibilityLabel={
                            isSaved ? 'Remove from wishlist' : 'Save to wishlist'
                          }
                          style={styles.heartFloating}>
                          <Heart
                            size={17}
                            color={isSaved ? '#4E2FA8' : '#2A185E'}
                            fill={isSaved ? '#4E2FA8' : 'transparent'}
                            strokeWidth={1.9}
                          />
                        </Pressable>
                      </View>

                      {/* Clean typographic stack matching Rewear mockup */}
                      <View style={styles.productMeta}>
                        <Text
                          numberOfLines={1}
                          style={[styles.productBrand, { color: theme.ink }]}>
                          {product.brand || product.category || 'Featured'}
                        </Text>
                        <Text
                          numberOfLines={2}
                          style={[
                            styles.productModel,
                            { color: theme.inkSecondary },
                          ]}>
                          {shortName}
                        </Text>

                        <View style={styles.priceLine}>
                          {lowest ? (
                            <>
                              <Text
                                style={[
                                  styles.priceCurrent,
                                  { color: theme.ink },
                                ]}>
                                {formatCompactMad(lowest.price, lowest.currency)}
                              </Text>
                              {highest && discountPct > 0 ? (
                                <Text
                                  style={[
                                    styles.priceStrike,
                                    { color: theme.inkTertiary },
                                  ]}>
                                  {formatBareNumber(highest.price)}
                                </Text>
                              ) : null}
                              {discountPct > 0 ? (
                                <View
                                  style={[
                                    styles.discountPill,
                                    { backgroundColor: theme.surfaceSubtle },
                                  ]}>
                                  <Text
                                    style={[
                                      styles.discountText,
                                      { color: theme.ink },
                                    ]}>
                                    -{discountPct}%
                                  </Text>
                                </View>
                              ) : offers.length > 1 ? (
                                <View
                                  style={[
                                    styles.discountPill,
                                    { backgroundColor: theme.surfaceSubtle },
                                  ]}>
                                  <Text
                                    style={[
                                      styles.discountText,
                                      { color: theme.inkSecondary },
                                    ]}>
                                    {offers.length} stores
                                  </Text>
                                </View>
                              ) : null}
                            </>
                          ) : (
                            <Text
                              style={[
                                styles.priceStrike,
                                { color: theme.inkTertiary, textDecorationLine: 'none' },
                              ]}>
                              No offers yet
                            </Text>
                          )}
                        </View>
                      </View>
                    </Pressable>
                  );
                })}
              </ScrollView>
            )}
          </View>

          {/* 4. BRANDS: Section header ("Brands" + "All >") & Horizontal square logo tile strip */}
          <View style={styles.sectionBlock}>
            <View style={styles.sectionHeaderRow}>
              <Text style={[styles.sectionHeading, { color: theme.ink }]}>
                Brands
              </Text>
              <Pressable
                onPress={() => router.push('/catalog')}
                hitSlop={8}
                style={({ pressed }) => [
                  styles.sectionLinkBtn,
                  { opacity: pressed ? 0.6 : 1 },
                ]}>
                <Text
                  style={[styles.sectionLinkText, { color: theme.inkSecondary }]}>
                  All
                </Text>
                <ChevronRight
                  size={16}
                  color={theme.inkSecondary}
                  strokeWidth={1.8}
                />
              </Pressable>
            </View>

            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.brandScroll}>
              {brandsList.map((brand) => {
                const active =
                  selectedBrand?.toLowerCase() === brand.toLowerCase();
                return (
                  <Pressable
                    key={brand}
                    onPress={() =>
                      setSelectedBrand((prev) =>
                        prev?.toLowerCase() === brand.toLowerCase()
                          ? null
                          : brand,
                      )
                    }
                    style={({ pressed }) => [
                      styles.brandTile,
                      isDesktop && styles.brandTileDesktop,
                      {
                        backgroundColor: active
                          ? theme.ctaBg
                          : theme.surfaceSubtle,
                        opacity: pressed ? 0.84 : 1,
                      },
                    ]}>
                    <BrandMark
                      name={brand}
                      color={active ? theme.ctaText : theme.ink}
                    />
                  </Pressable>
                );
              })}

              <Pressable
                onPress={() => router.push('/catalog')}
                accessibilityLabel="Browse all brands"
                style={({ pressed }) => [
                  styles.brandMoreTile,
                  isDesktop && styles.brandMoreTileDesktop,
                  {
                    backgroundColor: theme.surfaceSubtle,
                    opacity: pressed ? 0.8 : 1,
                  },
                ]}>
                <ChevronRight size={20} color={theme.ink} strokeWidth={1.8} />
              </Pressable>
            </ScrollView>
          </View>
        </View>
      </ScrollView>

      {/* Product Detail & Offer Comparison Modal Sheet */}
      <Modal
        visible={activeCompared !== null}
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
            {activeCompared ? (
              <>
                <View style={styles.modalTopRow}>
                  <View style={styles.modalHeaderLeft}>
                    <Text
                      style={[
                        styles.modalBrand,
                        { color: theme.inkSecondary },
                      ]}>
                      {activeCompared.product.brand ||
                        activeCompared.product.category ||
                        'Product'}
                    </Text>
                    <Text style={[styles.modalTitle, { color: theme.ink }]}>
                      {activeCompared.product.name}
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

                {activeCompared.product.description ? (
                  <Text
                    style={[
                      styles.modalDesc,
                      { color: theme.inkSecondary },
                    ]}>
                    {activeCompared.product.description}
                  </Text>
                ) : null}

                <View style={styles.modalOffersList}>
                  {activeCompared.offers.length === 0 ? (
                    <Text
                      style={[styles.mutedCopy, { color: theme.inkSecondary }]}>
                      No competing retail offers tracked for this product yet.
                    </Text>
                  ) : (
                    activeCompared.offers.map((offer, idx) => {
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
                                ? theme.ink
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
                                styles.searchMatchStore,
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
                      wishlistByProduct.has(activeCompared.product.id)
                        ? 'Saved in Wishlist'
                        : 'Save to Wishlist'
                    }
                    variant="secondary"
                    icon={
                      <Heart
                        size={14}
                        color={theme.ink}
                        fill={
                          wishlistByProduct.has(activeCompared.product.id)
                            ? theme.ink
                            : 'transparent'
                        }
                        strokeWidth={1.8}
                      />
                    }
                    onPress={() =>
                      void handleToggleWishlist(activeCompared.product.id)
                    }
                  />
                  <Button
                    label="Offers & Landed Cost"
                    onPress={() => {
                      const productId = activeCompared.product.id;
                      setActiveProductId(null);
                      router.push({ pathname: '/catalog', params: { product: productId } });
                    }}
                  />
                </View>
              </>
            ) : null}
          </Pressable>
        </Pressable>
      </Modal>
    </SafeAreaView>
  );
}

/**
 * Minimalist typographic brand emblems inside the rounded square brand tiles
 */
function BrandMark({ name, color }: { name: string; color: string }) {
  const lower = name.trim().toLowerCase();
  if (lower === 'sony') {
    return (
      <Text
        style={[
          styles.brandMarkSerif,
          { color, letterSpacing: 2.2, fontSize: 15 },
        ]}>
        SONY
      </Text>
    );
  }
  if (lower === 'logitech') {
    return (
      <Text
        style={[
          styles.brandMarkSans,
          { color, fontSize: 13, fontWeight: '800', letterSpacing: -0.5 },
        ]}>
        logi
      </Text>
    );
  }
  if (lower === 'lg') {
    return (
      <View style={[styles.lgEmblem, { borderColor: color }]}>
        <Text
          style={[
            styles.brandMarkSans,
            { color, fontSize: 13, fontWeight: '800', letterSpacing: 0.4 },
          ]}>
          LG
        </Text>
      </View>
    );
  }
  return (
    <Text
      numberOfLines={2}
      style={[
        styles.brandMarkSans,
        {
          color,
          fontSize: name.length > 7 ? 10 : 12,
          fontWeight: '800',
          textAlign: 'center',
          letterSpacing: 0.4,
        },
      ]}>
      {name.toUpperCase()}
    </Text>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    width: '100%',
  },
  scroll: {
    flex: 1,
    width: '100%',
  },
  scrollContent: {
    width: '100%',
    paddingHorizontal: Spacing.three,
    paddingTop: Spacing.two + 6,
    paddingBottom: Platform.OS === 'web' ? 128 : BottomTabInset + Spacing.four,
    alignItems: 'center',
  },
  desktopPad: {
    paddingHorizontal: Spacing.five,
    paddingTop: Spacing.four + 4,
    paddingBottom: 128,
  },
  container: {
    width: '100%',
    gap: Spacing.four - 2,
  },

  /* 1. Header */
  topHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.two,
  },
  brandStack: {
    gap: 2,
  },
  brandWordmarkRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
  },
  brandTitle: {
    fontSize: 30,
    lineHeight: 34,
    fontWeight: '800',
    letterSpacing: -1,
    fontFamily: Fonts.sans,
  },
  brandRegMark: {
    fontSize: 12,
    fontWeight: '700',
    marginTop: 4,
    marginLeft: 2,
    fontFamily: Fonts.sans,
  },
  brandSubtitle: {
    fontSize: 13.5,
    fontWeight: '400',
    letterSpacing: -0.1,
    fontFamily: Fonts.sans,
  },
  headerActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  iconCircle: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  notifBadge: {
    position: 'absolute',
    top: 4,
    right: 2,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    paddingHorizontal: 4,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#E5484D',
    borderWidth: 1.5,
    borderColor: '#FFFFFF',
  },
  notifBadgeText: {
    color: '#FFFFFF',
    fontSize: 10,
    lineHeight: 12,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },

  /* Inline Drawers (Search & Alerts) */
  inlineDrawer: {
    borderRadius: Radii.lg,
    borderWidth: 1,
    padding: 14,
    gap: 12,
  },
  drawerModeRow: {
    flexDirection: 'row',
    gap: 8,
  },
  modeChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: Radii.pill,
  },
  modeChipLabel: {
    fontSize: 12.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  searchInputBar: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: Radii.pill,
    paddingLeft: 14,
    paddingRight: 5,
    paddingVertical: 5,
    gap: 8,
  },
  searchInput: {
    flex: 1,
    minWidth: 0,
    fontSize: 14,
    paddingVertical: 6,
    fontFamily: Fonts.sans,
  },
  searchMatches: {
    gap: 2,
  },
  searchMatchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    paddingVertical: 10,
    borderTopWidth: 1,
  },
  searchMatchLeft: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  searchMatchTitle: {
    fontSize: 13.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  searchMatchStore: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  searchMatchPrice: {
    fontSize: 13.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  alertsTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
    flexWrap: 'wrap',
  },
  alertsTitleWrap: {
    gap: 2,
  },
  alertsTitle: {
    fontSize: 15,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  alertsActionsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  mutedCopy: {
    fontSize: 13,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },

  /* 2. Category Showcase Cards */
  categoryScroll: {
    gap: 12,
    paddingRight: 4,
  },
  categoryCard: {
    borderRadius: 22,
    overflow: 'hidden',
    position: 'relative',
    backgroundColor: '#2E1C66',
  },
  categoryImg: {
    width: '100%',
    height: '100%',
  },
  categoryScrim: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    height: '65%',
  },
  categoryOverlay: {
    position: 'absolute',
    left: 14,
    right: 12,
    bottom: 14,
    flexDirection: 'row',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: 8,
  },
  categoryTextCol: {
    flex: 1,
    gap: 2,
  },
  categoryTitle: {
    fontSize: 18,
    fontWeight: '700',
    letterSpacing: -0.35,
    color: '#FFFFFF',
    fontFamily: Fonts.sans,
  },
  categoryCount: {
    fontSize: 12,
    fontWeight: '400',
    color: 'rgba(255, 255, 255, 0.8)',
    fontFamily: Fonts.sans,
  },
  categoryArrowCircle: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: 'rgba(245, 242, 255, 0.9)',
    alignItems: 'center',
    justifyContent: 'center',
  },

  /* 3. Section Headers & New In */
  sectionBlock: {
    gap: 14,
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  sectionTitleGroup: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  sectionHeading: {
    fontSize: 21,
    fontWeight: '700',
    letterSpacing: -0.45,
    fontFamily: Fonts.sans,
  },
  activeFilterChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radii.pill,
  },
  activeFilterText: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  sectionLinkBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 2,
  },
  sectionLinkText: {
    fontSize: 14,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  productScroll: {
    gap: 12,
    paddingRight: 4,
  },
  productCard: {
    gap: 9,
  },
  productImgBox: {
    width: '100%',
    borderRadius: 18,
    overflow: 'hidden',
    position: 'relative',
  },
  productImg: {
    width: '100%',
    height: '100%',
  },
  heartFloating: {
    position: 'absolute',
    top: 10,
    right: 10,
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: 'rgba(245, 242, 255, 0.88)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  productMeta: {
    gap: 2,
    paddingHorizontal: 2,
  },
  productBrand: {
    fontSize: 14,
    fontWeight: '700',
    letterSpacing: -0.2,
    fontFamily: Fonts.sans,
  },
  productModel: {
    fontSize: 12.5,
    fontWeight: '400',
    fontFamily: Fonts.sans,
  },
  priceLine: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: 4,
  },
  priceCurrent: {
    fontSize: 13.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  priceStrike: {
    fontSize: 12,
    fontWeight: '500',
    textDecorationLine: 'line-through',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  discountPill: {
    paddingHorizontal: 7,
    paddingVertical: 2.5,
    borderRadius: Radii.pill,
  },
  discountText: {
    fontSize: 11,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  emptyInline: {
    borderRadius: 20,
    borderWidth: 1,
    padding: 20,
    alignItems: 'flex-start',
    gap: 8,
  },
  emptyInlineTitle: {
    fontSize: 15,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },

  /* 4. Brands Strip */
  brandScroll: {
    gap: 10,
    paddingRight: 4,
  },
  brandTile: {
    width: 76,
    height: 76,
    borderRadius: 18,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 8,
  },
  brandTileDesktop: {
    width: 92,
    height: 84,
  },
  brandMoreTile: {
    width: 56,
    height: 76,
    borderRadius: 18,
    alignItems: 'center',
    justifyContent: 'center',
  },
  brandMoreTileDesktop: {
    width: 68,
    height: 84,
  },
  brandMarkSerif: {
    fontWeight: '700',
    fontFamily: Fonts.serif,
  },
  brandMarkSans: {
    fontFamily: Fonts.sans,
  },
  lgEmblem: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 1.8,
    alignItems: 'center',
    justifyContent: 'center',
  },

  /* Product Offer Comparison Modal */
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(24, 13, 56, 0.46)',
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
  modalHeaderLeft: {
    flex: 1,
    gap: 2,
  },
  modalBrand: {
    fontSize: 12.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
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
  modalDesc: {
    fontSize: 13.5,
    lineHeight: 20,
    fontFamily: Fonts.sans,
  },
  modalOffersList: {
    gap: 8,
  },
  modalOfferRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    padding: 13,
    borderRadius: 16,
    borderWidth: 1,
  },
  modalOfferLeft: {
    flex: 1,
    minWidth: 0,
    gap: 3,
  },
  modalStoreRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    flexWrap: 'wrap',
  },
  modalStoreName: {
    fontSize: 14,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  modalOfferRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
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
