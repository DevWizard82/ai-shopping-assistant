import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  landedCostApi,
  type LandedCostEstimateRead,
  type LandedCostEstimateSummaryRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  EmptyState,
  LoadingState,
  SectionTitle,
} from '@/components/ui/basic';
import { LandedCostEstimateView } from '@/components/ui/landed-cost-estimate';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { formatShortDate } from '@/lib/format';
import {
  describeLandedCostError,
  estimateListingLabel,
  formatMoneyString,
  landedCostStatusLabel,
  landedCostStatusTone,
} from '@/lib/landed-cost';

const PAGE_SIZE = 20;

export function LandedCostHistory({
  isAuthenticated,
  refreshKey = 0,
}: {
  isAuthenticated: boolean;
  refreshKey?: number;
}) {
  const theme = useTheme();
  const [items, setItems] = useState<LandedCostEstimateSummaryRead[]>([]);
  const [skip, setSkip] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<LandedCostEstimateRead | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const load = useCallback(async (nextSkip: number) => {
    setLoading(true);
    setError(null);
    try {
      const response = await landedCostApi.list(nextSkip, PAGE_SIZE);
      setItems(response.items);
      setSkip(response.skip);
    } catch (err) {
      const described = describeLandedCostError(err);
      setError(`${described.title}: ${described.detail}`);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isAuthenticated) void load(skip);
  }, [isAuthenticated, load, refreshKey, skip]);

  const openDetail = async (id: string) => {
    if (expandedId === id) {
      setExpandedId(null);
      setDetail(null);
      return;
    }
    setExpandedId(id);
    setDetail(null);
    setDetailLoading(true);
    setDetailError(null);
    try {
      setDetail(await landedCostApi.get(id));
    } catch (err) {
      const described = describeLandedCostError(err);
      setDetailError(`${described.title}: ${described.detail}`);
    } finally {
      setDetailLoading(false);
    }
  };

  if (!isAuthenticated) {
    return (
      <Banner
        tone="warning"
        message="Sign in to view your landed-cost estimate history."
      />
    );
  }

  return (
    <View style={styles.panel}>
      <SectionTitle
        title="Estimate history"
        subtitle="Your persisted estimates. Opening one never recalculates it."
      />

      {error ? (
        <View style={styles.errorWrap}>
          <Banner tone="danger" message={error} />
          <Button
            label="Retry"
            variant="secondary"
            size="sm"
            onPress={() => void load(skip)}
          />
        </View>
      ) : null}

      {loading ? <LoadingState label="Loading estimate history..." /> : null}

      {!loading && !error && items.length === 0 ? (
        <EmptyState
          title="No landed-cost estimates yet"
          description="Create one from an offer in the Offers tab."
        />
      ) : null}

      {items.map((item) => {
        const expanded = expandedId === item.id;
        return (
          <View
            key={item.id}
            style={[
              styles.card,
              { borderColor: theme.border, backgroundColor: theme.surface },
            ]}>
            <View style={styles.cardHeader}>
              <View style={styles.cardTitleWrap}>
                <Badge
                  label={landedCostStatusLabel(item.status)}
                  tone={landedCostStatusTone(item.status)}
                  dot
                />
                <Text style={[styles.cardTitle, { color: theme.ink }]}>
                  {estimateListingLabel(item)}
                </Text>
                <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                  {formatShortDate(item.created_at)}
                </Text>
              </View>
              <View style={styles.cardActions}>
                <Text style={[styles.total, { color: theme.ink }]}>
                  {formatMoneyString(item.total)}
                </Text>
                <Button
                  label={expanded ? 'Hide' : 'Open'}
                  variant="secondary"
                  size="sm"
                  loading={expanded && detailLoading}
                  onPress={() => void openDetail(item.id)}
                />
              </View>
            </View>

            {expanded ? (
              <View style={[styles.detailWrap, { borderTopColor: theme.border }]}>
                {detailError ? (
                  <Banner tone="danger" message={detailError} />
                ) : detail ? (
                  <LandedCostEstimateView estimate={detail} />
                ) : null}
              </View>
            ) : null}
          </View>
        );
      })}

      <View style={styles.pagination}>
        <Button
          label="Previous"
          variant="secondary"
          size="sm"
          disabled={skip === 0 || loading}
          onPress={() => setSkip(Math.max(0, skip - PAGE_SIZE))}
        />
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          Page starting at {skip + 1}
        </Text>
        <Button
          label="Next"
          variant="secondary"
          size="sm"
          disabled={items.length < PAGE_SIZE || loading}
          onPress={() => setSkip(skip + PAGE_SIZE)}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
  },
  errorWrap: {
    gap: 8,
    alignItems: 'flex-start',
  },
  card: {
    borderWidth: 1,
    borderRadius: Radii.lg,
    padding: 16,
    gap: 10,
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  cardTitleWrap: {
    flex: 1,
    minWidth: 200,
    gap: 6,
  },
  cardTitle: {
    fontSize: 15,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  cardActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    flexWrap: 'wrap',
  },
  total: {
    fontSize: 15,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  meta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  detailWrap: {
    borderTopWidth: 1,
    paddingTop: Spacing.three,
  },
  pagination: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    alignItems: 'center',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
});
