import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
} from 'lucide-react-native';
import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Fonts, Radii } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

export type TraceStatus = 'pending' | 'running' | 'complete' | 'error';

export function Trace({
  title,
  subtitle,
  status = 'complete',
  icon,
  defaultOpen = false,
  children,
}: {
  title: string;
  subtitle?: string;
  status?: TraceStatus;
  icon?: React.ReactNode;
  defaultOpen?: boolean;
  children?: React.ReactNode;
}) {
  const theme = useTheme();
  const [open, setOpen] = useState(defaultOpen);
  const expandable = Boolean(children);

  const statusColor =
    status === 'error'
      ? theme.crimson
      : status === 'complete'
        ? theme.emerald
        : status === 'running'
          ? theme.primary
          : theme.inkTertiary;

  const renderLeading = () => {
    if (icon) return icon;
    if (status === 'error') {
      return <AlertCircle size={14} color={statusColor} strokeWidth={2} />;
    }
    if (status === 'complete') {
      return <CheckCircle2 size={14} color={statusColor} strokeWidth={2} />;
    }
    if (status === 'running') {
      return <Loader2 size={14} color={statusColor} strokeWidth={2} />;
    }
    return (
      <View
        style={[
          styles.pendingDot,
          { borderColor: theme.borderStrong },
        ]}
      />
    );
  };

  return (
    <View
      style={[
        styles.root,
        {
          backgroundColor: theme.surfaceSubtle,
          borderColor: theme.borderLight,
        },
      ]}>
      <Pressable
        disabled={!expandable}
        onPress={() => expandable && setOpen((v) => !v)}
        accessibilityRole={expandable ? 'button' : undefined}
        style={({ pressed }) => [
          styles.header,
          expandable && pressed && { opacity: 0.78 },
        ]}>
        <View style={styles.leading}>{renderLeading()}</View>
        <View style={styles.titleWrap}>
          <Text
            numberOfLines={1}
            style={[styles.title, { color: theme.ink }]}>
            {title}
          </Text>
          {subtitle ? (
            <Text
              numberOfLines={1}
              style={[styles.subtitle, { color: theme.inkSecondary }]}>
              {subtitle}
            </Text>
          ) : null}
        </View>
        {expandable ? (
          open ? (
            <ChevronDown size={14} color={theme.inkSecondary} strokeWidth={2} />
          ) : (
            <ChevronRight size={14} color={theme.inkSecondary} strokeWidth={2} />
          )
        ) : null}
      </Pressable>

      {expandable && open ? (
        <View style={[styles.body, { borderTopColor: theme.border }]}>
          {children}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    borderWidth: 1,
    borderRadius: Radii.md,
    overflow: 'hidden',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 9,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  leading: {
    width: 18,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pendingDot: {
    width: 10,
    height: 10,
    borderRadius: 999,
    borderWidth: 1.8,
  },
  titleWrap: {
    flex: 1,
    minWidth: 0,
    gap: 1,
  },
  title: {
    fontSize: 13,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  subtitle: {
    fontSize: 11.5,
    fontFamily: Fonts.sans,
  },
  body: {
    borderTopWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: 8,
  },
});
