import { ExternalLink } from 'lucide-react-native';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import type {
  NormalizedAttributeRead,
  NormalizedProductRead,
  ProductOffersRead,
} from '@/api';
import {
  Badge,
  Button,
  Divider,
  EmptyState,
  LoadingState,
  PriceText,
  SectionTitle,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { formatMoney, formatShortDate } from '@/lib/format';
import {
  attributeStateTone,
  formatAttributeScalar,
} from '@/lib/normalized';
import { paginationBounds } from '@/lib/pagination';

function attributeValues(attribute: NormalizedAttributeRead): string {
  if (attribute.values.length > 0) {
    return attribute.values.map(formatAttributeScalar).join(' · ');
  }
  if (attribute.candidates.length > 0) {
    const text = attribute.candidates.map(formatAttributeScalar).join(' · ');
    return attribute.candidates_truncated ? `${text} …` : text;
  }
  return '—';
}

export function NormalizedProductPanel({
  product,
  offers,
  offersLoading,
  offersError,
  onOffersPage,
}: {
  product: NormalizedProductRead | null;
  offers: ProductOffersRead | null;
  offersLoading: boolean;
  offersError: string | null;
  onOffersPage: (skip: number) => void;
}) {
  const theme = useTheme();
  const bounds = offers
    ? paginationBounds(
        offers.skip,
        offers.items.length,
        offers.total,
        offers.limit,
      )
    : null;

  return (
    <View style={styles.panel}>
      {product ? (
        <>
          <SectionTitle
            title="Normalized product"
            subtitle="Canonical attributes and identifiers persisted by the normalization pipeline"
          />

          <View style={styles.tagRow}>
            <Badge
              label={
                product.normalization.version
                  ? `v${product.normalization.version}`
                  : 'Not normalized'
              }
              tone={product.normalization.version ? 'accent' : 'neutral'}
            />
            <Badge label={`Generation ${product.normalization.generation}`} />
            <Badge label={product.status} tone="neutral" />
            {product.normalization.normalized_at ? (
              <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                Normalized {formatShortDate(product.normalization.normalized_at)}
              </Text>
            ) : null}
          </View>

          {product.identifiers.length > 0 ? (
            <View style={styles.tagRow}>
              {product.identifiers.map((identifier) => (
                <Badge
                  key={`${identifier.scheme}-${identifier.value}-${identifier.role ?? ''}-${identifier.manufacturer_scope ?? ''}`}
                  tone="accent"
                  label={[
                    identifier.scheme.toUpperCase(),
                    identifier.value,
                    identifier.role,
                    identifier.manufacturer_scope,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                />
              ))}
            </View>
          ) : null}

          <View
            style={[
              styles.table,
              { borderColor: theme.border, backgroundColor: theme.surface },
            ]}>
            {product.attributes.map((attribute) => (
              <View
                key={attribute.key}
                style={[styles.attributeRow, { borderBottomColor: theme.border }]}>
                <View style={styles.attributeLeft}>
                  <Text style={[styles.attributeKey, { color: theme.ink }]}>
                    {attribute.key}
                  </Text>
                  <Badge
                    label={attribute.state}
                    tone={attributeStateTone(attribute.state)}
                    dot
                  />
                  {attribute.is_complete === false ? (
                    <Badge label="Incomplete" tone="warning" />
                  ) : null}
                </View>
                <Text
                  style={[styles.attributeValue, { color: theme.inkSecondary }]}>
                  {attributeValues(attribute)}
                </Text>
              </View>
            ))}
          </View>

          <Divider />
        </>
      ) : null}

      <SectionTitle
        title="Retailer offers"
        subtitle={
          offers
            ? `${offers.total} ${offers.total === 1 ? 'offer' : 'offers'} across retailers`
            : undefined
        }
      />

      {offersError ? (
        <Text style={[styles.error, { color: theme.crimson }]}>{offersError}</Text>
      ) : null}

      {offersLoading && !offers ? (
        <LoadingState label="Fetching retailer offers..." />
      ) : offers && offers.items.length > 0 ? (
        <View
          style={[
            styles.offersBox,
            { borderColor: theme.border, backgroundColor: theme.surface },
          ]}>
          {offers.items.map((offer, index) => (
            <View
              key={offer.id}
              style={[
                styles.offerRow,
                index > 0 && {
                  borderTopWidth: 1,
                  borderTopColor: theme.border,
                },
              ]}>
              <View style={styles.offerLeft}>
                <Text style={[styles.offerTitle, { color: theme.ink }]}>
                  {offer.retailer.name}
                  {offer.retailer.country_code
                    ? ` · ${offer.retailer.country_code}`
                    : ''}
                </Text>
                <Text
                  numberOfLines={1}
                  style={[styles.meta, { color: theme.inkSecondary }]}>
                  {offer.title}
                </Text>
                <View style={styles.tagRow}>
                  <Badge
                    label={offer.availability}
                    tone={
                      offer.availability === 'in_stock'
                        ? 'success'
                        : offer.availability === 'out_of_stock'
                          ? 'danger'
                          : 'neutral'
                    }
                  />
                  <Badge label={offer.condition} />
                  <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                    Checked {formatShortDate(offer.last_checked_at)}
                  </Text>
                </View>
              </View>
              <View style={styles.offerRight}>
                <PriceText size="lg">
                  {formatMoney(offer.price, offer.currency)}
                </PriceText>
                <Pressable
                  onPress={() => void Linking.openURL(offer.url)}
                  hitSlop={6}>
                  <ExternalLink
                    size={15}
                    color={theme.inkSecondary}
                    strokeWidth={2}
                  />
                </Pressable>
              </View>
            </View>
          ))}
        </View>
      ) : offers ? (
        <EmptyState
          title="No retailer offers"
          description="This product has no listings attached yet."
        />
      ) : null}

      {offers && offers.total > offers.limit ? (
        <View style={styles.pagination}>
          <Button
            label="Previous"
            variant="secondary"
            size="sm"
            disabled={!bounds?.canGoBack || offersLoading}
            onPress={() =>
              onOffersPage(Math.max(0, offers.skip - offers.limit))
            }
          />
          <Text style={[styles.meta, { color: theme.inkSecondary }]}>
            {bounds?.firstItem}–{bounds?.lastItem} of {offers.total}
          </Text>
          <Button
            label="Next"
            variant="secondary"
            size="sm"
            disabled={!bounds?.canGoForward || offersLoading}
            onPress={() => onOffersPage(offers.skip + offers.limit)}
          />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  meta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  table: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: 'hidden',
  },
  attributeRow: {
    borderBottomWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 10,
    gap: 6,
  },
  attributeLeft: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  attributeKey: {
    fontSize: 13,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  attributeValue: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  error: {
    fontSize: 13,
    fontFamily: Fonts.sans,
  },
  offersBox: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: 'hidden',
  },
  offerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    paddingVertical: 11,
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  offerLeft: {
    flex: 1,
    minWidth: 200,
    gap: 5,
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
  pagination: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'flex-end',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
});
