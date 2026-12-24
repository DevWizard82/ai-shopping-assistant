import { useCallback, useEffect, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  landedCostApi,
  type LandedCostEstimateSummaryRead,
  type LandedCostInsightRead,
  type ListingRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  EmptyState,
  LoadingState,
  SectionTitle,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { formatShortDate } from '@/lib/format';
import {
  describeLandedCostError,
  formatDecimalString,
  formatMoneyString,
  humanizeIdentifier,
  landedCostInsightRequest,
} from '@/lib/landed-cost';
import { createRequestGate } from '@/lib/request-gate';

function InsightView({ insight }: { insight: LandedCostInsightRead }) {
  const theme = useTheme();
  const available = insight.status === 'available';

  return (
    <View style={styles.result} accessibilityLiveRegion="polite">
      <View style={styles.tagRow}>
        <Badge
          label={available ? 'Available insight' : 'Unavailable insight'}
          tone={available ? 'success' : 'danger'}
          dot
        />
        {insight.absence_reason ? (
          <Badge
            label={humanizeIdentifier(insight.absence_reason)}
            tone="warning"
          />
        ) : null}
        <Text style={[styles.meta, { color: theme.inkTertiary }]}>
          Listing {insight.listing_id.slice(0, 8)}… · estimate{' '}
          {insight.estimate_id ? `${insight.estimate_id.slice(0, 8)}…` : 'none'}
        </Text>
      </View>

      {available ? (
        <View style={[styles.summaryBox, { borderColor: theme.border }]}>
          <View style={styles.summaryRow}>
            <Text style={[styles.label, { color: theme.inkSecondary }]}>
              Original listing price
            </Text>
            <Text style={[styles.value, { color: theme.ink }]}>
              {formatMoneyString(insight.listing_price)}
            </Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={[styles.label, { color: theme.inkSecondary }]}>
              Exact landed-cost total
            </Text>
            <Text style={[styles.value, { color: theme.ink }]}>
              {formatMoneyString(insight.exact_total)}
            </Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={[styles.label, { color: theme.inkSecondary }]}>
              Display-rounded total
            </Text>
            <Text style={[styles.total, { color: theme.cobaltInk }]}>
              {formatMoneyString(insight.display_total)}
            </Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={[styles.label, { color: theme.inkSecondary }]}>
              Display currency
            </Text>
            <Text style={[styles.value, { color: theme.ink }]}>
              {insight.display_currency}
            </Text>
          </View>
          {insight.difference_from_listing_price ? (
            <View style={styles.summaryRow}>
              <Text style={[styles.label, { color: theme.inkSecondary }]}>
                Cost difference from listing price (not savings)
              </Text>
              <Text style={[styles.value, { color: theme.ink }]}>
                {formatMoneyString(insight.difference_from_listing_price)}
              </Text>
            </View>
          ) : null}
          <View style={styles.summaryRow}>
            <Text style={[styles.label, { color: theme.inkSecondary }]}>
              Estimate created / as of
            </Text>
            <Text style={[styles.meta, { color: theme.inkSecondary }]}>
              {insight.estimate_created_at
                ? formatShortDate(insight.estimate_created_at)
                : 'unknown'}{' '}
              · {insight.estimate_as_of ?? 'unknown'}
            </Text>
          </View>
        </View>
      ) : (
        <Banner
          tone="warning"
          message={
            insight.absence_reason
              ? `No usable landed-cost total: ${humanizeIdentifier(
                  insight.absence_reason,
                )}.`
              : 'No usable landed-cost total.'
          }
        />
      )}

      {insight.comparability && !available ? (
        <View style={styles.stack}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Comparability rejection reasons
          </Text>
          {insight.comparability.reasons.map((reason) => (
            <Text
              key={reason}
              style={[styles.meta, { color: theme.crimson }]}>
              • {humanizeIdentifier(reason)}
            </Text>
          ))}
        </View>
      ) : null}

      {insight.fx_snapshots.length > 0 ? (
        <View style={styles.stack}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            FX provenance
          </Text>
          {insight.fx_snapshots.map((snapshot) => (
            <Text
              key={`${snapshot.base}-${snapshot.quote}-${snapshot.captured_at}`}
              style={[styles.meta, { color: theme.inkSecondary }]}>
              {snapshot.base}→{snapshot.quote} @{' '}
              {formatDecimalString(snapshot.rate)}
              {snapshot.source ? ` · ${snapshot.source}` : ''}
              {snapshot.provider_id ? ` · ${snapshot.provider_id}` : ''}
              {` · observed ${snapshot.observed_at ? formatShortDate(snapshot.observed_at) : 'missing'}`}
            </Text>
          ))}
        </View>
      ) : null}

      {insight.rule_references.length > 0 ? (
        <View style={styles.stack}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Customs rule provenance
          </Text>
          {insight.rule_references.map((reference) => (
            <Text
              key={`${reference.rule_id}-${reference.version}`}
              style={[styles.meta, { color: theme.inkSecondary }]}>
              {reference.rule_id}@{reference.version}
              {reference.source ? ` · ${reference.source}` : ''}
            </Text>
          ))}
        </View>
      ) : null}

      {insight.warnings.length > 0 ? (
        <View style={styles.stack}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Warnings
          </Text>
          {insight.warnings.map((warning) => (
            <Text
              key={`${warning.code}-${warning.detail}`}
              style={[styles.meta, { color: theme.amber }]}>
              {humanizeIdentifier(warning.code)}: {warning.detail}
            </Text>
          ))}
        </View>
      ) : null}

      <Text style={[styles.meta, { color: theme.inkTertiary }]}>
        This saved estimate uses its recorded assumptions. Quantity is not
        modelled by A3, scenario context may be missing or incompatible, and
        FX/customs configuration may prevent a complete estimate. It is not a
        final purchase price, customs declaration or legal guarantee.
      </Text>
    </View>
  );
}

export function LandedCostInsightPanel({
  listing,
  isAuthenticated,
  refreshKey = 0,
}: {
  listing: ListingRead;
  isAuthenticated: boolean;
  refreshKey?: number;
}) {
  const theme = useTheme();
  const [estimates, setEstimates] = useState<LandedCostEstimateSummaryRead[]>(
    [],
  );
  const [loadingList, setLoadingList] = useState(false);
  const [listError, setListError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [insight, setInsight] = useState<LandedCostInsightRead | null>(null);
  const [requesting, setRequesting] = useState(false);
  const [insightError, setInsightError] = useState<string | null>(null);
  const requestGate = useRef(createRequestGate<string>());

  const resetPrivateState = useCallback(() => {
    requestGate.current.deactivate();
    setEstimates([]);
    setSelectedId(null);
    setInsight(null);
    setRequesting(false);
    setInsightError(null);
    setListError(null);
  }, []);

  useEffect(() => {
    if (!isAuthenticated) {
      resetPrivateState();
      return;
    }
    let active = true;
    setLoadingList(true);
    setListError(null);
    landedCostApi
      .list(0, 50)
      .then((response) => {
        if (active) setEstimates(response.items);
      })
      .catch((err) => {
        if (!active) return;
        const described = describeLandedCostError(err);
        setListError(`${described.title}: ${described.detail}`);
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => {
      active = false;
    };
  }, [isAuthenticated, refreshKey, resetPrivateState]);

  const selectEstimate = (estimateId: string) => {
    requestGate.current.deactivate();
    setRequesting(false);
    setSelectedId(estimateId);
    setInsight(null);
    setInsightError(null);
  };

  const requestInsight = async () => {
    if (!selectedId || requesting) return;
    const requestId = selectedId;
    requestGate.current.activate(requestId);
    setRequesting(true);
    setInsight(null);
    setInsightError(null);
    try {
      const response = await landedCostApi.insight(
        landedCostInsightRequest(requestId, listing.id),
      );
      if (requestGate.current.isActive(requestId)) setInsight(response);
    } catch (err) {
      if (requestGate.current.isActive(requestId)) {
        const described = describeLandedCostError(err);
        setInsightError(`${described.title}: ${described.detail}`);
      }
    } finally {
      if (requestGate.current.isActive(requestId)) setRequesting(false);
    }
  };

  if (!isAuthenticated) {
    return (
      <Banner
        tone="warning"
        message="Sign in to request a landed-cost insight for your saved estimates."
      />
    );
  }

  return (
    <View style={styles.panel}>
      <SectionTitle
        title="Landed-cost insight"
        subtitle={`Owner-only saved estimate for ${listing.title}`}
      />
      <Text style={[styles.meta, { color: theme.inkSecondary }]}>
        This is separate from the listing-price deal evaluation. Select one of
        your saved estimates; nothing is requested automatically.
      </Text>

      {listError ? (
        <View style={styles.errorWrap}>
          <Banner tone="danger" message={listError} />
        </View>
      ) : null}

      {loadingList ? (
        <LoadingState label="Loading your saved estimates..." />
      ) : estimates.length === 0 ? (
        <EmptyState
          title="No saved estimates"
          description="Create a landed-cost estimate from an offer first."
        />
      ) : (
        <View style={styles.chipWrap}>
          {estimates.map((estimate) => (
            <Button
              key={estimate.id}
              label={`${humanizeIdentifier(estimate.status)} · ${estimate.listing_title ?? estimate.listing_id?.slice(0, 8) ?? 'estimate'} · ${formatMoneyString(estimate.total)}`}
              size="sm"
              variant={selectedId === estimate.id ? 'primary' : 'secondary'}
              onPress={() => selectEstimate(estimate.id)}
            />
          ))}
        </View>
      )}

      <View style={styles.actionRow}>
        <Button
          label="Request insight"
          size="sm"
          loading={requesting}
          disabled={!selectedId || requesting}
          onPress={() => void requestInsight()}
        />
        {selectedId ? (
          <Button
            label="Clear"
            size="sm"
            variant="ghost"
            onPress={() => {
              requestGate.current.deactivate();
              setRequesting(false);
              setSelectedId(null);
              setInsight(null);
              setInsightError(null);
            }}
          />
        ) : null}
      </View>

      {insightError ? (
        <View style={styles.errorWrap}>
          <Banner tone="danger" message={insightError} />
          <Button
            label="Retry insight"
            size="sm"
            variant="secondary"
            disabled={!selectedId || requesting}
            onPress={() => void requestInsight()}
          />
        </View>
      ) : null}

      {insight ? <InsightView insight={insight} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
    paddingTop: Spacing.two,
  },
  result: {
    gap: Spacing.three,
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  summaryBox: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
    gap: 6,
  },
  summaryRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  label: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  value: {
    fontSize: 14,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  total: {
    fontSize: 18,
    fontWeight: '800',
    fontFamily: Fonts.sans,
  },
  meta: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  errorWrap: {
    gap: 8,
    alignItems: 'flex-start',
  },
  stack: {
    gap: 5,
  },
});
