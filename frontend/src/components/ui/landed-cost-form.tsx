import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  landedCostApi,
  type ImportRegime,
  type LandedCostEstimateRead,
  type ListingRead,
  type LogisticsCostStatus,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  Field,
  SectionTitle,
  SegmentedControl,
} from '@/components/ui/basic';
import { LandedCostEstimateView } from '@/components/ui/landed-cost-estimate';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { describeLandedCostError, formatMoneyString } from '@/lib/landed-cost';

interface CostDraft {
  amount: string;
  currency: string;
  status: Extract<LogisticsCostStatus, 'known' | 'estimated'>;
}

const AMOUNT_PATTERN = /^\d+(?:\.\d+)?$/;
const CURRENCY_PATTERN = /^[A-Za-z]{3}$/;

function emptyCost(currency: string): CostDraft {
  return { amount: '', currency, status: 'known' };
}

function CostFields({
  label,
  value,
  onChange,
}: {
  label: string;
  value: CostDraft;
  onChange: (next: CostDraft) => void;
}) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.costGroup,
        {
          backgroundColor: theme.surfaceWarm,
          borderColor: theme.borderLight,
        },
      ]}>
      <Text style={[styles.costLabel, { color: theme.ink }]}>{label}</Text>
      <View style={styles.twoCol}>
        <View style={styles.flexOne}>
          <Field
            label="Amount (optional)"
            value={value.amount}
            onChangeText={(amount) => onChange({ ...value, amount })}
            placeholder="Leave blank to keep unknown"
            keyboardType="decimal-pad"
          />
        </View>
        <View style={styles.currencyCol}>
          <Field
            label="Currency"
            value={value.currency}
            onChangeText={(currency) =>
              onChange({ ...value, currency: currency.toUpperCase() })
            }
            maxLength={3}
            autoCapitalize="characters"
          />
        </View>
      </View>
      <SegmentedControl
        value={value.status}
        onChange={(status) => onChange({ ...value, status })}
        options={[
          { value: 'known', label: 'Known' },
          { value: 'estimated', label: 'Estimated' },
        ]}
      />
    </View>
  );
}

export function LandedCostForm({
  listing,
  onCreated,
  onCancel,
}: {
  listing: ListingRead;
  onCreated?: (estimate: LandedCostEstimateRead) => void;
  onCancel?: () => void;
}) {
  const theme = useTheme();
  const [importRegime, setImportRegime] = useState<ImportRegime | null>(null);
  const [hsCode, setHsCode] = useState('');
  const [origin, setOrigin] = useState('');
  const [shipping, setShipping] = useState(emptyCost(listing.currency));
  const [insurance, setInsurance] = useState(emptyCost(listing.currency));
  const [domestic, setDomestic] = useState(emptyCost(listing.currency));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<LandedCostEstimateRead | null>(null);

  const validateCost = (
    cost: CostDraft,
    label: string,
  ):
    | {
        ok: true;
        value?: {
          status: 'known' | 'estimated';
          amount: string;
          currency: string;
        };
      }
    | { ok: false; message: string } => {
    const amount = cost.amount.trim();
    if (!amount) return { ok: true };
    if (!AMOUNT_PATTERN.test(amount)) {
      return { ok: false, message: `${label}: enter a non-negative decimal amount.` };
    }
    if (!CURRENCY_PATTERN.test(cost.currency.trim())) {
      return { ok: false, message: `${label}: enter a three-letter currency.` };
    }
    return {
      ok: true,
      value: {
        status: cost.status,
        amount,
        currency: cost.currency.trim().toUpperCase(),
      },
    };
  };

  const submit = async () => {
    if (submitting) return;
    if (!importRegime) {
      setError('Choose the import regime that applies.');
      return;
    }
    if (origin.trim() && !/^[A-Za-z]{2}$/.test(origin.trim())) {
      setError('Country of origin must be a two-letter country code.');
      return;
    }

    const shippingValue = validateCost(shipping, 'Shipping');
    if (!shippingValue.ok) return setError(shippingValue.message);
    const insuranceValue = validateCost(insurance, 'Insurance');
    if (!insuranceValue.ok) return setError(insuranceValue.message);
    const domesticValue = validateCost(domestic, 'Domestic delivery');
    if (!domesticValue.ok) return setError(domesticValue.message);

    setSubmitting(true);
    setError(null);
    try {
      const estimate = await landedCostApi.create({
        listing_id: listing.id,
        import_regime: importRegime,
        hs_code: hsCode.trim() || null,
        country_of_origin: origin.trim().toUpperCase() || null,
        shipping: shippingValue.value
          ? { ...shippingValue.value, source: 'manual entry' }
          : null,
        insurance: insuranceValue.value
          ? { ...insuranceValue.value, source: 'manual entry' }
          : null,
        domestic_delivery: domesticValue.value
          ? { ...domesticValue.value, source: 'manual entry' }
          : null,
      });
      setCreated(estimate);
      onCreated?.(estimate);
    } catch (err) {
      setError(
        `${describeLandedCostError(err).title}: ${describeLandedCostError(err).detail}`,
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <View style={styles.panel}>
      <SectionTitle
        title="Estimate landed cost"
        subtitle={listing.title}
      />
      <View style={styles.tagRow}>
        <Badge label={listing.currency} tone="accent" />
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          Listing price {formatMoneyString({ amount: listing.price, currency: listing.currency })}
        </Text>
      </View>

      <Text style={[styles.helper, { color: theme.inkSecondary }]}>
        Choose the import regime. HS code and origin are optional facts; leave
        them blank if unknown. Missing customs or FX data is reported by the
        backend, not guessed here.
      </Text>

      <View style={styles.chipWrap}>
        <Button
          label="Personal import"
          size="sm"
          variant={importRegime === 'personal' ? 'primary' : 'secondary'}
          onPress={() => setImportRegime('personal')}
        />
        <Button
          label="Commercial import"
          size="sm"
          variant={importRegime === 'commercial' ? 'primary' : 'secondary'}
          onPress={() => setImportRegime('commercial')}
        />
      </View>

      <View style={styles.twoCol}>
        <View style={styles.flexOne}>
          <Field
            label="HS code (optional)"
            value={hsCode}
            onChangeText={setHsCode}
            placeholder="8517.13"
          />
        </View>
        <View style={styles.flexOne}>
          <Field
            label="Country of origin (optional)"
            value={origin}
            onChangeText={setOrigin}
            placeholder="FR"
            maxLength={2}
            autoCapitalize="characters"
          />
        </View>
      </View>

      <CostFields label="International shipping" value={shipping} onChange={setShipping} />
      <CostFields label="Insurance" value={insurance} onChange={setInsurance} />
      <CostFields label="Domestic delivery" value={domestic} onChange={setDomestic} />

      {error ? <Banner tone="danger" message={error} /> : null}

      <View style={styles.actions}>
        {onCancel ? (
          <Button label="Close" variant="ghost" onPress={onCancel} />
        ) : null}
        <Button
          label="Calculate estimate"
          loading={submitting}
          disabled={submitting || !importRegime}
          onPress={() => void submit()}
        />
      </View>

      {created ? (
        <View style={[styles.resultWrap, { borderTopColor: theme.border }]}>
          <LandedCostEstimateView estimate={created} />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    gap: Spacing.three,
    paddingTop: Spacing.two,
  },
  costGroup: {
    gap: 10,
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 12,
  },
  costLabel: {
    fontSize: 13,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  twoCol: {
    flexDirection: 'row',
    gap: Spacing.two + 4,
    alignItems: 'flex-end',
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 180,
  },
  currencyCol: {
    width: 96,
  },
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  helper: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  meta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  actions: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 8,
    flexWrap: 'wrap',
  },
  resultWrap: {
    borderTopWidth: 1,
    paddingTop: Spacing.three,
  },
});
