import { Image, type ImageSource } from 'expo-image';
import { LinearGradient } from 'expo-linear-gradient';
import {
  ArrowRight,
  Bell,
  Bot,
  Check,
  Heart,
  MapPin,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  Tag,
  TrendingDown,
} from 'lucide-react-native';
import React, { useEffect, useRef, useState, type ReactNode } from 'react';
import {
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
  type ViewStyle,
} from 'react-native';
import Animated, {
  Easing,
  FadeIn,
  FadeInDown,
  ZoomIn,
  interpolate,
  interpolateColor,
  runOnJS,
  useAnimatedReaction,
  useAnimatedScrollHandler,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSpring,
  withTiming,
  type SharedValue,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, {
  Circle,
  Defs,
  Path,
  RadialGradient,
  Rect,
  Stop,
} from 'react-native-svg';

import { Colors, Fonts, Radii, Spacing } from '@/constants/theme';
import { useColorScheme } from '@/hooks/use-color-scheme';

// Bundled monochrome studio editorial product imagery
const PROD_HEADPHONES_IMG = require('../../../assets/images/editorial/prod-headphones.jpg');

// ─── Brand ──────────────────────────────────────────────────────────────────

const APP_NAME = 'ShopAI';

const SLIDES = [
  {
    key: 'compare',
    title: 'Compare offers\nacross Morocco',
    body: `Track live MAD prices from trusted local retailers and spot the lowest deal in seconds.`,
  },
  {
    key: 'brief',
    title: 'AI briefs built\naround your budget',
    body: `Tell ${APP_NAME} what you need and your MAD ceiling — we score every offer for value and stock.`,
  },
  {
    key: 'history',
    title: 'Buy when the\nprice drops',
    body: 'Price history snapshots and wishlists reveal real discounts so you never overpay.',
  },
] as const;

// ─── Contract ───────────────────────────────────────────────────────────────

export type OfferPreview = {
  retailer: string;
  price: string;
  best?: boolean;
};

export type PricePointPreview = {
  label: string;
  ratio: number;
  best?: boolean;
};

export type WelcomeCarouselData = {
  featuredProduct?: {
    name: string;
    subtitle: string;
    image?: ImageSource;
    savingsBadge: string;
    retailerCountLabel: string;
    cityLabel: string;
    offers: OfferPreview[];
  };
  briefSummary?: {
    matchScore: string;
    budgetLabel: string;
    checksPassed: number;
    checksTotal: number;
    deliveryCity: string;
  };
  priceHistory?: {
    headlinePrice: string;
    dropPercentLabel: string;
    alertLabel: string;
    points: PricePointPreview[];
  };
};

export type WelcomeCarouselActions = {
  /** Final CTA on the last slide (routes to Home after onboarding). */
  getStarted?: () => void;
  /** Skip button in the top-right header (routes directly to Home). */
  skip?: () => void;
  /** Optional sign-in link (hidden once authenticated). */
  signIn?: () => void;
};

type Props = {
  data?: WelcomeCarouselData;
  on?: WelcomeCarouselActions;
  finalCtaLabel?: string;
};

const DEFAULT_DATA: Required<WelcomeCarouselData> = {
  featuredProduct: {
    name: 'Sony WH-1000XM5',
    subtitle: '3 Moroccan retailers compared',
    image: PROD_HEADPHONES_IMG,
    savingsBadge: 'Save 11% today',
    retailerCountLabel: '3 verified stores',
    cityLabel: 'Casablanca · MAD',
    offers: [
      { retailer: 'Atlas Electro', price: '3,390 MAD', best: true },
      { retailer: 'CasaTech', price: '3,650 MAD' },
      { retailer: 'Rabat Digital', price: '3,790 MAD' },
    ],
  },
  briefSummary: {
    matchScore: '94%',
    budgetLabel: 'under 3,500 MAD',
    checksPassed: 3,
    checksTotal: 4,
    deliveryCity: 'Casablanca delivery',
  },
  priceHistory: {
    headlinePrice: '3,390 MAD',
    dropPercentLabel: '-14%',
    alertLabel: 'Drop alerts ready',
    points: [
      { label: 'M', ratio: 0.92 },
      { label: 'T', ratio: 0.88 },
      { label: 'W', ratio: 0.81 },
      { label: 'T', ratio: 0.74 },
      { label: 'F', ratio: 0.69 },
      { label: 'S', ratio: 0.52, best: true },
      { label: 'S', ratio: 0.62 },
    ],
  },
};

// ─── Palette (Royal Violet & Soft Lavender charte graphique) ────────────────

const SPRING = { damping: 16, stiffness: 220, mass: 0.7 };
const TABULAR = { fontVariant: ['tabular-nums' as const] };

type Tone = {
  bg: readonly [string, string];
  bloom: string;
  accent: string;
  pop: string;
  popFg: string;
  card: string;
  edge: string;
  fg: string;
  muted: string;
  line: string;
  /** Primary button fill: crisp white in light mode; pastel lavender in dark mode. */
  button: string;
};

const LIGHT_TONES: Tone[] = [
  // Slide 1: Airy Light Lavender & Deep Purple Buttons (true inverse of Dark Mode)
  {
    bg: ['#F5F0FF', '#DDD0FA'],
    bloom: '#BBA2F7',
    accent: Colors.light.primary,
    pop: '#2A185E',
    popFg: '#FFFFFF',
    card: Colors.light.surface,
    edge: '#DFD4FA',
    fg: Colors.light.ink,
    muted: Colors.light.inkSecondary,
    line: Colors.light.surfaceWarm,
    button: Colors.light.ctaBg,
  },
  // Slide 2: Soft Periwinkle & Royal Purple
  {
    bg: ['#EFEAFF', '#D2C2F9'],
    bloom: '#A98DF7',
    accent: '#5B38B8',
    pop: '#2A185E',
    popFg: '#FFFFFF',
    card: Colors.light.surface,
    edge: '#DDD2FA',
    fg: Colors.light.ink,
    muted: Colors.light.inkSecondary,
    line: '#EFE9FF',
    button: Colors.light.ctaBg,
  },
  // Slide 3: Pale Lilac & Plum-Indigo
  {
    bg: ['#F4EFFF', '#D9CBFB'],
    bloom: '#B89CF8',
    accent: Colors.light.primary,
    pop: '#2A185E',
    popFg: '#FFFFFF',
    card: Colors.light.surface,
    edge: '#DFD4FA',
    fg: Colors.light.ink,
    muted: Colors.light.inkSecondary,
    line: Colors.light.surfaceWarm,
    button: Colors.light.ctaBg,
  },
];

const DARK_TONES: Tone[] = [
  {
    bg: ['#3C2380', Colors.dark.canvas],
    bloom: '#9E83F0',
    accent: Colors.dark.primary,
    pop: '#E6DCFF',
    popFg: '#241354',
    card: Colors.dark.surface,
    edge: 'rgba(221,210,250,0.14)',
    fg: Colors.dark.ink,
    muted: Colors.dark.inkSecondary,
    line: Colors.dark.surfaceMuted,
    button: Colors.dark.ctaBg,
  },
  {
    bg: ['#4C2FA3', '#150D2C'],
    bloom: '#A98DF7',
    accent: '#C4B0F8',
    pop: '#DDD2FA',
    popFg: '#241354',
    card: '#1E153A',
    edge: 'rgba(221,210,250,0.14)',
    fg: Colors.dark.ink,
    muted: '#B5A8D8',
    line: '#2D2054',
    button: '#C4B0F8',
  },
  {
    bg: ['#331B70', '#100921'],
    bloom: '#B296F8',
    accent: Colors.dark.primary,
    pop: '#E9DEFF',
    popFg: '#231350',
    card: '#1A1230',
    edge: 'rgba(221,210,250,0.14)',
    fg: Colors.dark.ink,
    muted: '#ADA0CE',
    line: '#2A1D4D',
    button: Colors.dark.ctaBg,
  },
];

function usePalette() {
  const dark = useColorScheme() === 'dark';
  return {
    dark,
    tones: dark ? DARK_TONES : LIGHT_TONES,
    onBg: dark ? '#FFFFFF' : Colors.light.ink,
    onBgMuted: dark ? 'rgba(246,243,255,0.78)' : Colors.light.inkSecondary,
    glass: dark ? 'rgba(221,210,250,0.14)' : 'rgba(42,24,94,0.08)',
    glassLine: dark ? 'rgba(221,210,250,0.22)' : 'rgba(42,24,94,0.16)',
    buttonFg: dark ? Colors.dark.ctaText : Colors.light.ctaText,
    logoBg: dark ? '#FFFFFF' : Colors.light.ctaBg,
    logoInk: dark ? Colors.dark.canvas : '#FFFFFF',
    dotColor: dark ? '#FFFFFF' : Colors.light.ctaBg,
  };
}

// ─── Layout constants ───────────────────────────────────────────────────────

const HEADER_H = 52;
const STAGE = { w: 340, h: 360 };
const TEXT_H = 156;
const BUTTON_H = 56;
const NEXT_W = 168;
const FOOTER_H = TEXT_H + 12 + 8 + 24 + BUTTON_H + 4 + 44 + 4;
const WIDE_BREAKPOINT = 600;
const MAX_COLUMN_WIDTH = 520;

type Motion = { index: number; scrollX: SharedValue<number>; width: number };

// ─── Backdrop: one gradient per slide, cross-faded by scroll position ───────

function Backdrop({
  index,
  scrollX,
  width,
  viewportWidth,
  tone,
  dark,
}: Motion & { viewportWidth: number; tone: Tone; dark: boolean }) {
  const fade = useAnimatedStyle(() => ({
    opacity:
      index === 0
        ? 1
        : interpolate(
            scrollX.value,
            [(index - 1) * width, index * width],
            [0, 1],
            'clamp',
          ),
  }));
  const drift = useAnimatedStyle(() => ({
    transform: [{ translateX: (scrollX.value - index * width) * -0.18 }],
  }));
  const size = 560;
  const id = `shopai-bloom-${index}`;
  return (
    <Animated.View
      pointerEvents="none"
      style={[StyleSheet.absoluteFill, fade]}>
      <LinearGradient colors={tone.bg} style={StyleSheet.absoluteFill} />
      <Animated.View
        style={[
          styles.bloom,
          { left: (viewportWidth - size) / 2, width: size, height: size },
          drift,
        ]}>
        <Svg width={size} height={size}>
          <Defs>
            <RadialGradient id={id} cx="50%" cy="50%" r="50%">
              <Stop
                offset="0"
                stopColor={tone.bloom}
                stopOpacity={dark ? 0.42 : 0.48}
              />
              <Stop offset="1" stopColor={tone.bloom} stopOpacity={0} />
            </RadialGradient>
          </Defs>
          <Rect width={size} height={size} fill={`url(#${id})`} />
        </Svg>
      </Animated.View>
    </Animated.View>
  );
}

// ─── Parallax layer: each illustration piece drifts at its own depth ────────

type LayerProps = Motion & {
  x: number;
  y: number;
  /** 0 moves with page, >0 lags behind, <0 runs ahead. */
  depth: number;
  tilt?: number;
  spin?: number;
  bob?: number;
  order?: number;
  children: ReactNode;
};

function Layer({
  index,
  scrollX,
  width,
  x,
  y,
  depth,
  tilt = 0,
  spin = 0,
  bob = 6,
  order = 0,
  children,
}: LayerProps) {
  const float = useSharedValue(0);
  useEffect(() => {
    float.value = withDelay(
      order * 240,
      withRepeat(
        withTiming(1, {
          duration: 2600 + order * 380,
          easing: Easing.inOut(Easing.sin),
        }),
        -1,
        true,
      ),
    );
  }, [float, order]);

  const style = useAnimatedStyle(() => {
    const offset = scrollX.value / width - index;
    const away = Math.min(Math.abs(offset), 1);
    return {
      opacity: interpolate(away, [0.5, 0.95], [1, 0], 'clamp'),
      transform: [
        { translateX: offset * width * depth },
        { translateY: (float.value - 0.5) * bob },
        { rotate: `${tilt + offset * spin}deg` },
        { scale: 1 - away * 0.14 },
      ],
    };
  });

  return (
    <Animated.View style={[styles.layer, { left: x, top: y }, style]}>
      <Animated.View
        entering={ZoomIn.delay(160 + order * 90)
          .springify()
          .damping(16)
          .stiffness(100)
          .mass(1)}>
        {children}
      </Animated.View>
    </Animated.View>
  );
}

// ─── Shared illustration primitives ─────────────────────────────────────────

function ArtCard({
  tone,
  width,
  children,
}: {
  tone: Tone;
  width: number;
  children: ReactNode;
}) {
  return (
    <View
      style={[
        styles.lift,
        styles.card,
        { width, backgroundColor: tone.card, borderColor: tone.edge },
      ]}>
      {children}
    </View>
  );
}

function Chip({
  tone,
  pop,
  children,
}: {
  tone: Tone;
  pop?: boolean;
  children: ReactNode;
}) {
  return (
    <View
      style={[
        styles.lift,
        styles.chip,
        {
          backgroundColor: pop ? tone.pop : tone.card,
          borderColor: pop ? 'transparent' : tone.edge,
        },
      ]}>
      {children}
    </View>
  );
}

function Glass({ size, children }: { size: number; children: ReactNode }) {
  const c = usePalette();
  return (
    <View
      style={[
        styles.glass,
        {
          width: size,
          height: size,
          borderRadius: size / 2,
          backgroundColor: c.glass,
          borderColor: c.glassLine,
        },
      ]}>
      {children}
    </View>
  );
}

function Star({ size, color }: { size: number; color: string }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path
        fill={color}
        d="M12 0c.9 6.6 4.5 10.2 12 12-7.5 1.8-11.1 5.4-12 12-.9-6.6-4.5-10.2-12-12C7.5 10.2 11.1 6.6 12 0Z"
      />
    </Svg>
  );
}

// ─── Slide 1: Moroccan offer comparison card, savings chip & retailer pill ──

function CompareArt({
  tone,
  featured,
  ...m
}: Motion & {
  tone: Tone;
  featured: NonNullable<WelcomeCarouselData['featuredProduct']>;
}) {
  const c = usePalette();
  const checkBg = c.dark ? Colors.dark.emerald : Colors.light.emerald;
  return (
    <>
      <Layer {...m} x={0} y={10} depth={0.3} bob={0}>
        <Svg width={STAGE.w} height={STAGE.w}>
          {[168, 124, 80].map((r, i) => (
            <Circle
              key={r}
              cx={STAGE.w / 2}
              cy={STAGE.w / 2}
              r={r}
              stroke={c.onBg}
              strokeOpacity={0.09 + i * 0.05}
              strokeWidth={1.2}
              fill="none"
            />
          ))}
        </Svg>
      </Layer>

      <Layer {...m} x={34} y={56} depth={0.12} tilt={-4} spin={-6} bob={5} order={0}>
        <ArtCard tone={tone} width={270}>
          <View style={styles.planHead}>
            <View
              style={[
                styles.productThumbWrap,
                { backgroundColor: tone.line },
              ]}>
              <Image
                source={featured.image ?? PROD_HEADPHONES_IMG}
                style={styles.productThumb}
                contentFit="cover"
              />
            </View>
            <View style={styles.fill}>
              <Text
                style={[styles.planTitle, { color: tone.fg }]}
                numberOfLines={1}>
                {featured.name}
              </Text>
              <Text
                style={[styles.small, { color: tone.muted }]}
                numberOfLines={1}>
                {featured.subtitle}
              </Text>
            </View>
          </View>
          <View style={styles.tasks}>
            {featured.offers.slice(0, 3).map((offer) => (
              <View
                key={`${offer.retailer}-${offer.price}`}
                style={[styles.task, { backgroundColor: tone.line }]}>
                <View
                  style={[
                    styles.taskCheck,
                    {
                      backgroundColor: offer.best ? checkBg : 'transparent',
                      borderWidth: offer.best ? 0 : 1.8,
                      borderColor: tone.muted,
                    },
                  ]}>
                  {offer.best ? (
                    <Check
                      size={12}
                      color={c.dark ? Colors.dark.canvas : '#fff'}
                      strokeWidth={3.2}
                    />
                  ) : null}
                </View>
                <Text
                  style={[styles.taskTitle, { color: tone.fg }]}
                  numberOfLines={1}>
                  {offer.retailer}
                </Text>
                <Text
                  style={[
                    styles.priceCell,
                    { color: offer.best ? checkBg : tone.muted },
                    TABULAR,
                  ]}>
                  {offer.price}
                </Text>
              </View>
            ))}
          </View>
        </ArtCard>
      </Layer>

      <Layer {...m} x={2} y={252} depth={0.5} bob={8} order={1}>
        <Glass size={56}>
          <ShoppingBag size={22} color={c.onBg} strokeWidth={2.2} />
        </Glass>
      </Layer>

      <Layer {...m} x={176} y={22} depth={-0.4} tilt={7} spin={10} bob={8} order={2}>
        <Chip tone={tone} pop>
          <Sparkles size={15} color={tone.popFg} strokeWidth={2.4} />
          <Text style={[styles.chipLabel, { color: tone.popFg }]}>
            {featured.savingsBadge}
          </Text>
        </Chip>
      </Layer>

      <Layer {...m} x={126} y={272} depth={-0.7} tilt={4} spin={-8} bob={7} order={3}>
        <View
          style={[
            styles.lift,
            styles.meeting,
            { backgroundColor: tone.card, borderColor: tone.edge },
          ]}>
          <View
            style={[
              styles.storeBadge,
              {
                backgroundColor: c.dark
                  ? Colors.dark.surfaceMuted
                  : Colors.light.ctaBg,
              },
            ]}>
            <Store size={17} color="#fff" strokeWidth={2.1} />
          </View>
          <View style={styles.fill}>
            <Text
              style={[styles.chipLabel, { color: tone.fg }]}
              numberOfLines={1}>
              {featured.retailerCountLabel}
            </Text>
            <Text style={[styles.small, { color: tone.muted }, TABULAR]}>
              {featured.cityLabel}
            </Text>
          </View>
          <Tag size={17} color={tone.accent} strokeWidth={2.2} />
        </View>
      </Layer>

      <Layer {...m} x={20} y={26} depth={-0.25} bob={10} order={4}>
        <Star size={20} color={tone.pop} />
      </Layer>
      <Layer {...m} x={312} y={206} depth={-0.9} bob={12} order={5}>
        <Star size={13} color={c.onBg} />
      </Layer>
    </>
  );
}

// ─── Slide 2: AI brief match ring that winds on as the slide arrives ────────

function BriefArt({
  tone,
  brief,
  ...m
}: Motion & {
  tone: Tone;
  brief: NonNullable<WelcomeCarouselData['briefSummary']>;
}) {
  const c = usePalette();
  const { index, scrollX, width } = m;
  const size = 236;
  const r = 98;
  const length = 2 * Math.PI * r;
  const scoreRatio = Math.min(
    0.96,
    Math.max(0.25, (parseInt(brief.matchScore, 10) || 94) / 100),
  );

  const wind = useAnimatedStyle(() => ({
    transform: [{ rotate: `${-90 + (scrollX.value / width - index) * 150}deg` }],
  }));

  return (
    <>
      <Layer {...m} x={0} y={2} depth={0.3} bob={0}>
        <Svg width={STAGE.w} height={STAGE.w}>
          <Circle
            cx={170}
            cy={170}
            r={164}
            stroke={c.onBg}
            strokeOpacity={0.22}
            strokeWidth={1.2}
            strokeDasharray="2 9"
            strokeLinecap="round"
            fill="none"
          />
          <Circle cx={54} cy={54} r={5} fill={c.onBg} fillOpacity={0.65} />
          <Circle cx={318} cy={240} r={4} fill={tone.pop} />
        </Svg>
      </Layer>

      <Layer {...m} x={52} y={54} depth={0.12} bob={5} order={0}>
        <View
          style={[
            styles.lift,
            styles.timer,
            {
              width: size,
              height: size,
              borderRadius: size / 2,
              backgroundColor: tone.card,
              borderColor: tone.edge,
            },
          ]}>
          <Animated.View style={[StyleSheet.absoluteFill, wind]}>
            <Svg width={size} height={size}>
              <Circle
                cx={size / 2}
                cy={size / 2}
                r={r}
                stroke={tone.line}
                strokeWidth={12}
                fill="none"
              />
              <Circle
                cx={size / 2}
                cy={size / 2}
                r={r}
                stroke={tone.accent}
                strokeWidth={12}
                strokeLinecap="round"
                strokeDasharray={`${length * scoreRatio} ${length}`}
                fill="none"
              />
            </Svg>
          </Animated.View>
          <Text style={[styles.timerLabel, { color: tone.accent }]}>
            AI VALUE MATCH
          </Text>
          <Text style={[styles.timerValue, { color: tone.fg }, TABULAR]}>
            {brief.matchScore}
          </Text>
          <Text style={[styles.timerNote, { color: tone.muted }]}>
            {brief.budgetLabel}
          </Text>
        </View>
      </Layer>

      <Layer {...m} x={272} y={40} depth={0.45} bob={9} order={1}>
        <Glass size={54}>
          <Bot size={22} color={c.onBg} strokeWidth={2.1} />
        </Glass>
      </Layer>

      <Layer {...m} x={2} y={34} depth={-0.4} tilt={-7} spin={9} bob={8} order={2}>
        <Chip tone={tone}>
          <Text style={[styles.chipLabel, { color: tone.fg }]}>
            {brief.checksPassed} of {brief.checksTotal} checks
          </Text>
          <View style={styles.sessions}>
            {Array.from({ length: brief.checksTotal }, (_, i) => (
              <View
                key={i}
                style={[
                  styles.session,
                  {
                    backgroundColor: tone.accent,
                    opacity: i < brief.checksPassed ? 1 : 0.25,
                  },
                ]}
              />
            ))}
          </View>
        </Chip>
      </Layer>

      <Layer {...m} x={20} y={252} depth={0.55} bob={7} order={3}>
        <View
          style={[
            styles.lift,
            styles.pause,
            { backgroundColor: tone.card, borderColor: tone.edge },
          ]}>
          <ShieldCheck size={25} color={tone.accent} strokeWidth={2.2} />
        </View>
      </Layer>

      <Layer {...m} x={122} y={280} depth={-0.7} tilt={5} spin={-8} bob={8} order={4}>
        <Chip tone={tone} pop>
          <MapPin size={15} color={tone.popFg} strokeWidth={2.4} />
          <Text style={[styles.chipLabel, { color: tone.popFg }]}>
            {brief.deliveryCity}
          </Text>
        </Chip>
      </Layer>
    </>
  );
}

// ─── Slide 3: price history bars that grow as the slide arrives ─────────────

function Bar({
  index,
  scrollX,
  width,
  slot,
  ratio,
  label,
  best,
  tone,
}: Motion & {
  slot: number;
  ratio: number;
  label: string;
  best: boolean;
  tone: Tone;
}) {
  const style = useAnimatedStyle(() => {
    const start = (index - 1 + slot * 0.05) * width;
    return {
      height: Math.max(
        10,
        104 *
          ratio *
          interpolate(scrollX.value, [start, index * width], [0.15, 1], 'clamp'),
      ),
    };
  });
  return (
    <View style={styles.bar}>
      <Animated.View
        style={[
          styles.barFill,
          { backgroundColor: tone.accent, opacity: best ? 1 : 0.28 },
          style,
        ]}
      />
      <Text
        style={[
          styles.barDay,
          {
            fontWeight: best ? '700' : '500',
            color: best ? tone.fg : tone.muted,
          },
        ]}>
        {label}
      </Text>
    </View>
  );
}

function HistoryArt({
  tone,
  history,
  ...m
}: Motion & {
  tone: Tone;
  history: NonNullable<WelcomeCarouselData['priceHistory']>;
}) {
  const c = usePalette();
  const dropColor = c.dark ? Colors.dark.emerald : Colors.light.emerald;
  return (
    <>
      <Layer {...m} x={0} y={8} depth={0.3} bob={0}>
        <Svg width={STAGE.w} height={STAGE.w}>
          <Circle
            cx={170}
            cy={170}
            r={166}
            stroke={c.onBg}
            strokeOpacity={0.16}
            strokeWidth={1.2}
            fill="none"
          />
          <Circle
            cx={170}
            cy={170}
            r={166}
            stroke={c.onBg}
            strokeOpacity={0.45}
            strokeWidth={3}
            strokeDasharray="0.1 86.8"
            strokeLinecap="round"
            fill="none"
          />
          <Circle cx={26} cy={86} r={5} fill={tone.pop} />
        </Svg>
      </Layer>

      <Layer {...m} x={30} y={58} depth={0.12} tilt={3} spin={-6} bob={5} order={0}>
        <ArtCard tone={tone} width={280}>
          <View style={styles.weekHead}>
            <View>
              <Text style={[styles.weekLabel, { color: tone.muted }]}>
                Lowest recorded
              </Text>
              <Text style={[styles.weekTotal, { color: tone.fg }, TABULAR]}>
                {history.headlinePrice}
              </Text>
            </View>
            <View style={styles.trend}>
              <TrendingDown size={13} color={dropColor} strokeWidth={2.6} />
              <Text style={[styles.trendLabel, { color: dropColor }]}>
                {history.dropPercentLabel}
              </Text>
            </View>
          </View>
          <View style={styles.bars}>
            {history.points.slice(0, 7).map((pt, i) => (
              <Bar
                key={`${pt.label}-${i}`}
                {...m}
                slot={i}
                ratio={pt.ratio}
                label={pt.label}
                best={Boolean(pt.best)}
                tone={tone}
              />
            ))}
          </View>
        </ArtCard>
      </Layer>

      <Layer {...m} x={274} y={4} depth={-0.4} tilt={10} spin={12} bob={7} order={1}>
        <View style={[styles.lift, styles.trophy, { backgroundColor: tone.pop }]}>
          <Heart
            size={27}
            color={tone.popFg}
            fill={tone.popFg}
            strokeWidth={2}
          />
        </View>
      </Layer>

      <Layer {...m} x={4} y={284} depth={-0.7} tilt={-6} spin={-8} bob={8} order={2}>
        <Chip tone={tone}>
          <Bell size={15} color={tone.accent} strokeWidth={2.3} />
          <Text style={[styles.chipLabel, { color: tone.fg }]}>
            {history.alertLabel}
          </Text>
        </Chip>
      </Layer>

      <Layer {...m} x={280} y={292} depth={0.5} bob={8} order={3}>
        <Glass size={52}>
          <Star size={20} color={c.onBg} />
        </Glass>
      </Layer>
    </>
  );
}

// ─── Copy: title and body trail the swipe at different speeds ───────────────

function SlideCopy({
  index,
  scrollX,
  width,
  title,
  body,
  active,
}: Motion & { title: string; body: string; active: boolean }) {
  const c = usePalette();
  const range = [(index - 1) * width, index * width, (index + 1) * width];
  const fade = useAnimatedStyle(() => ({
    opacity: interpolate(
      scrollX.value,
      [(index - 0.5) * width, index * width, (index + 0.5) * width],
      [0, 1, 0],
      'clamp',
    ),
  }));
  const titleStyle = useAnimatedStyle(() => ({
    transform: [
      { translateX: interpolate(scrollX.value, range, [width * 0.3, 0, -width * 0.3]) },
    ],
  }));
  const bodyStyle = useAnimatedStyle(() => ({
    transform: [
      { translateX: interpolate(scrollX.value, range, [width * 0.6, 0, -width * 0.6]) },
    ],
  }));

  return (
    <Animated.View
      aria-hidden={!active}
      style={[StyleSheet.absoluteFill, styles.copy, fade]}>
      <Animated.Text
        role="heading"
        style={[styles.copyTitle, { color: c.onBg }, titleStyle]}>
        {title}
      </Animated.Text>
      <Animated.Text
        style={[styles.copyBody, { color: c.onBgMuted }, bodyStyle]}>
        {body}
      </Animated.Text>
    </Animated.View>
  );
}

// ─── Pagination: the active dot stretches into a pill ───────────────────────

function PageDot({
  index,
  scrollX,
  width,
  active,
  onPress,
}: Motion & { active: boolean; onPress: () => void }) {
  const c = usePalette();
  const style = useAnimatedStyle(() => {
    const t = Math.max(0, 1 - Math.abs(scrollX.value / width - index));
    return { width: 8 + t * 20, opacity: 0.35 + t * 0.65 };
  });
  return (
    <Pressable
      onPress={onPress}
      hitSlop={10}
      role="tab"
      aria-selected={active}
      aria-label={`Slide ${index + 1} of ${SLIDES.length}`}>
      <Animated.View
        style={[styles.dot, { backgroundColor: c.dotColor }, style]}
      />
    </Pressable>
  );
}

// ─── Primary button: "Next" widens into "Get started" on the last slide ─────

function PrimaryButton({
  scrollX,
  width,
  last,
  done,
  finalLabel,
  onPress,
}: {
  scrollX: SharedValue<number>;
  width: number;
  last: boolean;
  done: boolean;
  finalLabel: string;
  onPress: () => void;
}) {
  const c = usePalette();
  const scale = useSharedValue(1);
  const lastIndex = SLIDES.length - 1;
  const full = Math.min(width - 48, 420);
  const stops = SLIDES.map((_, i) => i * width);
  const fills = c.tones.map((t) => t.button);

  const shell = useAnimatedStyle(() => {
    const p = interpolate(
      scrollX.value,
      [(lastIndex - 1) * width, lastIndex * width],
      [0, 1],
      'clamp',
    );
    return {
      width: NEXT_W + (full - NEXT_W) * p,
      transform: [{ scale: scale.value }],
    };
  });
  const fill = useAnimatedStyle(() => ({
    backgroundColor: interpolateColor(scrollX.value, stops, fills),
  }));
  const nextLabel = useAnimatedStyle(() => {
    const p = interpolate(
      scrollX.value,
      [(lastIndex - 1) * width, lastIndex * width],
      [0, 1],
      'clamp',
    );
    return {
      opacity: interpolate(p, [0, 0.45], [1, 0], 'clamp'),
      transform: [{ translateY: -p * 18 }],
    };
  });
  const startLabel = useAnimatedStyle(() => {
    const p = interpolate(
      scrollX.value,
      [(lastIndex - 1) * width, lastIndex * width],
      [0, 1],
      'clamp',
    );
    return {
      opacity: interpolate(p, [0.55, 1], [0, 1], 'clamp'),
      transform: [{ translateY: (1 - p) * 18 }],
    };
  });

  const label = [styles.buttonText, { color: c.buttonFg }];
  return (
    <Pressable
      role="button"
      aria-label={done ? 'Welcome aboard' : last ? finalLabel : 'Next'}
      onPress={onPress}
      testID="getStarted"
      onPressIn={() => {
        scale.value = withSpring(0.95, SPRING);
      }}
      onPressOut={() => {
        scale.value = withSpring(1, SPRING);
      }}>
      <Animated.View style={[styles.button, shell]}>
        <Animated.View style={[styles.buttonFill, fill]}>
          {done ? (
            <Animated.View
              entering={ZoomIn.springify().damping(16).stiffness(100).mass(1)}
              style={styles.label}>
              <Check size={20} color={c.buttonFg} strokeWidth={3} />
              <Text style={label}>Welcome aboard</Text>
            </Animated.View>
          ) : (
            <>
              <Animated.View style={[styles.label, nextLabel]}>
                <Text style={label}>Next</Text>
                <ArrowRight size={19} color={c.buttonFg} strokeWidth={2.6} />
              </Animated.View>
              <Animated.View style={[styles.label, startLabel]}>
                <Text style={label}>{finalLabel}</Text>
                <ArrowRight size={19} color={c.buttonFg} strokeWidth={2.6} />
              </Animated.View>
            </>
          )}
        </Animated.View>
      </Animated.View>
    </Pressable>
  );
}

// ─── Screen ─────────────────────────────────────────────────────────────────

export default function WelcomeCarouselScreen({
  data,
  on = {},
  finalCtaLabel = 'Start shopping',
}: Props) {
  const c = usePalette();
  const insets = useSafeAreaInsets();
  const window = useWindowDimensions();

  // Keep a centred column (<= 520pt) on tablets and desktop web above 600pt
  const isWide = window.width >= WIDE_BREAKPOINT;
  const pageWidth = Math.max(
    1,
    isWide
      ? Math.min(MAX_COLUMN_WIDTH, window.width - Spacing.five)
      : window.width || 390,
  );

  const [measured, setMeasured] = useState(0);
  const height = measured || window.height;
  const scrollRef = useRef<Animated.ScrollView>(null);
  const scrollX = useSharedValue(0);
  const [index, setIndex] = useState(0);
  const [done, setDone] = useState(false);
  const lastIndex = SLIDES.length - 1;
  const last = index === lastIndex;

  const resolvedData: Required<WelcomeCarouselData> = {
    featuredProduct: data?.featuredProduct ?? DEFAULT_DATA.featuredProduct,
    briefSummary: data?.briefSummary ?? DEFAULT_DATA.briefSummary,
    priceHistory: data?.priceHistory ?? DEFAULT_DATA.priceHistory,
  };

  // Keep scroll aligned when resizing window on web/tablet
  const prevWidthRef = useRef(pageWidth);
  useEffect(() => {
    if (prevWidthRef.current !== pageWidth) {
      prevWidthRef.current = pageWidth;
      scrollX.value = index * pageWidth;
      scrollRef.current?.scrollTo({ x: index * pageWidth, animated: false });
    }
  }, [pageWidth, index, scrollX]);

  const onScroll = useAnimatedScrollHandler((e) => {
    scrollX.value = e.contentOffset.x;
  });

  useAnimatedReaction(
    () => Math.min(lastIndex, Math.max(0, Math.round(scrollX.value / pageWidth))),
    (now, before) => {
      if (now !== before) runOnJS(setIndex)(now);
    },
    [pageWidth],
  );

  const goTo = (i: number) => {
    const clamped = Math.min(lastIndex, Math.max(0, i));
    scrollRef.current?.scrollTo({ x: clamped * pageWidth, animated: true });
  };

  // Keyboard arrow navigation on web for desktop ergonomics
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof globalThis.window === 'undefined') {
      return;
    }
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') {
        goTo(index + 1);
      } else if (e.key === 'ArrowLeft') {
        goTo(index - 1);
      }
    };
    globalThis.window.addEventListener('keydown', handleKeyDown);
    return () => globalThis.window.removeEventListener('keydown', handleKeyDown);
  }, [index, pageWidth]);

  const onPrimary = () => {
    if (!last) {
      goTo(index + 1);
      return;
    }
    if (on.getStarted) {
      on.getStarted();
      return;
    }
    setDone(true);
  };

  useEffect(() => {
    if (!done) return;
    const reset = setTimeout(() => setDone(false), 2200);
    return () => clearTimeout(reset);
  }, [done]);

  const stageTop = insets.top + HEADER_H;
  const stageRoom = Math.max(200, height - stageTop - FOOTER_H - insets.bottom);
  const stageScale = Math.min(
    1,
    (pageWidth - 28) / STAGE.w,
    stageRoom / STAGE.h,
  );

  const skip = useAnimatedStyle(() => ({
    opacity: interpolate(
      scrollX.value,
      [(lastIndex - 1) * pageWidth, (lastIndex - 0.4) * pageWidth],
      [1, 0],
      'clamp',
    ),
  }));

  return (
    <View
      onLayout={(e) => setMeasured(e.nativeEvent.layout.height)}
      style={[styles.screen, { backgroundColor: c.tones[0].bg[1] }]}>
      {/* Full-bleed cross-fading gradient backdrop */}
      {c.tones.map((tone, i) => (
        <Backdrop
          key={SLIDES[i].key}
          index={i}
          scrollX={scrollX}
          width={pageWidth}
          viewportWidth={window.width}
          tone={tone}
          dark={c.dark}
        />
      ))}

      {/* Centred responsive column on tablet/web; full-width on phones */}
      <View
        style={[
          styles.column,
          { width: pageWidth, height },
        ]}>
        <Animated.ScrollView
          ref={scrollRef}
          horizontal
          pagingEnabled
          bounces={false}
          decelerationRate="fast"
          showsHorizontalScrollIndicator={false}
          scrollEventThrottle={16}
          onScroll={onScroll}
          style={[
            StyleSheet.absoluteFill,
            Platform.OS === 'web'
              ? ({ scrollSnapType: 'x mandatory' } as ViewStyle)
              : null,
          ]}
          aria-label={`${APP_NAME} introduction`}>
          {SLIDES.map((slide, i) => (
            <View
              key={slide.key}
              style={[
                { width: pageWidth, height, paddingTop: stageTop },
                Platform.OS === 'web'
                  ? ({ scrollSnapAlign: 'start' } as ViewStyle)
                  : null,
              ]}>
              <View style={[styles.stageRoom, { height: stageRoom }]}>
                <View
                  style={[
                    styles.stage,
                    { transform: [{ scale: stageScale }] },
                  ]}>
                  {i === 0 ? (
                    <CompareArt
                      index={i}
                      scrollX={scrollX}
                      width={pageWidth}
                      tone={c.tones[i]}
                      featured={resolvedData.featuredProduct}
                    />
                  ) : i === 1 ? (
                    <BriefArt
                      index={i}
                      scrollX={scrollX}
                      width={pageWidth}
                      tone={c.tones[i]}
                      brief={resolvedData.briefSummary}
                    />
                  ) : (
                    <HistoryArt
                      index={i}
                      scrollX={scrollX}
                      width={pageWidth}
                      tone={c.tones[i]}
                      history={resolvedData.priceHistory}
                    />
                  )}
                </View>
              </View>
            </View>
          ))}
        </Animated.ScrollView>

        {/* Header */}
        <View
          pointerEvents="box-none"
          style={[styles.header, { top: insets.top }]}>
          <Animated.View
            entering={FadeIn.duration(500)}
            pointerEvents="none"
            style={styles.brand}>
            <View style={[styles.logo, { backgroundColor: c.logoBg }]}>
              <Star size={14} color={c.logoInk} />
            </View>
            <View style={styles.brandWordmarkRow}>
              <Text style={[styles.appName, { color: c.onBg }]}>
                {APP_NAME}
              </Text>
              <Text style={[styles.appReg, { color: c.onBg }]}>®</Text>
            </View>
          </Animated.View>
          <Animated.View style={skip}>
            <Pressable
              role="button"
              aria-label="Skip introduction"
              disabled={last}
              onPress={() => {
                if (on.skip) {
                  on.skip();
                } else {
                  goTo(lastIndex);
                }
              }}
              hitSlop={12}
              style={styles.skip}>
              <Text style={[styles.quiet, { color: c.onBgMuted }]}>Skip</Text>
            </Pressable>
          </Animated.View>
        </View>

        {/* Copy and controls, anchored above the home indicator */}
        <View
          pointerEvents="box-none"
          style={[styles.footer, { paddingBottom: insets.bottom + 4 }]}>
          <Animated.View
            entering={FadeInDown.delay(260).duration(520)}
            pointerEvents="none"
            style={styles.copySlot}>
            {SLIDES.map((slide, i) => (
              <SlideCopy
                key={slide.key}
                index={i}
                scrollX={scrollX}
                width={pageWidth}
                title={slide.title}
                body={slide.body}
                active={i === index}
              />
            ))}
          </Animated.View>

          <Animated.View
            entering={FadeIn.delay(420).duration(400)}
            role="tablist"
            style={styles.dots}>
            {SLIDES.map((slide, i) => (
              <PageDot
                key={slide.key}
                index={i}
                scrollX={scrollX}
                width={pageWidth}
                active={i === index}
                onPress={() => goTo(i)}
              />
            ))}
          </Animated.View>

          <Animated.View
            entering={FadeInDown.delay(480)
              .springify()
              .damping(16)
              .stiffness(100)
              .mass(1)}
            style={styles.buttonSlot}>
            <PrimaryButton
              scrollX={scrollX}
              width={pageWidth}
              last={last}
              done={done}
              finalLabel={finalCtaLabel}
              onPress={onPrimary}
            />
          </Animated.View>

          {on.signIn ? (
            <Animated.View
              entering={FadeIn.delay(620).duration(400)}
              style={styles.linkSlot}>
              <Pressable
                role="link"
                aria-label="I already have an account"
                hitSlop={4}
                onPress={() => on.signIn?.()}
                style={({ pressed }) => [
                  styles.link,
                  { opacity: pressed ? 0.6 : 1 },
                ]}
                testID="signIn">
                <Text style={[styles.quiet, { color: c.onBgMuted }]}>
                  I already have an account
                </Text>
              </Pressable>
            </Animated.View>
          ) : (
            <View style={styles.linkSlot} />
          )}
        </View>
      </View>
    </View>
  );
}

// ─── Styles ─────────────────────────────────────────────────────────────────

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    overflow: 'hidden',
    alignItems: 'center',
  },
  column: {
    position: 'relative',
    overflow: 'hidden',
  },
  fill: { flex: 1 },
  bloom: { position: 'absolute', top: -150 },
  stageRoom: { alignItems: 'center', justifyContent: 'center' },
  stage: { width: STAGE.w, height: STAGE.h },
  layer: { position: 'absolute' },

  // Illustration primitives
  lift: {
    borderWidth: 1,
    ...Platform.select({
      ios: {
        shadowColor: '#1A0D3D',
        shadowOpacity: 0.28,
        shadowRadius: 24,
        shadowOffset: { width: 0, height: 14 },
      },
      android: {
        elevation: 8,
      },
      web: {
        boxShadow: '0 14px 32px rgba(26, 13, 61, 0.28)',
      } as ViewStyle,
      default: {},
    }),
  },
  card: { borderRadius: 26, padding: Spacing.three },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    height: 38,
    paddingHorizontal: 14,
    borderRadius: Radii.pill,
  },
  chipLabel: { fontSize: 13, fontWeight: '700', fontFamily: Fonts.sans },
  glass: { alignItems: 'center', justifyContent: 'center', borderWidth: 1 },
  small: { fontSize: 12, fontFamily: Fonts.sans },

  // Slide 1: Offer comparison
  planHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginBottom: 12,
  },
  productThumbWrap: {
    width: 40,
    height: 40,
    borderRadius: Radii.sm,
    overflow: 'hidden',
  },
  productThumb: { width: '100%', height: '100%' },
  planTitle: { fontSize: 15, fontWeight: '700', fontFamily: Fonts.sans },
  tasks: { gap: Spacing.two },
  task: {
    height: 44,
    borderRadius: 14,
    paddingHorizontal: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  taskCheck: {
    width: 20,
    height: 20,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  taskTitle: {
    flex: 1,
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  priceCell: {
    fontSize: 12,
    fontWeight: '700',
    fontFamily: Fonts.mono,
  },
  meeting: {
    width: 212,
    borderRadius: Radii.lg,
    padding: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  storeBadge: {
    width: 38,
    height: 38,
    borderRadius: 19,
    alignItems: 'center',
    justifyContent: 'center',
  },

  // Slide 2: AI brief score ring
  timer: { alignItems: 'center', justifyContent: 'center' },
  timerLabel: {
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.4,
    fontFamily: Fonts.sans,
  },
  timerValue: {
    fontSize: 50,
    lineHeight: 58,
    fontWeight: '800',
    letterSpacing: -1.5,
    fontFamily: Fonts.sans,
  },
  timerNote: { fontSize: 13, fontFamily: Fonts.sans },
  sessions: { flexDirection: 'row', gap: 3 },
  session: { width: 6, height: 6, borderRadius: 3 },
  pause: {
    width: 64,
    height: 64,
    borderRadius: 32,
    alignItems: 'center',
    justifyContent: 'center',
  },

  // Slide 3: Price history chart
  weekHead: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
  },
  weekLabel: { fontSize: 12, fontWeight: '500', fontFamily: Fonts.sans },
  weekTotal: {
    fontSize: 28,
    lineHeight: 36,
    fontWeight: '800',
    letterSpacing: -0.8,
    fontFamily: Fonts.sans,
  },
  trend: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    height: 26,
    paddingHorizontal: 9,
    borderRadius: 13,
    backgroundColor: 'rgba(34,197,94,0.16)',
  },
  trendLabel: { fontSize: 12, fontWeight: '700', fontFamily: Fonts.sans },
  bars: {
    height: 128,
    marginTop: 14,
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 9,
  },
  bar: { flex: 1, alignItems: 'center', justifyContent: 'flex-end', gap: 6 },
  barFill: { width: '100%', borderRadius: Radii.xs },
  barDay: { fontSize: 11, fontFamily: Fonts.sans },
  trophy: {
    width: 66,
    height: 66,
    borderRadius: Radii.lg,
    alignItems: 'center',
    justifyContent: 'center',
    borderColor: 'transparent',
  },

  // Header
  header: {
    position: 'absolute',
    left: 0,
    right: 0,
    height: HEADER_H,
    paddingHorizontal: Spacing.four,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  logo: {
    width: 30,
    height: 30,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  brandWordmarkRow: { flexDirection: 'row', alignItems: 'flex-start' },
  appName: {
    fontSize: 18,
    fontWeight: '800',
    letterSpacing: -0.5,
    fontFamily: Fonts.sans,
  },
  appReg: {
    fontSize: 9,
    fontWeight: '700',
    marginTop: 2,
    marginLeft: 1,
    fontFamily: Fonts.sans,
  },
  skip: { paddingVertical: 8, paddingLeft: 12 },
  quiet: { fontSize: 15, fontWeight: '600', fontFamily: Fonts.sans },

  // Footer: Copy and controls
  footer: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    alignItems: 'center',
  },
  copySlot: { alignSelf: 'stretch', height: TEXT_H },
  copy: { alignItems: 'center', paddingHorizontal: Spacing.five },
  copyTitle: {
    fontSize: 31,
    lineHeight: 36,
    fontWeight: '800',
    letterSpacing: -0.9,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  copyBody: {
    marginTop: 12,
    maxWidth: 330,
    fontSize: 16,
    lineHeight: 24,
    textAlign: 'center',
    fontFamily: Fonts.sans,
  },
  dots: {
    marginTop: 12,
    height: 8,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  dot: { height: 8, borderRadius: 4 },
  buttonSlot: { marginTop: Spacing.four },
  button: {
    height: BUTTON_H,
    borderRadius: BUTTON_H / 2,
    ...Platform.select({
      ios: {
        shadowColor: '#1A0D3D',
        shadowOpacity: 0.3,
        shadowRadius: 20,
        shadowOffset: { width: 0, height: 10 },
      },
      android: {
        elevation: 8,
      },
      web: {
        boxShadow: '0 10px 24px rgba(26, 13, 61, 0.30)',
      } as ViewStyle,
      default: {},
    }),
  },
  buttonFill: {
    flex: 1,
    borderRadius: BUTTON_H / 2,
    overflow: 'hidden',
  },
  buttonText: {
    fontSize: 17,
    fontWeight: '700',
    letterSpacing: -0.2,
    fontFamily: Fonts.sans,
  },
  label: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  linkSlot: { marginTop: Spacing.one },
  link: { height: 44, paddingHorizontal: Spacing.three, justifyContent: 'center' },
});
