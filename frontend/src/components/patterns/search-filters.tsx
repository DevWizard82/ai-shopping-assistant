import { Image, type ImageSource } from 'expo-image';
import {
  ArrowUpDown,
  ChevronLeft,
  Clock,
  Heart,
  Search,
  SearchX,
  SlidersHorizontal,
  Star,
  TrendingUp,
  Truck,
  X,
} from 'lucide-react-native';
import React, {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentRef,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from 'react';
import {
  Platform,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  useWindowDimensions,
  type LayoutChangeEvent,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import Animated, {
  Easing,
  FadeIn,
  FadeInDown,
  FadeOut,
  FadeOutLeft,
  LinearTransition,
  ZoomIn,
  ZoomOut,
  cancelAnimation,
  interpolate,
  interpolateColor,
  useAnimatedRef,
  useAnimatedScrollHandler,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Colors, Fonts } from '@/constants/theme';
import { useColorScheme } from '@/hooks/use-color-scheme';
import { storage } from '@/lib/storage';
import { AnimatedThemeToggler } from '@/components/ui/animated-theme-toggler';

// ─── Brand & Helpers ────────────────────────────────────────────────────────

const APP_NAME = 'ShopAI';
const STORAGE_RECENTS_KEY = 'aisa_recent_searches';

function tint(hex: string, alpha: number) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

// ─── Types ──────────────────────────────────────────────────────────────────

export type SearchProduct = {
  id: string;
  name: string;
  category: string;
  finish: string;
  price: number;
  was?: number;
  currency?: string;
  rating?: number;
  reviews?: number;
  freeShipping?: boolean;
  inStock: boolean;
  image: ImageSource | string;
  alt: string;
  tint: string;
  offerCount?: number;
};

export type SearchFiltersData = {
  /** Catalog products in default ("Relevance") order. */
  products: SearchProduct[];
  /** Category names in display order. */
  categories: string[];
  /** Product IDs currently saved to the shopper's wishlist. */
  saved: string[];
  /** Trending search terms tailored to the catalog. */
  trending?: string[];
  /** Optional initial query to prefill. */
  initialQuery?: string;
};

export type SearchFiltersActions = {
  openProduct?: (p: { id: string }) => void;
  toggleSaved?: (p: { id: string; saved: boolean }) => void | Promise<void>;
  back?: () => void;
};

type Props = {
  data: SearchFiltersData;
  on?: SearchFiltersActions;
  chrome?: { tabBar?: boolean };
};

// ─── Price Tiers, Sorts & Quick Filters ─────────────────────────────────────

const PRICES = [
  { key: 'low', label: 'Under 1,500 MAD', test: (n: number) => n < 1500 },
  {
    key: 'mid',
    label: '1,500 – 4,000',
    test: (n: number) => n >= 1500 && n <= 4000,
  },
  { key: 'high', label: '4,000+ MAD', test: (n: number) => n > 4000 },
] as const;
type PriceKey = (typeof PRICES)[number]['key'];

const SORTS = [
  { key: 'relevance', label: 'Relevance' },
  { key: 'low', label: 'Price: low to high' },
  { key: 'rated', label: 'Top rated' },
] as const;
type SortKey = (typeof SORTS)[number]['key'];

type Filters = {
  price: PriceKey | null;
  categories: string[];
  rating: number;
  sale: boolean;
  shipping: boolean;
  stock: boolean;
};

const NO_FILTERS: Filters = {
  price: null,
  categories: [],
  rating: 0,
  sale: false,
  shipping: false,
  stock: false,
};

type Quick = 'sale' | 'shipping' | 'rating' | 'stock';
const QUICK: { key: Quick; label: string }[] = [
  { key: 'sale', label: 'On sale' },
  { key: 'shipping', label: 'Free shipping' },
  { key: 'rating', label: '4 stars and up' },
  { key: 'stock', label: 'In stock' },
];

const DEFAULT_TRENDING = [
  'sony',
  'headphones',
  'logitech',
  'monitor',
  'audio',
  '4k',
];
const DEFAULT_RECENTS = ['sony xm5', 'logitech mouse', '4k monitor'];

const activeCount = (f: Filters) =>
  (f.price ? 1 : 0) +
  (f.categories.length ? 1 : 0) +
  (f.rating ? 1 : 0) +
  (f.sale ? 1 : 0) +
  (f.shipping ? 1 : 0) +
  (f.stock ? 1 : 0);

const quickOn = (f: Filters, key: Quick) =>
  key === 'rating' ? f.rating >= 4 : f[key];

const toggleQuick = (f: Filters, key: Quick): Filters =>
  key === 'rating'
    ? { ...f, rating: f.rating >= 4 ? 0 : 4 }
    : { ...f, [key]: !f[key] };

const wordsOf = (query: string) =>
  query.trim().toLowerCase().split(/\s+/).filter(Boolean);

function filterProducts(
  products: SearchProduct[],
  words: string[],
  f: Filters,
  sort: SortKey = 'relevance',
): SearchProduct[] {
  const price = PRICES.find((p) => p.key === f.price);
  const list = products.filter((p) => {
    const text = `${p.name} ${p.category} ${p.finish}`.toLowerCase();
    if (!words.every((w) => text.includes(w))) return false;
    if (price && !price.test(p.price)) return false;
    if (f.categories.length && !f.categories.includes(p.category)) return false;
    return (
      (f.rating === 0 || (p.rating !== undefined && p.rating >= f.rating)) &&
      (!f.sale || Boolean(p.was && p.was > p.price)) &&
      (!f.shipping || p.freeShipping === true) &&
      (!f.stock || p.inStock)
    );
  });
  if (sort === 'low') return list.sort((a, b) => a.price - b.price);
  if (sort === 'rated') {
    return list.sort(
      (a, b) =>
        (b.rating ?? -1) - (a.rating ?? -1) ||
        (b.reviews ?? 0) - (a.reviews ?? 0),
    );
  }
  const inName = (p: SearchProduct) =>
    words.every((w) => p.name.toLowerCase().includes(w)) ? 0 : 1;
  return list.sort((a, b) => inName(a) - inName(b));
}

function segments(text: string, words: string[]) {
  if (!words.length) return [{ text, hit: false }];
  const pattern = new RegExp(
    `(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`,
    'ig',
  );
  return text
    .split(pattern)
    .filter(Boolean)
    .map((part) => ({ text: part, hit: words.includes(part.toLowerCase()) }));
}

const formatPrice = (n: number, currency = 'MAD') => {
  const rounded = Math.round(n)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  const cur = currency.toUpperCase();
  if (cur === 'USD') return `$${rounded}`;
  if (cur === 'EUR') return `€${rounded}`;
  return `${rounded} ${cur}`;
};
const comma = (n: number) =>
  n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const plural = (n: number, word: string) =>
  `${n} ${word}${n === 1 ? '' : 's'}`;

// ─── Palette (Royal Violet Dark + Soft Lavender Light Inverse) ───────────────

const STAR = '#F59E0B';
const SPRING = { damping: 18, stiffness: 260, mass: 0.7 };
const TAP_SPRING = { damping: 18, stiffness: 260, mass: 0.7 };
const TABULAR = { fontVariant: ['tabular-nums' as const] };
const CHIPS_H = 50;
const THUMB = 88;
const MAX_COLUMN = 560;
const MOVE = LinearTransition.duration(300);

function usePalette() {
  const dark = useColorScheme() === 'dark';
  const t = dark ? Colors.dark : Colors.light;
  return {
    dark,
    bg: t.canvas,
    fg: t.ink,
    inverse: t.ctaText,
    ctaBg: t.ctaBg,
    ctaText: t.ctaText,
    muted: t.inkSecondary,
    faint: t.inkTertiary,
    chip: t.surfaceSubtle,
    line: t.border,
    accent: t.primary,
    onAccent: dark ? Colors.dark.ctaText : '#FFFFFF',
    wash: dark ? tint(t.primary, 0.24) : tint(t.primary, 0.13),
    sheet: t.surface,
    pill: t.surfaceSubtle,
    track: t.surfaceMuted,
    hairline: dark ? 'rgba(221,210,250,0.12)' : 'rgba(42,24,94,0.09)',
    scrim: dark ? 'rgba(9,5,20,0.72)' : 'rgba(28,16,59,0.42)',
  };
}
type Palette = ReturnType<typeof usePalette>;

const pop = (peak: number) =>
  withSequence(
    withTiming(peak, { duration: 140, easing: Easing.out(Easing.back(2.4)) }),
    withTiming(1, { duration: 190, easing: Easing.out(Easing.cubic) }),
  );

// ─── Shared Helpers ─────────────────────────────────────────────────────────

function useSynced<T>(value: T): [T, Dispatch<SetStateAction<T>>] {
  const [state, setState] = useState(value);
  const [prev, setPrev] = useState(value);
  if (prev !== value) {
    setPrev(value);
    setState(value);
  }
  return [state, setState];
}

function loadStoredRecents(): string[] {
  const raw = storage.getItem(STORAGE_RECENTS_KEY);
  if (!raw) return DEFAULT_RECENTS;
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return parsed.filter((x): x is string => typeof x === 'string').slice(0, 6);
    }
  } catch {
    // Ignore malformed storage
  }
  return DEFAULT_RECENTS;
}

function Tap({
  children,
  label,
  onPress,
  to = 0.92,
  role = 'button',
  disabled,
  hitSlop = 6,
  style,
  testID,
}: {
  children: ReactNode;
  label: string;
  onPress?: () => void;
  to?: number;
  role?: 'button' | 'link' | 'tab' | 'checkbox' | 'radio' | 'switch';
  disabled?: boolean;
  hitSlop?: number;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}) {
  const scale = useSharedValue(1);
  const pressed = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Pressable
      role={role}
      aria-label={label}
      aria-disabled={disabled || undefined}
      disabled={disabled}
      onPress={onPress}
      hitSlop={hitSlop}
      onPressIn={() => {
        scale.value = withSpring(to, TAP_SPRING);
      }}
      onPressOut={() => {
        scale.value = withSpring(1, TAP_SPRING);
      }}
      style={style}
      testID={testID}>
      <Animated.View style={pressed}>{children}</Animated.View>
    </Pressable>
  );
}

// ─── Photo Tile ─────────────────────────────────────────────────────────────

function Photo({
  image,
  alt,
  tintColor,
  size,
}: {
  image: ImageSource | string;
  alt: string;
  tintColor: string;
  size: number;
}) {
  const shown = useSharedValue(0);
  const pulse = useSharedValue(0.15);
  useEffect(() => {
    pulse.value = withRepeat(
      withSequence(
        withTiming(0.45, { duration: 700 }),
        withTiming(0.15, { duration: 700 }),
      ),
      -1,
    );
    return () => cancelAnimation(pulse);
  }, [pulse]);
  const imageStyle = useAnimatedStyle(() => ({ opacity: shown.value }));
  const placeholder = useAnimatedStyle(() => ({
    opacity: (1 - shown.value) * pulse.value,
  }));
  const source: ImageSource =
    typeof image === 'string' ? { uri: image } : image;

  return (
    <View
      style={[
        styles.photo,
        { width: size, height: size, backgroundColor: tintColor },
      ]}>
      <Animated.View
        style={[StyleSheet.absoluteFill, styles.photoPlaceholder, placeholder]}
      />
      <Animated.View style={[StyleSheet.absoluteFill, imageStyle]}>
        <Image
          source={source}
          accessibilityLabel={alt}
          contentFit="cover"
          style={{ width: size, height: size }}
          onLoad={() => {
            cancelAnimation(pulse);
            shown.value = withTiming(1, { duration: 280 });
          }}
        />
      </Animated.View>
    </View>
  );
}

// ─── Filter Badge & Pill ────────────────────────────────────────────────────

function FilterBadge({
  count,
  ring,
  color,
  ink,
}: {
  count: number;
  ring: string;
  color: string;
  ink: string;
}) {
  const scale = useSharedValue(1);
  const last = useRef(count);
  useEffect(() => {
    if (last.current === count) return;
    last.current = count;
    scale.value = pop(1.45);
  }, [count, scale]);
  const style = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Animated.View
      pointerEvents="none"
      entering={ZoomIn.duration(180)}
      exiting={ZoomOut.duration(140)}
      style={styles.countBadgeSlot}>
      <Animated.View
        style={[
          styles.countBadge,
          { backgroundColor: color, borderColor: ring },
          style,
        ]}>
        <Animated.Text
          key={count}
          entering={FadeInDown.duration(180)}
          style={[styles.countBadgeText, { color: ink }, TABULAR]}>
          {count}
        </Animated.Text>
      </Animated.View>
    </Animated.View>
  );
}

function Pill({
  label,
  selected,
  onPress,
  base,
  grow,
  stars,
  pal,
}: {
  label: string;
  selected: boolean;
  onPress: () => void;
  base: string;
  grow?: boolean;
  stars?: number;
  pal: Palette;
}) {
  const on = useSharedValue(selected ? 1 : 0);
  useEffect(() => {
    on.value = withTiming(selected ? 1 : 0, {
      duration: 220,
      easing: Easing.out(Easing.cubic),
    });
  }, [selected, on]);
  const fill = useAnimatedStyle(() => ({
    opacity: on.value,
    transform: [{ scale: 0.8 + on.value * 0.2 }],
  }));
  const text = useAnimatedStyle(() => ({
    color: interpolateColor(on.value, [0, 1], [pal.fg, pal.ctaText]),
  }));
  return (
    <Pressable
      role="checkbox"
      aria-checked={selected}
      aria-label={label}
      onPress={onPress}
      style={[
        styles.pill,
        { backgroundColor: base },
        grow ? styles.pillGrow : null,
      ]}>
      <Animated.View
        pointerEvents="none"
        style={[
          StyleSheet.absoluteFill,
          styles.pillFill,
          { backgroundColor: pal.ctaBg },
          fill,
        ]}
      />
      {stars ? (
        <>
          <Animated.Text style={[styles.pillLabel, TABULAR, text]}>
            {stars}
          </Animated.Text>
          <View>
            <Star size={13} color={STAR} fill={STAR} />
          </View>
          <Animated.Text style={[styles.pillLabel, text]}>and up</Animated.Text>
        </>
      ) : (
        <Animated.Text numberOfLines={1} style={[styles.pillLabel, text]}>
          {label}
        </Animated.Text>
      )}
    </Pressable>
  );
}

function SectionTitle({
  children,
  action,
  pal,
}: {
  children: ReactNode;
  action?: ReactNode;
  pal: Palette;
}) {
  return (
    <View style={styles.sectionTitle}>
      <Text style={[styles.sectionTitleText, { color: pal.fg }]}>
        {children}
      </Text>
      {action}
    </View>
  );
}

// ─── Search Field & Filter Button ───────────────────────────────────────────

function SearchField({
  value,
  onChange,
  onSubmit,
  onClear,
  clearable,
  inputRef,
  pal,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  onClear: () => void;
  clearable: boolean;
  inputRef: React.RefObject<ComponentRef<typeof TextInput> | null>;
  pal: Palette;
}) {
  const [focused, setFocused] = useState(false);
  const ring = useSharedValue(0);
  useEffect(() => {
    ring.value = withTiming(focused ? 1 : 0, { duration: 180 });
  }, [focused, ring]);
  const box = useAnimatedStyle(() => ({
    borderColor: interpolateColor(ring.value, [0, 1], [pal.chip, pal.accent]),
  }));
  return (
    <Animated.View
      style={[styles.searchField, { backgroundColor: pal.chip }, box]}>
      <Search
        size={18}
        color={focused || value ? pal.fg : pal.muted}
        strokeWidth={2.2}
      />
      <TextInput
        ref={inputRef}
        value={value}
        onChangeText={onChange}
        onSubmitEditing={onSubmit}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        placeholder={`Search ${APP_NAME}`}
        placeholderTextColor={pal.muted}
        selectionColor={pal.accent}
        aria-label="Search products"
        autoCapitalize="none"
        autoCorrect={false}
        returnKeyType="search"
        style={[
          styles.searchInput,
          { color: pal.fg },
          Platform.OS === 'web' ? ({ outlineStyle: 'none' } as object) : null,
        ]}
      />
      {clearable && (
        <Animated.View
          entering={ZoomIn.duration(160)}
          exiting={ZoomOut.duration(120)}>
          <Pressable
            role="button"
            aria-label="Clear search"
            hitSlop={8}
            onPress={() => {
              onClear();
              inputRef.current?.focus();
            }}
            style={[styles.clearButton, { backgroundColor: pal.faint }]}>
            <X size={14} color={pal.chip} strokeWidth={3} />
          </Pressable>
        </Animated.View>
      )}
    </Animated.View>
  );
}

function FilterButton({
  count,
  open,
  onPress,
  pal,
}: {
  count: number;
  open: boolean;
  onPress: () => void;
  pal: Palette;
}) {
  const scale = useSharedValue(1);
  const style = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Pressable
      role="button"
      aria-label={count ? `Filters, ${count} active` : 'Filters'}
      aria-expanded={open}
      onPress={onPress}
      onPressIn={() => {
        scale.value = withSpring(0.92, SPRING);
      }}
      onPressOut={() => {
        scale.value = withSpring(1, SPRING);
      }}>
      <Animated.View
        style={[
          styles.filterButton,
          { backgroundColor: count ? pal.ctaBg : pal.chip },
          style,
        ]}>
        <SlidersHorizontal
          size={19}
          color={count ? pal.ctaText : pal.fg}
          strokeWidth={2.2}
        />
        {count > 0 && (
          <FilterBadge
            count={count}
            ring={pal.bg}
            color={pal.accent}
            ink={pal.onAccent}
          />
        )}
      </Animated.View>
    </Pressable>
  );
}

// ─── Discover (Recent Searches, Trending, Categories) ───────────────────────

function RecentRow({
  term,
  onPick,
  onRemove,
  pal,
}: {
  term: string;
  onPick: () => void;
  onRemove: () => void;
  pal: Palette;
}) {
  return (
    <View style={styles.recentRow}>
      <Pressable
        role="button"
        aria-label={`Search for ${term}`}
        onPress={onPick}
        style={styles.recentPick}>
        <View style={[styles.recentIcon, { backgroundColor: pal.chip }]}>
          <Clock size={16} color={pal.muted} strokeWidth={2.1} />
        </View>
        <Text numberOfLines={1} style={[styles.recentTerm, { color: pal.fg }]}>
          {term}
        </Text>
      </Pressable>
      <Pressable
        role="button"
        aria-label={`Remove ${term} from recent searches`}
        hitSlop={8}
        onPress={onRemove}
        style={styles.recentRemove}>
        <X size={17} color={pal.faint} strokeWidth={2.3} />
      </Pressable>
    </View>
  );
}

function Discover({
  products,
  categories,
  trending,
  recents,
  columnWidth,
  onPick,
  onRemove,
  onClearAll,
  pal,
}: {
  products: SearchProduct[];
  categories: string[];
  trending: string[];
  recents: string[];
  columnWidth: number;
  onPick: (term: string) => void;
  onRemove: (term: string) => void;
  onClearAll: () => void;
  pal: Palette;
}) {
  const tile = Math.max(140, Math.floor((columnWidth - 40 - 12) / 2));
  const shelves = categories.filter((category) =>
    products.some((p) => p.category === category),
  );
  return (
    <Animated.View entering={FadeIn.duration(240)} style={styles.discover}>
      {recents.length > 0 && (
        <Animated.View exiting={FadeOut.duration(160)}>
          <SectionTitle
            pal={pal}
            action={
              <Pressable
                role="button"
                aria-label="Clear all recent searches"
                hitSlop={10}
                onPress={onClearAll}>
                <Text style={[styles.clearAll, { color: pal.muted }]}>
                  Clear all
                </Text>
              </Pressable>
            }>
            Recent searches
          </SectionTitle>
        </Animated.View>
      )}
      {recents.map((term) => (
        <Animated.View
          key={term}
          layout={MOVE}
          entering={FadeIn.duration(220)}
          exiting={FadeOutLeft.duration(220)}>
          <RecentRow
            term={term}
            onPick={() => onPick(term)}
            onRemove={() => onRemove(term)}
            pal={pal}
          />
        </Animated.View>
      ))}

      <Animated.View
        layout={MOVE}
        style={{ marginTop: recents.length ? 18 : 0 }}>
        <SectionTitle
          pal={pal}
          action={
            <TrendingUp size={18} color={pal.accent} strokeWidth={2.4} />
          }>
          Trending
        </SectionTitle>
        <View style={styles.trending}>
          {trending.map((term) => (
            <Tap
              key={term}
              label={`Search for ${term}`}
              onPress={() => onPick(term)}
              to={0.94}>
              <View style={[styles.trendChip, { backgroundColor: pal.chip }]}>
                <Text style={[styles.chipLabel, { color: pal.fg }]}>
                  {term}
                </Text>
              </View>
            </Tap>
          ))}
        </View>

        {shelves.length > 0 && (
          <View style={styles.categorySection}>
            <SectionTitle pal={pal}>Shop by category</SectionTitle>
            <View style={styles.categoryGrid}>
              {shelves.map((category) => {
                const items = products.filter((p) => p.category === category);
                return (
                  <Tap
                    key={category}
                    label={`${category}, ${plural(items.length, 'item')}`}
                    onPress={() => onPick(category.toLowerCase())}
                    to={0.96}>
                    <View
                      style={[
                        styles.categoryTile,
                        { width: tile, backgroundColor: pal.chip },
                      ]}>
                      <View style={styles.categoryPhoto}>
                        <Photo
                          image={items[0].image}
                          alt={items[0].alt}
                          tintColor={items[0].tint}
                          size={52}
                        />
                      </View>
                      <View style={styles.fill}>
                        <Text
                          numberOfLines={1}
                          style={[styles.categoryName, { color: pal.fg }]}>
                          {category}
                        </Text>
                        <Text
                          style={[
                            styles.categoryCount,
                            { color: pal.muted },
                            TABULAR,
                          ]}>
                          {plural(items.length, 'item')}
                        </Text>
                      </View>
                    </View>
                  </Tap>
                );
              })}
            </View>
          </View>
        )}
      </Animated.View>
    </Animated.View>
  );
}

// ─── Result Row ─────────────────────────────────────────────────────────────

function SaveButton({
  saved,
  onPress,
  name,
  pal,
}: {
  saved: boolean;
  onPress: () => void;
  name: string;
  pal: Palette;
}) {
  const scale = useSharedValue(1);
  const style = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Pressable
      role="button"
      aria-label={saved ? `Remove ${name} from saved` : `Save ${name}`}
      aria-pressed={saved}
      hitSlop={6}
      onPress={() => {
        scale.value = pop(1.4);
        onPress();
      }}
      style={styles.saveButton}>
      <Animated.View style={style}>
        <Heart
          size={20}
          color={saved ? pal.accent : pal.faint}
          fill={saved ? pal.accent : 'transparent'}
          strokeWidth={2.1}
        />
      </Animated.View>
    </Pressable>
  );
}

function ResultRow({
  product,
  words,
  saved,
  onOpen,
  onSave,
  pal,
}: {
  product: SearchProduct;
  words: string[];
  saved: boolean;
  onOpen: () => void;
  onSave: () => void;
  pal: Palette;
}) {
  const scale = useSharedValue(1);
  const press = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  const off =
    product.was && product.was > product.price
      ? Math.round((1 - product.price / product.was) * 100)
      : 0;
  return (
    <View>
      <Animated.View style={press}>
        <Pressable
          role="link"
          aria-label={`${product.name}, ${product.finish}, ${formatPrice(product.price, product.currency)}${product.inStock ? '' : ', sold out'}`}
          onPress={onOpen}
          testID="openProduct"
          onPressIn={() => {
            scale.value = withSpring(0.975, SPRING);
          }}
          onPressOut={() => {
            scale.value = withSpring(1, SPRING);
          }}
          style={styles.resultRow}>
          <View style={styles.resultPhoto}>
            <Photo
              image={product.image}
              alt={product.alt}
              tintColor={product.tint}
              size={THUMB}
            />
            {!product.inStock && (
              <View
                pointerEvents="none"
                style={[
                  StyleSheet.absoluteFill,
                  styles.soldOutVeil,
                  { backgroundColor: pal.bg },
                ]}
              />
            )}
            <View
              pointerEvents="none"
              style={[
                StyleSheet.absoluteFill,
                styles.resultHairline,
                { borderColor: pal.hairline },
              ]}
            />
          </View>

          <View style={styles.fill}>
            <Text
              numberOfLines={1}
              style={[styles.resultName, { color: pal.fg }]}>
              {segments(product.name, words).map((part, i) =>
                part.hit ? (
                  <Text
                    key={i}
                    style={[styles.resultHit, { backgroundColor: pal.wash }]}>
                    {part.text}
                  </Text>
                ) : (
                  part.text
                ),
              )}
            </Text>
            <Text
              numberOfLines={1}
              style={[styles.resultMeta, { color: pal.muted }]}>
              {product.category} · {product.finish}
            </Text>
            {product.rating !== undefined || product.freeShipping ? (
              <View style={styles.resultRating}>
                {product.rating !== undefined ? (
                  <>
                    <Star size={13} color={STAR} fill={STAR} />
                    <Text
                      style={[styles.ratingValue, { color: pal.fg }, TABULAR]}>
                      {product.rating.toFixed(1)}
                    </Text>
                    {product.reviews !== undefined ? (
                      <Text
                        style={[styles.ratingCount, { color: pal.muted }, TABULAR]}>
                        ({comma(product.reviews)})
                      </Text>
                    ) : null}
                  </>
                ) : null}
                {product.freeShipping ? (
                  <View style={styles.shipping}>
                    <Truck size={13} color={pal.muted} strokeWidth={2.1} />
                    <Text style={[styles.ratingCount, { color: pal.muted }]}>
                      Free shipping
                    </Text>
                  </View>
                ) : null}
              </View>
            ) : null}
            <View style={styles.priceRow}>
              <Text
                style={[
                  styles.price,
                  { color: off ? pal.accent : pal.fg },
                  TABULAR,
                ]}>
                {formatPrice(product.price, product.currency)}
              </Text>
              {product.was && product.was > product.price ? (
                <Text style={[styles.was, { color: pal.faint }, TABULAR]}>
                  {formatPrice(product.was, product.currency)}
                </Text>
              ) : null}
              {off > 0 ? (
                <View style={[styles.offTag, { backgroundColor: pal.wash }]}>
                  <Text
                    style={[styles.offText, { color: pal.accent }, TABULAR]}>
                    −{off}%
                  </Text>
                </View>
              ) : null}
              <View style={styles.fill} />
              {!product.inStock && (
                <View style={[styles.soldOut, { backgroundColor: pal.chip }]}>
                  <Text style={[styles.soldOutText, { color: pal.muted }]}>
                    Sold out
                  </Text>
                </View>
              )}
            </View>
          </View>
        </Pressable>
      </Animated.View>
      <SaveButton
        saved={saved}
        onPress={onSave}
        name={product.name}
        pal={pal}
      />
    </View>
  );
}

// ─── Empty State ────────────────────────────────────────────────────────────

function NoResults({
  term,
  hidden,
  trending,
  onClearFilters,
  onClearSearch,
  onPick,
  pal,
}: {
  term: string;
  hidden: number;
  trending: string[];
  onClearFilters: () => void;
  onClearSearch: () => void;
  onPick: (term: string) => void;
  pal: Palette;
}) {
  const ideas = trending.filter((t) => t !== term).slice(0, 3);
  const filtered = hidden > 0;
  return (
    <Animated.View
      entering={FadeIn.delay(160).duration(260)}
      exiting={FadeOut.duration(100)}
      style={styles.empty}>
      <View style={[styles.emptyIcon, { backgroundColor: pal.chip }]}>
        <SearchX size={29} color={pal.muted} />
      </View>
      <Text numberOfLines={2} style={[styles.emptyTitle, { color: pal.fg }]}>
        {term ? `No results for “${term}”` : 'Nothing matches these filters'}
      </Text>
      <Text style={[styles.emptyBody, { color: pal.muted }]}>
        {filtered
          ? `${plural(hidden, 'item')} ${hidden === 1 ? 'matches' : 'match'} without your filters.`
          : 'Check the spelling, or try one of these.'}
      </Text>

      {filtered ? (
        <View style={styles.emptyAction}>
          <Tap label="Clear filters" onPress={onClearFilters} to={0.96}>
            <View
              style={[styles.clearFilters, { backgroundColor: pal.ctaBg }]}>
              <Text style={[styles.emptyLink, { color: pal.ctaText }]}>
                Clear filters
              </Text>
            </View>
          </Tap>
        </View>
      ) : (
        <Pressable
          role="button"
          aria-label="Clear search"
          hitSlop={10}
          onPress={onClearSearch}
          style={styles.clearSearch}>
          <Text style={[styles.emptyLink, { color: pal.accent }]}>
            Clear search
          </Text>
        </Pressable>
      )}

      <View style={styles.ideas}>
        {ideas.map((idea) => (
          <Tap
            key={idea}
            label={`Search for ${idea}`}
            onPress={() => onPick(idea)}
            to={0.94}>
            <View style={[styles.ideaChip, { backgroundColor: pal.chip }]}>
              <Search size={14} color={pal.muted} strokeWidth={2.4} />
              <Text style={[styles.chipLabel, { color: pal.fg }]}>{idea}</Text>
            </View>
          </Tap>
        ))}
      </View>
    </Animated.View>
  );
}

// ─── Filter Sheet ───────────────────────────────────────────────────────────

function Toggle({
  label,
  hint,
  on,
  onPress,
  pal,
}: {
  label: string;
  hint: string;
  on: boolean;
  onPress: () => void;
  pal: Palette;
}) {
  const t = useSharedValue(on ? 1 : 0);
  useEffect(() => {
    t.value = withTiming(on ? 1 : 0, {
      duration: 200,
      easing: Easing.out(Easing.cubic),
    });
  }, [on, t]);
  const track = useAnimatedStyle(() => ({
    backgroundColor: interpolateColor(t.value, [0, 1], [pal.track, pal.ctaBg]),
  }));
  const thumb = useAnimatedStyle(() => ({
    transform: [{ translateX: t.value * 20 }],
    backgroundColor: interpolateColor(
      t.value,
      [0, 1],
      ['#FFFFFF', pal.ctaText],
    ),
  }));
  return (
    <Pressable
      role="switch"
      aria-checked={on}
      aria-label={label}
      onPress={onPress}
      style={styles.toggle}>
      <View style={styles.fill}>
        <Text style={[styles.toggleLabel, { color: pal.fg }]}>{label}</Text>
        <Text style={[styles.toggleHint, { color: pal.muted }]}>{hint}</Text>
      </View>
      <Animated.View style={[styles.toggleTrack, track]}>
        <Animated.View style={[styles.toggleThumb, thumb]} />
      </Animated.View>
    </Pressable>
  );
}

function RatingStar({
  value,
  filled,
  selected,
  onPress,
  pal,
}: {
  value: number;
  filled: boolean;
  selected: boolean;
  onPress: () => void;
  pal: Palette;
}) {
  const scale = useSharedValue(1);
  const was = useRef(filled);
  useEffect(() => {
    if (was.current === filled) return;
    was.current = filled;
    if (filled) scale.value = pop(1.3);
  }, [filled, scale]);
  const style = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));
  return (
    <Pressable
      role="radio"
      aria-checked={selected}
      aria-label={`${plural(value, 'star')} and up`}
      hitSlop={4}
      onPress={onPress}>
      <Animated.View style={style}>
        <Star
          size={32}
          color={filled ? STAR : pal.track}
          fill={filled ? STAR : 'transparent'}
          strokeWidth={1.8}
        />
      </Animated.View>
    </Pressable>
  );
}

function SheetSection({
  title,
  hint,
  children,
  pal,
}: {
  title: string;
  hint?: string;
  children: ReactNode;
  pal: Palette;
}) {
  return (
    <View style={styles.sheetSection}>
      <View style={styles.sheetSectionHead}>
        <Text style={[styles.sheetSectionTitle, { color: pal.fg }]}>
          {title}
        </Text>
        {hint ? (
          <Animated.Text
            key={hint}
            entering={FadeIn.duration(180)}
            style={[styles.sheetSectionHint, { color: pal.muted }]}>
            {hint}
          </Animated.Text>
        ) : null}
      </View>
      {children}
    </View>
  );
}

function FilterSheet({
  open,
  applied,
  products,
  categories,
  words,
  onApply,
  onClose,
  pal,
}: {
  open: boolean;
  applied: Filters;
  products: SearchProduct[];
  categories: string[];
  words: string[];
  onApply: (f: Filters) => void;
  onClose: () => void;
  pal: Palette;
}) {
  const insets = useSafeAreaInsets();
  const { height: screen } = useWindowDimensions();
  const [mounted, setMounted] = useState(false);
  const [draft, setDraft] = useState(applied);
  const [sheetH, setSheetH] = useState(660);
  const t = useSharedValue(0);
  const latest = useRef(applied);
  latest.current = applied;

  useEffect(() => {
    if (open) {
      setDraft(latest.current);
      setMounted(true);
      t.value = withTiming(1, {
        duration: 340,
        easing: Easing.out(Easing.cubic),
      });
      return;
    }
    t.value = withTiming(0, {
      duration: 220,
      easing: Easing.in(Easing.cubic),
    });
    const id = setTimeout(() => setMounted(false), 240);
    return () => clearTimeout(id);
  }, [open, t]);

  const backdrop = useAnimatedStyle(() => ({ opacity: t.value }));
  const slide = useAnimatedStyle(() => ({
    transform: [{ translateY: (1 - t.value) * sheetH }],
  }));

  const count = useMemo(
    () => filterProducts(products, words, draft).length,
    [products, words, draft],
  );
  const changes = activeCount(draft);
  const set = (patch: Partial<Filters>) =>
    setDraft((d) => ({ ...d, ...patch }));
  const toggleCategory = (c: string) =>
    setDraft((d) => ({
      ...d,
      categories: d.categories.includes(c)
        ? d.categories.filter((v) => v !== c)
        : [...d.categories, c],
    }));

  if (!mounted) return null;
  return (
    <Modal
      transparent
      visible={mounted}
      animationType="none"
      statusBarTranslucent
      onRequestClose={onClose}>
      <View style={[StyleSheet.absoluteFill, styles.sheetLayer]}>
      <Animated.View
        style={[
          StyleSheet.absoluteFill,
          { backgroundColor: pal.scrim },
          backdrop,
        ]}>
        <Pressable
          role="button"
          aria-label="Close filters"
          onPress={onClose}
          style={StyleSheet.absoluteFill}
        />
      </Animated.View>

      <Animated.View
        role="dialog"
        aria-label="Filters"
        onLayout={(e: LayoutChangeEvent) =>
          setSheetH(e.nativeEvent.layout.height)
        }
        style={[
          styles.sheet,
          {
            maxHeight: screen - insets.top - 16,
            backgroundColor: pal.sheet,
            paddingBottom: insets.bottom + 14,
          },
          slide,
        ]}>
        <View style={styles.grabberSlot}>
          <View style={[styles.grabber, { backgroundColor: pal.track }]} />
        </View>
        <View style={styles.sheetHeader}>
          <Text style={[styles.sheetTitle, { color: pal.fg }]}>Filters</Text>
          <Tap label="Close" onPress={onClose}>
            <View style={[styles.sheetClose, { backgroundColor: pal.pill }]}>
              <X size={17} color={pal.fg} strokeWidth={2.4} />
            </View>
          </Tap>
        </View>

        <ScrollView
          showsVerticalScrollIndicator={false}
          style={styles.sheetScroll}
          contentContainerStyle={styles.sheetContent}>
          <View style={styles.sheetBody}>
            <SheetSection title="Price (MAD)" pal={pal}>
              <View style={styles.priceRowPills}>
                {PRICES.map((p) => (
                  <Pill
                    key={p.key}
                    label={p.label}
                    selected={draft.price === p.key}
                    onPress={() =>
                      set({ price: draft.price === p.key ? null : p.key })
                    }
                    base={pal.pill}
                    grow
                    pal={pal}
                  />
                ))}
              </View>
            </SheetSection>

            {categories.length > 0 && (
              <SheetSection
                title="Category"
                hint={
                  draft.categories.length
                    ? `${draft.categories.length} selected`
                    : 'All'
                }
                pal={pal}>
                <View style={styles.categoryPills}>
                  {categories.map((c) => (
                    <Pill
                      key={c}
                      label={c}
                      selected={draft.categories.includes(c)}
                      onPress={() => toggleCategory(c)}
                      base={pal.pill}
                      pal={pal}
                    />
                  ))}
                </View>
              </SheetSection>
            )}

            <SheetSection
              title="Rating"
              hint={
                draft.rating
                  ? draft.rating === 5
                    ? '5 stars only'
                    : `${plural(draft.rating, 'star')} and up`
                  : 'Any rating'
              }
              pal={pal}>
              <View
                role="radiogroup"
                aria-label="Minimum rating"
                style={styles.stars}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <RatingStar
                    key={n}
                    value={n}
                    filled={n <= draft.rating}
                    selected={n === draft.rating}
                    onPress={() => set({ rating: draft.rating === n ? 0 : n })}
                    pal={pal}
                  />
                ))}
              </View>
            </SheetSection>

            <View style={[styles.toggles, { borderTopColor: pal.line }]}>
              <Toggle
                label="On sale"
                hint="Only items with savings across retailers"
                on={draft.sale}
                onPress={() => set({ sale: !draft.sale })}
                pal={pal}
              />
              <Toggle
                label="Free shipping"
                hint="Delivered at no extra cost"
                on={draft.shipping}
                onPress={() => set({ shipping: !draft.shipping })}
                pal={pal}
              />
              <Toggle
                label="In stock"
                hint="Hide items that are sold out"
                on={draft.stock}
                onPress={() => set({ stock: !draft.stock })}
                pal={pal}
              />
            </View>
          </View>
        </ScrollView>

        <View style={styles.sheetFooter}>
          <Tap
            label="Reset filters"
            onPress={() => setDraft(NO_FILTERS)}
            to={0.96}>
            <View
              style={[
                styles.reset,
                { backgroundColor: pal.pill, opacity: changes ? 1 : 0.5 },
              ]}>
              <Text style={[styles.resetLabel, { color: pal.fg }]}>Reset</Text>
            </View>
          </Tap>
          <View style={styles.fill}>
            <Tap
              label={
                count
                  ? `Show ${plural(count, 'result')}`
                  : 'No results, show anyway'
              }
              onPress={() => onApply(draft)}
              to={0.97}>
              <View
                style={[
                  styles.apply,
                  { backgroundColor: pal.ctaBg, opacity: count ? 1 : 0.55 },
                ]}>
                <Animated.Text
                  key={count}
                  entering={FadeInDown.duration(200)}
                  style={[styles.applyLabel, { color: pal.ctaText }, TABULAR]}>
                  {count ? `Show ${plural(count, 'result')}` : 'No results'}
                </Animated.Text>
              </View>
            </Tap>
          </View>
        </View>
      </Animated.View>
    </View>
    </Modal>
  );
}

// ─── Screen ─────────────────────────────────────────────────────────────────

export default function SearchFiltersScreen({ data, on = {} }: Props) {
  const pal = usePalette();
  const insets = useSafeAreaInsets();
  const { width: windowWidth } = useWindowDimensions();

  const columnWidth = Math.min(MAX_COLUMN, windowWidth || 390);
  const trending =
    data.trending && data.trending.length > 0
      ? data.trending
      : DEFAULT_TRENDING;

  const [query, setQuery] = useState(data.initialQuery ?? '');
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [sort, setSort] = useState(0);
  const [recents, setRecents] = useState<string[]>(() => loadStoredRecents());
  const [saved, setSaved] = useSynced(data.saved);
  const [browsing, setBrowsing] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const inputRef = useRef<ComponentRef<typeof TextInput>>(null);
  const listRef = useAnimatedRef<Animated.ScrollView>();

  const [settled, setSettled] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSettled(true), 1100);
    return () => clearTimeout(t);
  }, []);

  const term = query.trim().toLowerCase().replace(/\s+/g, ' ');
  const words = useMemo(() => wordsOf(term), [term]);
  const showResults = words.length > 0 || browsing;
  const results = useMemo(
    () => filterProducts(data.products, words, filters, SORTS[sort].key),
    [data.products, words, filters, sort],
  );
  const unfiltered = useMemo(
    () => filterProducts(data.products, words, NO_FILTERS).length,
    [data.products, words],
  );
  const active = activeCount(filters);

  useEffect(() => {
    listRef.current?.scrollTo({ y: 0, animated: false });
  }, [term, listRef]);

  const updateRecents = (updater: (prev: string[]) => string[]) => {
    setRecents((prev) => {
      const next = updater(prev);
      storage.setItem(STORAGE_RECENTS_KEY, JSON.stringify(next));
      return next;
    });
  };

  const remember = (text: string) => {
    const clean = text.trim().toLowerCase();
    if (clean) {
      updateRecents((r) => [clean, ...r.filter((v) => v !== clean)].slice(0, 5));
    }
  };
  const type = (text: string) => {
    setQuery(text);
    if (!text.trim()) setBrowsing(false);
  };
  const pick = (text: string) => {
    setQuery(text);
    remember(text);
  };
  const clearSearch = () => {
    setQuery('');
    setBrowsing(false);
  };
  const toggleSaved = (id: string) => {
    const was = saved.includes(id);
    setSaved((s) => (was ? s.filter((v) => v !== id) : [...s, id]));
    on.toggleSaved?.({ id, saved: !was });
  };

  const reveal = useSharedValue(showResults ? 1 : 0);
  useEffect(() => {
    reveal.value = withTiming(showResults ? 1 : 0, {
      duration: 240,
      easing: Easing.out(Easing.cubic),
    });
  }, [showResults, reveal]);
  const chips = useAnimatedStyle(() => ({
    height: reveal.value * CHIPS_H,
    opacity: reveal.value,
  }));

  const scrollY = useSharedValue(0);
  const onScroll = useAnimatedScrollHandler((e) => {
    scrollY.value = e.contentOffset.y;
  });
  const hairline = useAnimatedStyle(() => ({
    opacity: interpolate(scrollY.value, [0, 20], [0, 1], 'clamp'),
  }));

  return (
    <View style={[styles.screen, { backgroundColor: pal.bg }]}>
      {/* Sticky header, centered cleanly on tablets & web */}
      <View
        style={[
          styles.headerOuter,
          { paddingTop: insets.top + 10, backgroundColor: pal.bg },
        ]}>
        <View style={[styles.column, { maxWidth: MAX_COLUMN }]}>
          <View style={styles.header}>
            {on.back ? (
              <Tap label="Back" onPress={on.back} to={0.9}>
                <View style={[styles.iconSquare, { backgroundColor: pal.chip }]}>
                  <ChevronLeft size={21} color={pal.fg} strokeWidth={2.2} />
                </View>
              </Tap>
            ) : null}
            <SearchField
              value={query}
              onChange={type}
              onSubmit={() => remember(query)}
              onClear={clearSearch}
              clearable={query.length > 0 || browsing}
              inputRef={inputRef}
              pal={pal}
            />
            <FilterButton
              count={active}
              open={sheetOpen}
              onPress={() => setSheetOpen(true)}
              pal={pal}
            />
            <AnimatedThemeToggler
              width={44}
              height={48}
              borderRadius={16}
              iconSize={18}
              strokeWidth={2}
              backgroundColor={pal.chip}
              iconColor={pal.fg}
            />
          </View>
          <Animated.View
            pointerEvents={showResults ? 'auto' : 'none'}
            aria-hidden={!showResults}
            style={[styles.chips, chips]}>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              aria-label="Quick filters"
              contentContainerStyle={styles.chipsContent}>
              {QUICK.map((q) => (
                <Pill
                  key={q.key}
                  label={q.label}
                  stars={q.key === 'rating' ? 4 : undefined}
                  selected={quickOn(filters, q.key)}
                  onPress={() => setFilters((f) => toggleQuick(f, q.key))}
                  base={pal.chip}
                  pal={pal}
                />
              ))}
            </ScrollView>
          </Animated.View>
        </View>
        <Animated.View
          style={[styles.headerRule, { backgroundColor: pal.line }, hairline]}
        />
      </View>

      {/* Scrollable Discover / Results area, centered on wide viewports */}
      <Animated.ScrollView
        ref={listRef}
        onScroll={onScroll}
        scrollEventThrottle={16}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        style={styles.fill}
        contentContainerStyle={[
          styles.listContent,
          {
            paddingBottom:
              Platform.OS === 'web' ? 136 : insets.bottom + 112,
          },
        ]}>
        <View style={[styles.column, { maxWidth: MAX_COLUMN }]}>
          {showResults ? (
            <View key="results" style={styles.results}>
              <Animated.View
                entering={FadeIn.duration(240)}
                style={styles.resultsHead}>
                <View style={styles.resultsCount}>
                  <Animated.Text
                    key={results.length}
                    entering={FadeInDown.duration(200)}
                    style={[styles.resultsTotal, { color: pal.fg }, TABULAR]}>
                    {plural(results.length, 'result')}
                  </Animated.Text>
                  <Text
                    numberOfLines={1}
                    style={[styles.resultsFor, { color: pal.muted }]}>
                    {term ? `for “${term}”` : 'in all products'}
                  </Text>
                </View>
                {results.length > 0 && (
                  <Pressable
                    role="button"
                    aria-label={`Sort by ${SORTS[sort].label}. Tap to change.`}
                    hitSlop={10}
                    onPress={() => setSort((s) => (s + 1) % SORTS.length)}
                    style={styles.sort}>
                    <ArrowUpDown size={14} color={pal.fg} strokeWidth={2.4} />
                    <Animated.Text
                      key={sort}
                      entering={FadeInDown.duration(200)}
                      style={[styles.sortLabel, { color: pal.fg }]}>
                      {SORTS[sort].label}
                    </Animated.Text>
                  </Pressable>
                )}
              </Animated.View>

              {results.map((p, i) => (
                <Animated.View
                  key={p.id}
                  layout={MOVE}
                  entering={
                    settled
                      ? FadeIn.duration(260)
                      : FadeInDown.delay(100 + i * 60).duration(400)
                  }
                  exiting={FadeOut.duration(160)}>
                  <ResultRow
                    product={p}
                    words={words}
                    saved={saved.includes(p.id)}
                    onOpen={() => on.openProduct?.({ id: p.id })}
                    onSave={() => toggleSaved(p.id)}
                    pal={pal}
                  />
                </Animated.View>
              ))}

              {results.length === 0 && (
                <NoResults
                  term={term}
                  hidden={active ? unfiltered : 0}
                  trending={trending}
                  onClearFilters={() => setFilters(NO_FILTERS)}
                  onClearSearch={clearSearch}
                  onPick={pick}
                  pal={pal}
                />
              )}
            </View>
          ) : (
            <Discover
              key="discover"
              products={data.products}
              categories={data.categories}
              trending={trending}
              recents={recents}
              columnWidth={columnWidth}
              onPick={pick}
              onRemove={(t) =>
                updateRecents((r) => r.filter((v) => v !== t))
              }
              onClearAll={() => updateRecents(() => [])}
              pal={pal}
            />
          )}
        </View>
      </Animated.ScrollView>

      <FilterSheet
        open={sheetOpen}
        applied={filters}
        products={data.products}
        categories={data.categories}
        words={words}
        onClose={() => setSheetOpen(false)}
        onApply={(f) => {
          setFilters(f);
          if (!words.length) setBrowsing(activeCount(f) > 0);
          setSheetOpen(false);
        }}
        pal={pal}
      />
    </View>
  );
}

// ─── Styles ─────────────────────────────────────────────────────────────────

const styles = StyleSheet.create({
  screen: { flex: 1 },
  fill: { flex: 1 },
  headerOuter: { alignItems: 'center' },
  column: { width: '100%' },

  // Header
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 20,
    paddingBottom: 10,
  },
  chips: { overflow: 'hidden' },
  chipsContent: { paddingHorizontal: 20, gap: 8 },
  headerRule: { width: '100%', height: 1 },
  iconSquare: {
    width: 44,
    height: 48,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  searchField: {
    flex: 1,
    height: 48,
    borderRadius: 16,
    borderWidth: 1.5,
    flexDirection: 'row',
    alignItems: 'center',
    paddingLeft: 13,
    paddingRight: 9,
    gap: 9,
  },
  searchInput: {
    flex: 1,
    minWidth: 0,
    height: '100%',
    fontSize: 16,
    fontWeight: '500',
    paddingVertical: 0,
    fontFamily: Fonts.sans,
  },
  clearButton: {
    width: 26,
    height: 26,
    borderRadius: 13,
    alignItems: 'center',
    justifyContent: 'center',
  },
  filterButton: {
    width: 48,
    height: 48,
    borderRadius: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  countBadgeSlot: { position: 'absolute', top: -5, right: -5 },
  countBadge: {
    minWidth: 21,
    height: 21,
    borderRadius: 11,
    paddingHorizontal: 4,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  countBadgeText: {
    fontSize: 11,
    fontWeight: '800',
    lineHeight: 14,
    fontFamily: Fonts.sans,
  },

  // Pills and photos
  pill: {
    height: 38,
    paddingHorizontal: 14,
    borderRadius: 19,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
  },
  pillGrow: { flex: 1, paddingHorizontal: 6 },
  pillFill: { borderRadius: 19 },
  pillLabel: { fontSize: 13.5, fontWeight: '600', fontFamily: Fonts.sans },
  photo: { overflow: 'hidden' },
  photoPlaceholder: { backgroundColor: '#FFFFFF' },

  // Discover
  discover: { paddingHorizontal: 20, paddingTop: 10, paddingBottom: 24 },
  sectionTitle: {
    height: 30,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  sectionTitleText: {
    fontSize: 18,
    fontWeight: '700',
    letterSpacing: -0.4,
    fontFamily: Fonts.sans,
  },
  clearAll: { fontSize: 14, fontWeight: '600', fontFamily: Fonts.sans },
  recentRow: { height: 50, flexDirection: 'row', alignItems: 'center' },
  recentPick: {
    flex: 1,
    height: '100%',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  recentIcon: {
    width: 34,
    height: 34,
    borderRadius: 17,
    alignItems: 'center',
    justifyContent: 'center',
  },
  recentTerm: { flex: 1, fontSize: 16, fontFamily: Fonts.sans },
  recentRemove: {
    width: 34,
    height: 34,
    marginRight: -8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  trending: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 },
  trendChip: {
    height: 38,
    paddingHorizontal: 15,
    borderRadius: 19,
    justifyContent: 'center',
  },
  chipLabel: { fontSize: 14.5, fontWeight: '600', fontFamily: Fonts.sans },
  categorySection: { marginTop: 26 },
  categoryGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    marginTop: 10,
  },
  categoryTile: {
    padding: 8,
    borderRadius: 20,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 11,
  },
  categoryPhoto: { borderRadius: 14, overflow: 'hidden' },
  categoryName: {
    fontSize: 15,
    fontWeight: '600',
    letterSpacing: -0.2,
    fontFamily: Fonts.sans,
  },
  categoryCount: { fontSize: 12.5, marginTop: 1, fontFamily: Fonts.sans },

  // Results
  listContent: { flexGrow: 1, alignItems: 'center' },
  results: { paddingHorizontal: 20, paddingBottom: 20 },
  resultsHead: {
    height: 40,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  resultsCount: { flex: 1, flexDirection: 'row', alignItems: 'baseline', gap: 4 },
  resultsTotal: { fontSize: 14.5, fontWeight: '700', fontFamily: Fonts.sans },
  resultsFor: { flexShrink: 1, fontSize: 14.5, fontFamily: Fonts.sans },
  sort: { flexDirection: 'row', alignItems: 'center', gap: 5, height: 30 },
  sortLabel: { fontSize: 14, fontWeight: '600', fontFamily: Fonts.sans },
  resultRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    paddingVertical: 9,
  },
  resultPhoto: { borderRadius: 20, overflow: 'hidden' },
  soldOutVeil: { opacity: 0.5 },
  resultHairline: { borderRadius: 20, borderWidth: 1 },
  resultName: {
    fontSize: 16,
    fontWeight: '500',
    letterSpacing: -0.2,
    paddingRight: 30,
    fontFamily: Fonts.sans,
  },
  resultHit: { fontWeight: '800', borderRadius: 4 },
  resultMeta: {
    fontSize: 13.5,
    marginTop: 2,
    paddingRight: 30,
    fontFamily: Fonts.sans,
  },
  resultRating: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 7,
  },
  ratingValue: { fontSize: 13, fontWeight: '600', fontFamily: Fonts.sans },
  ratingCount: { fontSize: 13, fontFamily: Fonts.sans },
  shipping: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginLeft: 6,
  },
  priceRow: {
    height: 22,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    marginTop: 6,
  },
  price: {
    fontSize: 16.5,
    fontWeight: '700',
    letterSpacing: -0.3,
    fontFamily: Fonts.sans,
  },
  was: {
    fontSize: 13,
    textDecorationLine: 'line-through',
    fontFamily: Fonts.sans,
  },
  offTag: {
    height: 20,
    paddingHorizontal: 6,
    borderRadius: 6,
    justifyContent: 'center',
  },
  offText: { fontSize: 11.5, fontWeight: '700', fontFamily: Fonts.sans },
  soldOut: {
    height: 22,
    paddingHorizontal: 8,
    borderRadius: 11,
    justifyContent: 'center',
  },
  soldOutText: { fontSize: 11.5, fontWeight: '600', fontFamily: Fonts.sans },
  saveButton: {
    position: 'absolute',
    top: 5,
    right: -8,
    width: 36,
    height: 36,
    alignItems: 'center',
    justifyContent: 'center',
  },

  // Empty state
  empty: {
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingTop: 44,
    paddingBottom: 24,
  },
  emptyIcon: {
    width: 72,
    height: 72,
    borderRadius: 36,
    alignItems: 'center',
    justifyContent: 'center',
  },
  emptyTitle: {
    fontSize: 20,
    fontWeight: '700',
    letterSpacing: -0.4,
    textAlign: 'center',
    marginTop: 18,
    fontFamily: Fonts.sans,
  },
  emptyBody: {
    fontSize: 15,
    lineHeight: 21,
    textAlign: 'center',
    marginTop: 6,
    fontFamily: Fonts.sans,
  },
  emptyAction: { marginTop: 18 },
  clearFilters: {
    height: 46,
    paddingHorizontal: 22,
    borderRadius: 23,
    justifyContent: 'center',
  },
  emptyLink: { fontSize: 15, fontWeight: '700', fontFamily: Fonts.sans },
  clearSearch: { marginTop: 16 },
  ideas: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    gap: 8,
    marginTop: 26,
  },
  ideaChip: {
    height: 38,
    paddingLeft: 12,
    paddingRight: 15,
    borderRadius: 19,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },

  // Filter sheet (zIndex 60 sits above the Liquid Glass Tab Bar)
  sheetLayer: { zIndex: 60, alignItems: 'center' },
  sheet: {
    position: 'absolute',
    bottom: 0,
    width: '100%',
    maxWidth: MAX_COLUMN,
    borderTopLeftRadius: 30,
    borderTopRightRadius: 30,
  },
  grabberSlot: { alignItems: 'center', paddingTop: 9 },
  grabber: { width: 38, height: 5, borderRadius: 3 },
  sheetHeader: {
    height: 50,
    paddingHorizontal: 20,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  sheetTitle: {
    fontSize: 22,
    fontWeight: '800',
    letterSpacing: -0.7,
    fontFamily: Fonts.sans,
  },
  sheetClose: {
    width: 34,
    height: 34,
    borderRadius: 17,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sheetScroll: { flexShrink: 1 },
  sheetContent: { paddingHorizontal: 20, paddingBottom: 6 },
  sheetBody: { marginTop: -14 },
  sheetSection: { marginTop: 20 },
  sheetSectionHead: {
    flexDirection: 'row',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    marginBottom: 10,
  },
  sheetSectionTitle: {
    fontSize: 15,
    fontWeight: '700',
    letterSpacing: -0.2,
    fontFamily: Fonts.sans,
  },
  sheetSectionHint: { fontSize: 13.5, fontFamily: Fonts.sans },
  priceRowPills: { flexDirection: 'row', gap: 8 },
  categoryPills: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  stars: { flexDirection: 'row', gap: 10 },
  toggles: { marginTop: 14, borderTopWidth: 1, paddingTop: 4 },
  toggle: { height: 54, flexDirection: 'row', alignItems: 'center' },
  toggleLabel: { fontSize: 16, fontWeight: '500', fontFamily: Fonts.sans },
  toggleHint: { fontSize: 13, marginTop: 1, fontFamily: Fonts.sans },
  toggleTrack: { width: 50, height: 30, borderRadius: 15, padding: 3 },
  toggleThumb: {
    width: 24,
    height: 24,
    borderRadius: 12,
    shadowColor: '#1C103B',
    shadowOpacity: 0.2,
    shadowRadius: 3,
    shadowOffset: { width: 0, height: 1 },
  },
  sheetFooter: {
    flexDirection: 'row',
    gap: 10,
    paddingHorizontal: 20,
    paddingTop: 12,
  },
  reset: {
    height: 54,
    paddingHorizontal: 24,
    borderRadius: 18,
    justifyContent: 'center',
  },
  resetLabel: { fontSize: 16, fontWeight: '600', fontFamily: Fonts.sans },
  apply: {
    height: 54,
    borderRadius: 18,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  applyLabel: { fontSize: 16, fontWeight: '700', fontFamily: Fonts.sans },
});
