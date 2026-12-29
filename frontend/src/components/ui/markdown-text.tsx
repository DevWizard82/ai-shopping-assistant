import React from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { Linking } from "react-native";

import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useTheme } from "@/hooks/use-theme";

export interface MarkdownTextProps {
  text: string;
  style?: any;
}

/**
 * Simple inline Markdown tokenizer. Splits text into segments that are
 * either plain text or inline formatting (bold, italic, code, link).
 */
interface Token {
  type: "text" | "bold" | "italic" | "code" | "link";
  content: string;
  url?: string;
}

function tokenizeInline(text: string): Token[] {
  const tokens: Token[] = [];
  let remaining = text;

  // Match bold (**text**), italic (*text* or _text_), inline code (`text`),
  // and links ([text](url))
  const pattern =
    /(\*\*[^*\n]+\*\*|\*[^*\n]+\*|_[^_\n]+_|`[^`\n]+`|\[[^\]]+\]\([^)]+\))/g;

  let lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(remaining)) !== null) {
    // Plain text before the match
    if (match.index > lastIndex) {
      tokens.push({
        type: "text",
        content: remaining.slice(lastIndex, match.index),
      });
    }

    const full = match[0];

    // Link: [text](url)
    const linkMatch = full.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
    if (linkMatch) {
      tokens.push({
        type: "link",
        content: linkMatch[1],
        url: linkMatch[2],
      });
    }
    // Bold: **text**
    else if (full.startsWith("**") && full.endsWith("**")) {
      tokens.push({ type: "bold", content: full.slice(2, -2) });
    }
    // Italic: *text* or _text_
    else if (
      (full.startsWith("*") && full.endsWith("*")) ||
      (full.startsWith("_") && full.endsWith("_"))
    ) {
      tokens.push({ type: "italic", content: full.slice(1, -1) });
    }
    // Inline code: `text`
    else if (full.startsWith("`") && full.endsWith("`")) {
      tokens.push({ type: "code", content: full.slice(1, -1) });
    }
    // Fallback: treat as plain text
    else {
      tokens.push({ type: "text", content: full });
    }

    lastIndex = pattern.lastIndex;
  }

  // Remaining plain text
  if (lastIndex < remaining.length) {
    tokens.push({ type: "text", content: remaining.slice(lastIndex) });
  }

  return tokens;
}

function renderInlineTokens(
  tokens: Token[],
  theme: ReturnType<typeof useTheme>,
  baseStyle: any,
): React.ReactNode {
  return (
    <Text style={[baseStyle, { color: theme.inkBody }]}>
      {tokens.map((token, idx) => {
        switch (token.type) {
          case "bold":
            return (
              <Text key={idx} style={[styles.bold, { color: theme.ink }]}>
                {token.content}
              </Text>
            );
          case "italic":
            return (
              <Text key={idx} style={[styles.italic, { color: theme.inkBody }]}>
                {token.content}
              </Text>
            );
          case "code":
            return (
              <Text
                key={idx}
                style={[
                  styles.inlineCode,
                  { color: theme.ink, backgroundColor: theme.surfaceSubtle },
                ]}
              >
                {token.content}
              </Text>
            );
          case "link": {
            const isValidUrl =
              typeof token.url === "string" &&
              (token.url.startsWith("https://") ||
                token.url.startsWith("http://"));
            return (
              <Pressable
                key={idx}
                onPress={() => {
                  if (isValidUrl && token.url) {
                    if (Platform.OS === "web") {
                      window.open(token.url, "_blank", "noopener,noreferrer");
                    } else {
                      Linking.openURL(token.url).catch(() => undefined);
                    }
                  }
                }}
                style={styles.linkPressable}
              >
                <Text
                  style={[
                    styles.link,
                    { color: theme.primary, textDecorationLine: "underline" },
                  ]}
                >
                  {token.content}
                </Text>
              </Pressable>
            );
          }
          default:
            return <Text key={idx}>{token.content}</Text>;
        }
      })}
    </Text>
  );
}

export function MarkdownText({ text, style }: MarkdownTextProps) {
  const theme = useTheme();

  // Split into blocks by double newlines (paragraphs)
  const blocks = text.split(/\n\n+/);

  return (
    <View style={[styles.container, style]}>
      {blocks.map((block, blockIdx) => {
        const trimmed = block.trim();
        if (!trimmed) return null;

        // Heading: # text, ## text, etc.
        const headingMatch = trimmed.match(/^(#{1,6})\s+(.+)/s);
        if (headingMatch) {
          const level = headingMatch[1].length;
          const headingText = headingMatch[2];
          const tokens = tokenizeInline(headingText);
          const headingStyles: Record<number, any> = {
            1: styles.h1,
            2: styles.h2,
            3: styles.h3,
            4: styles.h4,
            5: styles.h5,
            6: styles.h6,
          };
          return (
            <View
              key={blockIdx}
              style={[headingStyles[level] || styles.h6, { color: theme.ink }]}
            >
              {renderInlineTokens(tokens, theme, {})}
            </View>
          );
        }

        // Code block: ```...```
        const codeBlockMatch = trimmed.match(/^```(\w+)?\n([\s\S]*?)\n```$/);
        if (codeBlockMatch) {
          const code = codeBlockMatch[2];
          return (
            <View
              key={blockIdx}
              style={[
                styles.codeBlock,
                {
                  backgroundColor: theme.surfaceSubtle,
                  borderColor: theme.border,
                },
              ]}
            >
              <Text style={[styles.codeBlockText, { color: theme.inkBody }]}>
                {code}
              </Text>
            </View>
          );
        }

        // Unordered list: - item or * item
        if (/^[-*]\s+/m.test(trimmed)) {
          const items = trimmed
            .split(/\n/)
            .filter((line) => /^[-*]\s+/.test(line.trim()));
          return (
            <View key={blockIdx} style={styles.listContainer}>
              {items.map((line, itemIdx) => {
                const content = line.trim().replace(/^[-*]\s+/, "");
                const tokens = tokenizeInline(content);
                return (
                  <View key={itemIdx} style={styles.listItem}>
                    <Text
                      style={[styles.listBullet, { color: theme.inkSecondary }]}
                    >
                      •
                    </Text>
                    <Text
                      style={[styles.listItemText, { color: theme.inkBody }]}
                    >
                      {renderInlineTokens(tokens, theme, {})}
                    </Text>
                  </View>
                );
              })}
            </View>
          );
        }

        // Ordered list: 1. item
        if (/^\d+\.\s+/m.test(trimmed)) {
          const items = trimmed
            .split(/\n/)
            .filter((line) => /^\d+\.\s+/.test(line.trim()));
          return (
            <View key={blockIdx} style={styles.listContainer}>
              {items.map((line, itemIdx) => {
                const content = line.trim().replace(/^\d+\.\s+/, "");
                const tokens = tokenizeInline(content);
                return (
                  <View key={itemIdx} style={styles.listItem}>
                    <Text
                      style={[styles.listNumber, { color: theme.inkSecondary }]}
                    >
                      {itemIdx + 1}.
                    </Text>
                    <Text
                      style={[styles.listItemText, { color: theme.inkBody }]}
                    >
                      {renderInlineTokens(tokens, theme, {})}
                    </Text>
                  </View>
                );
              })}
            </View>
          );
        }

        // Regular paragraph
        const tokens = tokenizeInline(trimmed);
        return (
          <Text key={blockIdx} style={[styles.paragraph, style]}>
            {renderInlineTokens(tokens, theme, style)}
          </Text>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: Spacing.two,
  },
  h1: {
    fontSize: 24,
    fontWeight: "800",
    lineHeight: 32,
    fontFamily: Fonts.sans,
    marginBottom: Spacing.one,
  },
  h2: {
    fontSize: 20,
    fontWeight: "700",
    lineHeight: 28,
    fontFamily: Fonts.sans,
    marginBottom: Spacing.one,
  },
  h3: {
    fontSize: 18,
    fontWeight: "700",
    lineHeight: 24,
    fontFamily: Fonts.sans,
    marginBottom: Spacing.one,
  },
  h4: {
    fontSize: 16,
    fontWeight: "700",
    lineHeight: 22,
    fontFamily: Fonts.sans,
    marginBottom: Spacing.one,
  },
  h5: {
    fontSize: 14,
    fontWeight: "600",
    lineHeight: 20,
    fontFamily: Fonts.sans,
    marginBottom: Spacing.one,
  },
  h6: {
    fontSize: 13,
    fontWeight: "600",
    lineHeight: 18,
    fontFamily: Fonts.sans,
    marginBottom: Spacing.one,
  },
  paragraph: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
  bold: {
    fontWeight: "700",
  },
  italic: {
    fontStyle: "italic",
  },
  inlineCode: {
    fontSize: 13,
    fontFamily: Platform.OS === "ios" ? "Courier" : "monospace",
    paddingHorizontal: 4,
    paddingVertical: 2,
    borderRadius: Radii.sm,
  },
  linkPressable: {
    paddingHorizontal: 2,
  },
  link: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
  codeBlock: {
    padding: Spacing.two,
    borderRadius: Radii.md,
    borderWidth: 1,
    marginVertical: Spacing.one,
  },
  codeBlockText: {
    fontSize: 13,
    fontFamily: Platform.OS === "ios" ? "Courier" : "monospace",
    lineHeight: 20,
  },
  listContainer: {
    gap: 4,
  },
  listItem: {
    flexDirection: "row",
    gap: Spacing.one,
  },
  listBullet: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
  listNumber: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
  listItemText: {
    fontSize: 14,
    lineHeight: 21,
    fontFamily: Fonts.sans,
  },
});
