/**Reusable shopping product card for retailer results.

* Displays product image, name, retailer, price, availability, and a
* clickable "View product" link. All values are rendered honestly — missing
* data is shown as "Not provided" rather than fabricated.
*/
import { ExternalLink as ExternalLinkIcon } from "lucide-react-native";
import React from "react";
import {
  Image as RNImage,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Image } from "expo-image";

import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useTheme } from "@/hooks/use-theme";

export interface ProductCardProps {
  title: string | null;
  brand?: string | null;
  retailer: string | null;
  price: number | null;
  currency: string | null;
  imageUrl: string | null;
  sourceUrl: string | null;
  availability: string | null;
  condition: string | null;
  specifications?: Record<string, string>;
  constraints?: Record<string, string>;
  budgetMatch?: boolean | null;
  matchType?: "exact" | "partial" | "alternative";
  onPress?: () => void;
}

const MAX_IMAGE_HEIGHT = 140;

function isValidHttpUrl(value: string | null | undefined): boolean {
  if (typeof value !== "string" || !value.trim()) return false;
  try {
    const url = new URL(value.trim());
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function ProductCard({
  title,
  brand = null,
  retailer,
  price,
  currency,
  imageUrl,
  sourceUrl,
  availability,
  condition,
  specifications = {},
  constraints = {},
  budgetMatch = null,
  matchType = "partial",
  onPress,
}: ProductCardProps) {
  const theme = useTheme();
  const hasValidImage = isValidHttpUrl(imageUrl);
  const hasValidSource = isValidHttpUrl(sourceUrl);

  const priceText =
    price !== null && price !== undefined && currency
      ? `${Number(price).toLocaleString(undefined, {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        })} ${currency}`
      : "Not provided";

  const availabilityText =
    availability && availability.trim()
      ? availability.charAt(0).toUpperCase() + availability.slice(1)
      : "Unknown";

  const conditionText =
    condition && condition.trim() ? `Condition: ${condition}` : null;
  const specificationEntries = Object.entries(specifications).slice(0, 4);
  const matchLabel =
    matchType === "exact"
      ? "Exact match"
      : matchType === "alternative"
        ? "Alternative"
        : "Partial match";

  const handlePress = () => {
    if (hasValidSource && sourceUrl) {
      if (Platform.OS === "web") {
        window.open(sourceUrl, "_blank", "noopener,noreferrer");
      } else if (onPress) {
        onPress();
      }
    } else if (onPress) {
      onPress();
    }
  };

  return (
    <View
      style={[
        styles.card,
        { backgroundColor: theme.surface, borderColor: theme.border },
      ]}
    >
      {/* Image section */}
      <View
        style={[
          styles.imageContainer,
          { backgroundColor: theme.surfaceSubtle },
        ]}
      >
        {hasValidImage && imageUrl ? (
          <Image
            style={[styles.productImage, { backgroundColor: theme.surfaceSubtle }]}
            source={{ uri: imageUrl }}
            contentFit="cover"
          />
        ) : (
          <View style={styles.imagePlaceholder}>
            <ExternalLinkIcon
              size={32}
              color={theme.border}
              strokeWidth={1.5}
            />
            <Text
              style={[
                styles.imagePlaceholderText,
                { color: theme.inkTertiary },
              ]}
            >
              No image
            </Text>
          </View>
        )}
      </View>

      {/* Title */}
      <Text style={[styles.title, { color: theme.ink }]} numberOfLines={2}>
        {title || "Untitled product"}
      </Text>
      {brand ? (
        <Text style={[styles.brand, { color: theme.inkSecondary }]}>
          {brand}
        </Text>
      ) : null}

      {/* Retailer */}
      <View style={styles.retailerRow}>
        <View
          style={[
            styles.retailerBadge,
            { backgroundColor: theme.surfaceSubtle },
          ]}
        >
          <Text style={[styles.retailerText, { color: theme.inkSecondary }]}>
            {retailer || "Unknown retailer"}
          </Text>
        </View>
        {conditionText ? (
          <Text style={[styles.conditionText, { color: theme.inkTertiary }]}>
            {conditionText}
          </Text>
        ) : null}
      </View>

      {/* Price */}
      <View style={styles.priceRow}>
        <Text style={[styles.priceText, { color: theme.ink }]}>
          Price: {priceText}
        </Text>
      </View>

      {/* Availability */}
      <View style={styles.availabilityRow}>
        <Text style={[styles.availabilityText, { color: theme.inkSecondary }]}>
          Availability: {availabilityText}
        </Text>
      </View>
      <View style={styles.evidenceSection}>
        <Text style={[styles.evidenceHeading, { color: theme.ink }]}>
          {matchLabel}
          {budgetMatch === false ? " · Over budget" : ""}
          {budgetMatch === true ? " · Within budget" : ""}
        </Text>
        {Object.entries(constraints).map(([name, status]) => (
          <Text
            key={`constraint-${name}`}
            style={[styles.evidenceText, { color: theme.inkSecondary }]}
          >
            {name.replace(/_/g, " ")}: {status.replace(/_/g, " ")}
          </Text>
        ))}
        {specificationEntries.map(([name, value]) => (
          <Text
            key={`specification-${name}`}
            style={[styles.evidenceText, { color: theme.inkSecondary }]}
            numberOfLines={2}
          >
            {name.replace(/_/g, " ")}: {value}
          </Text>
        ))}
      </View>

      {/* Action */}
      <Pressable
        style={[
          styles.actionButton,
          { backgroundColor: theme.surfaceSubtle, borderColor: theme.border },
        ]}
        onPress={handlePress}
      >
        <View style={styles.actionButtonContent}>
          <Text style={[styles.actionText, { color: theme.primary }]}>
            View product
          </Text>
          <ExternalLinkIcon size={14} color={theme.primary} strokeWidth={2} />
        </View>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 1,
    borderRadius: Radii.lg,
    padding: Spacing.three,
    gap: Spacing.two,
    maxWidth: 300,
  },
  imageContainer: {
    width: "100%",
    height: MAX_IMAGE_HEIGHT,
    borderRadius: Radii.md,
    overflow: "hidden",
    alignItems: "center",
    justifyContent: "center",
  },
  productImage: {
    width: "100%",
    height: MAX_IMAGE_HEIGHT,
  },
  imagePlaceholder: {
    width: "100%",
    height: MAX_IMAGE_HEIGHT,
    alignItems: "center",
    justifyContent: "center",
  },
  imagePlaceholderText: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  title: {
    fontSize: 15,
    fontWeight: "700",
    lineHeight: 20,
    fontFamily: Fonts.sans,
    marginTop: Spacing.one,
  },
  brand: {
    fontSize: 12,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  retailerRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: Spacing.one,
    flexWrap: "wrap",
  },
  retailerBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: Radii.pill,
  },
  retailerText: {
    fontSize: 11,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  conditionText: {
    fontSize: 11,
    fontWeight: "500",
    fontFamily: Fonts.sans,
  },
  priceRow: {
    marginTop: Spacing.one,
  },
  priceText: {
    fontSize: 16,
    fontWeight: "800",
    fontFamily: Fonts.sans,
  },
  availabilityRow: {
    marginTop: Spacing.one,
  },
  availabilityText: {
    fontSize: 12,
    fontWeight: "500",
    fontFamily: Fonts.sans,
  },
  evidenceSection: {
    gap: Spacing.one,
  },
  evidenceHeading: {
    fontSize: 12,
    fontWeight: "700",
    fontFamily: Fonts.sans,
  },
  evidenceText: {
    fontSize: 11,
    fontFamily: Fonts.sans,
  },
  actionButton: {
    marginTop: Spacing.two,
    paddingVertical: Spacing.two,
    borderRadius: Radii.md,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderStyle: "solid",
  },
  actionButtonContent: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  actionText: {
    fontSize: 13,
    fontWeight: "700",
    fontFamily: Fonts.sans,
  },
});
