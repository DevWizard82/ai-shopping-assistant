import { Sparkles, User } from "lucide-react-native";
import React from "react";
import { StyleSheet, Text, View } from "react-native";

import { Badge } from "@/components/ui/basic";
import { MarkdownText } from "@/components/ui/markdown-text";
import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useTheme } from "@/hooks/use-theme";

export function UserMessage({
  text,
  budgetLabel,
  timestamp,
}: {
  text: string;
  budgetLabel?: string | null;
  timestamp?: string;
}) {
  const theme = useTheme();
  return (
    <View style={styles.userRow}>
      <View style={[styles.userBubble, { backgroundColor: theme.ctaBg }]}>
        <Text style={[styles.userText, { color: theme.ctaText }]}>{text}</Text>
        {budgetLabel || timestamp ? (
          <View style={styles.userMetaRow}>
            {budgetLabel ? (
              <Text
                style={[
                  styles.userMeta,
                  { color: theme.ctaText, opacity: 0.85 },
                ]}
              >
                {budgetLabel}
              </Text>
            ) : null}
            {timestamp ? (
              <Text
                style={[
                  styles.userMeta,
                  { color: theme.ctaText, opacity: 0.7 },
                ]}
              >
                {timestamp}
              </Text>
            ) : null}
          </View>
        ) : null}
      </View>
      <View
        style={[
          styles.avatar,
          { backgroundColor: theme.surfaceSubtle, borderColor: theme.border },
        ]}
      >
        <User size={14} color={theme.inkSecondary} strokeWidth={1.9} />
      </View>
    </View>
  );
}

export function AssistantMessage({
  modelLabel,
  text,
  children,
}: {
  modelLabel?: string;
  text: string;
  children?: React.ReactNode;
}) {
  const theme = useTheme();
  return (
    <View style={styles.assistantRow}>
      <View
        style={[
          styles.avatar,
          { backgroundColor: theme.ctaBg, borderColor: theme.ctaBg },
        ]}
      >
        <Sparkles size={14} color={theme.ctaText} strokeWidth={2} />
      </View>
      <View
        style={[
          styles.assistantCard,
          {
            backgroundColor: theme.surface,
            borderColor: theme.borderLight,
          },
        ]}
      >
        <View style={styles.assistantHeader}>
          <Text style={[styles.assistantName, { color: theme.ink }]}>
            ShopAI
          </Text>
          {modelLabel ? <Badge label={modelLabel} /> : null}
        </View>
        <MarkdownText text={text} style={{ color: theme.inkBody }} />
        {children ? <View style={styles.slotStack}>{children}</View> : null}
      </View>
    </View>
  );
}

export function MessageThread({ children }: { children: React.ReactNode }) {
  return <View style={styles.thread}>{children}</View>;
}

const styles = StyleSheet.create({
  thread: {
    gap: Spacing.three,
  },
  userRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    alignItems: "flex-end",
    gap: 8,
  },
  userBubble: {
    maxWidth: "84%",
    borderRadius: 20,
    borderBottomRightRadius: 6,
    paddingHorizontal: 15,
    paddingVertical: 11,
    gap: 6,
  },
  userText: {
    fontSize: 14.5,
    lineHeight: 20,
    fontWeight: "500",
    fontFamily: Fonts.sans,
  },
  userMetaRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    alignItems: "center",
  },
  userMeta: {
    fontSize: 11.5,
    fontFamily: Fonts.sans,
  },
  assistantRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8,
  },
  avatar: {
    width: 30,
    height: 30,
    borderRadius: 999,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 2,
  },
  assistantCard: {
    flex: 1,
    minWidth: 0,
    borderWidth: 1,
    borderRadius: Radii.lg,
    borderTopLeftRadius: 6,
    padding: 15,
    gap: 11,
  },
  assistantHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
    flexWrap: "wrap",
  },
  assistantName: {
    fontSize: 13.5,
    fontWeight: "700",
    fontFamily: Fonts.sans,
  },
  assistantText: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
  slotStack: {
    gap: 10,
  },
});
