/**
 * Real-time agent execution timeline.
 *
 * Displays tool invocation status as events arrive via SSE or polling.
 * Each tool call shows: status (pending/running/complete/error), query.
 */

import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
} from "lucide-react-native";
import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useTheme } from "@/hooks/use-theme";

export interface TimelineEvent {
  id: string;
  eventType: string;
  timestamp: number;
  data: {
    step_index?: number;
    tool_name?: string;
    tool_call_id?: string;
    latency_ms?: number | null;
    error?: any;
    duration_ms?: number;
    tool_calls?: number;
    answer_length?: number;
    reason?: string;
    error_type?: string;
  };
}

export type TimelineStatus = "pending" | "running" | "complete" | "error";

function mapEventStatus(eventType: string): TimelineStatus {
  if (eventType.endsWith("_completed") || eventType.endsWith("_completed"))
    return "complete";
  if (eventType.endsWith("_failed") || eventType.endsWith("_error"))
    return "error";
  if (eventType.endsWith("_started")) return "running";
  return "pending";
}

function getStatusColor(
  status: TimelineStatus,
  theme: ReturnType<typeof useTheme>,
) {
  switch (status) {
    case "error":
      return theme.crimson;
    case "complete":
      return theme.emerald;
    case "running":
      return theme.primary;
    default:
      return theme.inkTertiary;
  }
}

function getStatusIcon(
  status: TimelineStatus,
  theme: ReturnType<typeof useTheme>,
) {
  const color = getStatusColor(status, theme);
  if (status === "error")
    return <AlertCircle size={14} color={color} strokeWidth={2} />;
  if (status === "complete")
    return <CheckCircle2 size={14} color={color} strokeWidth={2} />;
  if (status === "running")
    return <Loader2 size={14} color={color} strokeWidth={2} />;
  return <View style={[styles.dot, { borderColor: theme.borderStrong }]} />;
}

function formatLatency(ms: number | null | undefined): string {
  if (ms == null) return "";
  return `${ms} ms`;
}

export interface ExecutionTimelineProps {
  events: TimelineEvent[];
  collapsed?: boolean;
}

export function ExecutionTimeline({
  events,
  collapsed = false,
}: ExecutionTimelineProps) {
  const theme = useTheme();
  const [open, setOpen] = React.useState(!collapsed);

  // Group events by logical phase
  const completedTools = events.filter(
    (e) => e.eventType === "tool_completed" || e.eventType === "tool_failed",
  );
  const runningTools = events.filter((e) => e.eventType === "tool_started");
  const executionCompleted = events.find(
    (e) => e.eventType === "execution_completed",
  );
  const executionFailed = events.find(
    (e) => e.eventType === "execution_failed",
  );

  const totalTools = completedTools.length + runningTools.length;
  const successfulTools = completedTools.filter(
    (e) => e.eventType === "tool_completed",
  ).length;
  const failedTools = completedTools.filter(
    (e) => e.eventType === "tool_failed",
  ).length;

  return (
    <View style={styles.container}>
      <Pressable onPress={() => setOpen((v) => !v)} style={styles.header}>
        <View style={styles.headerRow}>
          <Text style={[styles.headerTitle, { color: theme.ink }]}>
            Agent Execution
          </Text>
          {totalTools > 0 ? (
            <Text style={[styles.headerBadge, { color: theme.inkSecondary }]}>
              {successfulTools} complete ·{" "}
              {failedTools > 0 ? failedTools + " failed · " : ""}
              {runningTools.length} running
            </Text>
          ) : null}
          {open ? (
            <ChevronDown size={14} color={theme.inkSecondary} strokeWidth={2} />
          ) : (
            <ChevronRight
              size={14}
              color={theme.inkSecondary}
              strokeWidth={2}
            />
          )}
        </View>
      </Pressable>

      {!open ? null : (
        <View style={styles.content}>
          {events.map((event) => {
            const status = mapEventStatus(event.eventType);
            const color = getStatusColor(status, theme);
            const data = event.data;
            const toolName = data.tool_name || "Agent";
            const latency = formatLatency(data.latency_ms);

            let subtitle = "";
            if (event.eventType === "tool_started") {
              subtitle = `Searching ${toolName}...`;
            } else if (event.eventType === "tool_completed") {
              subtitle = `Completed · ${latency}`;
            } else if (event.eventType === "tool_failed") {
              subtitle = `Failed · ${latency}`;
            } else if (event.eventType === "execution_completed") {
              subtitle = `Finished · ${data.duration_ms ? data.duration_ms + " ms" : ""}`;
            } else if (event.eventType === "execution_failed") {
              subtitle = `Failed: ${data.reason || "unknown"}`;
            } else if (event.eventType === "llm_completed") {
              subtitle = `Generated response · ${latency}`;
            } else if (event.eventType === "llm_failed") {
              subtitle = `LLM error · ${latency}`;
            }

            return (
              <View key={event.id} style={styles.eventRow}>
                <View style={styles.eventMarker}>
                  {getStatusIcon(status, theme)}
                </View>
                <View style={styles.eventContent}>
                  <View style={styles.eventHeader}>
                    <Text style={[styles.eventTitle, { color: theme.ink }]}>
                      {toolName}
                    </Text>
                    <Text style={[styles.eventStatus, { color }]}>
                      {status.charAt(0).toUpperCase() + status.slice(1)}
                    </Text>
                  </View>
                  {subtitle ? (
                    <Text
                      style={[
                        styles.eventSubtitle,
                        { color: theme.inkSecondary },
                      ]}
                    >
                      {subtitle}
                    </Text>
                  ) : null}
                </View>
              </View>
            );
          })}

          {executionFailed && (
            <View
              style={[
                styles.failureBox,
                {
                  backgroundColor: theme.surfaceWarm,
                  borderColor: theme.border,
                },
              ]}
            >
              <Text style={[styles.failureTitle, { color: theme.crimson }]}>
                Execution failed
              </Text>
              <Text
                style={[styles.failureMessage, { color: theme.inkSecondary }]}
              >
                {executionFailed.data.reason ||
                  "Agent execution did not complete successfully."}
              </Text>
            </View>
          )}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: Spacing.one,
  },
  header: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: Spacing.two,
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing.one,
  },
  headerTitle: {
    fontSize: 14,
    fontWeight: "700",
    fontFamily: Fonts.sans,
  },
  headerBadge: {
    fontSize: 12,
    fontWeight: "500",
    fontFamily: Fonts.sans,
  },
  content: {
    marginTop: Spacing.one,
    gap: Spacing.one,
  },
  eventRow: {
    flexDirection: "row",
    gap: Spacing.one,
    alignItems: "flex-start",
  },
  eventMarker: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 1.5,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 2,
  },
  eventContent: {
    flex: 1,
  },
  eventHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing.one,
  },
  eventTitle: {
    fontSize: 13,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  eventStatus: {
    fontSize: 11,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  eventSubtitle: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  failureBox: {
    padding: Spacing.two,
    borderRadius: Radii.md,
    marginTop: Spacing.two,
    gap: Spacing.one,
  },
  failureTitle: {
    fontSize: 13,
    fontWeight: "700",
    fontFamily: Fonts.sans,
  },
  failureMessage: {
    fontSize: 12,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  dot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
    borderWidth: 1,
  },
});
