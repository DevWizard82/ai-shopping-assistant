import { ArrowUp, SlidersHorizontal, X } from 'lucide-react-native';
import React, { useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { Field } from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

import { ModelSelector, type AssistantMode } from './sources-and-actions';

export function PromptInput({
  value,
  onChangeText,
  budgetMin = '',
  onChangeBudgetMin,
  budgetMax = '',
  onChangeBudgetMax,
  currency = 'MAD',
  onChangeCurrency,
  mode,
  onChangeMode,
  sending,
  onSend,
  placeholder = 'Ask ShopAI — e.g. ANC headphones under 3,500 MAD...',
}: {
  value: string;
  onChangeText: (text: string) => void;
  budgetMin?: string;
  onChangeBudgetMin?: (text: string) => void;
  budgetMax?: string;
  onChangeBudgetMax?: (text: string) => void;
  currency?: string;
  onChangeCurrency?: (text: string) => void;
  mode?: AssistantMode;
  onChangeMode?: (next: AssistantMode) => void;
  sending: boolean;
  onSend: () => void;
  placeholder?: string;
}) {
  const theme = useTheme();
  const [showBudget, setShowBudget] = useState(false);
  const canSend = value.trim().length >= 2 && !sending;
  const supportsBudget = Boolean(onChangeBudgetMin && onChangeBudgetMax);
  const supportsMode = Boolean(mode && onChangeMode);
  const hasBudget = supportsBudget && Boolean(budgetMin.trim() || budgetMax.trim());

  return (
    <View
      style={[
        styles.shell,
        {
          backgroundColor: theme.surface,
          borderColor: theme.borderStrong,
        },
      ]}>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={theme.inkTertiary}
        multiline
        style={[styles.input, { color: theme.ink }]}
        onSubmitEditing={() => {
          if (canSend) onSend();
        }}
      />

      {supportsBudget && showBudget ? (
        <View
          style={[
            styles.budgetDrawer,
            {
              backgroundColor: theme.surfaceSubtle,
              borderColor: theme.borderLight,
            },
          ]}>
          <View style={styles.budgetRow}>
            <View style={styles.flexOne}>
              <Field
                label="Min"
                value={budgetMin}
                onChangeText={onChangeBudgetMin!}
                placeholder="0"
                keyboardType="decimal-pad"
              />
            </View>
            <View style={styles.flexOne}>
              <Field
                label="Max"
                value={budgetMax}
                onChangeText={onChangeBudgetMax!}
                placeholder="3500"
                keyboardType="decimal-pad"
              />
            </View>
            <View style={styles.currencyCol}>
              <Field
                label="Currency"
                value={currency}
                onChangeText={(t) => onChangeCurrency?.(t.toUpperCase())}
                placeholder="MAD"
                maxLength={3}
                autoCapitalize="characters"
              />
            </View>
          </View>
        </View>
      ) : null}

      <View style={styles.toolbar}>
        <View style={styles.toolbarLeft}>
          {supportsMode ? <ModelSelector mode={mode!} onChange={onChangeMode!} /> : null}
          {supportsBudget ? (
            <Pressable
              onPress={() => setShowBudget((v) => !v)}
              style={({ pressed }) => [
                styles.budgetPill,
                {
                  backgroundColor:
                    hasBudget || showBudget
                      ? theme.surfaceWarm
                      : theme.surfaceSubtle,
                  borderColor:
                    hasBudget || showBudget ? theme.primary : theme.borderLight,
                  opacity: pressed ? 0.8 : 1,
                },
              ]}>
              <SlidersHorizontal
                size={12}
                color={hasBudget || showBudget ? theme.primary : theme.inkSecondary}
                strokeWidth={2}
              />
              <Text
                style={[
                  styles.budgetPillText,
                  {
                    color:
                      hasBudget || showBudget ? theme.ink : theme.inkSecondary,
                  },
                ]}>
                {hasBudget
                  ? `${budgetMin.trim() || '0'}–${budgetMax.trim() || '∞'} ${currency || 'MAD'}`
                  : 'Budget'}
              </Text>
              {hasBudget ? (
                <Pressable
                  onPress={(e) => {
                    e.stopPropagation();
                    onChangeBudgetMin?.('');
                    onChangeBudgetMax?.('');
                  }}
                  hitSlop={6}>
                  <X size={11} color={theme.inkSecondary} strokeWidth={2.2} />
                </Pressable>
              ) : null}
            </Pressable>
          ) : null}
        </View>

        <Pressable
          disabled={!canSend}
          onPress={onSend}
          accessibilityRole="button"
          accessibilityLabel="Send shopping request"
          style={({ pressed }) => [
            styles.sendBtn,
            {
              backgroundColor: canSend ? theme.ctaBg : theme.surfaceSubtle,
              opacity: pressed && canSend ? 0.85 : 1,
              transform: [{ scale: pressed && canSend ? 0.94 : 1 }],
            },
          ]}>
          {sending ? (
            <ActivityIndicator size="small" color={theme.ctaText} />
          ) : (
            <ArrowUp
              size={18}
              color={canSend ? theme.ctaText : theme.inkTertiary}
              strokeWidth={2.3}
            />
          )}
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  shell: {
    borderWidth: 1,
    borderRadius: Radii.lg,
    padding: 13,
    gap: 10,
  },
  input: {
    fontSize: 15,
    lineHeight: 22,
    minHeight: 44,
    maxHeight: 130,
    fontFamily: Fonts.sans,
  },
  budgetDrawer: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 11,
  },
  budgetRow: {
    flexDirection: 'row',
    gap: Spacing.two,
    alignItems: 'flex-end',
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 96,
  },
  currencyCol: {
    width: 82,
  },
  toolbar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    flexWrap: 'wrap',
  },
  toolbarLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 7,
    flex: 1,
  },
  budgetPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  budgetPillText: {
    fontSize: 11.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  sendBtn: {
    width: 38,
    height: 38,
    borderRadius: 999,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
