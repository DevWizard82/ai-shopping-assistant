import { StyleSheet, Text, View } from 'react-native';

import type {
  CostLineRead,
  LandedCostEstimateRead,
} from '@/api';
import { Badge, Banner, SectionTitle } from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { formatShortDate } from '@/lib/format';
import {
  formatDecimalString,
  formatMoneyString,
  humanizeIdentifier,
  landedCostStatusLabel,
  landedCostStatusTone,
} from '@/lib/landed-cost';

function lineTone(status: string) {
  if (status === 'known') return 'success' as const;
  if (status === 'estimated') return 'warning' as const;
  if (status === 'unknown') return 'danger' as const;
  return 'neutral' as const;
}

function CostLine({ line }: { line: CostLineRead }) {
  const theme = useTheme();
  return (
    <View style={[styles.lineRow, { borderTopColor: theme.border }]}>
      <View style={styles.lineHeader}>
        <Text style={[styles.lineTitle, { color: theme.ink }]}>
          {humanizeIdentifier(line.component)}
        </Text>
        <Badge
          label={humanizeIdentifier(line.status)}
          tone={lineTone(line.status)}
          dot
        />
        {line.rate ? <Badge label={`rate ${line.rate}`} tone="accent" /> : null}
      </View>

      <Text style={[styles.amount, { color: theme.ink }]}>
        {line.amount
          ? formatMoneyString(line.amount)
          : 'Amount unavailable'}
      </Text>

      {line.source_amount ? (
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          Original: {formatMoneyString(line.source_amount)}
        </Text>
      ) : null}
      {line.basis ? (
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          Basis: {formatMoneyString(line.basis)}
        </Text>
      ) : null}
      {line.exchange_rate ? (
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          FX {line.exchange_rate.base}→{line.exchange_rate.quote} @{' '}
          {formatDecimalString(line.exchange_rate.rate)}
          {line.exchange_rate.source ? ` · ${line.exchange_rate.source}` : ''}
        </Text>
      ) : null}
      {line.rule ? (
        <Text style={[styles.meta, { color: theme.inkTertiary }]}>
          Rule {line.rule.rule_id}@{line.rule.version}
          {line.rule.source ? ` · ${line.rule.source}` : ''}
        </Text>
      ) : null}
      {line.explanation ? (
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          {line.explanation}
        </Text>
      ) : null}
      {line.provenance ? (
        <Text style={[styles.meta, { color: theme.inkTertiary }]}>
          {line.provenance}
        </Text>
      ) : null}
    </View>
  );
}

export function LandedCostEstimateView({
  estimate,
}: {
  estimate: LandedCostEstimateRead;
}) {
  const theme = useTheme();
  const isComplete = estimate.status === 'complete';
  const isPartial = estimate.status === 'partial';

  return (
    <View style={styles.panel}>
      <View style={styles.header}>
        <Badge
          label={landedCostStatusLabel(estimate.status)}
          tone={landedCostStatusTone(estimate.status)}
          dot
        />
        <Text style={[styles.meta, { color: theme.inkTertiary }]}>
          Created {formatShortDate(estimate.created_at)} · calculator{' '}
          {estimate.calculator_version} · as of {estimate.as_of}
        </Text>
      </View>

      {isComplete ? (
        <Banner
          tone="success"
          message="Complete estimate. All required components resolved."
        />
      ) : isPartial ? (
        <Banner
          tone="warning"
          message="Partial estimate: the displayed total is not a complete landed cost. Unknown components are excluded, never treated as zero."
        />
      ) : (
        <Banner
          tone="danger"
          message="Landed cost unavailable. No meaningful total could be calculated."
        />
      )}

      <View
        style={[
          styles.summaryBox,
          { borderColor: theme.border, backgroundColor: theme.surface },
        ]}>
        <View style={styles.summaryRow}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Item price
          </Text>
          <Text style={[styles.summaryValue, { color: theme.ink }]}>
            {formatMoneyString(estimate.item_price)}
          </Text>
        </View>
        <View style={styles.summaryRow}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Known subtotal
          </Text>
          <Text style={[styles.summaryValue, { color: theme.ink }]}>
            {formatMoneyString(estimate.known_subtotal)}
          </Text>
        </View>
        <View style={styles.summaryRow}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Estimated subtotal
          </Text>
          <Text style={[styles.summaryValue, { color: theme.ink }]}>
            {formatMoneyString(estimate.estimated_subtotal)}
          </Text>
        </View>
        <View style={styles.summaryRow}>
          <Text style={[styles.label, { color: theme.inkSecondary }]}>
            Exact total
          </Text>
          <Text style={[styles.summaryValue, { color: theme.ink }]}>
            {formatMoneyString(estimate.exact_total)}
          </Text>
        </View>
        <View
          style={[
            styles.summaryRow,
            styles.totalHighlight,
            { backgroundColor: theme.surfaceSubtle },
          ]}>
          <Text style={[styles.totalLabel, { color: theme.ink }]}>
            Display total ({estimate.display_currency})
          </Text>
          <Text style={[styles.totalValue, { color: theme.primary }]}>
            {formatMoneyString(estimate.total)}
          </Text>
        </View>
      </View>

      <SectionTitle title="Cost breakdown" />
      <View
        style={[
          styles.box,
          { borderColor: theme.border, backgroundColor: theme.surface },
        ]}>
        {estimate.lines.map((line, index) => (
          <View
            key={`${index}-${line.component}`}
            style={index === 0 ? undefined : [styles.topBorder, { borderTopColor: theme.border }]}>
            <CostLine line={line} />
          </View>
        ))}
      </View>

      <SectionTitle title="Customs resolution" />
      <View style={styles.tagRow}>
        <Badge
          label={estimate.customs_resolution.status}
          tone={
            estimate.customs_resolution.status === 'resolved'
              ? 'success'
              : 'warning'
          }
        />
        {estimate.customs_resolution.reasons.map((reason) => (
          <Text
            key={reason}
            style={[styles.meta, { color: theme.inkSecondary }]}>
            {reason}
          </Text>
        ))}
      </View>

      {estimate.missing.length > 0 ? (
        <>
          <SectionTitle title="Missing requirements" />
          <View style={styles.stack}>
            {estimate.missing.map((item, index) => (
              <Text
                key={`${index}-${item.component}`}
                style={[styles.meta, { color: theme.crimson }]}>
                {humanizeIdentifier(item.component)}: {item.reason}
              </Text>
            ))}
          </View>
        </>
      ) : null}

      {estimate.fx_snapshots.length > 0 ? (
        <>
          <SectionTitle title="FX snapshots used" />
          <View style={styles.stack}>
            {estimate.fx_snapshots.map((snapshot) => (
              <Text
                key={`${snapshot.base}-${snapshot.quote}-${snapshot.captured_at}`}
                style={[styles.meta, { color: theme.inkSecondary }]}>
                {snapshot.base}→{snapshot.quote} @{' '}
                {formatDecimalString(snapshot.rate)}
                {snapshot.source ? ` · ${snapshot.source}` : ''}
                {snapshot.provider_id ? ` · ${snapshot.provider_id}` : ''}
                {` · observed ${snapshot.observed_at ? formatShortDate(snapshot.observed_at) : 'missing'}`}
                {` · captured ${formatShortDate(snapshot.captured_at)}`}
              </Text>
            ))}
          </View>
        </>
      ) : null}

      {estimate.fx_errors.length > 0 ? (
        <>
          <SectionTitle title="FX resolution errors" />
          <View style={styles.stack}>
            {estimate.fx_errors.map((item) => (
              <Text
                key={`${item.base}-${item.quote}-${item.reason}`}
                style={[styles.meta, { color: theme.crimson }]}>
                {item.base}→{item.quote}: {item.reason}
              </Text>
            ))}
          </View>
        </>
      ) : null}

      <Text style={[styles.disclaimer, { color: theme.inkTertiary }]}>
        This is an estimate, not a customs declaration or a legal guarantee.
        Empty customs or FX data is shown as unresolved, never as zero tax.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
  },
  header: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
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
    fontSize: 13,
    fontFamily: Fonts.sans,
  },
  summaryValue: {
    fontSize: 14,
    fontWeight: '600',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  totalHighlight: {
    marginTop: 4,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: Radii.sm,
  },
  totalLabel: {
    fontSize: 13.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  totalValue: {
    fontSize: 18,
    fontWeight: '800',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  box: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: 'hidden',
  },
  lineRow: {
    paddingHorizontal: 14,
    paddingVertical: 11,
    gap: 5,
  },
  lineHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  lineTitle: {
    fontSize: 14,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  amount: {
    fontSize: 15,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  meta: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  stack: {
    gap: 6,
  },
  topBorder: {
    borderTopWidth: 1,
  },
  disclaimer: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
});
