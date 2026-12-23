import { useRouter } from 'expo-router';
import {
  Bot,
  ChevronDown,
  ChevronUp,
  ListChecks,
  Lock,
  Plus,
  Sparkles,
  Trash2,
} from 'lucide-react-native';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import {
  agentRunsApi,
  listingsApi,
  searchResultsApi,
  sessionsApi,
  type AgentRunRead,
  type ListingRead,
  type SearchResultRead,
  type ShoppingSessionRead,
} from '@/api';
import {
  Badge,
  Banner,
  Button,
  Card,
  Divider,
  EmptyState,
  Field,
  LoadingState,
  MonoText,
  PriceText,
  ScreenShell,
  SectionTitle,
} from '@/components/ui/basic';
import { Fonts, Radii, Spacing } from '@/constants/theme';
import { useApp } from '@/context/AppContext';
import { useTheme } from '@/hooks/use-theme';
import { formatMoney, formatShortDate } from '@/lib/format';

const STATUS_OPTIONS = ['pending', 'open', 'in_progress', 'completed'] as const;

const PROMPT_IDEAS = [
  {
    label: 'ANC headphones under 3,500 MAD',
    query:
      'Wireless noise-cancelling headphones with local warranty in Casablanca',
    min: '2000',
    max: '3500',
  },
  {
    label: 'Ergonomic mouse under 1,200 MAD',
    query: 'Quiet ergonomic Bluetooth mouse for Mac and Windows',
    min: '600',
    max: '1200',
  },
  {
    label: '4K USB-C monitor under 5,500 MAD',
    query: '27-inch 4K IPS monitor with USB-C power delivery',
    min: '3500',
    max: '5500',
  },
] as const;

export default function SessionsScreen() {
  const theme = useTheme();
  const router = useRouter();
  const { isAuthenticated, canManageCatalogue, apiBaseUrl } = useApp();

  const [sessions, setSessions] = useState<ShoppingSessionRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: 'success' | 'danger';
    message: string;
  } | null>(null);

  // Composer
  const [query, setQuery] = useState('');
  const [budgetMin, setBudgetMin] = useState('');
  const [budgetMax, setBudgetMax] = useState('');
  const [currency, setCurrency] = useState('MAD');

  // Expanded session workbench
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [results, setResults] = useState<SearchResultRead[]>([]);
  const [agentRuns, setAgentRuns] = useState<AgentRunRead[]>([]);
  const [loadingDetails, setLoadingDetails] = useState(false);

  const [selectedListingId, setSelectedListingId] = useState('');
  const [resultRank, setResultRank] = useState('1');
  const [resultScore, setResultScore] = useState('0.92');
  const [resultNotes, setResultNotes] = useState('');
  const [agentName, setAgentName] = useState('price_comparison_agent');

  const listingMap = useMemo(
    () => new Map(listings.map((l) => [l.id, l])),
    [listings],
  );

  const filteredSessions = useMemo(() => {
    if (statusFilter === 'all') return sessions;
    return sessions.filter((s) => s.status === statusFilter);
  }, [sessions, statusFilter]);

  const loadSessions = useCallback(async () => {
    if (!isAuthenticated) {
      setSessions([]);
      return;
    }
    setLoading(true);
    try {
      const [sessionList, listingList] = await Promise.all([
        sessionsApi.list(0, 50),
        listingsApi.list(0, 50).catch(() => []),
      ]);
      setSessions(sessionList);
      setListings(listingList);
      if (listingList.length > 0 && !selectedListingId) {
        setSelectedListingId(listingList[0].id);
      }
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not load sessions',
      });
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, selectedListingId]);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions, apiBaseUrl]);

  const loadSessionDetails = useCallback(async (sessionId: string) => {
    setLoadingDetails(true);
    try {
      const [resList, runList] = await Promise.all([
        searchResultsApi.bySession(sessionId),
        agentRunsApi.bySession(sessionId),
      ]);
      setResults(resList);
      setAgentRuns(runList);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not load session details',
      });
    } finally {
      setLoadingDetails(false);
    }
  }, []);

  const handleToggleExpand = async (sessionId: string) => {
    if (expandedId === sessionId) {
      setExpandedId(null);
      return;
    }
    setExpandedId(sessionId);
    await loadSessionDetails(sessionId);
  };

  const handleCreateSession = async () => {
    if (query.trim().length < 3) {
      setFeedback({
        tone: 'danger',
        message: 'Enter a shopping request of at least 3 characters.',
      });
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      const created = await sessionsApi.create({
        query: query.trim(),
        budget_min: budgetMin.trim() || null,
        budget_max: budgetMax.trim() || null,
        currency: (currency.trim() || 'MAD').toUpperCase(),
        preferences: {},
      });
      setQuery('');
      setBudgetMin('');
      setBudgetMax('');
      setFeedback({ tone: 'success', message: 'Shopping session launched.' });
      await loadSessions();
      setExpandedId(created.id);
      await loadSessionDetails(created.id);
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not create session',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdateStatus = async (sessionId: string, nextStatus: string) => {
    setFeedback(null);
    try {
      await sessionsApi.updateStatus(sessionId, nextStatus);
      await loadSessions();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not update status',
      });
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    setFeedback(null);
    try {
      await sessionsApi.remove(sessionId);
      if (expandedId === sessionId) setExpandedId(null);
      setFeedback({ tone: 'success', message: 'Session deleted.' });
      await loadSessions();
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message:
          err instanceof Error ? err.message : 'Could not delete session',
      });
    }
  };

  const handleAttachResult = async (sessionId: string) => {
    const rankNum = Number.parseInt(resultRank, 10);
    const scoreNum = resultScore.trim() ? Number.parseFloat(resultScore) : null;
    if (!Number.isFinite(rankNum) || rankNum < 1) {
      setFeedback({ tone: 'danger', message: 'Rank must be 1 or greater.' });
      return;
    }
    const listing = listings.find((l) => l.id === selectedListingId);
    setSubmitting(true);
    setFeedback(null);
    try {
      await searchResultsApi.create({
        session_id: sessionId,
        listing_id: listing?.id ?? null,
        rank: rankNum,
        relevance_score: Number.isFinite(scoreNum ?? NaN) ? scoreNum : null,
        notes: resultNotes.trim() || null,
        captured_price: listing?.price ?? null,
        captured_currency: listing?.currency ?? null,
      });
      setResultNotes('');
      setResultRank(String(rankNum + 1));
      await loadSessionDetails(sessionId);
      setFeedback({ tone: 'success', message: 'Ranked offer attached.' });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not attach offer',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateAgentRun = async (sessionId: string) => {
    if (agentName.trim().length < 2) {
      setFeedback({
        tone: 'danger',
        message: 'Agent name must be at least 2 characters.',
      });
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      await agentRunsApi.create({
        session_id: sessionId,
        agent_name: agentName.trim(),
        input_data: { source: 'web_workspace' },
      });
      await loadSessionDetails(sessionId);
      setFeedback({ tone: 'success', message: 'Agent run logged.' });
    } catch (err) {
      setFeedback({
        tone: 'danger',
        message: err instanceof Error ? err.message : 'Could not log agent run',
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (!isAuthenticated) {
    return (
      <ScreenShell
        title="Ask ShopAI"
        subtitle="Tell us what you want to buy and your MAD budget to track the best deals">
        <EmptyState
          icon={<Lock size={22} color={theme.primary} strokeWidth={1.7} />}
          title="Sign in to ask ShopAI"
          description="Save your shopping requests, compare local and imported MAD budgets, and review matched deals."
          action={
            <Button
              label="Sign in"
              onPress={() => router.push('/sign-in')}
            />
          }
        />
      </ScreenShell>
    );
  }

  return (
    <ScreenShell
      title={canManageCatalogue ? 'Shopping Sessions' : 'Ask ShopAI'}
      subtitle={
        canManageCatalogue
          ? 'Manage structured shopping briefs, ranked offers, and agent execution runs'
          : 'Describe what you want to buy with your MAD budget and review curated matches'
      }
      refreshing={loading}
      onRefresh={() => void loadSessions()}>
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}

      {/* Prompt Composer */}
      <Card variant="elevated" padding="lg">
        <SectionTitle
          title="What are you looking to buy?"
          subtitle="Pick a quick idea or write your own request with an optional MAD budget"
        />

        <View style={styles.chipWrap}>
          {PROMPT_IDEAS.map((idea) => (
            <Pressable
              key={idea.label}
              onPress={() => {
                setQuery(idea.query);
                setBudgetMin(idea.min);
                setBudgetMax(idea.max);
              }}
              style={[
                styles.ideaChip,
                {
                  backgroundColor: theme.surfaceSubtle,
                  borderColor: theme.borderLight,
                },
              ]}>
              <Sparkles size={12} color={theme.primary} strokeWidth={1.9} />
              <Text style={[styles.ideaChipText, { color: theme.inkBody }]}>
                {idea.label}
              </Text>
            </Pressable>
          ))}
        </View>

        <Field
          label="Your shopping request"
          value={query}
          onChangeText={setQuery}
          placeholder="Example: 27-inch 4K monitor with USB-C under 5,500 MAD"
          multiline
        />

        <View style={styles.budgetRow}>
          <View style={styles.flexOne}>
            <Field
              label="Min budget"
              value={budgetMin}
              onChangeText={setBudgetMin}
              placeholder="0"
              keyboardType="decimal-pad"
            />
          </View>
          <View style={styles.flexOne}>
            <Field
              label="Max budget"
              value={budgetMax}
              onChangeText={setBudgetMax}
              placeholder="3500"
              keyboardType="decimal-pad"
            />
          </View>
          <View style={styles.currencyCol}>
            <Field
              label="Currency"
              value={currency}
              onChangeText={setCurrency}
              placeholder="MAD"
              maxLength={3}
              autoCapitalize="characters"
            />
          </View>
          <Button
            label={canManageCatalogue ? 'Launch Session' : 'Ask ShopAI'}
            icon={<Sparkles size={14} color={theme.ctaText} strokeWidth={2} />}
            loading={submitting}
            onPress={() => void handleCreateSession()}
          />
        </View>
      </Card>

      {/* Filter Pills */}
      {sessions.length > 0 ? (
        <View style={styles.filterRow}>
          {(['all', ...STATUS_OPTIONS] as const).map((status) => {
            const active = statusFilter === status;
            const label =
              status === 'all'
                ? `All (${sessions.length})`
                : status === 'in_progress'
                  ? 'In progress'
                  : status.charAt(0).toUpperCase() + status.slice(1);
            return (
              <Pressable
                key={status}
                onPress={() => setStatusFilter(status)}
                style={[
                  styles.filterPill,
                  {
                    backgroundColor: active ? theme.ctaBg : theme.surface,
                    borderColor: active ? theme.ctaBg : theme.borderLight,
                  },
                ]}>
                <Text
                  style={[
                    styles.filterPillText,
                    { color: active ? theme.ctaText : theme.inkSecondary },
                  ]}>
                  {label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      ) : null}

      {loading && sessions.length === 0 ? (
        <LoadingState label="Loading your requests..." />
      ) : filteredSessions.length === 0 ? (
        <EmptyState
          icon={<Sparkles size={22} color={theme.primary} strokeWidth={1.7} />}
          title="No shopping requests yet"
          description="Tell ShopAI what you're looking for above to compare offers and track your budget."
        />
      ) : (
        <View style={styles.listGap}>
          {filteredSessions.map((session) => {
            const expanded = expandedId === session.id;
            const statusTone =
              session.status === 'completed'
                ? 'success'
                : session.status === 'in_progress'
                  ? 'accent'
                  : 'warning';

            return (
              <Card key={session.id} padding="md">
                <View style={styles.rowBetween}>
                  <View style={styles.titleBlock}>
                    <Text style={[styles.itemTitle, { color: theme.ink }]}>
                      {session.query}
                    </Text>
                    <View style={styles.tagRow}>
                      <Badge
                        label={
                          session.status === 'in_progress'
                            ? 'In progress'
                            : session.status.charAt(0).toUpperCase() +
                              session.status.slice(1)
                        }
                        tone={statusTone}
                        dot
                      />
                      {session.budget_min || session.budget_max ? (
                        <Badge
                          label={`${session.budget_min ?? '0'} – ${session.budget_max ?? 'open'} ${session.currency}`}
                          variant="border"
                        />
                      ) : (
                        <Badge label={session.currency} variant="border" />
                      )}
                      <Text
                        style={[
                          styles.dateMeta,
                          { color: theme.inkTertiary },
                        ]}>
                        {formatShortDate(session.created_at)}
                      </Text>
                    </View>
                  </View>

                  <View style={styles.actionRow}>
                    <Button
                      label={
                        canManageCatalogue
                          ? expanded
                            ? 'Hide Workbench'
                            : 'Open Workbench'
                          : expanded
                            ? 'Hide matches'
                            : 'View matches'
                      }
                      variant="secondary"
                      size="sm"
                      icon={
                        expanded ? (
                          <ChevronUp
                            size={13}
                            color={theme.ink}
                            strokeWidth={1.8}
                          />
                        ) : (
                          <ChevronDown
                            size={13}
                            color={theme.ink}
                            strokeWidth={1.8}
                          />
                        )
                      }
                      onPress={() => void handleToggleExpand(session.id)}
                    />
                    <Button
                      label="Delete"
                      variant="danger"
                      size="sm"
                      icon={
                        <Trash2
                          size={12}
                          color={theme.crimson}
                          strokeWidth={1.8}
                        />
                      }
                      onPress={() => void handleDeleteSession(session.id)}
                    />
                  </View>
                </View>

                {canManageCatalogue ? (
                  <View style={styles.statusSwitchRow}>
                    <Text
                      style={[
                        styles.statusSwitchLabel,
                        { color: theme.inkTertiary },
                      ]}>
                      Status
                    </Text>
                    {STATUS_OPTIONS.map((st) => {
                      const current = session.status === st;
                      return (
                        <Pressable
                          key={st}
                          onPress={() => void handleUpdateStatus(session.id, st)}
                          style={[
                            styles.stagePill,
                            {
                              backgroundColor: current
                                ? theme.surfaceWarm
                                : theme.surfaceSubtle,
                              borderColor: current
                                ? theme.primary
                                : theme.borderLight,
                            },
                          ]}>
                          <Text
                            style={[
                              styles.stagePillText,
                              {
                                color: current ? theme.ink : theme.inkSecondary,
                              },
                            ]}>
                            {st.replace('_', ' ')}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>
                ) : null}

                {expanded ? (
                  <View style={styles.workbenchWrap}>
                    <Divider />
                    {loadingDetails ? (
                      <LoadingState
                        label={
                          canManageCatalogue
                            ? 'Loading ranked results and agent runs...'
                            : 'Loading matched offers...'
                        }
                      />
                    ) : (
                      <>
                        {/* Ranked Offers */}
                        <View style={styles.subSection}>
                          <SectionTitle
                            title={
                              canManageCatalogue
                                ? `Ranked Search Results (${results.length})`
                                : `Matched offers (${results.length})`
                            }
                            right={
                              <ListChecks
                                size={16}
                                color={theme.primary}
                                strokeWidth={1.7}
                              />
                            }
                          />

                          {results.length === 0 && !canManageCatalogue ? (
                            <Text
                              style={[
                                styles.descText,
                                { color: theme.inkSecondary },
                              ]}>
                              No matched offers yet — curated Moroccan and
                              imported matches for this request will appear
                              here.
                            </Text>
                          ) : null}

                          {results.length > 0 ? (
                            <View style={styles.nestedList}>
                              {results.map((r) => {
                                const linkedListing = r.listing_id
                                  ? listingMap.get(r.listing_id)
                                  : null;
                                const pct =
                                  r.relevance_score !== null
                                    ? Math.round(r.relevance_score * 100)
                                    : null;
                                return (
                                  <View
                                    key={r.id}
                                    style={[
                                      styles.nestedRow,
                                      {
                                        borderColor: theme.border,
                                        backgroundColor: theme.surfaceSubtle,
                                      },
                                    ]}>
                                    <View style={styles.rowBetween}>
                                      <View style={styles.titleBlock}>
                                        <View style={styles.tagRow}>
                                          <Badge
                                            label={`#${r.rank}`}
                                            tone="accent"
                                          />
                                          {pct !== null ? (
                                            <Badge
                                              label={`${pct}% match`}
                                              tone="success"
                                            />
                                          ) : null}
                                        </View>
                                        <Text
                                          style={[
                                            styles.nestedTitle,
                                            { color: theme.ink },
                                          ]}>
                                          {linkedListing?.title ??
                                            'Matched offer'}
                                        </Text>
                                        {r.notes ? (
                                          <Text
                                            style={[
                                              styles.descText,
                                              { color: theme.inkSecondary },
                                            ]}>
                                            {r.notes}
                                          </Text>
                                        ) : null}
                                      </View>

                                      <View style={styles.rightStack}>
                                        {r.captured_price ? (
                                          <PriceText>
                                            {formatMoney(
                                              r.captured_price,
                                              r.captured_currency ?? 'MAD',
                                            )}
                                          </PriceText>
                                        ) : null}
                                        {canManageCatalogue ? (
                                          <Button
                                            label="Remove"
                                            variant="danger"
                                            size="sm"
                                            onPress={() =>
                                              void searchResultsApi
                                                .remove(r.id)
                                                .then(() =>
                                                  loadSessionDetails(
                                                    session.id,
                                                  ),
                                                )
                                            }
                                          />
                                        ) : null}
                                      </View>
                                    </View>
                                  </View>
                                );
                              })}
                            </View>
                          ) : null}

                          {canManageCatalogue ? (
                            <>
                              {listings.length > 0 ? (
                                <View style={styles.chipWrap}>
                                  {listings.slice(0, 6).map((l) => (
                                    <Button
                                      key={l.id}
                                      label={`${l.title.slice(0, 24)} (${formatMoney(l.price, l.currency)})`}
                                      size="sm"
                                      variant={
                                        selectedListingId === l.id
                                          ? 'primary'
                                          : 'secondary'
                                      }
                                      onPress={() => setSelectedListingId(l.id)}
                                    />
                                  ))}
                                </View>
                              ) : null}

                              <View style={styles.budgetRow}>
                                <View style={styles.smallCol}>
                                  <Field
                                    label="Rank"
                                    value={resultRank}
                                    onChangeText={setResultRank}
                                    keyboardType="number-pad"
                                  />
                                </View>
                                <View style={styles.smallCol}>
                                  <Field
                                    label="Score (0-1)"
                                    value={resultScore}
                                    onChangeText={setResultScore}
                                    keyboardType="decimal-pad"
                                  />
                                </View>
                                <View style={styles.flexOne}>
                                  <Field
                                    label="Evaluation note"
                                    value={resultNotes}
                                    onChangeText={setResultNotes}
                                    placeholder="Lowest price with 12-month warranty"
                                  />
                                </View>
                                <Button
                                  label="Attach Offer"
                                  variant="secondary"
                                  loading={submitting}
                                  onPress={() =>
                                    void handleAttachResult(session.id)
                                  }
                                />
                              </View>
                            </>
                          ) : null}
                        </View>

                        {canManageCatalogue ? (
                          <>
                            <Divider />

                            {/* Agent Runs (Admin Workbench) */}
                            <View style={styles.subSection}>
                              <SectionTitle
                                title={`Agent Execution Log (${agentRuns.length})`}
                                right={
                                  <Bot
                                    size={16}
                                    color={theme.primary}
                                    strokeWidth={1.7}
                                  />
                                }
                              />

                              {agentRuns.map((run) => (
                                <View
                                  key={run.id}
                                  style={[
                                    styles.nestedRow,
                                    {
                                      borderColor: theme.border,
                                      backgroundColor: theme.surfaceSubtle,
                                    },
                                  ]}>
                                  <View style={styles.rowBetween}>
                                    <View style={styles.titleBlock}>
                                      <View style={styles.tagRow}>
                                        <Text
                                          style={[
                                            styles.nestedTitle,
                                            { color: theme.ink },
                                          ]}>
                                          {run.agent_name}
                                        </Text>
                                        <Badge label={run.status} dot />
                                      </View>
                                      <MonoText>{run.id}</MonoText>
                                    </View>
                                    <Button
                                      label="Delete"
                                      variant="danger"
                                      size="sm"
                                      onPress={() =>
                                        void agentRunsApi
                                          .remove(run.id)
                                          .then(() =>
                                            loadSessionDetails(session.id),
                                          )
                                      }
                                    />
                                  </View>
                                </View>
                              ))}

                              <View style={styles.budgetRow}>
                                <View style={styles.flexOne}>
                                  <Field
                                    label="Record agent run"
                                    value={agentName}
                                    onChangeText={setAgentName}
                                    placeholder="price_comparison_agent"
                                  />
                                </View>
                                <Button
                                  label="Log Run"
                                  variant="secondary"
                                  loading={submitting}
                                  onPress={() =>
                                    void handleCreateAgentRun(session.id)
                                  }
                                />
                              </View>
                            </View>
                          </>
                        ) : null}
                      </>
                    )}
                  </View>
                ) : null}
              </Card>
            );
          })}
        </View>
      )}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  chipWrap: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  ideaChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 13,
    paddingVertical: 7,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  ideaChipText: {
    fontSize: 12,
    letterSpacing: 0.2,
    fontFamily: Fonts.sans,
  },
  budgetRow: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: Spacing.two + 4,
    flexWrap: 'wrap',
  },
  flexOne: {
    flex: 1,
    minWidth: 140,
  },
  currencyCol: {
    width: 92,
  },
  smallCol: {
    width: 96,
  },
  filterRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  filterPill: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  filterPillText: {
    fontSize: 12.5,
    fontWeight: '600',
    fontFamily: Fonts.sans,
  },
  dateMeta: {
    fontSize: 12,
    fontFamily: Fonts.sans,
  },
  listGap: {
    gap: Spacing.three,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: Spacing.three,
    flexWrap: 'wrap',
  },
  titleBlock: {
    flex: 1,
    minWidth: 200,
    gap: 6,
  },
  itemTitle: {
    fontSize: 16,
    lineHeight: 23,
    fontFamily: Fonts.sans,
  },
  tagRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  actionRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
  },
  statusSwitchRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 6,
  },
  statusSwitchLabel: {
    fontSize: 10,
    letterSpacing: 1.8,
    marginRight: 4,
    fontFamily: Fonts.sans,
  },
  stagePill: {
    paddingHorizontal: 11,
    paddingVertical: 5,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  stagePillText: {
    fontSize: 11,
    letterSpacing: 0.6,
    textTransform: 'capitalize',
    fontFamily: Fonts.sans,
  },
  workbenchWrap: {
    gap: Spacing.three,
  },
  subSection: {
    gap: Spacing.two + 4,
  },
  nestedList: {
    gap: 8,
  },
  nestedRow: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 14,
  },
  nestedTitle: {
    fontSize: 14,
    fontFamily: Fonts.sans,
  },
  descText: {
    fontSize: 13,
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  rightStack: {
    alignItems: 'flex-end',
    gap: 8,
  },
});
