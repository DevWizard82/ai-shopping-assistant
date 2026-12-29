/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  buildEvidenceSources,
  buildFailedTurn,
  buildStepTraces,
  buildToolTraces,
  buildTurnFromExecution,
  classifyAgentExecutionError,
  collectRunProductIds,
  extractRetailerProducts,
  reconstructTurnsFromHistory,
} = require('./agent-execution.ts');

const DEMO_HEADPHONES = {
  id: '81940242-2c71-4889-9da4-63978eccadbd',
  name: 'Wireless Headphones ANC',
  brand: 'DemoSound',
  model_number: 'DS-ANC-200',
  category: 'electronics',
  description: null,
  attributes: {},
  created_at: '2026-12-25T10:44:54Z',
  updated_at: '2026-12-25T10:44:54Z',
};

const DEMO_RETAILER = {
  id: '82d21828-4004-46f5-b3d7-ad36a7eec9e7',
  name: 'Demo Retail Maroc',
  website_url: 'https://example.com/demo-retail',
  country_code: 'MA',
  is_active: true,
  created_at: '2026-12-25T10:44:54Z',
  updated_at: '2026-12-25T10:44:54Z',
};

const DEMO_LISTING = {
  id: '8b1dad9a-9515-41bf-a1b2-b60240e8cdf1',
  product_id: DEMO_HEADPHONES.id,
  retailer_id: DEMO_RETAILER.id,
  external_id: null,
  title: 'DemoSound DS-ANC-200 Wireless Headphones',
  url: 'https://example.com/demo-retail/81940242',
  price: '899.00',
  currency: 'MAD',
  seller_name: null,
  availability: 'in_stock',
  condition: 'new',
  last_checked_at: null,
  created_at: '2026-12-25T10:44:54Z',
  updated_at: '2026-12-25T10:44:54Z',
};

test('absent HP EliteBook run produces honest empty matches with no unrelated demo products', () => {
  const execution = {
    run_id: 'b34d1b91-5419-44a2-9a61-4724c28ada68',
    status: 'completed',
    answer: 'I was unable to find the product "HP elitebook 1050 G1" in the catalogue.',
    evidence: [
      {
        tool_name: 'search_catalogue',
        tool_call_id: 'call_1',
        ok: true,
        arguments: { q: 'HP elitebook 1050 G1' },
        result: { items: [], total: 0, skip: 0, limit: 5 },
        error_code: null,
      },
    ],
    product_ids: [],
    limitations: [],
  };

  // Even when unrelated demo listings/products exist in memory maps, they MUST NOT appear.
  const turn = buildTurnFromExecution({
    sessionId: '5d1a7299-3bb6-4bef-8158-2492303a2c49',
    userText: 'Find the product "HP elitebook 1050 G1" in our catalogue.',
    budgetLabel: null,
    timestamp: 'Just now',
    execution,
    modelName: 'gpt-4o-mini-2024-07-18',
    productsById: new Map([[DEMO_HEADPHONES.id, DEMO_HEADPHONES]]),
    offersByProductId: new Map([[DEMO_HEADPHONES.id, [DEMO_LISTING]]]),
    retailersById: new Map([[DEMO_RETAILER.id, DEMO_RETAILER]]),
  });

  assert.equal(turn.status, 'completed');
  assert.equal(turn.matchedProducts.length, 0);
  assert.equal(turn.sources.length, 0);
  assert.equal(turn.toolTraces.length, 1);
  assert.equal(turn.toolTraces[0].toolName, 'search_catalogue');
  assert.match(turn.toolTraces[0].inputSummary, /HP elitebook 1050 G1/);
  assert.doesNotMatch(turn.toolTraces[0].inputSummary, /"q":"product"/);
  assert.equal(turn.toolTraces[0].outputSummary, '0 matches in local catalogue');
  assert.doesNotMatch(JSON.stringify(turn), /Wireless Headphones ANC|Demo Electro|Demo Retail|sessions\.persist|listings\.search/);
});

test('missing evidence never generates fabricated sources or tool calls', () => {
  const execution = {
    run_id: 'run-empty',
    status: 'completed',
    answer: 'Hello! How can I help you search the catalogue?',
    evidence: [],
    product_ids: [],
    limitations: [],
  };

  const turn = buildTurnFromExecution({
    sessionId: 'sess-1',
    userText: 'hello',
    budgetLabel: null,
    timestamp: 'Just now',
    execution,
    productsById: new Map([[DEMO_HEADPHONES.id, DEMO_HEADPHONES]]),
    offersByProductId: new Map([[DEMO_HEADPHONES.id, [DEMO_LISTING]]]),
    retailersById: new Map([[DEMO_RETAILER.id, DEMO_RETAILER]]),
  });

  assert.equal(turn.evidenceCount, 0);
  assert.equal(turn.toolTraces.length, 0);
  assert.equal(turn.stepTraces.length, 0);
  assert.equal(turn.sources.length, 0);
  assert.equal(turn.matchedProducts.length, 0);
});

test('actual product_ids, evidence sources, and limitations render accurately', () => {
  const execution = {
    run_id: 'run-found',
    status: 'completed',
    answer: 'Found Wireless Headphones ANC with 1 stored offer.',
    evidence: [
      {
        tool_name: 'search_catalogue',
        tool_call_id: 'call-1',
        ok: true,
        arguments: { q: 'wireless headphones' },
        result: { items: [{ id: DEMO_HEADPHONES.id }], total: 1 },
        error_code: null,
      },
      {
        tool_name: 'get_product_offers',
        tool_call_id: 'call-2',
        ok: true,
        arguments: { product_id: DEMO_HEADPHONES.id },
        result: {
          items: [
            {
              id: DEMO_LISTING.id,
              url: DEMO_LISTING.url,
              price: '899.00',
              currency: 'MAD',
              title: DEMO_LISTING.title,
              retailer: { id: DEMO_RETAILER.id, name: DEMO_RETAILER.name },
            },
          ],
          total: 1,
        },
        error_code: null,
      },
    ],
    product_ids: [DEMO_HEADPHONES.id, 'missing-product-id'],
    limitations: ['step_limit_reached'],
  };

  const turn = buildTurnFromExecution({
    sessionId: 'sess-2',
    userText: 'Find wireless headphones',
    budgetLabel: null,
    timestamp: 'Just now',
    execution,
    productsById: new Map([[DEMO_HEADPHONES.id, DEMO_HEADPHONES]]),
    offersByProductId: new Map([[DEMO_HEADPHONES.id, [DEMO_LISTING]]]),
    retailersById: new Map([[DEMO_RETAILER.id, DEMO_RETAILER]]),
  });

  assert.equal(turn.matchedProducts.length, 2);
  assert.equal(turn.matchedProducts[0].product?.name, 'Wireless Headphones ANC');
  assert.equal(turn.matchedProducts[0].unresolved, false);
  assert.equal(turn.matchedProducts[0].offers.length, 1);
  assert.equal(turn.matchedProducts[1].productId, 'missing-product-id');
  assert.equal(turn.matchedProducts[1].unresolved, true);
  assert.deepEqual(turn.limitations, ['step_limit_reached']);
  assert.equal(turn.sources.length, 1);
  assert.equal(turn.sources[0].label, 'Demo Retail Maroc');
  assert.equal(turn.sources[0].priceLabel, '899.00 MAD');
});

test('buildEvidenceSources ignores failed calls and non-HTTP URLs', () => {
  const sources = buildEvidenceSources([
    {
      tool_name: 'search_listings',
      tool_call_id: 'call-fail',
      ok: false,
      arguments: { query: 'laptop' },
      result: [{ id: '1', url: 'https://example.com/bad', title: 'Bad' }],
      error_code: 'timeout',
    },
    {
      tool_name: 'search_listings',
      tool_call_id: 'call-js',
      ok: true,
      arguments: { query: 'laptop' },
      result: [
        { id: '2', url: 'javascript:alert(1)', title: 'Unsafe' },
        { id: '3', url: 'https://example.com/ok', title: 'Safe', price: '100', currency: 'MAD' },
      ],
      error_code: null,
    },
  ]);

  assert.equal(sources.length, 1);
  assert.equal(sources[0].url, 'https://example.com/ok');
});

test('discovery execution evidence renders only returned retailer product data', () => {
  const evidence = [
    {
      tool_name: 'discover_products',
      tool_call_id: 'discover-1',
      ok: true,
      arguments: {},
      result: {
        status: 'completed',
        ingestion_status: 'succeeded',
        results: [
          {
            listing_id: 'persisted-listing-id',
            product_id: 'persisted-product-id',
            title: 'Quiet ergonomic Bluetooth mouse',
            brand: 'SourceBrand',
            retailer: 'UltraPC',
            retailer_slug: 'ultrapc',
            price: '999.00',
            currency: 'MAD',
            image_url: 'https://ultrapc.example/images/mouse.jpg',
            source_url: 'https://ultrapc.example/products/mouse',
            availability: 'in_stock',
            condition: null,
            specifications: { connectivity: 'Bluetooth', click_noise: 'quiet' },
            constraints: {
              bluetooth: 'verified',
              ergonomic: 'verified',
              quiet_clicks: 'verified',
              maximum_price: 'within_budget',
            },
            budget_match: true,
            match_type: 'exact',
          },
        ],
      },
      error_code: null,
    },
  ];

  const products = extractRetailerProducts(evidence);
  const sources = buildEvidenceSources(evidence);

  assert.equal(products.length, 1);
  assert.equal(products[0].title, 'Quiet ergonomic Bluetooth mouse');
  assert.equal(products[0].brand, 'SourceBrand');
  assert.equal(products[0].listingId, 'persisted-listing-id');
  assert.equal(products[0].price, 999);
  assert.equal(products[0].matchType, 'exact');
  assert.deepEqual(products[0].specifications, {
    connectivity: 'Bluetooth',
    click_noise: 'quiet',
  });
  assert.equal(sources.length, 1);
  assert.equal(sources[0].url, 'https://ultrapc.example/products/mouse');
});

test('persisted execution history reconstructs completed, failed, running, and cancelled runs chronologically', () => {
  const runs = [
    {
      id: 'run-cancelled',
      session_id: 'sess-h',
      agent_name: 'shopai_consumer_agent',
      status: 'cancelled',
      input_data: { query: 'third question' },
      output_data: null,
      error_message: 'Agent execution cancelled.',
      model_name: null,
      prompt_tokens: null,
      completion_tokens: null,
      started_at: '2026-12-26T12:03:00Z',
      finished_at: '2026-12-26T12:03:05Z',
    },
    {
      id: 'run-failed',
      session_id: 'sess-h',
      agent_name: 'shopai_consumer_agent',
      status: 'failed',
      input_data: { query: 'second question' },
      output_data: null,
      error_message: 'LLM provider request failed.',
      model_name: null,
      prompt_tokens: null,
      completion_tokens: null,
      started_at: '2026-12-26T12:02:00Z',
      finished_at: '2026-12-26T12:02:04Z',
    },
    {
      id: 'run-completed',
      session_id: 'sess-h',
      agent_name: 'shopai_consumer_agent',
      status: 'completed',
      input_data: { query: 'first question', currency: 'MAD' },
      output_data: {
        answer: 'No matches found.',
        evidence: [],
        product_ids: [],
        limitations: [],
      },
      error_message: null,
      model_name: 'gpt-4o-mini-2024-07-18',
      prompt_tokens: 100,
      completion_tokens: 20,
      started_at: '2026-12-26T12:01:00Z',
      finished_at: '2026-12-26T12:01:03Z',
    },
  ];

  const steps = [
    {
      id: 's0',
      run_id: 'run-completed',
      step_index: 0,
      kind: 'llm',
      status: 'completed',
      tool_name: null,
      tool_call_id: null,
      arguments: { model: 'gpt-4o-mini', tool_count: 14, message_count: 2 },
      result_summary: { tool_calls: ['search_catalogue'], has_content: false },
      error: null,
      latency_ms: 420,
      input_tokens: 100,
      output_tokens: 10,
      created_at: '2026-12-26T12:01:01Z',
    },
    {
      id: 's1',
      run_id: 'run-completed',
      step_index: 1,
      kind: 'tool',
      status: 'completed',
      tool_name: 'search_catalogue',
      tool_call_id: 'call-1',
      arguments: { q: 'HP elitebook 1050 G1' },
      result_summary: {
        ok: true,
        data: { items: [], total: 0, skip: 0, limit: 5 },
        error: null,
      },
      error: null,
      latency_ms: 9,
      input_tokens: null,
      output_tokens: null,
      created_at: '2026-12-26T12:01:02Z',
    },
  ];

  const turns = reconstructTurnsFromHistory({
    sessionId: 'sess-h',
    fallbackQuery: 'fallback',
    fallbackBudgetLabel: null,
    runs,
    stepsByRunId: new Map([['run-completed', steps]]),
    productsById: new Map([[DEMO_HEADPHONES.id, DEMO_HEADPHONES]]),
    offersByProductId: new Map(),
    retailersById: new Map(),
    formatTimestamp: (iso?: string) => iso ?? 'n/a',
  });

  assert.deepEqual(
    turns.map((t: { userText: string; status: string }) => [t.userText, t.status]),
    [
      ['first question', 'completed'],
      ['second question', 'failed'],
      ['third question', 'interrupted'],
    ],
  );
  assert.equal(turns[0].totalLatencyMs, 429);
  assert.equal(turns[0].hasPersistedSteps, true);
  assert.equal(turns[0].toolTraces[0].toolName, 'search_catalogue');
  assert.equal(turns[0].toolTraces[0].outputSummary, '0 matches in local catalogue');
  assert.equal(turns[1].failure?.kind, 'failed');
  assert.equal(turns[2].failure?.kind, 'interrupted');
});

test('error classifier maps HTTP status codes and network failures honestly', () => {
  assert.equal(
    classifyAgentExecutionError({ status: 401, message: 'Unauthorized' }).kind,
    'auth_required',
  );
  assert.equal(
    classifyAgentExecutionError({ status: 429, message: 'Rate limited' }).kind,
    'rate_limited',
  );
  assert.equal(
    classifyAgentExecutionError(
      Object.assign(new Error('Agent execution is disabled'), { status: 503 }),
    ).kind,
    'agent_disabled',
  );
  assert.equal(
    classifyAgentExecutionError(
      Object.assign(new Error('Agent provider is not configured'), { status: 503 }),
    ).kind,
    'provider_unconfigured',
  );
  assert.equal(
    classifyAgentExecutionError({ status: 504, message: 'Timeout' }).kind,
    'timeout',
  );
  assert.equal(
    classifyAgentExecutionError({ status: 502, message: 'Bad Gateway' }).kind,
    'provider_error',
  );
  assert.equal(
    classifyAgentExecutionError(new TypeError('Failed to fetch')).kind,
    'backend_unavailable',
  );
});

test('buildFailedTurn never attaches product cards or sources', () => {
  const turn = buildFailedTurn({
    id: 'err-1',
    userText: 'Find HP elitebook',
    budgetLabel: null,
    timestamp: 'Just now',
    failure: classifyAgentExecutionError(new TypeError('Failed to fetch')),
  });
  assert.equal(turn.status, 'failed');
  assert.equal(turn.matchedProducts.length, 0);
  assert.equal(turn.sources.length, 0);
  assert.equal(turn.evidenceCount, 0);
});

test('collectRunProductIds deduplicates IDs strictly from persisted output_data', () => {
  const ids = collectRunProductIds([
    {
      id: 'r1',
      session_id: 's1',
      agent_name: 'a',
      status: 'completed',
      input_data: {},
      output_data: { product_ids: [DEMO_HEADPHONES.id, 'p2'] },
      error_message: null,
      model_name: null,
      prompt_tokens: null,
      completion_tokens: null,
      started_at: null,
      finished_at: null,
    },
    {
      id: 'r2',
      session_id: 's1',
      agent_name: 'a',
      status: 'completed',
      input_data: {},
      output_data: { product_ids: ['p2', 'p3'] },
      error_message: null,
      model_name: null,
      prompt_tokens: null,
      completion_tokens: null,
      started_at: null,
      finished_at: null,
    },
  ]);
  assert.deepEqual(ids, [DEMO_HEADPHONES.id, 'p2', 'p3']);
});

test('buildToolTraces and buildStepTraces preserve tool errors without fabricating success', () => {
  const steps = [
    {
      id: 'err-step',
      run_id: 'r1',
      step_index: 0,
      kind: 'tool',
      status: 'failed',
      tool_name: 'search_catalogue',
      tool_call_id: 'c1',
      arguments: { q: 'laptop' },
      result_summary: null,
      error: { code: 'timeout', message: 'timed out' },
      latency_ms: 5000,
      input_tokens: null,
      output_tokens: null,
      created_at: '2026-12-26T12:00:00Z',
    },
  ];
  const toolTraces = buildToolTraces(steps, []);
  const stepTraces = buildStepTraces(steps);
  assert.equal(toolTraces[0].status, 'error');
  assert.equal(toolTraces[0].errorCode, 'timeout');
  assert.equal(stepTraces[0].status, 'error');
  assert.match(stepTraces[0].detail, /timeout/);
});
