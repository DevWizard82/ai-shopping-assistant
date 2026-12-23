import { ChevronDown, ChevronUp } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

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

const ORIGIN_PRESETS = [
  { code: 'FR', label: 'France' },
  { code: 'ES', label: 'Spain' },
  { code: 'US', label: 'USA' },
  { code: 'CN', label: 'China' },
  { code: 'DE', label: 'Germany' },
  { code: 'MA', label: 'Morocco' },
] as const;

const HS_PRESETS = [
  { code: '8517.13', label: 'Smartphone' },
  { code: '8518.30', label: 'Headphones' },
  { code: '8471.30', label: 'Laptop' },
  { code: '8528.52', label: 'Monitor' },
] as const;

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
            placeholder="Leave blank if unknown"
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
  const [showLogistics, setShowLogistics] = useState(false);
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
      return {
        ok: false,
        message: `${label}: enter a non-negative decimal amount.`,
      };
    }
    if (!CURRENCY_PATTERN.test(cost.currency.trim())) {
      return {
        ok: false,
        message: `${label}: enter a three-letter currency.`,
      };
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
      const described = describeLandedCostError(err);
      setError(`${described.title}: ${described.detail}`);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <View style={styles.panel}>
      <SectionTitle
        title="Estimate total cost in MAD"
        subtitle={listing.title}
      />

      <View style={styles.tagRow}>
        <Badge label={listing.currency} tone="accent" />
        <Text style={[styles.meta, { color: theme.inkSecondary }]}>
          Store price{' '}
          {formatMoneyString({
            amount: listing.price,
            currency: listing.currency,
          })}
        </Text>
      </View>

      {/* Step 1: Import Regime */}
      <View style={styles.stepGroup}>
        <Text style={[styles.stepLabel, { color: theme.ink }]}>
          Import type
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
      </View>

      {/* Step 2: Quick Country of Origin presets */}
      <View style={styles.stepGroup}>
        <Text style={[styles.stepLabel, { color: theme.ink }]}>
          Ships from (optional)
        </Text>
        <View style={styles.chipWrap}>
          {ORIGIN_PRESETS.map((preset) => {
            const active = origin.trim().toUpperCase() === preset.code;
            return (
              <Pressable
                key={preset.code}
                onPress={() => setOrigin(active ? '' : preset.code)}
                style={({ pressed }) => [
                  styles.presetChip,
                  {
                    backgroundColor: active
                      ? theme.ctaBg
                      : theme.surfaceSubtle,
                    borderColor: active ? theme.ctaBg : theme.borderLight,
                    opacity: pressed ? 0.85 : 1,
                  },
                ]}>
                <Text
                  style={[
                    styles.presetChipText,
                    { color: active ? theme.ctaText : theme.inkBody },
                  ]}>
                  {preset.label} ({preset.code})
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {/* Step 3: Quick Product / HS presets */}
      <View style={styles.stepGroup}>
        <Text style={[styles.stepLabel, { color: theme.ink }]}>
          Product category / HS code (optional)
        </Text>
        <View style={styles.chipWrap}>
          {HS_PRESETS.map((preset) => {
            const active = hsCode.trim() === preset.code;
            return (
              <Pressable
                key={preset.code}
                onPress={() => setHsCode(active ? '' : preset.code)}
                style={({ pressed }) => [
                  styles.presetChip,
                  {
                    backgroundColor: active
                      ? theme.ctaBg
                      : theme.surfaceSubtle,
                    borderColor: active ? theme.ctaBg : theme.borderLight,
                    opacity: pressed ? 0.85 : 1,
                  },
                ]}>
                <Text
                  style={[
                    styles.presetChipText,
                    { color: active ? theme.ctaText : theme.inkBody },
                  ]}>
                  {preset.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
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
            label="Country code (optional)"
            value={origin}
            onChangeText={setOrigin}
            placeholder="FR"
            maxLength={2}
            autoCapitalize="characters"
          />
        </View>
      </View>

      {/* Collapsible Logistics Costs for clean mobile height */}
      <Pressable
        onPress={() => setShowLogistics((v) => !v)}
        style={[
          styles.logisticsToggle,
          {
            backgroundColor: theme.surfaceSubtle,
            borderColor: theme.borderLight,
          },
        ]}>
        <Text style={[styles.logisticsToggleText, { color: theme.ink }]}>
          {showLogistics
            ? 'Hide shipping, insurance & delivery inputs'
            : 'Add shipping, insurance or local delivery (optional)'}
        </Text>
        {showLogistics ? (
          <ChevronUp size={16} color={theme.inkSecondary} strokeWidth={1.9} />
        ) : (
          <ChevronDown size={16} color={theme.inkSecondary} strokeWidth={1.9} />
        )}
      </Pressable>

      {showLogistics ? (
        <View style={styles.logisticsStack}>
          <CostFields
            label="International shipping"
            value={shipping}
            onChange={setShipping}
          />
          <CostFields
            label="Insurance"
            value={insurance}
            onChange={setInsurance}
          />
          <CostFields
            label="Domestic delivery"
            value={domestic}
            onChange={setDomestic}
          />
        </View>
      ) : null}

      <Text style={[styles.helper, { color: theme.inkSecondary }]}>
        Missing customs or exchange-rate facts are reported transparently by the
        backend — never guessed or treated as zero.
      </Text>

      {error ? <Banner tone="danger" message={error} /> : null}

      <View style={styles.actions}>
        {onCancel ? (
          <Button label="Close" variant="ghost" onPress={onCancel} />
        ) : null}
        <Button
          label="Calculate MAD total"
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
  stepGroup: {
    gap: 8,
  },
  stepLabel: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  presetChip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  presetChipText: {
    fontSize: 12.5,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  logisticsToggle: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: Radii.md,
    borderWidth: 1,
  },
  logisticsToggleText: {
    flex: 1,
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  logisticsStack: {
    gap: Spacing.two + 4,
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
    minWidth: 160,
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
    fontSize: 12.5,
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
