import { Image } from "expo-image";
import { useRouter } from "expo-router";
import {
  Bot,
  Calculator,
  Check,
  ExternalLink,
  Heart,
  ListChecks,
  MessageSquarePlus,
  Sparkles,
  Trash2,
  Wrench,
} from "lucide-react-native";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";

import {
  agentRunsApi,
  listingsApi,
  productsApi,
  retailersApi,
  searchResultsApi,
  sessionsApi,
  wishlistApi,
  type AgentRunRead,
  type ListingRead,
  type ProductRead,
  type RetailerRead,
  type SearchResultRead,
  type ShoppingSessionRead,
  type WishlistItemRead,
} from "@/api";
import {
  AssistantMessage,
  ChainOfThought,
  Confirmation,
  MessageThread,
  Plan,
  PromptInput,
  Reasoning,
  Sources,
  Suggestion,
  Tool,
  UserMessage,
  type AssistantMode,
  type ChainOfThoughtStep,
  type PlanStep,
  type SourceItem,
} from "@/components/ai-elements";
import {
  extractRetailerProducts,
  extractRetailerProductsFromRun,
  type AgentRetailerProduct,
} from "@/lib/agent-execution";
import {
  Badge,
  Banner,
  Button,
  Card,
  Divider,
  Field,
  LoadingState,
  PriceText,
  ScreenShell,
  SectionTitle,
} from "@/components/ui/basic";
import { LandedCostForm } from "@/components/ui/landed-cost-form";
import { Fonts, Radii, Spacing } from "@/constants/theme";
import { useApp } from "@/context/AppContext";
import { useTheme } from "@/hooks/use-theme";
import { formatMoney, formatShortDate, toNumber } from "@/lib/format";
import { getProductImage, getShortModelName } from "@/lib/product-media";
import { MarkdownText } from "@/components/ui/markdown-text";
import { ExecutionTimeline } from "@/components/ai-elements/execution-timeline";
import { type TimelineEvent } from "@/components/ai-elements/execution-timeline";
import { ProductCard } from "@/components/ui/product-card";

const STATUS_OPTIONS = ["pending", "open", "in_progress", "completed"] as const;

const SUGGESTED_PROMPTS = [
  {
    label: "Best ANC headphones under 3,500 MAD",
    query: "Best wireless noise-cancelling headphones under 3500 MAD",
    min: "",
    max: "3500",
  },
  {
    label: "Quiet ergonomic mouse under 1,200 MAD",
    query: "Quiet ergonomic Bluetooth mouse under 1200 MAD",
    min: "",
    max: "1200",
  },
  {
    label: "27-inch 4K USB-C monitor under 5,500 MAD",
    query: "27-inch 4K IPS monitor with USB-C power delivery under 5500 MAD",
    min: "",
    max: "5500",
  },
  {
    label: "Compare best local deals in Morocco",
    query:
      "Compare the best tech deals currently tracked across Moroccan stores",
    min: "",
    max: "",
  },
] as const;

const STOP_WORDS = new Set([
  "the",
  "for",
  "and",
  "with",
  "under",
  "over",
  "best",
  "find",
  "show",
  "compare",
  "from",
  "mad",
  "morocco",
  "moroccan",
  "stores",
  "deals",
  "buy",
  "want",
  "need",
  "looking",
  "price",
  "cheapest",
  "good",
  "currently",
  "tracked",
  "across",
]);

interface RankedOffer {
  listing: ListingRead & { product_id: string };
  product: ProductRead | null;
  retailer: RetailerRead | null;
  score: number;
  withinBudget: boolean;
  reason: string;
}

interface ChatTurn {
  id: string;
  userText: string;
  budgetLabel: string | null;
  timestamp: string;
  mode: AssistantMode;
  assistantText: string;
  reasoningSummary: string;
  reasoningDetails: string;
  durationLabel: string;
  cotSteps: ChainOfThoughtStep[];
  toolCall: {
    name: string;
    label: string;
    inputSummary: string;
    outputSummary: string;
  };
  planSteps: PlanStep[];
  picks: RankedOffer[];
  retailerProducts: AgentRetailerProduct[];
  sources: SourceItem[];
  confirmationState: "pending" | "approved" | "denied";
  sessionId?: string;
}

function extractMaxBudgetFromText(text: string): number | null {
  const match = text.match(/(?:under|below|max|<=|less than)\s*(\d[\d\s,.]*)/i);
  if (!match) return null;
  const cleaned = match[1].replace(/[\s,]/g, "");
  const num = Number(cleaned);
  return Number.isFinite(num) && num > 0 ? num : null;
}

function rankOffersForPrompt(
  prompt: string,
  listings: ListingRead[],
  productMap: Map<string, ProductRead>,
  retailerMap: Map<string, RetailerRead>,
  budgetMin: number | null,
  budgetMax: number | null,
): RankedOffer[] {
  const tokens = prompt
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length >= 2 && !STOP_WORDS.has(w));

  // Deduplicate by product+retailer+price so identical seeded copies don't crowd the picks
  const seen = new Set<string>();
  const uniqueListings = listings.filter(
    (l): l is ListingRead & { product_id: string } => {
      if (!l.product_id) return false;
      const key = `${l.product_id}:${l.retailer_id}:${l.price}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    },
  );

  const scored = uniqueListings.map((listing) => {
    const product = productMap.get(listing.product_id) ?? null;
    const retailer = retailerMap.get(listing.retailer_id) ?? null;
    const haystack = [
      listing.title,
      listing.seller_name,
      product?.name,
      product?.brand,
      product?.category,
      product?.description,
      retailer?.name,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();

    let hits = 0;
    for (const token of tokens) {
      if (haystack.includes(token)) hits += 1;
    }

    const priceNum = toNumber(listing.price) ?? 0;
    const aboveMin = budgetMin === null || priceNum >= budgetMin;
    const belowMax = budgetMax === null || priceNum <= budgetMax;
    const withinBudget = aboveMin && belowMax;

    const textScore =
      tokens.length === 0
        ? 0.85
        : Math.min(1, hits / Math.max(1, Math.min(tokens.length, 3)));
    const budgetBoost = withinBudget ? 0.15 : -0.1;
    const stockBoost = listing.availability === "in_stock" ? 0.05 : 0;
    const score = Math.max(
      0.2,
      Math.min(0.99, textScore + budgetBoost + stockBoost),
    );

    const reason = withinBudget
      ? budgetMax
        ? `Fits your ${budgetMax.toLocaleString("en-US")} MAD cap`
        : "Lowest tracked price in Morocco"
      : `Slightly above your ${budgetMax?.toLocaleString("en-US")} MAD target`;

    return {
      listing,
      product,
      retailer,
      score,
      withinBudget,
      reason,
      hits,
      priceNum,
    };
  });

  const matched =
    tokens.length > 0 ? scored.filter((item) => item.hits > 0) : scored;
  const pool = matched.length > 0 ? matched : scored;

  pool.sort((a, b) => {
    if (b.hits !== a.hits) return b.hits - a.hits;
    if (a.withinBudget !== b.withinBudget) return a.withinBudget ? -1 : 1;
    return a.priceNum - b.priceNum;
  });

  // Keep best offer per product first (up to 3 top picks)
  const picks: RankedOffer[] = [];
  const usedProducts = new Set<string>();
  for (const item of pool) {
    if (picks.length >= 3) break;
    if (usedProducts.has(item.listing.product_id) && pool.length > 3) continue;
    usedProducts.add(item.listing.product_id);
    picks.push({
      listing: item.listing,
      product: item.product,
      retailer: item.retailer,
      score: item.score,
      withinBudget: item.withinBudget,
      reason: item.reason,
    });
  }
  return picks;
}

export default function SessionsScreen() {
  const theme = useTheme();
  const router = useRouter();
  const { isAuthenticated, canManageCatalogue, apiBaseUrl } = useApp();

  // Live backend catalogue & session state
  const [sessions, setSessions] = useState<ShoppingSessionRead[]>([]);
  const [products, setProducts] = useState<ProductRead[]>([]);
  const [retailers, setRetailers] = useState<RetailerRead[]>([]);
  const [listings, setListings] = useState<ListingRead[]>([]);
  const [wishlist, setWishlist] = useState<WishlistItemRead[]>([]);
  const [loading, setLoading] = useState(false);

  // Active chat state
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [prompt, setPrompt] = useState("");
  const [budgetMin, setBudgetMin] = useState("");
  const [budgetMax, setBudgetMax] = useState("");
  const [currency, setCurrency] = useState("MAD");
  const [mode, setMode] = useState<AssistantMode>("deep");
  const [sending, setSending] = useState(false);

  // Inline Landed Cost Estimator inside chat
  const [estimatingListingId, setEstimatingListingId] = useState<string | null>(
    null,
  );
  const [savingWishlistId, setSavingWishlistId] = useState<string | null>(null);

  // Admin / Curator Workbench drawer
  const [showStudioDrawer, setShowStudioDrawer] = useState(false);
  const [sessionResults, setSessionResults] = useState<SearchResultRead[]>([]);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [sessionRuns, setSessionRuns] = useState<AgentRunRead[]>([]);
  const [loadingWorkbench, setLoadingWorkbench] = useState(false);
  const [selectedListingId, setSelectedListingId] = useState("");
  const [resultRank, setResultRank] = useState("1");
  const [resultScore, setResultScore] = useState("0.92");
  const [resultNotes, setResultNotes] = useState("");
  const [agentName, setAgentName] = useState("shopping_concierge_agent");
  const [studioBusy, setStudioBusy] = useState(false);

  const [feedback, setFeedback] = useState<{
    tone: "success" | "danger" | "warning";
    message: string;
  } | null>(null);

  const productMap = useMemo(
    () => new Map(products.map((p) => [p.id, p])),
    [products],
  );
  const retailerMap = useMemo(
    () => new Map(retailers.map((r) => [r.id, r])),
    [retailers],
  );
  const listingMap = useMemo(
    () => new Map(listings.map((l) => [l.id, l])),
    [listings],
  );
  const wishlistByProduct = useMemo(
    () => new Map(wishlist.map((w) => [w.product_id, w])),
    [wishlist],
  );

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    try {
      const [prods, rets, lists, sess, wl] = await Promise.all([
        productsApi.list(0, 100).catch(() => []),
        retailersApi.list(0, 50, false).catch(() => []),
        listingsApi.list(0, 100).catch(() => []),
        isAuthenticated
          ? sessionsApi.list(0, 50).catch(() => [])
          : Promise.resolve([]),
        isAuthenticated
          ? wishlistApi.list().catch(() => [])
          : Promise.resolve([]),
      ]);
      setProducts(prods);
      setRetailers(rets);
      setListings(lists);
      setSessions(sess);
      setWishlist(wl);
      if (lists.length > 0 && !selectedListingId) {
        setSelectedListingId(lists[0].id);
      }
    } finally {
      setLoading(false);
    }
  }, [isAuthenticated, selectedListingId]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace, apiBaseUrl]);

  const loadSessionThread = useCallback(
    async (session: ShoppingSessionRead) => {
      setActiveSessionId(session.id);
      setLoadingWorkbench(true);
      setEstimatingListingId(null);
      try {
        const [resList, runList] = await Promise.all([
          searchResultsApi.bySession(session.id).catch(() => []),
          agentRunsApi.bySession(session.id).catch(() => []),
        ]);
        setSessionResults(resList);
        setSessionRuns(runList);

        const picks: RankedOffer[] = resList
          .map((r) => {
            const listing = r.listing_id ? listingMap.get(r.listing_id) : null;
            if (!listing) return null;
            return {
              listing,
              product: listing.product_id
                ? (productMap.get(listing.product_id) ?? null)
                : null,
              retailer: retailerMap.get(listing.retailer_id) ?? null,
              score: r.relevance_score ?? 0.9,
              withinBudget: true,
              reason: r.notes || "Saved match for this shopping brief",
            };
          })
          .filter((x): x is RankedOffer => x !== null);

        const fallbackPicks =
          picks.length > 0
            ? picks
            : rankOffersForPrompt(
                session.query,
                listings,
                productMap,
                retailerMap,
                toNumber(session.budget_min),
                toNumber(session.budget_max),
              );

        const persistedRetailerProducts = runList.flatMap(
          extractRetailerProductsFromRun,
        );
        const latestCompletedRun = runList.find(
          (run) =>
              run.status === "completed" &&
              typeof run.output_data?.answer === "string" &&
              run.output_data.answer.trim(),
        );
        const persistedAnswer =
          typeof latestCompletedRun?.output_data?.answer === "string"
              ? latestCompletedRun.output_data.answer.trim()
              : null;
        const top = fallbackPicks[0];
        const sources: SourceItem[] = fallbackPicks.map((p) => ({
          id: p.listing.id,
          label: p.retailer?.name ?? p.listing.seller_name ?? "Tracked store",
          url: p.listing.url,
          priceLabel: formatMoney(p.listing.price, p.listing.currency),
        }));
        sources.push(
          ...persistedRetailerProducts.flatMap((product) =>
            product.sourceUrl
              ? [
                  {
                    id: product.listingId ?? product.sourceUrl,
                    label: product.retailer ?? "Retailer",
                    url: product.sourceUrl,
                    priceLabel:
                      product.price !== null && product.currency
                        ? formatMoney(product.price, product.currency)
                        : undefined,
                  },
                ]
              : [],
          ),
        );

        const budgetLabel =
          session.budget_min || session.budget_max
            ? `${session.budget_min ?? "0"}–${session.budget_max ?? "open"} ${session.currency}`
            : null;

        const restoredTurn: ChatTurn = {
          id: `session-${session.id}`,
          sessionId: session.id,
          userText: session.query,
          budgetLabel,
          timestamp: formatShortDate(session.created_at),
          mode: "deep",
          assistantText: persistedAnswer ?? (top
            ? `Here are the top matches for "${session.query}". Best current price is ${formatMoney(top.listing.price, top.listing.currency)} at ${top.retailer?.name ?? top.listing.seller_name ?? "a verified store"}. You can add any pick to My List or run a full MAD customs & shipping estimate right below.`
            : `Your shopping request "${session.query}" is saved. Once matching retail offers are tracked, they will appear right here.`),
          reasoningSummary: `Restored saved session (${fallbackPicks.length} ${fallbackPicks.length === 1 ? "match" : "matches"})`,
          reasoningDetails: `Loaded persisted shopping session created ${formatShortDate(session.created_at)} with ${resList.length} saved ranked results and ${runList.length} agent execution logs.`,
          durationLabel: session.status.replace("_", " "),
          cotSteps: [
            {
              id: "s1",
              label: "Loaded shopping request & budget",
              detail: budgetLabel ?? `Default currency: ${session.currency}`,
              status: "complete",
            },
            {
              id: "s2",
              label: "Retrieved tracked offers & store prices",
              detail: `${fallbackPicks.length} candidate offers ranked in ${session.currency}`,
              status: "complete",
            },
            {
              id: "s3",
              label: "Landed-cost MAD calculator ready",
              detail:
                "Tap Estimate MAD cost on any offer to compute FX, customs & shipping",
              status: "complete",
            },
          ],
          toolCall: {
            name: "shopping_sessions.restore",
            label: "Restored session & ranked offers",
            inputSummary: `session_id=${session.id.slice(0, 8)}…`,
            outputSummary: `${fallbackPicks.length} offers · ${runList.length} agent runs`,
          },
          planSteps: [
            {
              id: "p1",
              label: "Parse budget & preferences",
              status: "complete",
            },
            {
              id: "p2",
              label: "Compare Moroccan & imported offers",
              status: "complete",
            },
            {
              id: "p3",
              label: "Estimate MAD customs & shipping",
              status: "pending",
              detail: "Optional per offer",
            },
            {
              id: "p4",
              label: "Save final picks to My List",
              status: "pending",
            },
          ],
          picks: fallbackPicks,
          retailerProducts: persistedRetailerProducts,
          sources,
          confirmationState:
            top && wishlistByProduct.has(top.listing.product_id)
              ? "approved"
              : "pending",
        };

        setTurns([restoredTurn]);
      } finally {
        setLoadingWorkbench(false);
      }
    },
    [listingMap, listings, productMap, retailerMap, wishlistByProduct],
  );

  const handleSendPrompt = async (override?: {
    query: string;
    min?: string;
    max?: string;
  }) => {
    const rawQuery = (override?.query ?? prompt).trim();
    if (rawQuery.length < 2 || sending) return;

    const minStr = (override?.min ?? budgetMin).trim();
    const maxStr = (override?.max ?? budgetMax).trim();
    const inferredMax = !maxStr ? extractMaxBudgetFromText(rawQuery) : null;
    const resolvedMax = maxStr ? toNumber(maxStr) : inferredMax;
    const resolvedMin = minStr ? toNumber(minStr) : null;
    const activeCurrency = (currency.trim() || "MAD").toUpperCase();
    const budgetLabel =
      resolvedMin !== null || resolvedMax !== null
        ? `${resolvedMin !== null ? resolvedMin.toLocaleString("en-US") : "0"}–${resolvedMax !== null ? resolvedMax.toLocaleString("en-US") : "∞"} ${activeCurrency}`
        : null;

    setSending(true);
    setFeedback(null);
    setPrompt("");
    const started = Date.now();
    let externalProducts: AgentRetailerProduct[] = [];
    let executionUnavailable = false;

    try {
      // 1. Live search against backend listings (with full catalogue fallback)
      const searchTerms = rawQuery
        .replace(/[^a-zA-Z0-9\s]/g, " ")
        .split(/\s+/)
        .filter((w) => w.length >= 3 && !STOP_WORDS.has(w.toLowerCase()));
      const primaryKeyword = searchTerms[0] ?? rawQuery.slice(0, 24);

      const [liveSearch, freshListings] = await Promise.all([
        listingsApi.search(primaryKeyword, 30).catch(() => []),
        listings.length > 0
          ? Promise.resolve(listings)
          : listingsApi.list(0, 100).catch(() => []),
      ]);

      const combinedListings =
        liveSearch.length > 0
          ? [...liveSearch, ...freshListings]
          : freshListings;

      const picks = rankOffersForPrompt(
        rawQuery,
        combinedListings,
        productMap,
        retailerMap,
        resolvedMin,
        resolvedMax,
      );

      // 2. Persist real ShoppingSession + SearchResults + AgentRun when authenticated
      let persistedSessionId = activeSessionId;
      let liveAnswer: string | null = null;
      if (isAuthenticated) {
        if (!persistedSessionId) {
          const created = await sessionsApi.create({
            query: rawQuery,
            budget_min: resolvedMin !== null ? String(resolvedMin) : null,
            budget_max: resolvedMax !== null ? String(resolvedMax) : null,
            currency: activeCurrency,
            preferences: { mode, source: "ai_elements_chat" },
          });
          persistedSessionId = created.id;
          setActiveSessionId(created.id);
          setSessions((prev) => [created, ...prev]);
        }

        // Persist top ranked matches & agent execution telemetry
        if (persistedSessionId) {
          await Promise.all(
            picks.slice(0, 3).map((pick, idx) =>
              searchResultsApi
                .create({
                  session_id: persistedSessionId!,
                  listing_id: pick.listing.id,
                  rank: idx + 1,
                  relevance_score: Number(pick.score.toFixed(2)),
                  notes: pick.reason,
                  captured_price: pick.listing.price,
                  captured_currency: pick.listing.currency,
                })
                .catch(() => undefined),
            ),
          );

          const run = await agentRunsApi
            .create({
              session_id: persistedSessionId,
              agent_name:
                mode === "deep"
                  ? "shopai_deep_mad_agent"
                  : "shopai_quick_compare",
              input_data: {
                query: rawQuery,
                budget_max: resolvedMax,
                currency: activeCurrency,
              },
            })
            .catch(() => null);

          if (run) {
            // Subscribe to SSE events for live timeline updates
            const cleanup = agentRunsApi.events(run.id, (event) => {
              const newEvent: TimelineEvent = {
                id: event.id,
                eventType: event.eventType,
                timestamp: event.timestamp,
                data: event.data,
              };
              setEvents((prev) => {
                // Avoid duplicate events
                if (prev.some((e) => e.id === newEvent.id)) return prev;
                return [...prev, newEvent].sort(
                  (a, b) => a.timestamp - b.timestamp,
                );
              });
            });

            // Execute the run and wait for completion while SSE streams live events
            const execution = await agentRunsApi
              .execute(run.id)
              .catch(() => null);

            setTimeout(() => {
              cleanup();
            }, 500);

            if (execution) {
              externalProducts = extractRetailerProducts(execution.evidence);
              if (execution.answer?.trim()) {
                liveAnswer = execution.answer.trim();
              }
            } else {
              executionUnavailable = true;
            }
          } else {
            executionUnavailable = true;
          }

          await sessionsApi
            .updateStatus(persistedSessionId, "completed")
            .catch(() => undefined);
        }
      }

      const elapsedSec = Math.max(0.2, (Date.now() - started) / 1000).toFixed(
        1,
      );
      const top = picks[0];
      const second = picks[1];
      let savingsNote = "";
      if (top && second) {
        const p1 = toNumber(top.listing.price);
        const p2 = toNumber(second.listing.price);
        if (p1 !== null && p2 !== null && p2 > p1) {
          savingsNote = ` — saving ${formatMoney(p2 - p1, top.listing.currency)} vs. the next store`;
        }
      }

      const assistantText =
        liveAnswer ??
        (executionUnavailable
          ? top
            ? `The live assistant could not complete this search. These are stored catalogue offers only: ${top.product?.name ?? top.listing.title} at ${formatMoney(top.listing.price, top.listing.currency)}.`
            : "The live assistant could not complete this search, and no stored catalogue offers matched."
          : top
          ? `I compared ${combinedListings.length} tracked offers for "${rawQuery}". The standout pick is ${top.product?.name ?? top.listing.title} at ${formatMoney(top.listing.price, top.listing.currency)} from ${top.retailer?.name ?? top.listing.seller_name ?? "a tracked store"}${savingsNote}. Tap "Estimate MAD cost" on any card to include shipping, FX, and Moroccan customs.`
          : `I searched the tracked catalogue for "${rawQuery}" and didn't find a direct store listing yet. Try a broader product keyword or check Explore Deals for newly added items.`);

      const sources: SourceItem[] = [
        ...picks.map((p) => ({
          id: p.listing.id,
          label: p.retailer?.name ?? p.listing.seller_name ?? "Tracked store",
          url: p.listing.url,
          priceLabel: formatMoney(p.listing.price, p.listing.currency),
        })),
        ...externalProducts.flatMap((product) =>
          product.sourceUrl
            ? [
                {
                  id: product.listingId ?? product.sourceUrl,
                  label: product.retailer ?? "Retailer",
                  url: product.sourceUrl,
                  priceLabel:
                    product.price !== null && product.currency
                      ? formatMoney(product.price, product.currency)
                      : undefined,
                },
              ]
            : [],
        ),
      ];

      const nextTurn: ChatTurn = {
        id: `turn-${Date.now()}`,
        sessionId: persistedSessionId ?? undefined,
        userText: rawQuery,
        budgetLabel,
        timestamp: "Just now",
        mode,
        assistantText,
        reasoningSummary: `Thought for ${elapsedSec}s · Ranked ${picks.length} best ${picks.length === 1 ? "pick" : "picks"}`,
        reasoningDetails:
          mode === "deep"
            ? `Extracted keywords (${searchTerms.slice(0, 4).join(", ") || "all deals"}) and ${budgetLabel ? `target budget ${budgetLabel}` : "open MAD budget"}. Queried live listings, deduplicated competing retailers, prioritized in-stock offers within budget, and prepared the Moroccan landed-cost estimator for each result.`
            : `Matched "${primaryKeyword}" against live tracked listings and sorted by lowest available price in ${activeCurrency}.`,
        durationLabel: `${elapsedSec}s`,
        cotSteps: [
          {
            id: "c1",
            label: "Understood shopping request",
            detail: budgetLabel
              ? `Target budget: ${budgetLabel}`
              : `Searching across all price ranges (${activeCurrency})`,
            status: "complete",
          },
          {
            id: "c2",
            label: "Queried live Moroccan & imported listings",
            detail: `Scanned ${combinedListings.length} listings across ${retailers.length} tracked retailers`,
            status: "complete",
            badge: `${picks.length} matched`,
          },
          {
            id: "c3",
            label: isAuthenticated
              ? "Saved brief & ranked matches to your history"
              : "Prepared live comparison (guest preview)",
            detail: isAuthenticated
              ? "Synced to PostgreSQL / FastAPI session history"
              : "Sign in anytime to save chats, list items, and MAD estimates",
            status: "complete",
          },
        ],
        toolCall: {
          name: "listings.search + sessions.persist",
          label: "Catalogue search & offer ranking",
          inputSummary: `q="${primaryKeyword}"${resolvedMax ? ` · max=${resolvedMax} ${activeCurrency}` : ""}`,
          outputSummary: `${picks.length} top picks · lowest ${top ? formatMoney(top.listing.price, top.listing.currency) : "n/a"}`,
        },
        planSteps: [
          {
            id: "p1",
            label: "Analyze request & MAD budget",
            status: "complete",
          },
          { id: "p2", label: "Compare live store offers", status: "complete" },
          {
            id: "p3",
            label: "Calculate landed cost in MAD (customs + FX)",
            status: "pending",
            detail: "Tap Estimate MAD cost on any pick below",
          },
          {
            id: "p4",
            label: "Add winner to My List",
            status:
              top && wishlistByProduct.has(top.listing.product_id)
                ? "complete"
                : "pending",
          },
        ],
        picks,
        retailerProducts: externalProducts,
        sources,
        confirmationState:
          top && wishlistByProduct.has(top.listing.product_id)
            ? "approved"
            : "pending",
      };

      setTurns((prev) => [...prev, nextTurn]);
      if (isAuthenticated) {
        void loadWorkspace();
      }
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error
            ? err.message
            : "Could not complete your shopping request.",
      });
    } finally {
      setSending(false);
    }
  };

  const handleAddPickToList = async (productId: string, turnId?: string) => {
    if (!isAuthenticated) {
      setFeedback({
        tone: "warning",
        message: "Sign in on Profile to save items to My List.",
      });
      return;
    }
    if (wishlistByProduct.has(productId)) {
      setFeedback({ tone: "success", message: "Already on My List." });
      return;
    }
    setSavingWishlistId(productId);
    setFeedback(null);
    try {
      const created = await wishlistApi.add({ product_id: productId });
      setWishlist((prev) => [...prev, created]);
      if (turnId) {
        setTurns((prev) =>
          prev.map((t) =>
            t.id === turnId
              ? {
                  ...t,
                  confirmationState: "approved",
                  planSteps: t.planSteps.map((s) =>
                    s.id === "p4" ? { ...s, status: "complete" } : s,
                  ),
                }
              : t,
          ),
        );
      }
      setFeedback({ tone: "success", message: "Added to My List." });
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not save to list",
      });
    } finally {
      setSavingWishlistId(null);
    }
  };

  const handleStartNewChat = () => {
    setActiveSessionId(null);
    setTurns([]);
    setEstimatingListingId(null);
    setSessionResults([]);
    setSessionRuns([]);
  };

  const handleDeleteActiveSession = async (sessionId: string) => {
    setFeedback(null);
    try {
      await sessionsApi.remove(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        handleStartNewChat();
      }
      setFeedback({ tone: "success", message: "Conversation removed." });
    } catch (err) {
      setFeedback({
        tone: "danger",
        message:
          err instanceof Error ? err.message : "Could not delete conversation",
      });
    }
  };

  // Admin / Curator Workbench actions (preserved 100%)
  const activeSession = useMemo(
    () => sessions.find((s) => s.id === activeSessionId) ?? null,
    [sessions, activeSessionId],
  );

  const handleUpdateSessionStatus = async (
    sessionId: string,
    nextStatus: string,
  ) => {
    setStudioBusy(true);
    try {
      const updated = await sessionsApi.updateStatus(sessionId, nextStatus);
      setSessions((prev) =>
        prev.map((s) => (s.id === sessionId ? updated : s)),
      );
      setFeedback({
        tone: "success",
        message: `Session status updated to ${nextStatus}.`,
      });
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not update status",
      });
    } finally {
      setStudioBusy(false);
    }
  };

  const handleManualAttachResult = async () => {
    if (!activeSessionId) return;
    const rankNum = Number.parseInt(resultRank, 10);
    const scoreNum = resultScore.trim() ? Number.parseFloat(resultScore) : null;
    if (!Number.isFinite(rankNum) || rankNum < 1) {
      setFeedback({ tone: "danger", message: "Rank must be >= 1." });
      return;
    }
    const listing = listings.find((l) => l.id === selectedListingId);
    setStudioBusy(true);
    try {
      await searchResultsApi.create({
        session_id: activeSessionId,
        listing_id: listing?.id ?? null,
        rank: rankNum,
        relevance_score: Number.isFinite(scoreNum ?? NaN) ? scoreNum : null,
        notes: resultNotes.trim() || null,
        captured_price: listing?.price ?? null,
        captured_currency: listing?.currency ?? null,
      });
      setResultNotes("");
      setResultRank(String(rankNum + 1));
      if (activeSession) await loadSessionThread(activeSession);
      setFeedback({ tone: "success", message: "Ranked offer attached." });
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not attach offer",
      });
    } finally {
      setStudioBusy(false);
    }
  };

  const handleManualAgentRun = async () => {
    if (!activeSessionId || agentName.trim().length < 2) return;
    setStudioBusy(true);
    try {
      await agentRunsApi.create({
        session_id: activeSessionId,
        agent_name: agentName.trim(),
        input_data: { source: "admin_studio" },
      });
      if (activeSession) await loadSessionThread(activeSession);
      setFeedback({ tone: "success", message: "Agent run logged." });
    } catch (err) {
      setFeedback({
        tone: "danger",
        message: err instanceof Error ? err.message : "Could not log run",
      });
    } finally {
      setStudioBusy(false);
    }
  };

  return (
    <ScreenShell
      title="Ask ShopAI"
      subtitle="Agentic shopping chat — compare Moroccan & imported prices, trace every step, and estimate MAD landed costs"
      refreshing={loading}
      onRefresh={() => void loadWorkspace()}
      rightAction={
        <View style={styles.headerActions}>
          {turns.length > 0 ? (
            <Button
              label="New chat"
              variant="secondary"
              size="sm"
              icon={
                <MessageSquarePlus
                  size={13}
                  color={theme.ink}
                  strokeWidth={2}
                />
              }
              onPress={handleStartNewChat}
            />
          ) : null}
          {canManageCatalogue && activeSession ? (
            <Button
              label={showStudioDrawer ? "Hide Studio" : "Studio"}
              variant={showStudioDrawer ? "primary" : "ghost"}
              size="sm"
              icon={
                <Wrench
                  size={13}
                  color={showStudioDrawer ? theme.ctaText : theme.ink}
                  strokeWidth={2}
                />
              }
              onPress={() => setShowStudioDrawer((v) => !v)}
            />
          ) : null}
        </View>
      }
    >
      {feedback ? (
        <Banner
          tone={feedback.tone}
          message={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      ) : null}

      {/* Saved Thread Switcher Strip */}
      {isAuthenticated && sessions.length > 0 ? (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.threadStrip}
        >
          <Pressable
            onPress={handleStartNewChat}
            style={[
              styles.threadChip,
              {
                backgroundColor: !activeSessionId ? theme.ctaBg : theme.surface,
                borderColor: !activeSessionId ? theme.ctaBg : theme.border,
              },
            ]}
          >
            <MessageSquarePlus
              size={13}
              color={!activeSessionId ? theme.ctaText : theme.primary}
              strokeWidth={2}
            />
            <Text
              style={[
                styles.threadChipText,
                { color: !activeSessionId ? theme.ctaText : theme.ink },
              ]}
            >
              New chat
            </Text>
          </Pressable>

          {sessions.slice(0, 10).map((s) => {
            const active = activeSessionId === s.id;
            return (
              <Pressable
                key={s.id}
                onPress={() => void loadSessionThread(s)}
                style={[
                  styles.threadChip,
                  {
                    backgroundColor: active ? theme.ctaBg : theme.surface,
                    borderColor: active ? theme.ctaBg : theme.border,
                  },
                ]}
              >
                <Text
                  numberOfLines={1}
                  style={[
                    styles.threadChipText,
                    { color: active ? theme.ctaText : theme.inkBody },
                  ]}
                >
                  {s.query}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      ) : null}

      {/* Empty Welcome State with AI Element Suggestions */}
      {turns.length === 0 ? (
        <Card variant="elevated" padding="lg">
          <View style={styles.emptyHero}>
            <View
              style={[
                styles.heroBadgeIcon,
                { backgroundColor: theme.surfaceSubtle },
              ]}
            >
              <Sparkles size={22} color={theme.primary} strokeWidth={1.9} />
            </View>
            <Text style={[styles.emptyHeroTitle, { color: theme.ink }]}>
              What are we shopping for today?
            </Text>
            <Text style={[styles.emptyHeroSub, { color: theme.inkSecondary }]}>
              Ask naturally with your MAD budget. ShopAI searches tracked
              Moroccan retailers, shows its reasoning & sources, and lets you
              calculate full customs + FX landed costs inline.
            </Text>
          </View>

          <View style={styles.suggestionGrid}>
            {SUGGESTED_PROMPTS.map((item) => (
              <Suggestion
                key={item.label}
                label={item.label}
                onPress={() =>
                  void handleSendPrompt({
                    query: item.query,
                    min: item.min,
                    max: item.max,
                  })
                }
              />
            ))}
          </View>

          {!isAuthenticated ? (
            <View
              style={[
                styles.guestNote,
                {
                  backgroundColor: theme.surfaceSubtle,
                  borderColor: theme.borderLight,
                },
              ]}
            >
              <Text style={[styles.guestText, { color: theme.inkSecondary }]}>
                Browsing as guest — you can chat right away, or sign in to save
                conversations, list items, and MAD estimates.
              </Text>
              <Button
                label="Sign in"
                size="sm"
                variant="secondary"
                onPress={() => router.push("/sign-in")}
              />
            </View>
          ) : null}
        </Card>
      ) : (
        <MessageThread>
          {turns.map((turn) => {
            const topPick = turn.picks[0] ?? null;
            return (
              <View key={turn.id} style={styles.turnBlock}>
                <UserMessage
                  text={turn.userText}
                  budgetLabel={turn.budgetLabel}
                  timestamp={turn.timestamp}
                />

                <AssistantMessage
                  modelLabel={
                    turn.mode === "deep" ? "Deep MAD Research" : "Quick Compare"
                  }
                  text={turn.assistantText}
                >
                  {/* AI Elements: Chain of Thought, Reasoning, Tool, Plan */}
                  <ExecutionTimeline events={[]} collapsed={false} />

                  {turn.mode === "deep" ? (
                    <Reasoning
                      summary={turn.reasoningSummary}
                      durationLabel={turn.durationLabel}
                      details={turn.reasoningDetails}
                    />
                  ) : null}

                  <Tool
                    name={turn.toolCall.name}
                    label={turn.toolCall.label}
                    inputSummary={turn.toolCall.inputSummary}
                    outputSummary={turn.toolCall.outputSummary}
                  />

                  <Plan title="Shopping checklist" steps={turn.planSteps} />

                  {/* Ranked ShopAI Pick Cards */}
                  {turn.picks.length > 0 ? (
                    <View style={styles.picksStack}>
                      {turn.picks.map((pick, idx) => {
                        const saved = wishlistByProduct.has(
                          pick.listing.product_id,
                        );
                        const estimating =
                          estimatingListingId === pick.listing.id;
                        const storeName =
                          pick.retailer?.name ??
                          pick.listing.seller_name ??
                          "Tracked store";
                        return (
                          <View
                            key={pick.listing.id}
                            style={[
                              styles.pickCard,
                              {
                                backgroundColor: theme.surfaceSubtle,
                                borderColor:
                                  idx === 0 ? theme.primary : theme.borderLight,
                              },
                            ]}
                          >
                            <View style={styles.pickTop}>
                              <View
                                style={[
                                  styles.pickThumb,
                                  { backgroundColor: theme.surface },
                                ]}
                              >
                                <Image
                                  source={getProductImage(pick.product)}
                                  style={styles.pickImg}
                                  contentFit="cover"
                                  transition={160}
                                />
                              </View>
                              <View style={styles.pickInfo}>
                                <View style={styles.pickTagRow}>
                                  {idx === 0 ? (
                                    <Badge label="Top pick" tone="success" />
                                  ) : (
                                    <Badge label={`Option #${idx + 1}`} />
                                  )}
                                  <Badge label={storeName} variant="border" />
                                </View>
                                <Text
                                  numberOfLines={2}
                                  style={[
                                    styles.pickTitle,
                                    { color: theme.ink },
                                  ]}
                                >
                                  {pick.product
                                    ? getShortModelName(pick.product)
                                    : pick.listing.title}
                                </Text>
                                <Text
                                  style={[
                                    styles.pickReason,
                                    { color: theme.inkSecondary },
                                  ]}
                                >
                                  {pick.reason}
                                </Text>
                                <PriceText size="md">
                                  {formatMoney(
                                    pick.listing.price,
                                    pick.listing.currency,
                                  )}
                                </PriceText>
                              </View>
                            </View>

                            <View style={styles.pickActions}>
                              <Button
                                label={saved ? "On My List" : "Add to My List"}
                                size="sm"
                                variant={saved ? "secondary" : "primary"}
                                loading={
                                  savingWishlistId === pick.listing.product_id
                                }
                                icon={
                                  saved ? (
                                    <Check
                                      size={13}
                                      color={theme.emerald}
                                      strokeWidth={2.2}
                                    />
                                  ) : (
                                    <Heart
                                      size={13}
                                      color={theme.ctaText}
                                      strokeWidth={2}
                                    />
                                  )
                                }
                                onPress={() =>
                                  void handleAddPickToList(
                                    pick.listing.product_id,
                                    turn.id,
                                  )
                                }
                              />

                              {isAuthenticated ? (
                                <Button
                                  label={
                                    estimating
                                      ? "Hide estimator"
                                      : "Estimate MAD cost"
                                  }
                                  size="sm"
                                  variant="secondary"
                                  icon={
                                    <Calculator
                                      size={13}
                                      color={theme.primary}
                                      strokeWidth={2}
                                    />
                                  }
                                  onPress={() =>
                                    setEstimatingListingId((cur) =>
                                      cur === pick.listing.id
                                        ? null
                                        : pick.listing.id,
                                    )
                                  }
                                />
                              ) : null}

                              <Button
                                label="Store"
                                size="sm"
                                variant="ghost"
                                icon={
                                  <ExternalLink
                                    size={12}
                                    color={theme.ink}
                                    strokeWidth={2}
                                  />
                                }
                                onPress={() =>
                                  void Linking.openURL(pick.listing.url)
                                }
                              />
                            </View>

                            {estimating ? (
                              <View
                                style={[
                                  styles.estimatorWrap,
                                  {
                                    backgroundColor: theme.surface,
                                    borderColor: theme.border,
                                  },
                                ]}
                              >
                                <LandedCostForm
                                  key={pick.listing.id}
                                  listing={pick.listing}
                                  onCreated={() => {
                                    setTurns((prev) =>
                                      prev.map((t) =>
                                        t.id === turn.id
                                          ? {
                                              ...t,
                                              planSteps: t.planSteps.map((s) =>
                                                s.id === "p3"
                                                  ? { ...s, status: "complete" }
                                                  : s,
                                              ),
                                            }
                                          : t,
                                      ),
                                    );
                                    setFeedback({
                                      tone: "success",
                                      message:
                                        "Landed-cost snapshot saved to My Estimates.",
                                    });
                                  }}
                                  onCancel={() => setEstimatingListingId(null)}
                                />
                              </View>
                            ) : null}
                          </View>
                        );
                      })}
                    </View>
                  ) : null}

                  {/* Retailer Product Cards */}
                  {turn.retailerProducts.length > 0 ? (
                    <View style={styles.picksStack}>
                      <Text style={[styles.sectionTitle, { color: theme.ink }]}>
                        Products from supported retailers
                      </Text>
                      {turn.retailerProducts.map((product) => (
                        <ProductCard
                          key={product.id}
                          title={product.title}
                          brand={product.brand}
                          retailer={product.retailer}
                          price={product.price}
                          currency={product.currency}
                          imageUrl={product.imageUrl}
                          sourceUrl={product.sourceUrl}
                          availability={product.availability}
                          condition={product.condition}
                          specifications={product.specifications}
                          constraints={product.constraints}
                          budgetMatch={product.budgetMatch}
                          matchType={product.matchType}
                        />
                      ))}
                    </View>
                  ) : null}

                  {/* AI Element: Confirmation Prompt */}
                  {topPick && isAuthenticated ? (
                    <Confirmation
                      title="Save top pick to My List?"
                      description={`Add ${topPick.product?.name ?? topPick.listing.title} (${formatMoney(topPick.listing.price, topPick.listing.currency)}) to your interactive MAD shopping list.`}
                      approveLabel="Add to My List"
                      denyLabel="Not now"
                      status={turn.confirmationState}
                      busy={savingWishlistId === topPick.listing.product_id}
                      onApprove={() =>
                        void handleAddPickToList(
                          topPick.listing.product_id,
                          turn.id,
                        )
                      }
                      onDeny={() =>
                        setTurns((prev) =>
                          prev.map((t) =>
                            t.id === turn.id
                              ? { ...t, confirmationState: "denied" }
                              : t,
                          ),
                        )
                      }
                    />
                  ) : null}

                  {/* AI Element: Sources */}
                  <Sources items={turn.sources} />
                </AssistantMessage>
              </View>
            );
          })}
        </MessageThread>
      )}

      {sending ? (
        <LoadingState label="ShopAI is searching stores and ranking MAD prices..." />
      ) : null}

      {/* AI Element: Prompt Input Composer */}
      <PromptInput
        value={prompt}
        onChangeText={setPrompt}
        budgetMin={budgetMin}
        onChangeBudgetMin={setBudgetMin}
        budgetMax={budgetMax}
        onChangeBudgetMax={setBudgetMax}
        currency={currency}
        onChangeCurrency={setCurrency}
        mode={mode}
        onChangeMode={setMode}
        sending={sending}
        onSend={() => void handleSendPrompt()}
      />

      {/* Admin / Curator Studio Workbench (hidden from normal shoppers) */}
      {canManageCatalogue && showStudioDrawer && activeSession ? (
        <Card variant="warm" padding="md">
          <SectionTitle
            title="Session Studio Workbench"
            subtitle={`Status: ${activeSession.status}`}
            right={
              <Button
                label="Delete session"
                variant="danger"
                size="sm"
                icon={
                  <Trash2 size={12} color={theme.crimson} strokeWidth={2} />
                }
                onPress={() => void handleDeleteActiveSession(activeSession.id)}
              />
            }
          />

          <View style={styles.stageRow}>
            {STATUS_OPTIONS.map((st) => {
              const current = activeSession.status === st;
              return (
                <Pressable
                  key={st}
                  onPress={() =>
                    void handleUpdateSessionStatus(activeSession.id, st)
                  }
                  style={[
                    styles.stagePill,
                    {
                      backgroundColor: current ? theme.ctaBg : theme.surface,
                      borderColor: current ? theme.ctaBg : theme.border,
                    },
                  ]}
                >
                  <Text
                    style={[
                      styles.stagePillText,
                      { color: current ? theme.ctaText : theme.inkSecondary },
                    ]}
                  >
                    {st.replace("_", " ")}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <Divider />

          {loadingWorkbench ? (
            <LoadingState label="Loading session records..." />
          ) : (
            <View style={styles.studioStack}>
              <SectionTitle
                title={`Persisted Search Results (${sessionResults.length})`}
                right={
                  <ListChecks size={15} color={theme.primary} strokeWidth={2} />
                }
              />
              {listings.length > 0 ? (
                <View style={styles.stageRow}>
                  {listings.slice(0, 6).map((l) => (
                    <Button
                      key={l.id}
                      label={`${l.title.slice(0, 22)} (${formatMoney(l.price, l.currency)})`}
                      size="sm"
                      variant={
                        selectedListingId === l.id ? "primary" : "secondary"
                      }
                      onPress={() => setSelectedListingId(l.id)}
                    />
                  ))}
                </View>
              ) : null}
              <View style={styles.studioRow}>
                <View style={styles.smallField}>
                  <Field
                    label="Rank"
                    value={resultRank}
                    onChangeText={setResultRank}
                    keyboardType="number-pad"
                  />
                </View>
                <View style={styles.smallField}>
                  <Field
                    label="Score"
                    value={resultScore}
                    onChangeText={setResultScore}
                    keyboardType="decimal-pad"
                  />
                </View>
                <View style={styles.flexField}>
                  <Field
                    label="Note"
                    value={resultNotes}
                    onChangeText={setResultNotes}
                    placeholder="Evaluation note"
                  />
                </View>
                <Button
                  label="Attach"
                  variant="secondary"
                  size="sm"
                  loading={studioBusy}
                  onPress={() => void handleManualAttachResult()}
                />
              </View>

              <Divider />

              <SectionTitle
                title={`Agent Runs (${sessionRuns.length})`}
                right={<Bot size={15} color={theme.primary} strokeWidth={2} />}
              />
              <View style={styles.studioRow}>
                <View style={styles.flexField}>
                  <Field
                    label="Agent name"
                    value={agentName}
                    onChangeText={setAgentName}
                  />
                </View>
                <Button
                  label="Log run"
                  variant="secondary"
                  size="sm"
                  loading={studioBusy}
                  onPress={() => void handleManualAgentRun()}
                />
              </View>
            </View>
          )}
        </Card>
      ) : null}
    </ScreenShell>
  );
}

const styles = StyleSheet.create({
  headerActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  threadStrip: {
    gap: 8,
    paddingVertical: 2,
  },
  threadChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    maxWidth: 210,
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  threadChipText: {
    fontSize: 12.5,
    fontWeight: "600",
    fontFamily: Fonts.sans,
  },
  emptyHero: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 6,
  },
  heroBadgeIcon: {
    width: 48,
    height: 48,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 2,
  },
  emptyHeroTitle: {
    fontSize: 20,
    fontWeight: "700",
    textAlign: "center",
    letterSpacing: -0.4,
    fontFamily: Fonts.sans,
  },
  emptyHeroSub: {
    fontSize: 13.5,
    lineHeight: 20,
    textAlign: "center",
    maxWidth: 460,
    fontFamily: Fonts.sans,
  },
  suggestionGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    justifyContent: "center",
  },
  guestNote: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    flexWrap: "wrap",
    gap: 10,
    padding: 12,
    borderRadius: Radii.md,
    borderWidth: 1,
  },
  guestText: {
    flex: 1,
    minWidth: 200,
    fontSize: 12.5,
    lineHeight: 18,
    fontFamily: Fonts.sans,
  },
  turnBlock: {
    gap: Spacing.three,
  },
  picksStack: {
    gap: 10,
  },
  pickCard: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 12,
    gap: 10,
  },
  pickTop: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 11,
  },
  pickThumb: {
    width: 64,
    height: 64,
    borderRadius: Radii.sm,
    overflow: "hidden",
  },
  pickImg: {
    width: "100%",
    height: "100%",
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: "700",
    fontFamily: Fonts.sans,
    marginBottom: 4,
  },
  pickInfo: {
    flex: 1,
    minWidth: 0,
    gap: 4,
  },
  pickTagRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    alignItems: "center",
  },
  pickTitle: {
    fontSize: 14.5,
    fontWeight: "700",
    lineHeight: 19,
    fontFamily: Fonts.sans,
  },
  pickReason: {
    fontSize: 12,
    lineHeight: 17,
    fontFamily: Fonts.sans,
  },
  pickActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 7,
    alignItems: "center",
  },
  estimatorWrap: {
    borderWidth: 1,
    borderRadius: Radii.md,
    padding: 12,
  },
  stageRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 7,
  },
  stagePill: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: Radii.pill,
    borderWidth: 1,
  },
  stagePillText: {
    fontSize: 12,
    fontWeight: "600",
    textTransform: "capitalize",
    fontFamily: Fonts.sans,
  },
  studioStack: {
    gap: Spacing.three,
  },
  studioRow: {
    flexDirection: "row",
    alignItems: "flex-end",
    flexWrap: "wrap",
    gap: 8,
  },
  smallField: {
    width: 78,
  },
  flexField: {
    flex: 1,
    minWidth: 160,
  },
});
