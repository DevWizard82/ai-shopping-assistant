import { Brain, Check, ListTodo, Wrench } from 'lucide-react-native';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Badge } from '@/components/ui/basic';
import { Fonts, Radii } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';

import { Trace, type TraceStatus } from './trace';

export interface ReasoningProps {
  summary: string;
  durationLabel?: string;
  status?: TraceStatus;
  details: string;
  defaultOpen?: boolean;
}

export function Reasoning({
  summary,
  durationLabel,
  status = 'complete',
  details,
  defaultOpen = false,
}: ReasoningProps) {
  const theme = useTheme();
  return (
    <Trace
      title={summary}
      subtitle={durationLabel}
      status={status}
      defaultOpen={defaultOpen}
      icon={<Brain size={14} color={theme.primary} strokeWidth={1.9} />}>
      <Text style={[styles.bodyCopy, { color: theme.inkSecondary }]}>
        {details}
      </Text>
    </Trace>
  );
}

export interface ToolCallProps {
  name: string;
  label: string;
  status?: TraceStatus;
  inputSummary?: string;
  outputSummary?: string;
  defaultOpen?: boolean;
}

export function Tool({
  name,
  label,
  status = 'complete',
  inputSummary,
  outputSummary,
  defaultOpen = false,
}: ToolCallProps) {
  const theme = useTheme();
  return (
    <Trace
      title={label}
      subtitle={name}
      status={status}
      defaultOpen={defaultOpen}
      icon={<Wrench size={13.5} color={theme.primary} strokeWidth={1.9} />}>
      {inputSummary ? (
        <View style={styles.ioRow}>
          <Text style={[styles.ioLabel, { color: theme.inkTertiary }]}>
            Input
          </Text>
          <Text style={[styles.ioValue, { color: theme.inkBody }]}>
            {inputSummary}
          </Text>
        </View>
      ) : null}
      {outputSummary ? (
        <View style={styles.ioRow}>
          <Text style={[styles.ioLabel, { color: theme.inkTertiary }]}>
            Result
          </Text>
          <Text style={[styles.ioValue, { color: theme.ink }]}>
            {outputSummary}
          </Text>
        </View>
      ) : null}
    </Trace>
  );
}

export interface PlanStep {
  id: string;
  label: string;
  status: TraceStatus;
  detail?: string;
}

export function Plan({
  title = 'Shopping plan',
  steps,
  defaultOpen = false,
}: {
  title?: string;
  steps: PlanStep[];
  defaultOpen?: boolean;
}) {
  const theme = useTheme();
  const completed = steps.filter((s) => s.status === 'complete').length;
  const overall: TraceStatus = steps.some((s) => s.status === 'error')
    ? 'error'
    : steps.some((s) => s.status === 'running')
      ? 'running'
      : completed === steps.length && steps.length > 0
        ? 'complete'
        : 'pending';

  return (
    <Trace
      title={title}
      subtitle={`${completed} of ${steps.length} steps complete`}
      status={overall}
      defaultOpen={defaultOpen}
      icon={<ListTodo size={14} color={theme.primary} strokeWidth={1.9} />}>
      <View style={styles.stepList}>
        {steps.map((step) => {
          const done = step.status === 'complete';
          return (
            <View key={step.id} style={styles.stepRow}>
              <View
                style={[
                  styles.stepBadge,
                  {
                    backgroundColor: done
                      ? theme.emeraldSoft
                      : theme.surface,
                    borderColor: done ? theme.emerald : theme.borderStrong,
                  },
                ]}>
                {done ? (
                  <Check size={10} color={theme.emerald} strokeWidth={2.5} />
                ) : null}
              </View>
              <View style={styles.stepTextCol}>
                <Text
                  style={[
                    styles.stepTitle,
                    { color: done ? theme.ink : theme.inkSecondary },
                  ]}>
                  {step.label}
                </Text>
                {step.detail ? (
                  <Text
                    style={[styles.stepDetail, { color: theme.inkTertiary }]}>
                    {step.detail}
                  </Text>
                ) : null}
              </View>
            </View>
          );
        })}
      </View>
    </Trace>
  );
}

export interface ChainOfThoughtStep {
  id: string;
  label: string;
  detail?: string;
  status?: TraceStatus;
  badge?: string;
}

export function ChainOfThought({
  summary,
  steps,
  status = 'complete',
  defaultOpen = false,
}: {
  summary: string;
  steps: ChainOfThoughtStep[];
  status?: TraceStatus;
  defaultOpen?: boolean;
}) {
  const theme = useTheme();
  return (
    <Trace
      title={summary}
      subtitle={`${steps.length} ${steps.length === 1 ? 'step' : 'steps'}`}
      status={status}
      defaultOpen={defaultOpen}>
      <View style={styles.cotList}>
        {steps.map((step, idx) => (
          <View key={step.id} style={styles.cotRow}>
            <View style={styles.railCol}>
              <View
                style={[
                  styles.cotDot,
                  {
                    backgroundColor:
                      step.status === 'error'
                        ? theme.crimson
                        : step.status === 'running'
                          ? theme.primary
                          : theme.emerald,
                  },
                ]}
              />
              {idx < steps.length - 1 ? (
                <View
                  style={[styles.cotLine, { backgroundColor: theme.border }]}
                />
              ) : null}
            </View>
            <View style={styles.cotContent}>
              <View style={styles.cotTitleRow}>
                <Text style={[styles.stepTitle, { color: theme.ink }]}>
                  {step.label}
                </Text>
                {step.badge ? <Badge label={step.badge} /> : null}
              </View>
              {step.detail ? (
                <Text style={[styles.stepDetail, { color: theme.inkSecondary }]}>
                  {step.detail}
                </Text>
              ) : null}
            </View>
          </View>
        ))}
      </View>
    </Trace>
  );
}

const styles = StyleSheet.create({
  bodyCopy: {
    fontSize: 12.5,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  ioRow: {
    gap: 2,
  },
  ioLabel: {
    fontSize: 11,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  ioValue: {
    fontSize: 12.5,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  stepList: {
    gap: 8,
  },
  stepRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 9,
  },
  stepBadge: {
    width: 18,
    height: 18,
    borderRadius: 999,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 1,
  },
  stepTextCol: {
    flex: 1,
    gap: 1,
  },
  stepTitle: {
    fontSize: 12.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  stepDetail: {
    fontSize: 12,
    lineHeight: 17,
    fontFamily: Fonts.sans,
  },
  cotList: {
    gap: 6,
  },
  cotRow: {
    flexDirection: 'row',
    gap: 10,
  },
  railCol: {
    width: 14,
    alignItems: 'center',
    paddingTop: 4,
  },
  cotDot: {
    width: 7,
    height: 7,
    borderRadius: Radii.pill,
  },
  cotLine: {
    width: 1.5,
    flex: 1,
    minHeight: 16,
    marginTop: 4,
  },
  cotContent: {
    flex: 1,
    paddingBottom: 6,
    gap: 3,
  },
  cotTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
  },
});
