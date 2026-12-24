import {
  Check,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Globe,
  ShieldQuestion,
  Sparkles,
  X,
} from 'lucide-react-native';
import React, { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { Button } from '@/components/ui/basic';
import { Fonts, Radii } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

export interface SourceItem {
  id: string;
  label: string;
  url: string;
  priceLabel?: string;
}

export function Sources({ items }: { items: SourceItem[] }) {
  const theme = useTheme();
  const [open, setOpen] = useState(false);

  if (items.length === 0) return null;

  return (
    <View style={styles.sourcesWrap}>
      <Pressable
        onPress={() => setOpen((v) => !v)}
        style={({ pressed }) => [
          styles.sourcesToggle,
          {
            backgroundColor: theme.surfaceSubtle,
            borderColor: theme.borderLight,
            opacity: pressed ? 0.8 : 1,
          },
        ]}>
        <Globe size={13} color={theme.primary} strokeWidth={2} />
        <Text style={[styles.sourcesToggleText, { color: theme.ink }]}>
          Used {items.length} {items.length === 1 ? 'source' : 'sources'}
        </Text>
        {open ? (
          <ChevronUp size={13} color={theme.inkSecondary} strokeWidth={2} />
        ) : (
          <ChevronDown size={13} color={theme.inkSecondary} strokeWidth={2} />
        )}
      </Pressable>

      {open ? (
        <View style={styles.sourcesList}>
          {items.map((src) => (
            <Pressable
              key={src.id}
              onPress={() => void Linking.openURL(src.url)}
              style={({ pressed }) => [
                styles.sourceChip,
                {
                  backgroundColor: theme.surfaceSubtle,
                  borderColor: theme.border,
                  opacity: pressed ? 0.8 : 1,
                },
              ]}>
              <Text
                numberOfLines={1}
                style={[styles.sourceLabel, { color: theme.ink }]}>
                {src.label}
              </Text>
              {src.priceLabel ? (
                <Text
                  style={[styles.sourcePrice, { color: theme.inkSecondary }]}>
                  {src.priceLabel}
                </Text>
              ) : null}
              <ExternalLink
                size={12}
                color={theme.primary}
                strokeWidth={2}
              />
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}

export function Confirmation({
  title,
  description,
  approveLabel = 'Approve',
  denyLabel = 'Not now',
  status = 'pending',
  busy = false,
  onApprove,
  onDeny,
}: {
  title: string;
  description: string;
  approveLabel?: string;
  denyLabel?: string;
  status?: 'pending' | 'approved' | 'denied';
  busy?: boolean;
  onApprove: () => void;
  onDeny: () => void;
}) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.confirmCard,
        {
          backgroundColor: theme.surfaceWarm,
          borderColor:
            status === 'approved'
              ? theme.emerald
              : status === 'denied'
                ? theme.border
                : theme.borderStrong,
        },
      ]}>
      <View style={styles.confirmHeader}>
        <ShieldQuestion size={16} color={theme.primary} strokeWidth={2} />
        <Text style={[styles.confirmTitle, { color: theme.ink }]}>{title}</Text>
      </View>
      <Text style={[styles.confirmDesc, { color: theme.inkSecondary }]}>
        {description}
      </Text>

      {status === 'pending' ? (
        <View style={styles.confirmActions}>
          <Button
            label={approveLabel}
            size="sm"
            loading={busy}
            icon={<Check size={13} color={theme.ctaText} strokeWidth={2.2} />}
            onPress={onApprove}
          />
          <Button
            label={denyLabel}
            variant="ghost"
            size="sm"
            icon={<X size={13} color={theme.inkSecondary} strokeWidth={2} />}
            onPress={onDeny}
          />
        </View>
      ) : (
        <Text
          style={[
            styles.confirmResolved,
            {
              color:
                status === 'approved' ? theme.emerald : theme.inkTertiary,
            },
          ]}>
          {status === 'approved' ? 'Approved and completed' : 'Dismissed'}
        </Text>
      )}
    </View>
  );
}

export function Suggestion({
  label,
  onPress,
}: {
  label: string;
  onPress: () => void;
}) {
  const theme = useTheme();
  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [
        styles.suggestionChip,
        {
          backgroundColor: theme.surface,
          borderColor: theme.border,
          opacity: pressed ? 0.85 : 1,
          transform: [{ scale: pressed ? 0.97 : 1 }],
        },
      ]}>
      <Sparkles size={12} color={theme.primary} strokeWidth={2} />
      <Text
        numberOfLines={1}
        style={[styles.suggestionText, { color: theme.inkBody }]}>
        {label}
      </Text>
    </Pressable>
  );
}

export type AssistantMode = 'fast' | 'deep';

export function ModelSelector({
  mode,
  onChange,
}: {
  mode: AssistantMode;
  onChange: (next: AssistantMode) => void;
}) {
  const theme = useTheme();
  return (
    <View
      style={[
        styles.selectorWrap,
        { backgroundColor: theme.surfaceSubtle, borderColor: theme.borderLight },
      ]}>
      {(
        [
          { id: 'fast', label: 'Quick Compare' },
          { id: 'deep', label: 'Deep MAD Research' },
        ] as const
      ).map((opt) => {
        const active = mode === opt.id;
        return (
          <Pressable
            key={opt.id}
            onPress={() => onChange(opt.id)}
            style={[
              styles.selectorPill,
              active && { backgroundColor: theme.surface },
            ]}>
            <Text
              style={[
                styles.selectorText,
                {
                  color: active ? theme.ink : theme.inkSecondary,
                  fontWeight: active ? '600' : '500',
                },
              ]}>
              {opt.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  sourcesWrap: {
    gap: 8,
  },
  sourcesToggle: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  sourcesToggleText: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  sourcesList: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 7,
  },
  sourceChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    maxWidth: '100%',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  sourceLabel: {
    flexShrink: 1,
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  sourcePrice: {
    fontSize: 11.5,
    fontFamily: Fonts.sans,
    fontVariant: ['tabular-nums'],
  },
  confirmCard: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 13,
    gap: 8,
  },
  confirmHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  confirmTitle: {
    flex: 1,
    fontSize: 13.5,
    fontWeight: '700',
    fontFamily: Fonts.sans,
  },
  confirmDesc: {
    fontSize: 12.5,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  confirmActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 2,
  },
  confirmResolved: {
    fontSize: 12,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  suggestionChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    maxWidth: '100%',
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  suggestionText: {
    flexShrink: 1,
    fontSize: 12.5,
    fontWeight: '500',
    fontFamily: Fonts.sans,
  },
  selectorWrap: {
    flexDirection: 'row',
    alignSelf: 'flex-start',
    padding: 3,
    borderRadius: Radii.pill,
    borderWidth: 1,
    gap: 3,
  },
  selectorPill: {
    paddingHorizontal: 11,
    paddingVertical: 5,
    borderRadius: Radii.pill,
  },
  selectorText: {
    fontSize: 11.5,
    fontFamily: Fonts.sans,
  },
});
