/**
 * Pure helpers that map real backend agent executions, persisted runs, and
 * persisted run steps into UI view models.
 *
 * Every displayed product card, tool trace, source link, limitation, and
 * failure state must originate from real backend data. Nothing in this module
 * performs client-side product discovery, keyword ranking, or demo fallback.
 */

import type {
  AgentEvidenceRead,
  AgentExecutionRead,
  AgentRunRead,
  AgentRunStepRead,
  ListingRead,
  ProductRead,
  RetailerRead,
} from '../api/types';

export type AgentFailureKind =
  | 'auth_required'
  | 'agent_disabled'
  | 'provider_unconfigured'
  | 'rate_limited'
  | 'timeout'
  | 'provider_error'
  | 'backend_unavailable'
  | 'failed'
  | 'interrupted';

export interface AgentFailureInfo {
  kind: AgentFailureKind;
  title: string;
  message: string;
  statusCode: number | null;
}

export interface AgentSourceItem {
  id: string;
  label: string;
  url: string;
  priceLabel?: string;
}

export interface AgentToolTraceItem {
  id: string;
  toolName: string;
  status: 'pending' | 'running' | 'complete' | 'error';
  inputSummary: string;
  outputSummary: string;
  latencyMs: number | null;
  errorCode: string | null;
}

export interface AgentStepTraceItem {
  id: string;
  label: string;
  detail: string;
  status: 'pending' | 'running' | 'complete' | 'error';
  badge?: string;
}

export interface AgentMatchedProduct {
  productId: string;
  product: ProductRead | null;
  offers: {
    listing: ListingRead;
    retailer: RetailerRead | null;
  }[];
  unresolved: boolean;
}

/**
 * Represents a retailer product result from an external retailer tool
 * (e.g. UltraPC search). All fields are optional and missing values are
 * rendered honestly rather than fabricated.
 */
export interface AgentRetailerProduct {
  id: string;
  listingId: string | null;
  productId: string | null;
  title: string | null;
  brand: string | null;
  retailer: string | null;
  price: number | null;
  currency: string | null;
  imageUrl: string | null;
  sourceUrl: string | null;
  availability: string | null;
  condition: string | null;
  specifications: Record<string, string>;
  constraints: Record<string, string>;
  budgetMatch: boolean | null;
  matchType: 'exact' | 'partial' | 'alternative';
}

/**
 * Extracts supported-retailer results from execution evidence.
 * Only includes successful tool results with actual product data.
 */
export function extractRetailerProducts(
  evidence: readonly AgentEvidenceRead[],
): AgentRetailerProduct[] {
  const products: AgentRetailerProduct[] = [];

  for (const item of evidence) {
    if (!item.ok) continue;
    if (
      item.tool_name !== 'discover_products' &&
      item.tool_name !== 'ultrapc_search'
    ) {
      continue;
    }

    const result = isRecord(item.result) ? item.result : null;
    if (!result) continue;

    const output =
      typeof result.ok === 'boolean' && 'data' in result
        ? (isRecord(result.data) ? result.data : null)
        : result;

    if (!output) continue;

    const resultItems = Array.isArray(output.results) ? output.results : [];

    for (const value of resultItems) {
      if (!isRecord(value)) continue;
      const sourceUrl = isHttpUrl(value.source_url) ? value.source_url : null;
      const imageUrl = isHttpUrl(value.image_url) ? value.image_url : null;
      const specifications = isRecord(value.specifications)
        ? Object.fromEntries(
            Object.entries(value.specifications).filter(
              (entry): entry is [string, string] => typeof entry[1] === 'string',
            ),
          )
        : {};
      const constraints = isRecord(value.constraints)
        ? Object.fromEntries(
            Object.entries(value.constraints).filter(
              (entry): entry is [string, string] => typeof entry[1] === 'string',
            ),
          )
        : {};
      const rawPrice = value.price;
      const numericPrice =
        typeof rawPrice === 'number'
          ? rawPrice
          : typeof rawPrice === 'string'
            ? Number.parseFloat(rawPrice)
            : Number.NaN;
      const legacyResult = item.tool_name === 'ultrapc_search';

      products.push({
        id:
          (typeof value.retailer_identifier === 'string' &&
            value.retailer_identifier) ||
          sourceUrl ||
          `${legacyResult ? 'ultrapc' : 'retailer'}-${products.length}`,
        listingId: typeof value.listing_id === 'string' ? value.listing_id : null,
        productId: typeof value.product_id === 'string' ? value.product_id : null,
        title: typeof value.title === 'string' ? value.title : null,
        brand: typeof value.brand === 'string' ? value.brand : null,
        retailer:
          typeof value.retailer === 'string'
            ? value.retailer
            : typeof value.retailer_slug === 'string'
              ? value.retailer_slug
              : legacyResult
                ? 'UltraPC'
                : null,
        price: Number.isFinite(numericPrice) ? numericPrice : null,
        currency: typeof value.currency === 'string' ? value.currency : null,
        imageUrl,
        sourceUrl,
        availability:
          typeof value.availability === 'string' ? value.availability : null,
        condition: typeof value.condition === 'string' ? value.condition : null,
        specifications,
        constraints,
        budgetMatch:
          typeof value.budget_match === 'boolean' ? value.budget_match : null,
        matchType:
          value.match_type === 'exact' || value.match_type === 'alternative'
            ? value.match_type
            : 'partial',
      });
    }
  }

  return products;
}

export type AgentTurnStatus =
  | 'pending'
  | 'running'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'interrupted';

export interface AgentChatTurn {
  id: string;
  sessionId?: string;
  runId?: string;
  userText: string;
  budgetLabel: string | null;
  timestamp: string;
  status: AgentTurnStatus;
  modelName: string | null;
  answer: string;
  failure: AgentFailureInfo | null;
  matchedProducts: AgentMatchedProduct[];
  retailerProducts: AgentRetailerProduct[];
  limitations: string[];
  evidenceCount: number;
  toolTraces: AgentToolTraceItem[];
  stepTraces: AgentStepTraceItem[];
  sources: AgentSourceItem[];
  totalLatencyMs: number | null;
  hasPersistedSteps: boolean;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function safeJson(value: unknown, maxLen = 240): string {
  if (value === null || value === undefined) return 'none';
  try {
    const raw = JSON.stringify(value);
    if (!raw) return 'none';
    return raw.length > maxLen ? `${raw.slice(0, maxLen - 1)}…` : raw;
  } catch {
    return '[unserializable]';
  }
}

function isHttpUrl(value: unknown): value is string {
  if (typeof value !== 'string') return false;
  return value.startsWith('https://') || value.startsWith('http://');
}

function mapStepStatus(
  status: string,
): 'pending' | 'running' | 'complete' | 'error' {
  if (status === 'completed') return 'complete';
  if (status === 'failed') return 'error';
  if (status === 'running') return 'running';
  return 'pending';
}

function formatResultSummary(
  toolName: string,
  result: unknown,
  ok: boolean,
  errorCode: string | null,
): string {
  if (!ok) {
    return errorCode ? `Error: ${errorCode}` : 'Tool execution failed';
  }
  if (isRecord(result)) {
    // Handle both raw tool results and wrapped ToolResult summaries stored in agent_run_steps.
    const inner =
      typeof result.ok === 'boolean' && 'data' in result ? result : null;
    if (inner) {
      if (!inner.ok) {
        const err = isRecord(inner.error) ? inner.error : null;
        const code =
          err && typeof err.code === 'string' ? err.code : errorCode;
        return code ? `Error: ${code}` : 'Tool execution failed';
      }
      return formatResultSummary(toolName, inner.data, true, null);
    }

    if (Array.isArray(result.items)) {
      const count = result.items.length;
      const total =
        typeof result.total === 'number' ? result.total : undefined;
      if (total !== undefined && total !== count) {
        return `${count} returned (${total} total in local catalogue)`;
      }
      return count === 0
        ? '0 matches in local catalogue'
        : `${count} ${count === 1 ? 'record' : 'records'} returned`;
    }
    if (typeof result.count === 'number') {
      return `${result.count} ${result.count === 1 ? 'record' : 'records'} returned`;
    }
    if (typeof result.id === 'string') {
      return `Record returned (id=${result.id.slice(0, 8)}…)`;
    }
    if (typeof result.verdict === 'string') {
      return `Verdict: ${result.verdict}`;
    }
    if (typeof result.status === 'string') {
      return `Status: ${result.status}`;
    }
    if (typeof result.relation === 'string') {
      return `Match relation: ${result.relation}`;
    }
  }
  if (Array.isArray(result)) {
    return result.length === 0
      ? '0 records returned'
      : `${result.length} ${result.length === 1 ? 'record' : 'records'} returned`;
  }
  return result === null || result === undefined
    ? 'Completed with no data'
    : `Result: ${safeJson(result, 160)}`;
}

/**
 * Classifies API/network errors from agent execution requests into explicit,
 * honest user-facing failure states. Never turns failures into empty searches.
 */
export function classifyAgentExecutionError(error: unknown): AgentFailureInfo {
  const statusCode =
    isRecord(error) && typeof error.status === 'number' ? error.status : null;
  const rawMessage =
    error instanceof Error
      ? error.message
      : typeof error === 'string'
        ? error
        : 'Agent execution failed.';
  const lower = rawMessage.toLowerCase();

  if (statusCode === 401) {
    return {
      kind: 'auth_required',
      title: 'Authentication required',
      message: 'Sign in to run the catalogue assistant and access your history.',
      statusCode,
    };
  }
  if (statusCode === 503) {
    if (lower.includes('not configured')) {
      return {
        kind: 'provider_unconfigured',
        title: 'Agent provider not configured',
        message:
          'The backend AI provider is not configured. Ask the administrator to configure the provider settings.',
        statusCode,
      };
    }
    return {
      kind: 'agent_disabled',
      title: 'Agent execution is disabled',
      message:
        'The backend agent feature is currently disabled on this server.',
      statusCode,
    };
  }
  if (statusCode === 429) {
    return {
      kind: 'rate_limited',
      title: 'Rate limit reached',
      message: rawMessage || 'Too many agent requests. Please wait and try again.',
      statusCode,
    };
  }
  if (statusCode === 504) {
    return {
      kind: 'timeout',
      title: 'Execution timed out',
      message:
        'The agent run exceeded its time limit before producing an answer.',
      statusCode,
    };
  }
  if (statusCode === 502) {
    return {
      kind: 'provider_error',
      title: 'AI provider error',
      message:
        'The AI provider failed while processing this run. No catalogue matches were fabricated.',
      statusCode,
    };
  }
  if (
    error instanceof TypeError ||
    lower.includes('failed to fetch') ||
    lower.includes('network request failed') ||
    lower.includes('networkerror') ||
    lower.includes('cannot reach')
  ) {
    return {
      kind: 'backend_unavailable',
      title: 'Backend unavailable',
      message:
        'Could not reach the ShopAI backend server. Check that the API is running and try again.',
      statusCode: null,
    };
  }

  return {
    kind: 'failed',
    title: 'Execution failed',
    message: rawMessage || 'The agent run failed before completing.',
    statusCode,
  };
}

/**
 * Extracts clickable source links ONLY from actual successful tool results
 * inside execution evidence that carry real HTTP(S) URLs.
 */
export function buildEvidenceSources(
  evidence: readonly AgentEvidenceRead[],
): AgentSourceItem[] {
  const seen = new Set<string>();
  const sources: AgentSourceItem[] = [];

  for (const item of evidence) {
    if (!item.ok) continue;

    if (item.tool_name === 'search_listings' && Array.isArray(item.result)) {
      for (const row of item.result) {
        if (!isRecord(row) || !isHttpUrl(row.url)) continue;
        const id = typeof row.id === 'string' ? row.id : row.url;
        if (seen.has(id)) continue;
        seen.add(id);
        const label =
          (typeof row.title === 'string' && row.title.trim()) ||
          (typeof row.seller_name === 'string' && row.seller_name.trim()) ||
          'Local listing';
        const priceLabel =
          row.price !== undefined &&
          row.price !== null &&
          typeof row.currency === 'string'
            ? `${String(row.price)} ${row.currency}`
            : undefined;
        sources.push({ id, label, url: row.url, priceLabel });
      }
    } else if (
      item.tool_name === 'get_product_offers' &&
      isRecord(item.result) &&
      Array.isArray(item.result.items)
    ) {
      for (const offer of item.result.items) {
        if (!isRecord(offer) || !isHttpUrl(offer.url)) continue;
        const id = typeof offer.id === 'string' ? offer.id : offer.url;
        if (seen.has(id)) continue;
        seen.add(id);
        const retailer = isRecord(offer.retailer) ? offer.retailer : null;
        const retailerName =
          retailer && typeof retailer.name === 'string'
            ? retailer.name.trim()
            : '';
        const title =
          typeof offer.title === 'string' ? offer.title.trim() : '';
        const label = retailerName || title || 'Catalogue offer';
        const priceLabel =
          offer.price !== undefined &&
          offer.price !== null &&
          typeof offer.currency === 'string'
            ? `${String(offer.price)} ${offer.currency}`
            : undefined;
        sources.push({ id, label, url: offer.url, priceLabel });
      }
    } else if (
      (item.tool_name === 'discover_products' ||
        item.tool_name === 'ultrapc_search') &&
      isRecord(item.result) &&
      Array.isArray(item.result.results)
    ) {
      for (const product of item.result.results) {
        if (!isRecord(product) || !isHttpUrl(product.source_url)) continue;
        const id =
          typeof product.listing_id === 'string'
            ? product.listing_id
            : product.source_url;
        if (seen.has(id)) continue;
        seen.add(id);
        const retailer =
          typeof product.retailer === 'string'
            ? product.retailer
            : typeof product.retailer_slug === 'string'
              ? product.retailer_slug
              : 'Retailer';
        const priceLabel =
          product.price !== null &&
          product.price !== undefined &&
          typeof product.currency === 'string'
            ? `${String(product.price)} ${product.currency}`
            : undefined;
        sources.push({
          id,
          label: retailer,
          url: product.source_url,
          priceLabel,
        });
      }
    }
  }

  return sources;
}

/**
 * Extracts real tool traces from persisted agent_run_steps when available,
 * otherwise from execution.evidence. Never fabricates tool calls.
 */
export function buildToolTraces(
  steps: readonly AgentRunStepRead[],
  evidence: readonly AgentEvidenceRead[],
): AgentToolTraceItem[] {
  const toolSteps = steps.filter((s) => s.kind === 'tool' && s.tool_name);
  if (toolSteps.length > 0) {
    return toolSteps.map((step) => {
      const errorObj = isRecord(step.error) ? step.error : null;
      const errorCode =
        errorObj && typeof errorObj.code === 'string' ? errorObj.code : null;
      return {
        id: step.id,
        toolName: step.tool_name ?? 'unknown_tool',
        status: mapStepStatus(step.status),
        inputSummary: safeJson(step.arguments),
        outputSummary: formatResultSummary(
          step.tool_name ?? '',
          step.result_summary,
          step.status === 'completed',
          errorCode,
        ),
        latencyMs: step.latency_ms,
        errorCode,
      };
    });
  }

  return evidence.map((item, idx) => ({
    id: item.tool_call_id ?? `ev-${idx}-${item.tool_name}`,
    toolName: item.tool_name,
    status: item.ok ? 'complete' : 'error',
    inputSummary: safeJson(item.arguments),
    outputSummary: formatResultSummary(
      item.tool_name,
      item.result,
      item.ok,
      item.error_code,
    ),
    latencyMs: null,
    errorCode: item.error_code,
  }));
}

/**
 * Extracts real step-by-step execution trace rows from persisted agent_run_steps.
 * Never invents chain-of-thought prose.
 */
export function buildStepTraces(
  steps: readonly AgentRunStepRead[],
): AgentStepTraceItem[] {
  return steps.map((step) => {
    const status = mapStepStatus(step.status);
    if (step.kind === 'llm') {
      const args = isRecord(step.arguments) ? step.arguments : {};
      const summary = isRecord(step.result_summary) ? step.result_summary : {};
      const model =
        typeof args.model === 'string' ? args.model : 'configured LLM';
      const requestedTools = Array.isArray(summary.tool_calls)
        ? summary.tool_calls.filter((t): t is string => typeof t === 'string')
        : [];
      const tokenParts: string[] = [];
      if (typeof step.input_tokens === 'number') {
        tokenParts.push(`${step.input_tokens} in`);
      }
      if (typeof step.output_tokens === 'number') {
        tokenParts.push(`${step.output_tokens} out`);
      }
      const details: string[] = [];
      if (step.status === 'failed') {
        details.push('Provider call failed');
      } else if (requestedTools.length > 0) {
        details.push(`Called: ${requestedTools.join(', ')}`);
      } else if (summary.has_content) {
        details.push('Produced final response');
      } else {
        details.push(`Status: ${step.status}`);
      }
      if (step.latency_ms !== null) {
        details.push(`${step.latency_ms} ms`);
      }
      if (tokenParts.length > 0) {
        details.push(`tokens: ${tokenParts.join(' / ')}`);
      }
      return {
        id: step.id,
        label: `LLM step (${model})`,
        detail: details.join(' · '),
        status,
        badge: `#${step.step_index + 1}`,
      };
    }

    const errorObj = isRecord(step.error) ? step.error : null;
    const errorCode =
      errorObj && typeof errorObj.code === 'string' ? errorObj.code : null;
    const resultText = formatResultSummary(
      step.tool_name ?? '',
      step.result_summary,
      step.status === 'completed',
      errorCode,
    );
    const detail =
      step.latency_ms !== null
        ? `${resultText} · ${step.latency_ms} ms`
        : resultText;

    return {
      id: step.id,
      label: `Tool: ${step.tool_name ?? 'unknown'}`,
      detail,
      status,
      badge: `#${step.step_index + 1}`,
    };
  });
}

function parseEvidenceArray(raw: unknown): AgentEvidenceRead[] {
  if (!Array.isArray(raw)) return [];
  const items: AgentEvidenceRead[] = [];
  for (const entry of raw) {
    if (!isRecord(entry) || typeof entry.tool_name !== 'string') continue;
    items.push({
      tool_name: entry.tool_name,
      tool_call_id:
        typeof entry.tool_call_id === 'string' ? entry.tool_call_id : null,
      ok: Boolean(entry.ok),
      arguments: isRecord(entry.arguments) ? entry.arguments : null,
      result: 'result' in entry ? entry.result : null,
      error_code:
        typeof entry.error_code === 'string' ? entry.error_code : null,
    });
  }
  return items;
}

/**
 * Restores source-backed retailer cards from one persisted agent run.
 */
export function extractRetailerProductsFromRun(
  run: AgentRunRead,
): AgentRetailerProduct[] {
  if (!isRecord(run.output_data)) return [];
  return extractRetailerProducts(parseEvidenceArray(run.output_data.evidence));
}

function parseStringArray(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter((v): v is string => typeof v === 'string' && v.length > 0);
}

function resolveMatchedProducts(
  productIds: readonly string[],
  productsById: ReadonlyMap<string, ProductRead>,
  offersByProductId: ReadonlyMap<string, readonly ListingRead[]>,
  retailersById: ReadonlyMap<string, RetailerRead>,
): AgentMatchedProduct[] {
  const uniqueIds: string[] = [];
  for (const id of productIds) {
    if (!uniqueIds.includes(id)) uniqueIds.push(id);
  }
  return uniqueIds.map((productId) => {
    const product = productsById.get(productId) ?? null;
    const listings = offersByProductId.get(productId) ?? [];
    return {
      productId,
      product,
      offers: listings.map((listing) => ({
        listing,
        retailer: retailersById.get(listing.retailer_id) ?? null,
      })),
      unresolved: product === null,
    };
  });
}

function sumStepLatency(steps: readonly AgentRunStepRead[]): number | null {
  let total = 0;
  let found = false;
  for (const step of steps) {
    if (typeof step.latency_ms === 'number' && step.latency_ms >= 0) {
      total += step.latency_ms;
      found = true;
    }
  }
  return found ? total : null;
}

function formatBudgetLabel(
  budgetMin: unknown,
  budgetMax: unknown,
  currency: unknown,
): string | null {
  const cur =
    typeof currency === 'string' && currency.trim()
      ? currency.trim().toUpperCase()
      : 'MAD';
  const hasMin =
    budgetMin !== null && budgetMin !== undefined && String(budgetMin).trim() !== '';
  const hasMax =
    budgetMax !== null && budgetMax !== undefined && String(budgetMax).trim() !== '';
  if (!hasMin && !hasMax) return null;
  return `${hasMin ? String(budgetMin) : '0'}–${hasMax ? String(budgetMax) : 'open'} ${cur}`;
}

export function buildTurnFromExecution(params: {
  sessionId: string;
  userText: string;
  budgetLabel: string | null;
  timestamp: string;
  execution: AgentExecutionRead;
  steps?: readonly AgentRunStepRead[];
  modelName?: string | null;
  productsById: ReadonlyMap<string, ProductRead>;
  offersByProductId: ReadonlyMap<string, readonly ListingRead[]>;
  retailersById: ReadonlyMap<string, RetailerRead>;
}): AgentChatTurn {
  const steps = params.steps ?? [];
  const evidence = params.execution.evidence ?? [];
  const status: AgentTurnStatus =
    params.execution.status === 'completed' ||
    params.execution.status === 'failed' ||
    params.execution.status === 'running' ||
    params.execution.status === 'pending' ||
    params.execution.status === 'cancelled'
      ? params.execution.status
      : 'interrupted';

  return {
    id: `run-${params.execution.run_id}`,
    sessionId: params.sessionId,
    runId: params.execution.run_id,
    userText: params.userText,
    budgetLabel: params.budgetLabel,
    timestamp: params.timestamp,
    status,
    modelName: params.modelName ?? null,
    answer: params.execution.answer ?? '',
    failure:
      status === 'failed'
        ? {
            kind: 'failed',
            title: 'Execution failed',
            message: 'The backend recorded this agent run as failed.',
            statusCode: null,
          }
        : status === 'cancelled' || status === 'interrupted'
          ? {
              kind: 'interrupted',
              title: 'Execution interrupted',
              message: 'This agent run did not complete.',
              statusCode: null,
            }
          : null,
    matchedProducts: resolveMatchedProducts(
      params.execution.product_ids ?? [],
      params.productsById,
      params.offersByProductId,
      params.retailersById,
    ),
    retailerProducts: extractRetailerProducts(evidence),
    limitations: params.execution.limitations ?? [],
    evidenceCount: evidence.length,
    toolTraces: buildToolTraces(steps, evidence),
    stepTraces: buildStepTraces(steps),
    sources: buildEvidenceSources(evidence),
    totalLatencyMs: sumStepLatency(steps),
    hasPersistedSteps: steps.length > 0,
  };
}

/**
 * Builds a visibly failed turn when execution could not start or failed
 * before returning an AgentExecutionRead payload.
 */
export function buildFailedTurn(params: {
  id: string;
  sessionId?: string;
  runId?: string;
  userText: string;
  budgetLabel: string | null;
  timestamp: string;
  failure: AgentFailureInfo;
  steps?: readonly AgentRunStepRead[];
}): AgentChatTurn {
  const steps = params.steps ?? [];
  return {
    id: params.id,
    sessionId: params.sessionId,
    runId: params.runId,
    userText: params.userText,
    budgetLabel: params.budgetLabel,
    timestamp: params.timestamp,
    status: params.failure.kind === 'interrupted' ? 'interrupted' : 'failed',
    modelName: null,
    answer: '',
    failure: params.failure,
    matchedProducts: [],
    retailerProducts: [],
    limitations: [],
    evidenceCount: 0,
    toolTraces: buildToolTraces(steps, []),
    stepTraces: buildStepTraces(steps),
    sources: [],
    totalLatencyMs: sumStepLatency(steps),
    hasPersistedSteps: steps.length > 0,
  };
}

/**
 * Reconstructs chronological conversation turns strictly from persisted
 * agent_runs and agent_run_steps. Never fabricates runs, tool calls, or matches.
 */
export function reconstructTurnsFromHistory(params: {
  sessionId: string;
  fallbackQuery: string;
  fallbackBudgetLabel: string | null;
  runs: readonly AgentRunRead[];
  stepsByRunId: ReadonlyMap<string, readonly AgentRunStepRead[]>;
  productsById: ReadonlyMap<string, ProductRead>;
  offersByProductId: ReadonlyMap<string, readonly ListingRead[]>;
  retailersById: ReadonlyMap<string, RetailerRead>;
  formatTimestamp: (iso: string | null) => string;
}): AgentChatTurn[] {
  // Backend returns newest first (started_at DESC NULLS LAST); reverse for chronological chat order.
  const ordered = [...params.runs].reverse();

  return ordered.map((run) => {
    const input = isRecord(run.input_data) ? run.input_data : {};
    const output = isRecord(run.output_data) ? run.output_data : null;
    const steps = params.stepsByRunId.get(run.id) ?? [];

    const userText =
      typeof input.query === 'string' && input.query.trim()
        ? input.query.trim()
        : params.fallbackQuery;

    const budgetLabel =
      formatBudgetLabel(input.budget_min, input.budget_max, input.currency) ??
      params.fallbackBudgetLabel;

    const evidence = output ? parseEvidenceArray(output.evidence) : [];
    const productIds = output ? parseStringArray(output.product_ids) : [];
    const limitations = output ? parseStringArray(output.limitations) : [];
    const answer =
      output && typeof output.answer === 'string' ? output.answer : '';

    let status: AgentTurnStatus;
    let failure: AgentFailureInfo | null = null;
    if (run.status === 'completed') {
      status = 'completed';
    } else if (run.status === 'failed') {
      status = 'failed';
      failure = {
        kind: 'failed',
        title: 'Execution failed',
        message:
          run.error_message || 'This persisted agent run ended with status: failed.',
        statusCode: null,
      };
    } else if (run.status === 'cancelled') {
      status = 'interrupted';
      failure = {
        kind: 'interrupted',
        title: 'Execution interrupted',
        message:
          run.error_message || 'This agent run was cancelled before completing.',
        statusCode: null,
      };
    } else if (run.status === 'running') {
      status = run.finished_at ? 'interrupted' : 'running';
      if (status === 'interrupted') {
        failure = {
          kind: 'interrupted',
          title: 'Execution interrupted',
          message:
            run.error_message || 'This run did not reach a terminal status.',
          statusCode: null,
        };
      }
    } else if (run.status === 'pending') {
      status = 'pending';
    } else {
      status = 'interrupted';
      failure = {
        kind: 'interrupted',
        title: 'Unknown run status',
        message: `Persisted status: ${run.status}`,
        statusCode: null,
      };
    }

    return {
      id: `run-${run.id}`,
      sessionId: params.sessionId,
      runId: run.id,
      userText,
      budgetLabel,
      timestamp: params.formatTimestamp(run.started_at ?? run.finished_at),
      status,
      modelName: run.model_name,
      answer,
      failure,
      matchedProducts:
        status === 'completed'
          ? resolveMatchedProducts(
              productIds,
              params.productsById,
              params.offersByProductId,
              params.retailersById,
            )
          : [],
      retailerProducts: extractRetailerProducts(evidence),
      limitations,
      evidenceCount: evidence.length,
      toolTraces: buildToolTraces(steps, evidence),
      stepTraces: buildStepTraces(steps),
      sources: buildEvidenceSources(evidence),
      totalLatencyMs: sumStepLatency(steps),
      hasPersistedSteps: steps.length > 0,
    };
  });
}

/**
 * Collects unique product IDs across runs so the caller can fetch only real
 * persisted products referenced by backend executions.
 */
export function collectRunProductIds(
  runs: readonly AgentRunRead[],
): string[] {
  const ids = new Set<string>();
  for (const run of runs) {
    if (!isRecord(run.output_data)) continue;
    for (const id of parseStringArray(run.output_data.product_ids)) {
      ids.add(id);
    }
  }
  return [...ids];
}
