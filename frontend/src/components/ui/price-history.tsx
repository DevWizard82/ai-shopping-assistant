import { TrendingDown, TrendingUp } from 'lucide-react-native';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { PriceHistoryRead } from '@/api';
import { Badge, MonoText, PriceText } from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import {
  formatMoney,
  formatRelativePercent,
  formatShortDate,
  toNumber,
} from '@/lib/format';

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

  const numericValues = points
    .map((pt) => toNumber(pt.price))
    .filter((n): n is number => n !== null);
  const minVal = numericValues.length > 0 ? Math.min(...numericValues) : 0;
  const maxVal = numericValues.length > 0 ? Math.max(...numericValues) : 1;
  const spread = maxVal - minVal || 1;

  const first = numericValues[0];
  const latest =
    toNumber(currentPrice) ?? numericValues[numericValues.length - 1];
  const delta =
    first !== undefined && latest !== undefined
      ? formatRelativePercent(latest, first)
      : null;

  return (
    <View style={styles.wrap}>
      <View style={styles.summaryRow}>
        <View style={styles.metricCol}>
          <Text style={[styles.metricLabel, { color: theme.inkTertiary }]}>
            LOWEST RECORDED
          </Text>
          <PriceText size="sm" tone="emerald">
            {formatMoney(minVal, currency)}
          </PriceText>
        </View>
        <View style={styles.metricCol}>
          <Text style={[styles.metricLabel, { color: theme.inkTertiary }]}>
            HIGHEST RECORDED
          </Text>
          <PriceText size="sm" tone="ink">
            {formatMoney(maxVal, currency)}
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
          {points.slice(-12).map((pt) => {
            const val = toNumber(pt.price) ?? minVal;
            const ratio =
              numericValues.length === 1
                ? 0.65
                : 0.25 + ((val - minVal) / spread) * 0.75;
            const isLowest = val === minVal;
            return (
              <View key={pt.id} style={styles.barCol}>
                <View style={styles.barTrack}>
                  <View
                    style={[
                      styles.barFill,
                      {
                        height: `${Math.round(ratio * 100)}%`,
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
          .map((pt) => (
            <View
              key={pt.id}
              style={[
                styles.pointRow,
                { borderBottomColor: theme.border },
              ]}>
              <PriceText size="sm">{formatMoney(pt.price, pt.currency)}</PriceText>
              <MonoText>{formatShortDate(pt.recorded_at)}</MonoText>
            </View>
          ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    gap: Spacing.two + 6,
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
