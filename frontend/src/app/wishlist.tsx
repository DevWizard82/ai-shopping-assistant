import { Image } from "expo-image";
import { useRouter } from "expo-router";
import {
  ArrowRight,
  Check,
  CheckSquare,
  Lock,
  Plus,
  ShoppingBag,
  Sparkles,
  Trash2,
} from "lucide-react-native";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import {
  listingsApi,
  productsApi,
  retailersApi,
  wishlistApi,
  type ListingRead,
  type ProductRead,
  type RetailerRead,
  type WishlistItemRead,
} from "@/api";
import {
  Badge,
  Banner,
  Button,
  Card,
  EmptyState,
  LoadingState,
  PriceText,
  ScreenShell,
  SectionTitle,
  useIsDesktopWeb,
} from "@/components/ui/basic";
import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useApp } from "@/context/AppContext";
import { useTheme } from "@/hooks/use-theme";
import { formatAvailability, formatMoney, toNumber } from "@/lib/format";
import { getProductImage, getShortModelName } from "@/lib/product-media";
import { storage } from "@/lib/storage";

const CHECKED_ITEMS_KEY = "aisa_list_checked_v1";

type ListFilter = "all" | "todo" | "bought";

function readCheckedIds(): string[] {
  const raw = storage.getItem(CHECKED_ITEMS_KEY);
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === "string")
      : [];
  } catch {
    return [];
  }
}

export default function WishlistScreen() {
  const theme = useTheme();
  const router = useRouter();
  const isDesktop = useIsDesktopWeb();
  const { isAuthenticated, apiBaseUrl } = useApp();

  const [items, setItems] = useState<WishlistItemRead[]>([]);
  const [products, setProducts] = useState<ProductRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [checkedIds, setCheckedIds] = useState<string[]>(() =>
    readCheckedIds(),
  );
  const [filter, setFilter] = useState<ListFilter>("all");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "danger";
    message: string;
  } | null>(null);

  const productMap = useMemo(
    () => new Map(products.map((p) => [p.id, p])),
    [products],
  );
  const retailerMap = useMemo(
    () => new Map(retailers.map((r) => [r.id, r])),
    [retailers],
  );
  const checkedSet = useMemo(() => new Set(checkedIds), [checkedIds]);

  const offersByProduct = useMemo(() => {
    const map = new Map<string, ListingRead[]>();
    for (const l of listings) {
      if (!l.product_id) continue;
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
      const [wl, prods, lists, rets] = await Promise.all([
        wishlistApi.list(),
        productsApi.list(0, 100).catch(() => []),
        listingsApi.list(0, 100).catch(() => []),
        retailersApi.list(0, 50, false).catch(() => []),
      ]);
      setItems(wl);
      setProducts(prods);
      setListings(lists);
      setRetailers(rets);
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not load your list",
      });
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void loadWishlist();
  }, [loadWishlist, apiBaseUrl]);

  const toggleChecked = (itemId: string) => {
    setCheckedIds((prev) => {
      const next = prev.includes(itemId)
        ? prev.filter((id) => id !== itemId)
        : [...prev, itemId];
      storage.setItem(CHECKED_ITEMS_KEY, JSON.stringify(next));
      return next;
    });
  };

  const handleRemove = async (itemId: string) => {
    setFeedback(null);
    try {
      await wishlistApi.remove(itemId);
      setCheckedIds((prev) => {
        const next = prev.filter((id) => id !== itemId);
        storage.setItem(CHECKED_ITEMS_KEY, JSON.stringify(next));
        return next;
      });
      await loadWishlist();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not remove item",
      });
    }
  };

  const handleQuickAdd = async (productId: string) => {
    setFeedback(null);
    try {
      await wishlistApi.add({ product_id: productId });
      setFeedback({ tone: "success", message: "Added to your shopping list." });
      await loadWishlist();
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not add item",
      });
    }
  };

  // Summary metrics
  const boughtCount = useMemo(
    () => items.filter((item) => checkedSet.has(item.id)).length,
    [items, checkedSet],
  );
  const todoCount = items.length - boughtCount;

  const estimatedRemainingMad = useMemo(() => {
    let total = 0;
    for (const item of items) {
      if (checkedSet.has(item.id)) continue;
      const lowest = offersByProduct.get(item.product_id)?.[0];
      if (!lowest) continue;
      const value = toNumber(lowest.price);
      if (value !== null && lowest.currency.toUpperCase() === "MAD") {
        total += value;
      }
    }
    return total;
  }, [items, checkedSet, offersByProduct]);

  const progressPct =
    items.length > 0 ? Math.round((boughtCount / items.length) * 100) : 0;

  const visibleItems = useMemo(() => {
    const filtered = items.filter((item) => {
      const bought = checkedSet.has(item.id);
      if (filter === "todo") return !bought;
      if (filter === "bought") return bought;
      return true;
    });
    // Put unchecked items first so the active shopping list stays at the top
    return filtered.slice().sort((a, b) => {
      const aDone = checkedSet.has(a.id) ? 1 : 0;
      const bDone = checkedSet.has(b.id) ? 1 : 0;
      return aDone - bDone;
    });
  }, [items, checkedSet, filter]);

  if (!isAuthenticated) {
    return (
      <ScreenShell
        title="My List"
        subtitle="Build your smart shopping list and track the lowest MAD total"
      >
        <EmptyState
          icon={<Lock size={22} color={theme.primary} strokeWidth={1.7} />}
          title="Sign in to save your shopping list"
          description="Check off items as you shop, watch live Moroccan store prices, and keep your total budget in MAD."
          action={
            <Button label="Sign in" onPress={() => router.push("/sign-in")} />
          }
        />
      </ScreenShell>
    );
  }

  return (
    <ScreenShell
      title="My List"
      subtitle="Check off items as you shop and track the lowest live price in MAD"
      refreshing={loading}
      onRefresh={() => void loadWishlist()}
      rightAction={
        <Button
          label="Ask AI"
          variant="secondary"
          size="sm"
          icon={<Sparkles size={13} color={theme.primary} strokeWidth={2} />}
          onPress={() => router.push("/sessions")}
        />
      }
    >
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}

      {/* Smart Budget & Progress Summary */}
      {items.length > 0 ? (
        <Card variant="elevated" padding="md">
          <View style={styles.summaryTop}>
            <View style={styles.summaryLeft}>
              <Text
                style={[styles.summaryLabel, { color: theme.inkSecondary }]}
              >
                Estimated remaining total
              </Text>
              <Text style={[styles.summaryTotal, { color: theme.ink }]}>
                {estimatedRemainingMad > 0
                  ? formatMoney(estimatedRemainingMad, "MAD")
                  : "All set"}
              </Text>
            </View>
            <Badge
              label={`${todoCount} to buy · ${boughtCount} bought`}
              tone={todoCount === 0 ? "success" : "accent"}
            />
          </View>

          <View
            style={[
              styles.progressTrack,
              { backgroundColor: theme.surfaceSubtle },
            ]}
          >
            <View
              style={[
                styles.progressFill,
                {
                  width: `${progressPct}%`,
                  backgroundColor:
                    progressPct === 100 ? theme.emerald : theme.primary,
                },
              ]}
            />
          </View>

          <View style={styles.filterRow}>
            {(
              [
                { value: "all", label: `All (${items.length})` },
                { value: "todo", label: `To buy (${todoCount})` },
                { value: "bought", label: `Bought (${boughtCount})` },
              ] as const
            ).map((opt) => {
              const active = filter === opt.value;
              return (
                <Pressable
                  key={opt.value}
                  onPress={() => setFilter(opt.value)}
                  style={[
                    styles.filterPill,
                    {
                      backgroundColor: active
                        ? theme.ctaBg
                        : theme.surfaceSubtle,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.filterPillText,
                      {
                        color: active ? theme.ctaText : theme.inkSecondary,
                        fontWeight: active ? "600" : "500",
                      },
                    ]}
                  >
                    {opt.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </Card>
      ) : null}

      {loading && items.length === 0 ? (
        <LoadingState label="Loading your shopping list..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={
            <CheckSquare size={22} color={theme.primary} strokeWidth={1.7} />
          }
          title="Your shopping list is empty"
          description="Tap the heart on any deal or quick-add products below to track your total budget in MAD."
          action={
            <Button
              label="Explore deals"
              icon={
                <ShoppingBag size={14} color={theme.ctaText} strokeWidth={2} />
              }
              onPress={() => router.push("/catalog")}
            />
          }
        />
      ) : visibleItems.length === 0 ? (
        <EmptyState
          icon={<Check size={22} color={theme.emerald} strokeWidth={2} />}
          title={
            filter === "todo"
              ? "Everything on your list is checked off"
              : "No items marked as bought yet"
          }
          description="Switch the filter above to view all items on your list."
        />
      ) : (
        <View style={isDesktop ? styles.gridTwo : styles.listGap}>
          {visibleItems.map((item) => {
            const product = productMap.get(item.product_id);
            const offers = offersByProduct.get(item.product_id) ?? [];
            const lowest = offers[0] ?? null;
            const lowestStore = lowest
              ? (retailerMap.get(lowest.retailer_id)?.name ??
                lowest.seller_name ??
                "Tracked store")
              : null;
            const bought = checkedSet.has(item.id);

            return (
              <Card
                key={item.id}
                padding="md"
                style={[
                  isDesktop ? styles.gridCard : undefined,
                  bought && styles.boughtCard,
                ]}
              >
                <View style={styles.cardRow}>
                  {/* Interactive Check-off Button */}
                  <Pressable
                    onPress={() => toggleChecked(item.id)}
                    accessibilityRole="checkbox"
                    accessibilityState={{ checked: bought }}
                    accessibilityLabel={`Mark ${product?.name ?? "item"} as ${bought ? "not bought" : "bought"}`}
                    hitSlop={8}
                    style={({ pressed }) => [
                      styles.checkbox,
                      {
                        borderColor: bought
                          ? theme.emerald
                          : theme.borderStrong,
                        backgroundColor: bought
                          ? theme.emerald
                          : theme.surfaceSubtle,
                        transform: [{ scale: pressed ? 0.92 : 1 }],
                      },
                    ]}
                  >
                    {bought ? (
                      <Check size={14} color="#FFFFFF" strokeWidth={2.5} />
                    ) : null}
                  </Pressable>

                  {/* Product Studio Thumbnail */}
                  <View
                    style={[
                      styles.thumbWrap,
                      { backgroundColor: theme.surfaceSubtle },
                    ]}
                  >
                    <Image
                      source={getProductImage(product, lowest?.image_url)}
                      style={styles.thumbImg}
                      contentFit="cover"
                      transition={180}
                    />
                  </View>

                  {/* Details */}
                  <View style={styles.titleBlock}>
                    {product?.brand ? (
                      <Text
                        style={[
                          styles.brandText,
                          { color: theme.inkSecondary },
                        ]}
                      >
                        {product.brand}
                      </Text>
                    ) : null}
                    <Text
                      numberOfLines={2}
                      style={[
                        styles.itemTitle,
                        { color: theme.ink },
                        bought && styles.boughtText,
                      ]}
                    >
                      {product ? getShortModelName(product) : "Saved product"}
                    </Text>

                    <View style={styles.priceRow}>
                      {lowest ? (
                        <PriceText
                          size="md"
                          tone={bought ? "muted" : "default"}
                        >
                          {formatMoney(lowest.price, lowest.currency)}
                        </PriceText>
                      ) : (
                        <Badge label="No offers yet" />
                      )}
                      {lowestStore ? (
                        <Text
                          numberOfLines={1}
                          style={[
                            styles.storeMeta,
                            { color: theme.inkSecondary },
                          ]}
                        >
                          at {lowestStore} ·{" "}
                          {formatAvailability(lowest?.availability)}
                        </Text>
                      ) : null}
                    </View>
                  </View>
                </View>

                <View
                  style={[
                    styles.footerRow,
                    { borderTopColor: theme.borderLight },
                  ]}
                >
                  <Pressable
                    onPress={() =>
                      router.push({
                        pathname: "/catalog",
                        params: { product: item.product_id },
                      })
                    }
                    style={styles.compareLink}
                  >
                    <Text
                      style={[styles.compareText, { color: theme.primary }]}
                    >
                      {offers.length > 0
                        ? `Compare ${offers.length} ${offers.length === 1 ? "offer" : "offers"} & MAD cost`
                        : "Check offers"}
                    </Text>
                    <ArrowRight
                      size={13}
                      color={theme.primary}
                      strokeWidth={2}
                    />
                  </Pressable>
                  {lowest?.url ? (
                    <Pressable
                      onPress={() => void Linking.openURL(lowest.url)}
                      accessibilityLabel={`Open retailer offer for ${product?.name ?? "product"}`}
                      style={styles.compareLink}
                    >
                      <Text
                        style={[
                          styles.compareText,
                          { color: theme.inkSecondary },
                        ]}
                      >
                        Retailer
                      </Text>
                    </Pressable>
                  ) : null}

                  <Pressable
                    onPress={() => void handleRemove(item.id)}
                    accessibilityLabel="Remove from list"
                    hitSlop={8}
                    style={[
                      styles.removeBtn,
                      { backgroundColor: theme.crimsonSoft },
                    ]}
                  >
                    <Trash2 size={14} color={theme.crimson} strokeWidth={1.9} />
                  </Pressable>
                </View>
              </Card>
            );
          })}
        </View>
      )}

      {unsavedProducts.length > 0 ? (
        <Card variant="warm" padding="md">
          <SectionTitle
            title="Quick add to your list"
            subtitle="Tap any tracked item to add it to your MAD budget"
          />
          <View style={styles.chipWrap}>
            {unsavedProducts.slice(0, 8).map((p) => {
              const lowest = offersByProduct.get(p.id)?.[0];
              return (
                <Pressable
                  key={p.id}
                  onPress={() => void handleQuickAdd(p.id)}
                  style={({ pressed }) => [
                    styles.quickChip,
                    {
                      backgroundColor: theme.surface,
                      borderColor: theme.border,
                      opacity: pressed ? 0.85 : 1,
                      transform: [{ scale: pressed ? 0.97 : 1 }],
                    },
                  ]}
                >
                  <Plus size={13} color={theme.primary} strokeWidth={2.2} />
                  <Text
                    numberOfLines={1}
                    style={[styles.quickChipName, { color: theme.ink }]}
                  >
                    {p.name}
                  </Text>
                  {lowest ? (
                    <Text
                      style={[
                        styles.quickChipPrice,
                        { color: theme.inkSecondary },
                      ]}
                    >
                      {formatMoney(lowest.price, lowest.currency)}
                    </Text>
                  ) : null}
                </Pressable>
              );
            })}
          </View>
        </Card>
      ) : null}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  summaryTop: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing.two,
    flexWrap: "wrap",
  },
  summaryLeft: {
    gap: 2,
  },
  summaryLabel: {
    fontSize: 12.5,
    fontWeight: "500",
    fontFamily: Fonts.sans,
  },
  summaryTotal: {
    fontSize: 24,
    fontWeight: "800",
    letterSpacing: -0.6,
    fontFamily: Fonts.sans,
    fontVariant: ["tabular-nums"],
  },
  progressTrack: {
    height: 7,
    borderRadius: Radii.pill,
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
    borderRadius: Radii.pill,
  },
  filterRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  filterPill: {
    paddingHorizontal: 13,
    paddingVertical: 7,
    borderRadius: Radii.pill,
  },
  filterPillText: {
    fontSize: 12.5,
    fontFamily: Fonts.sans,
  },
  gridTwo: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: Spacing.three,
  },
  gridCard: {
    width: "48.5%",
    minWidth: 310,
    flexGrow: 1,
    justifyContent: "space-between",
  },
  boughtCard: {
    opacity: 0.72,
  },
  listGap: {
    gap: Spacing.three,
  },
  cardRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
  },
  checkbox: {
    width: 26,
    height: 26,
    borderRadius: 999,
    borderWidth: 1.8,
    alignItems: "center",
    justifyContent: "center",
  },
  thumbWrap: {
    width: 68,
    height: 68,
    borderRadius: Radii.md,
    overflow: "hidden",
  },
  thumbImg: {
    width: "100%",
    height: "100%",
  },
  titleBlock: {
    flex: 1,
    gap: 3,
  },
  brandText: {
    fontSize: 11.5,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  itemTitle: {
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 20,
    fontFamily: Fonts.sans,
  },
  boughtText: {
    textDecorationLine: "line-through",
  },
  priceRow: {
    flexDirection: "row",
    alignItems: "baseline",
    flexWrap: "wrap",
    gap: 6,
    marginTop: 2,
  },
  storeMeta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  footerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing.two,
    paddingTop: 10,
    borderTopWidth: 1,
  },
  compareLink: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    paddingVertical: 4,
  },
  compareText: {
    fontSize: 13,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  removeBtn: {
    width: 32,
    height: 32,
    borderRadius: Radii.pill,
    alignItems: "center",
    justifyContent: "center",
  },
  chipWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  quickChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    maxWidth: "100%",
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  quickChipName: {
    flexShrink: 1,
    fontSize: 13,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  quickChipPrice: {
    fontSize: 12,
    fontFamily: Fonts.sans,
    fontVariant: ["tabular-nums"],
  },
});
