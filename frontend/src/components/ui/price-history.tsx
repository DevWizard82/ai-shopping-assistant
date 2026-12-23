import { TrendingDown, TrendingUp } from 'lucide-react-native';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { PriceHistoryRead } from '@/api';
import { Badge, MonoText, PriceText } from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { formatShortDate } from '@/lib/format';
import { formatDecimalString } from '@/lib/landed-cost';
import {
  compareDecimals,
  decimalBarPercent,
  decimalChangePercent,
  decimalMinMax,
  groupByCurrency,
} from '@/lib/price-history';

function formatPrice(value: string, currency: string): string {
  return `${formatDecimalString(value)} ${currency}`;
}

function CurrencyHistory({
  currency,
  points,
  currentPrice,
}: {
  currency: string;
  points: PriceHistoryRead[];
  currentPrice?: string;
}) {
  const theme = useTheme();
  const values = points.map((point) => point.price);
  const bounds = decimalMinMax(values);
  if (!bounds) return null;

  // The API returns newest first; compare the oldest observation to the latest.
  const latest = currentPrice ?? points[0].price;
  const oldest = points[points.length - 1].price;
  const delta = decimalChangePercent(oldest, latest);

  return (
    <View style={styles.group}>
      <View style={styles.summaryRow}>
        <Badge label={currency} tone="accent" />
        <View style={styles.metricCol}>
          <Text style={[styles.metricLabel, { color: theme.inkTertiary }]}>
            LOWEST RECORDED
          </Text>
          <PriceText size="sm" tone="emerald">
            {formatPrice(bounds.min, currency)}
          </PriceText>
        </View>
        <View style={styles.metricCol}>
          <Text style={[styles.metricLabel, { color: theme.inkTertiary }]}>
            HIGHEST RECORDED
          </Text>
          <PriceText size="sm" tone="ink">
            {formatPrice(bounds.max, currency)}
          </PriceText>
        </View>
        {delta && delta.direction !== 'flat' ? (
          <Badge
            label={delta.label}
            tone={delta.direction === 'down' ? 'success' : 'danger'}
            icon={
              delta.direction === 'down' ? (
                <TrendingDown size={13} color={theme.emerald} strokeWidth={1.8} />
              ) : (
                <TrendingUp size={13} color={theme.crimson} strokeWidth={1.8} />
              )
            }
          />
        ) : null}
      </View>

      <View
        style={[
          styles.chartBox,
          { backgroundColor: theme.surfaceWarm, borderColor: theme.border },
        ]}>
        <View style={styles.barsRow}>
          {points
            .slice(0, 12)
            .reverse()
            .map((point) => {
              const isLowest = compareDecimals(point.price, bounds.min) === 0;
            return (
              <View key={point.id} style={styles.barCol}>
                <View style={styles.barTrack}>
                  <View
                    style={[
                      styles.barFill,
                      {
                        height: decimalBarPercent(
                          point.price,
                          bounds.min,
                          bounds.max,
                        ),
                        backgroundColor: isLowest
                          ? theme.secondary
                          : theme.primary,
                      },
                    ]}
                  />
                </View>
              </View>
            );
          })}
        </View>
      </View>

      <View style={styles.rowsWrap}>
        {points
          .slice()
          .reverse()
          .map((point) => (
            <View
              key={point.id}
              style={[
                styles.pointRow,
                { borderBottomColor: theme.border },
              ]}>
              <PriceText size="sm">
                {formatPrice(point.price, point.currency)}
              </PriceText>
              <MonoText>{formatShortDate(point.observed_at)}</MonoText>
            </View>
          ))}
      </View>
    </View>
  );
}

export function PriceHistoryPanel({
  points,
  currentPrice,
  currency,
}: {
  points: PriceHistoryRead[];
  currentPrice?: string;
  currency: string;
}) {
  const theme = useTheme();

  if (points.length === 0) {
    return (
      <Text style={[styles.emptyCopy, { color: theme.inkSecondary }]}>
        No historical price snapshots recorded for this offer yet.
      </Text>
    );
  }

  const groups = groupByCurrency(points);

  return (
    <View style={styles.wrap}>
      {groups.length > 1 ? (
        <Text style={[styles.warning, { color: theme.amber }]}>
          This history contains multiple currencies. Each currency is shown
          separately; amounts cannot be compared without an explicit conversion.
        </Text>
      ) : null}
      {groups.map((group) => (
        <CurrencyHistory
          key={group.currency}
          currency={group.currency}
          points={group.points}
          currentPrice={
            group.currency === currency ? currentPrice : undefined
          }
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    gap: Spacing.two + 6,
  },
  group: {
    gap: Spacing.two + 4,
  },
  warning: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  emptyCopy: {
    fontSize: 13,
    lineHeight: 20,
    fontFamily: Fonts.sans,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: Spacing.three,
  },
  metricCol: {
    gap: 3,
  },
  metricLabel: {
    fontSize: 10,
    letterSpacing: 1.6,
    fontFamily: Fonts.sans,
  },
  chartBox: {
    borderWidth: 1,
    borderRadius: Radii.none,
    padding: Spacing.three,
  },
  barsRow: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    height: 76,
    gap: 8,
  },
  barCol: {
    flex: 1,
    height: '100%',
    justifyContent: 'flex-end',
  },
  barTrack: {
    width: '100%',
    height: '100%',
    justifyContent: 'flex-end',
    alignItems: 'center',
  },
  barFill: {
    width: '100%',
    maxWidth: 24,
    borderRadius: Radii.none,
    minHeight: 8,
  },
  rowsWrap: {
    gap: 2,
  },
  pointRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 9,
    borderBottomWidth: 1,
  },
});
