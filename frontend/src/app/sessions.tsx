import { useRouter } from 'expo-router';
import {
  AlertCircle,
  Bot,
  Clock3,
  MessageSquarePlus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import {
  agentRunsApi,
  productsApi,
  sessionsApi,
  type AgentExecutionRead,
  type AgentRunRead,
  type ProductRead,
  type ShoppingSessionRead,
} from '@/api';
import { ApiError } from '@/api/client';
import {
  AssistantMessage,
  ChainOfThought,
  MessageThread,
  PromptInput,
  UserMessage,
  type ChainOfThoughtStep,
} from '@/components/ai-elements';
import {
  Badge,
  Banner,
  Button,
  Card,
  Divider,
  EmptyState,
  LoadingState,
  ScreenShell,
  SectionTitle,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { formatShortDate } from '@/lib/format';

interface ExecutionTurn {
  id: string;
  sessionId: string;
  question: string;
  runId?: string;
  status: 'running' | 'completed' | 'failed';
  answer: string;
  evidence: AgentExecutionRead['evidence'];
  productIds: string[];
  limitations: string[];
  error?: string;
  createdAt: string;
}

const SUGGESTIONS = [
  'Find a good smartphone under 3000 MAD with reliable delivery options.',
  'Compare the best laptop offers and tell me which one looks safest to buy.',
  'What is the landed cost estimate for my saved session and where is data missing?',
];

function statusTone(status: string): 'neutral' | 'success' | 'warning' | 'danger' | 'accent' {
  if (status === 'completed') return 'success';
  if (status === 'running' || status === 'pending') return 'warning';
  if (status === 'failed' || status === 'cancelled') return 'danger';
  return 'neutral';
}

function evidenceLabel(name: string): string {
  return name.replace(/_/g, ' ');
}

function summarizeEvidence(item: AgentExecutionRead['evidence'][number]): {
  title: string;
  detail: string;
  warnings: string[];
  unavailable: string[];
  estimate: boolean;
} {
  const warnings: string[] = [];
  const unavailable: string[] = [];
  let estimate = false;
  let detail = item.ok ? 'Verified tool result.' : `Tool failed${item.error_code ? ` (${item.error_code})` : ''}.`;
  const result = item.result as any;

  if (!item.ok) {
    unavailable.push(item.error_code || 'tool_error');
    return { title: evidenceLabel(item.tool_name), detail, warnings, unavailable, estimate };
  }

  if (item.tool_name === 'get_price_statistics' && result) {
    const median = result.median?.amount ? `${result.median.amount} ${result.median.currency}` : null;
    const count = result.count ?? 0;
    detail = median ? `Median ${median} from ${count} observations.` : `No usable price history (${count} observations).`;
    if (result.stale) warnings.push('Price history is stale.');
    if (Array.isArray(result.limitations)) warnings.push(...result.limitations.map(String));
    if (!median) unavailable.push('No median price available');
  } else if (item.tool_name === 'compare_product_offers' && result) {
    const offers = Array.isArray(result.offers) ? result.offers.length : 0;
    detail = `Compared ${offers} offers in ${result.currency || 'target currency'}.`;
    if (result.cheapest) detail += ` Cheapest: ${result.cheapest.amount} ${result.cheapest.currency}.`;
    if (Array.isArray(result.excluded_offers) && result.excluded_offers.length > 0) {
      warnings.push(`${result.excluded_offers.length} offer(s) excluded from comparison.`);
    }
  } else if (item.tool_name === 'evaluate_product_deal' && result) {
    detail = `Verdict: ${String(result.verdict || 'unknown')}.`;
    if (result.confidence) detail += ` Confidence: ${result.confidence}.`;
    if (Array.isArray(result.limitations)) warnings.push(...result.limitations.map(String));
    if (Array.isArray(result.warnings)) warnings.push(...result.warnings.map(String));
    if (String(result.verdict) === 'insufficient_evidence') unavailable.push('Insufficient evidence');
  } else if (item.tool_name === 'get_landed_cost_estimate' && result) {
    estimate = true;
    detail = `Stored landed-cost estimate: ${String(result.status || 'unknown')}.`;
    if (result.total) detail += ` Total ${result.total.amount} ${result.total.currency}.`;
    else unavailable.push('No total available');
    if (Array.isArray(result.missing)) unavailable.push(...result.missing.map((m: any) => String(m.component || m.reason || 'missing data')));
    if (Array.isArray(result.fx_errors)) warnings.push(...result.fx_errors.map((e: any) => String(e.reason || 'FX unavailable')));
    if (result.customs_resolution?.status) warnings.push(`Customs: ${result.customs_resolution.status}.`);
  } else if (item.tool_name === 'get_landed_cost_insight' && result) {
    estimate = true;
    detail = `Landed-cost insight: ${String(result.status || 'unknown')}.`;
    if (result.absence_reason) unavailable.push(String(result.absence_reason));
    if (Array.isArray(result.warnings)) warnings.push(...result.warnings.map((w: any) => String(w.detail || w.code || 'warning')));
    if (result.difference_from_listing_price) {
      detail += ` Difference ${result.difference_from_listing_price.amount} ${result.difference_from_listing_price.currency}.`;
    }
  } else if (item.tool_name === 'get_shopping_session' && result) {
    detail = `Session: ${String(result.query || 'saved session')}.`;
  } else if (item.tool_name === 'get_session_results' && result) {
    const count = typeof result.count === 'number' ? result.count : Array.isArray(result.items) ? result.items.length : 0;
    detail = `Stored session results: ${count}.`;
    if (count === 0) unavailable.push('No stored results');
  } else if (item.tool_name === 'get_shipping_profile' && result) {
    detail = `Shipping profile: ${String(result.city || 'saved profile')}, ${String(result.country_code || '')}.`;
  } else if ((item.tool_name === 'search_catalogue' || item.tool_name === 'search_listings') && result) {
    const count = Array.isArray(result) ? result.length : Array.isArray(result.items) ? result.items.length : 0;
    detail = `Found ${count} catalogue result(s).`;
    if (count === 0) unavailable.push('No matching results');
  } else if (item.tool_name === 'get_product_offers' && result) {
    const count = Array.isArray(result.items) ? result.items.length : Number(result.total ?? 0);
    detail = `Found ${count} offer(s).`;
    if (count === 0) unavailable.push('No offers found');
  } else if (item.tool_name === 'get_product' && result) {
    detail = `Product: ${String(result.name || result.id || 'product')}.`;
  } else if (item.tool_name === 'get_normalized_product' && result) {
    detail = `Normalized product: ${String(result.name || result.id || 'product')}.`;
  } else if (item.tool_name === 'match_products' && result) {
    detail = `Match: ${String(result.relation || result.family?.outcome || 'result')}.`;
  }

  return { title: evidenceLabel(item.tool_name), detail, warnings, unavailable, estimate };
}

export default function SessionsScreen() {
  const theme = useTheme();
  const router = useRouter();
  const { isAuthenticated, logout } = useApp();

  const [sessions, setSessions] = useState<ShoppingSessionRead[]>([]);
  const [runsBySession, setRunsBySession] = useState<Record<string, AgentRunRead[]>>({});
  const [products, setProducts] = useState<ProductRead[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [prompt, setPrompt] = useState('');
  const [budgetMin, setBudgetMin] = useState('');
  const [budgetMax, setBudgetMax] = useState('');
  const [currency, setCurrency] = useState('MAD');
  const [turns, setTurns] = useState<ExecutionTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [banner, setBanner] = useState<{ tone: 'success' | 'danger' | 'warning'; message: string } | null>(null);
  const turnSeq = React.useRef(0);

  const activeSession = useMemo(
    () => sessions.find((session) => session.id === activeSessionId) ?? null,
    [sessions, activeSessionId],
  );
  const activeRuns = useMemo(
    () => (activeSessionId ? runsBySession[activeSessionId] ?? [] : []),
    [activeSessionId, runsBySession],
  );
  const productMap = useMemo(() => new Map(products.map((p) => [p.id, p])), [products]);

  const loadSessions = useCallback(async () => {
    if (!isAuthenticated) {
      setSessions([]);
      setRunsBySession({});
      setTurns([]);
      return;
    }
    setLoading(true);
    try {
      const [sessionRows, productRows] = await Promise.all([
        sessionsApi.list(0, 30),
        productsApi.list(0, 100).catch(() => []),
      ]);
      setSessions(sessionRows);
      setProducts(productRows);
      if (!activeSessionId && sessionRows.length > 0) {
        setActiveSessionId(sessionRows[0].id);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await logout();
        return;
      }
      setBanner({ tone: 'danger', message: err instanceof Error ? err.message : 'Could not load Ask AI history.' });
    } finally {
      setLoading(false);
    }
  }, [activeSessionId, isAuthenticated, logout]);

  const loadRuns = useCallback(async (sessionId: string) => {
    if (!isAuthenticated) return;
    try {
      const runs = await agentRunsApi.bySession(sessionId);
      setRunsBySession((prev) => ({ ...prev, [sessionId]: runs }));
      const restored: ExecutionTurn[] = runs
        .slice()
        .reverse()
        .map((run) => {
          const output = (run.output_data ?? {}) as Record<string, unknown>;
          const evidence = Array.isArray(output.evidence) ? (output.evidence as AgentExecutionRead['evidence']) : [];
          const limitations = Array.isArray(output.limitations) ? output.limitations.map(String) : [];
          const productIds = Array.isArray(output.product_ids) ? output.product_ids.map(String) : [];
          const answer = typeof output.answer === 'string' && output.answer.trim()
            ? output.answer
            : run.status === 'failed'
              ? (run.error_message || 'This run failed before producing an answer.')
              : 'No final answer was returned.';
          const input = (run.input_data ?? {}) as Record<string, unknown>;
          const question = typeof input.query === 'string' && input.query.trim() ? input.query : 'Saved shopping question';
          return {
            id: run.id,
            sessionId,
            question,
            runId: run.id,
            status: (run.status as ExecutionTurn['status']) || 'failed',
            answer,
            evidence,
            productIds,
            limitations,
            error: run.error_message ?? undefined,
            createdAt: run.started_at || run.finished_at || new Date().toISOString(),
          };
        });
      setTurns(restored);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await logout();
        return;
      }
      setBanner({ tone: 'danger', message: err instanceof Error ? err.message : 'Could not load session runs.' });
    }
  }, [isAuthenticated, logout]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial async load
    void loadSessions();
  }, [loadSessions]);

  const selectSession = useCallback((sessionId: string | null) => {
    setActiveSessionId(sessionId);
    if (sessionId) {
      void loadRuns(sessionId);
    } else {
      setTurns([]);
    }
  }, [loadRuns]);

  const startNewChat = () => {
    selectSession(null);
    setPrompt('');
    setBanner(null);
  };

  const handleSend = async (override?: string) => {
    const question = (override ?? prompt).trim();
    if (!question || sending) return;
    if (!isAuthenticated) {
      setBanner({ tone: 'warning', message: 'Sign in to ask ShopAI. Agent runs are owner-scoped.' });
      router.push('/sign-in');
      return;
    }

    setSending(true);
    setBanner(null);
    turnSeq.current += 1;
    const localId = `local-${turnSeq.current}`;
    const now = new Date().toISOString();
    const optimistic: ExecutionTurn = {
      id: localId,
      sessionId: activeSessionId ?? 'pending',
      question,
      status: 'running',
      answer: 'ShopAI is checking saved catalogue, pricing and landed-cost data...',
      evidence: [],
      productIds: [],
      limitations: [],
      createdAt: now,
    };
    setTurns((prev) => [...prev, optimistic]);
    setPrompt('');

    try {
      let sessionId = activeSessionId;
      if (!sessionId) {
        const session = await sessionsApi.create({
          query: question,
          budget_min: budgetMin.trim() || null,
          budget_max: budgetMax.trim() || null,
          currency: currency.trim() || 'MAD',
          preferences: { source: 'ask_ai' },
        });
        sessionId = session.id;
        setSessions((prev) => [session, ...prev.filter((s) => s.id !== session.id)]);
        setActiveSessionId(session.id);
      }

      const run = await agentRunsApi.create({
        session_id: sessionId,
        agent_name: 'shopping-assistant',
        input_data: { query: question },
      });
      setTurns((prev) => prev.map((t) => (t.id === localId ? { ...t, sessionId: sessionId!, runId: run.id } : t)));

      const result = await agentRunsApi.execute(run.id);
      const completed: ExecutionTurn = {
        id: run.id,
        sessionId: sessionId!,
        question,
        runId: run.id,
        status: 'completed',
        answer: result.answer,
        evidence: result.evidence || [],
        productIds: result.product_ids || [],
        limitations: result.limitations || [],
        createdAt: new Date().toISOString(),
      };
      setTurns((prev) => prev.map((t) => (t.id === localId ? completed : t)));
      await loadRuns(sessionId!);
      await loadSessions();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await logout();
        return;
      }
      let message = err instanceof Error ? err.message : 'Agent execution failed.';
      if (err instanceof ApiError) {
        if (err.status === 503) message = 'Ask AI is currently unavailable. The agent is disabled or not configured.';
        if (err.status === 504) message = 'The agent took too long to answer. Try a narrower question.';
        if (err.status === 429) message = err.message || 'Too many agent requests. Please wait and retry.';
        if (err.status === 409) message = 'This run could not be started. It may already be running or completed.';
      }
      setTurns((prev) => prev.map((t) => (t.id === localId ? { ...t, status: 'failed', answer: 'I could not complete this request.', error: message } : t)));
      setBanner({ tone: 'danger', message });
    } finally {
      setSending(false);
    }
  };

  const retryTurn = async (turn: ExecutionTurn) => {
    if (sending) return;
    setPrompt(turn.question);
    await handleSend(turn.question);
  };

  return (
    <ScreenShell
      title="Ask ShopAI"
      subtitle="Real agent runs over saved catalogue, pricing and landed-cost data"
      refreshing={loading}
      onRefresh={() => void loadSessions()}
      rightAction={
        <Button
          label="New chat"
          variant="secondary"
          size="sm"
          icon={<MessageSquarePlus size={13} color={theme.ink} strokeWidth={2} />}
          onPress={startNewChat}
        />
      }
    >
      {banner ? <Banner tone={banner.tone} message={banner.message} onDismiss={() => setBanner(null)} /> : null}

      {!isAuthenticated ? (
        <Card variant="warm" padding="md">
          <SectionTitle title="Sign in required" subtitle="Ask AI uses owner-scoped sessions, runs and landed-cost records." />
          <Text style={[styles.body, { color: theme.inkSecondary }]}>You can browse the app as a guest, but agent execution needs a signed-in account so results stay private.</Text>
          <View style={styles.row}>
            <Button label="Sign in" onPress={() => router.push('/sign-in')} />
            <Button label="Create account" variant="secondary" onPress={() => router.push('/sign-up')} />
          </View>
        </Card>
      ) : null}

      {isAuthenticated && sessions.length > 0 ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.threadStrip}>
          <Pressable onPress={startNewChat} style={[styles.threadChip, { backgroundColor: !activeSessionId ? theme.ctaBg : theme.surface, borderColor: !activeSessionId ? theme.ctaBg : theme.border }]}>
            <Text style={[styles.threadChipText, { color: !activeSessionId ? theme.ctaText : theme.ink }]}>New chat</Text>
          </Pressable>
          {sessions.slice(0, 12).map((session) => {
            const active = activeSessionId === session.id;
            return (
              <Pressable key={session.id} onPress={() => selectSession(session.id)} style={[styles.threadChip, { backgroundColor: active ? theme.ctaBg : theme.surface, borderColor: active ? theme.ctaBg : theme.border }]}>
                <Text numberOfLines={1} style={[styles.threadChipText, { color: active ? theme.ctaText : theme.inkBody }]}>{session.query}</Text>
              </Pressable>
            );
          })}
        </ScrollView>
      ) : null}

      {activeSession ? (
        <Card variant="warm" padding="sm">
          <View style={styles.rowBetween}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={[styles.meta, { color: theme.inkSecondary }]}>Current session</Text>
              <Text style={[styles.sessionTitle, { color: theme.ink }]} numberOfLines={2}>{activeSession.query}</Text>
            </View>
            <Badge label={activeSession.status} tone={statusTone(activeSession.status)} />
          </View>
          <Text style={[styles.meta, { color: theme.inkTertiary }]}>New questions in this session create new agent runs. Prior completed answers are included as server-validated context.</Text>
        </Card>
      ) : null}

      {turns.length === 0 ? (
        <Card variant="elevated" padding="lg">
          <View style={styles.emptyHero}>
            <View style={[styles.heroBadgeIcon, { backgroundColor: theme.surfaceSubtle }]}>
              <Sparkles size={22} color={theme.primary} strokeWidth={1.9} />
            </View>
            <Text style={[styles.emptyHeroTitle, { color: theme.ink }]}>Ask a real shopping question</Text>
            <Text style={[styles.emptyHeroSub, { color: theme.inkSecondary }]}>ShopAI uses server-side tools to read catalogue data, price history, and your saved sessions/landed-cost estimates. It never calculates taxes or FX itself.</Text>
          </View>
          <View style={styles.suggestionGrid}>
            {SUGGESTIONS.map((item) => (
              <Pressable key={item} onPress={() => void handleSend(item)} style={[styles.suggestion, { borderColor: theme.border, backgroundColor: theme.surfaceSubtle }]}>
                <Text style={[styles.suggestionText, { color: theme.inkBody }]}>{item}</Text>
              </Pressable>
            ))}
          </View>
        </Card>
      ) : (
        <MessageThread>
          {turns.map((turn) => {
            const steps: ChainOfThoughtStep[] = turn.evidence.length > 0
              ? turn.evidence.map((item, index) => ({
                  id: `${turn.id}-${index}`,
                  label: evidenceLabel(item.tool_name),
                  detail: summarizeEvidence(item).detail,
                  status: item.ok ? 'complete' : 'error',
                }))
              : [{ id: `${turn.id}-pending`, label: turn.status === 'running' ? 'Running agent' : 'No tool evidence', detail: turn.status === 'running' ? 'Waiting for the backend execution result.' : 'This run returned no tool evidence.', status: turn.status === 'running' ? 'running' : 'pending' }];
            return (
              <View key={turn.id} style={styles.turnBlock}>
                <UserMessage text={turn.question} timestamp={formatShortDate(turn.createdAt)} />
                <AssistantMessage modelLabel={turn.status === 'completed' ? 'Verified run' : turn.status} text={turn.answer}>
                  <ChainOfThought summary={turn.status === 'running' ? 'Agent is working' : `Execution ${turn.status}`} steps={steps} status={turn.status === 'failed' ? 'error' : turn.status === 'running' ? 'running' : 'complete'} />
                  {turn.error ? (
                    <View style={[styles.errorBox, { borderColor: theme.crimson, backgroundColor: theme.surfaceSubtle }]}>
                      <View style={styles.row}><AlertCircle size={14} color={theme.crimson} strokeWidth={2} /><Text style={[styles.errorText, { color: theme.crimson }]}>{turn.error}</Text></View>
                      <Button label="Retry" size="sm" variant="secondary" icon={<RefreshCw size={12} color={theme.ink} strokeWidth={2} />} onPress={() => void retryTurn(turn)} disabled={sending} />
                    </View>
                  ) : null}

                  {turn.productIds.length > 0 ? (
                    <View style={styles.sectionGap}>
                      <Text style={[styles.sectionLabel, { color: theme.ink }]}>Product references</Text>
                      <View style={styles.wrapRow}>
                        {turn.productIds.map((id) => {
                          const product = productMap.get(id);
                          return <Badge key={id} label={product?.name ? `${product.name}` : `Product ${id.slice(0, 8)}`} tone="accent" />;
                        })}
                      </View>
                    </View>
                  ) : null}

                  {turn.evidence.length > 0 ? (
                    <View style={styles.sectionGap}>
                      <Text style={[styles.sectionLabel, { color: theme.ink }]}>Evidence</Text>
                      {turn.evidence.map((item, index) => {
                        const summary = summarizeEvidence(item);
                        return (
                          <View key={`${turn.id}-ev-${index}`} style={[styles.evidenceCard, { borderColor: theme.borderLight, backgroundColor: theme.surfaceSubtle }]}>
                            <View style={styles.rowBetween}>
                              <Text style={[styles.evidenceTitle, { color: theme.ink }]}>{summary.title}</Text>
                              <Badge label={item.ok ? 'verified tool result' : 'tool error'} tone={item.ok ? 'success' : 'danger'} />
                            </View>
                            <Text style={[styles.body, { color: theme.inkSecondary }]}>{summary.detail}</Text>
                            <View style={styles.wrapRow}>
                              {summary.estimate ? <Badge label="estimate" tone="warning" /> : <Badge label="stored/calculated" tone="neutral" />}
                              {summary.unavailable.map((u, i) => <Badge key={`${u}-${i}`} label={u} tone="warning" />)}
                            </View>
                            {summary.warnings.length > 0 ? (
                              <View style={styles.warningList}>
                                {summary.warnings.slice(0, 4).map((warning, i) => (
                                  <View key={`${warning}-${i}`} style={styles.row}>
                                    <ShieldAlert size={12} color={theme.amber} strokeWidth={2} />
                                    <Text style={[styles.warningText, { color: theme.inkSecondary }]}>{warning}</Text>
                                  </View>
                                ))}
                              </View>
                            ) : null}
                          </View>
                        );
                      })}
                    </View>
                  ) : null}

                  {turn.limitations.length > 0 ? (
                    <View style={styles.sectionGap}>
                      <Text style={[styles.sectionLabel, { color: theme.ink }]}>Limitations</Text>
                      {turn.limitations.map((item, i) => (
                        <Text key={`${item}-${i}`} style={[styles.body, { color: theme.inkSecondary }]}>• {item}</Text>
                      ))}
                    </View>
                  ) : null}
                </AssistantMessage>
              </View>
            );
          })}
        </MessageThread>
      )}

      {sending ? <LoadingState label="Running the agent. This can take a moment." /> : null}

      <PromptInput
        value={prompt}
        onChangeText={setPrompt}
        budgetMin={budgetMin}
        onChangeBudgetMin={!activeSessionId ? setBudgetMin : undefined}
        budgetMax={budgetMax}
        onChangeBudgetMax={!activeSessionId ? setBudgetMax : undefined}
        currency={currency}
        onChangeCurrency={!activeSessionId ? setCurrency : undefined}
        sending={sending}
        onSend={() => void handleSend()}
      />

      {isAuthenticated && activeRuns.length > 0 ? (
        <Card variant="warm" padding="md">
          <SectionTitle title="Session run history" subtitle="Server-validated runs for this shopping session." right={<Clock3 size={15} color={theme.primary} strokeWidth={2} />} />
          <View style={styles.sectionGap}>
            {activeRuns.slice(0, 8).map((run) => (
              <View key={run.id} style={styles.rowBetween}>
                <Text style={[styles.meta, { color: theme.inkSecondary }]}>{run.agent_name}</Text>
                <Badge label={run.status} tone={statusTone(run.status)} />
              </View>
            ))}
          </View>
          <Divider />
          <Text style={[styles.meta, { color: theme.inkTertiary }]}>Only saved run status/answer evidence is shown. Tokens, provider details and internal IDs are not exposed as controls.</Text>
        </Card>
      ) : null}

      {!isAuthenticated ? <EmptyState icon={<Bot size={20} color={theme.primary} strokeWidth={1.8} />} title="Private by default" description="Sign in to run Ask AI against your own sessions and estimates." /> : null}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  body: { fontSize: 13, lineHeight: 19, fontFamily: Fonts.sans },
  meta: { fontSize: 12, lineHeight: 17, fontFamily: Fonts.sans },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  rowBetween: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10 },
  wrapRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  threadStrip: { gap: 8, paddingVertical: 2 },
  threadChip: { maxWidth: 220, paddingHorizontal: 13, paddingVertical: 8, borderRadius: Radii.pill, borderWidth: 1 },
  threadChipText: { fontSize: 12.5, fontWeight: '600', fontFamily: Fonts.sans },
  sessionTitle: { fontSize: 14, fontWeight: '700', fontFamily: Fonts.sans },
  emptyHero: { alignItems: 'center', gap: 8, paddingVertical: 6 },
  heroBadgeIcon: { width: 48, height: 48, borderRadius: 999, alignItems: 'center', justifyContent: 'center' },
  emptyHeroTitle: { fontSize: 20, fontWeight: '700', textAlign: 'center', fontFamily: Fonts.sans },
  emptyHeroSub: { fontSize: 13.5, lineHeight: 20, textAlign: 'center', maxWidth: 520, fontFamily: Fonts.sans },
  suggestionGrid: { gap: 8 },
  suggestion: { borderWidth: 1, borderRadius: Radii.md, padding: 12 },
  suggestionText: { fontSize: 13, lineHeight: 18, fontFamily: Fonts.sans },
  turnBlock: { gap: Spacing.three },
  errorBox: { borderWidth: 1, borderRadius: Radii.md, padding: 10, gap: 8 },
  errorText: { flex: 1, fontSize: 12.5, lineHeight: 18, fontFamily: Fonts.sans },
  sectionGap: { gap: 8 },
  sectionLabel: { fontSize: 12.5, fontWeight: '700', fontFamily: Fonts.sans },
  evidenceCard: { borderWidth: 1, borderRadius: Radii.md, padding: 10, gap: 6 },
  evidenceTitle: { fontSize: 12.5, fontWeight: '700', fontFamily: Fonts.sans, textTransform: 'capitalize' },
  warningList: { gap: 4 },
  warningText: { flex: 1, fontSize: 12, lineHeight: 17, fontFamily: Fonts.sans },
});
