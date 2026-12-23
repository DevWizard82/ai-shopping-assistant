import { RefreshCw } from 'lucide-react-native';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  matchingApi,
  type ProductMatchResultRead,
  type ProductRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  LoadingState,
  SectionTitle,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import {
  directionLabel,
  directionTone,
  outcomeLabel,
  outcomeTone,
  relationLabel,
  relationTone,
} from '@/lib/matching';

function unique(values: string[]): string[] {
  return Array.from(new Set(values));
}

export function ProductMatchingPanel({
  product,
  products,
  isAuthenticated,
}: {
  product: ProductRead;
  products: ProductRead[];
  isAuthenticated: boolean;
}) {
  const theme = useTheme();
  const [rightProductId, setRightProductId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ProductMatchResultRead | null>(null);
  const [error, setError] = useState<string | null>(null);

  const others = products.filter((item) => item.id !== product.id);
  const rightProduct = others.find((item) => item.id === rightProductId);
  const unresolvedFamily = result
    ? unique([
        ...result.family.left_family_key.unresolved,
        ...result.family.right_family_key.unresolved,
      ])
    : [];

  const runMatch = async () => {
    if (!rightProductId) return;
    setLoading(true);
    setError(null);
    try {
      setResult(await matchingApi.matchProduct(product.id, rightProductId));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : 'Could not run product match');
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.panel}>
      <SectionTitle
        title="Product matching"
        subtitle="Compare this product with another persisted product. Matching policy runs on the server."
      />

      {!isAuthenticated ? (
        <Banner
          tone="warning"
          message="Sign in to run product matching. The backend requires an authenticated active user."
        />
      ) : others.length === 0 ? (
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          Add another product to compare against this one.
        </Text>
      ) : (
        <>
          <Text style={[styles.pickerLabel, { color: theme.inkSecondary }]}>
            Compare with
          </Text>
          <View style={styles.chipWrap}>
            {others.map((item) => (
              <Button
                key={item.id}
                label={item.name}
                size="sm"
                variant={rightProductId === item.id ? 'primary' : 'secondary'}
                onPress={() => {
                  setRightProductId(item.id);
                  setResult(null);
                  setError(null);
                }}
              />
            ))}
          </View>

          <View style={styles.actionRow}>
            <Button
              label="Run match"
              size="sm"
              loading={loading}
              disabled={!rightProductId}
              onPress={() => void runMatch()}
            />
            {rightProduct ? (
              <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                {product.name} ↔ {rightProduct.name}
              </Text>
            ) : null}
          </View>
        </>
      )}

      {error ? (
        <View style={styles.errorWrap}>
          <Banner tone="danger" message={error} />
          <Button
            label="Retry"
            variant="secondary"
            size="sm"
            icon={<RefreshCw size={13} color={theme.ink} strokeWidth={2} />}
            onPress={() => void runMatch()}
          />
        </View>
      ) : null}

      {loading ? <LoadingState label="Evaluating product match..." /> : null}

      {!loading && result ? (
        <View
          style={[
            styles.resultBox,
            { borderColor: theme.border, backgroundColor: theme.surface },
          ]}>
          <View style={styles.resultHeader}>
            <Badge
              label={relationLabel(result.relation)}
              tone={relationTone(result.relation)}
              dot
            />
            <Badge
              label={`Family: ${outcomeLabel(result.family.outcome)}`}
              tone={outcomeTone(result.family.outcome)}
            />
            <Badge
              label={
                result.variant
                  ? `Variant: ${outcomeLabel(result.variant.outcome)}`
                  : 'Variant: not evaluated'
              }
              tone={result.variant ? outcomeTone(result.variant.outcome) : 'neutral'}
            />
          </View>

          {result.explanation.length > 0 ? (
            <View style={styles.explanation}>
              {result.explanation.map((line, index) => (
                <Text
                  key={`${index}-${line}`}
                  style={[styles.explanationText, { color: theme.ink }]}>
                  • {line}
                </Text>
              ))}
            </View>
          ) : null}

          {result.configuration_issues.length > 0 ? (
            <Banner
              tone="warning"
              message={`Configuration: ${result.configuration_issues.join(' · ')}`}
            />
          ) : null}

          {unresolvedFamily.length > 0 ? (
            <View style={styles.chipWrap}>
              <Text style={[styles.meta, { color: theme.inkSecondary }]}>
                Family unresolved:
              </Text>
              {unresolvedFamily.map((item) => (
                <Badge key={item} label={item} tone="warning" />
              ))}
            </View>
          ) : null}

          {result.variant && result.variant.unresolved_attributes.length > 0 ? (
            <View style={styles.chipWrap}>
              <Text style={[styles.meta, { color: theme.inkSecondary }]}>
                Variant unresolved:
              </Text>
              {result.variant.unresolved_attributes.map((item) => (
                <Badge key={item} label={item} tone="warning" />
              ))}
            </View>
          ) : null}

          <View style={styles.signals}>
            <Text style={[styles.pickerLabel, { color: theme.inkSecondary }]}>
              Signals ({result.signals.length})
            </Text>
            {result.signals.length === 0 ? (
              <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                No signals returned.
              </Text>
            ) : (
              result.signals.map((signal, index) => (
                <View
                  key={`${index}-${signal.kind}-${signal.attribute_key ?? ''}-${signal.explanation}`}
                  style={[styles.signalRow, { borderTopColor: theme.border }]}>
                  <View style={styles.signalBadges}>
                    <Badge
                      label={directionLabel(signal.direction)}
                      tone={directionTone(signal.direction)}
                    />
                    <Badge label={signal.strength} />
                    <Text style={[styles.meta, { color: theme.inkTertiary }]}>
                      {signal.kind}
                      {signal.attribute_key ? ` · ${signal.attribute_key}` : ''}
                    </Text>
                  </View>
                  <Text style={[styles.signalText, { color: theme.inkSecondary }]}>
                    {signal.explanation}
                  </Text>
                </View>
              ))
            )}
          </View>

          <Text style={[styles.meta, { color: theme.inkTertiary }]}>
            Matching is read-only: no products are merged or modified.
          </Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
  },
  pickerLabel: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 10,
  },
  meta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  errorWrap: {
    gap: 8,
    alignItems: 'flex-start',
  },
  resultBox: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
    gap: Spacing.three,
  },
  resultHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  explanation: {
    gap: 4,
  },
  explanationText: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  signals: {
    gap: 8,
  },
  signalRow: {
    borderTopWidth: 1,
    paddingTop: 8,
    gap: 4,
  },
  signalBadges: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  signalText: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
});
