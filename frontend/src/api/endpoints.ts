import { apiRequest } from './client';
import type {
  AgentRunCreate,
  AgentRunRead,
  AgentRunStepRead,
  AgentExecutionRead,
  DealNotificationListRead,
  DealNotificationMarkReadRead,
  DealNotificationUnreadCountRead,
  ForgotPasswordRequest,
  ForgotPasswordResponse,
  GoogleAuthRequest,
  HealthResponse,
  LandedCostEstimateCreate,
  LandedCostEstimateListRead,
  LandedCostEstimateRead,
  LandedCostInsightCreate,
  LandedCostInsightRead,
  ListingCreate,
  ListingRead,
  ListingUpdate,
  LoginRequest,
  NormalizedProductRead,
  PasswordResetOtpCompleteRequest,
  PasswordResetOtpRequest,
  PasswordResetOtpRequestResponse,
  PasswordResetOtpVerifyRequest,
  PasswordResetOtpVerifyResponse,
  PriceHistoryCreate,
  PriceHistoryRead,
  ProductCreate,
  ProductMatchRequest,
  ProductMatchResultRead,
  ProductOffersRead,
  ProductRead,
  ProductUpdate,
  ResetPasswordRequest,
  ResetPasswordResponse,
  RetailerCreate,
  RetailerIngestRequest,
  RetailerIngestResponse,
  RetailerRead,
  RetailerSearchRequest,
  RetailerSearchResponse,
  RetailerUpdate,
  SearchResultCreate,
  SearchResultRead,
  ShippingProfileCreate,
  ShippingProfileRead,
  ShippingProfileUpdate,
  ShoppingSessionCreate,
  ShoppingSessionRead,
  TokenResponse,
  UserCreate,
  UserRead,
  UserUpdate,
  WishlistItemCreate,
  WishlistItemRead,
} from './types';

export const healthApi = {
  check: (baseUrl?: string) =>
    apiRequest<HealthResponse>('/health', { baseUrl }),
};

export const authApi = {
  register: (data: UserCreate) =>
    apiRequest<UserRead>('/auth/register', { method: 'POST', body: data }),
  login: (data: LoginRequest) =>
    apiRequest<TokenResponse>('/auth/login', { method: 'POST', body: data }),
  google: (data: GoogleAuthRequest) =>
    apiRequest<TokenResponse>('/auth/google', { method: 'POST', body: data }),
  me: () => apiRequest<UserRead>('/auth/me'),
  forgotPassword: (data: ForgotPasswordRequest) =>
    apiRequest<ForgotPasswordResponse>('/auth/forgot-password', {
      method: 'POST',
      body: data,
    }),
  resetPassword: (data: ResetPasswordRequest) =>
    apiRequest<ResetPasswordResponse>('/auth/reset-password', {
      method: 'POST',
      body: data,
    }),
  requestPasswordResetOtp: (data: PasswordResetOtpRequest) =>
    apiRequest<PasswordResetOtpRequestResponse>(
      '/auth/password-reset/request',
      { method: 'POST', body: data },
    ),
  verifyPasswordResetOtp: (data: PasswordResetOtpVerifyRequest) =>
    apiRequest<PasswordResetOtpVerifyResponse>(
      '/auth/password-reset/verify',
      { method: 'POST', body: data },
    ),
  completePasswordReset: (data: PasswordResetOtpCompleteRequest) =>
    apiRequest<ResetPasswordResponse>('/auth/password-reset/complete', {
      method: 'POST',
      body: data,
    }),
};

export const usersApi = {
  list: (skip = 0, limit = 50) =>
    apiRequest<UserRead[]>('/users/', { query: { skip, limit } }),
  get: (userId: string) => apiRequest<UserRead>(`/users/${userId}`),
  update: (userId: string, data: UserUpdate) =>
    apiRequest<UserRead>(`/users/${userId}`, { method: 'PATCH', body: data }),
  remove: (userId: string) =>
    apiRequest<void>(`/users/${userId}`, { method: 'DELETE' }),
};

export const productsApi = {
  list: (skip = 0, limit = 50) =>
    apiRequest<ProductRead[]>('/products/', { query: { skip, limit } }),
  get: (productId: string) => apiRequest<ProductRead>(`/products/${productId}`),
  normalized: (productId: string) =>
    apiRequest<NormalizedProductRead>(`/products/${productId}/normalized`),
  offers: (productId: string, skip = 0, limit = 20) =>
    apiRequest<ProductOffersRead>(`/products/${productId}/offers`, {
      query: { skip, limit },
    }),
  create: (data: ProductCreate) =>
    apiRequest<ProductRead>('/products/', { method: 'POST', body: data }),
  update: (productId: string, data: ProductUpdate) =>
    apiRequest<ProductRead>(`/products/${productId}`, {
      method: 'PATCH',
      body: data,
    }),
  remove: (productId: string) =>
    apiRequest<void>(`/products/${productId}`, { method: 'DELETE' }),
};

export const matchingApi = {
  matchProduct: (leftProductId: string, rightProductId: string) =>
    apiRequest<ProductMatchResultRead>('/matching/product', {
      method: 'POST',
      body: {
        left_product_id: leftProductId,
        right_product_id: rightProductId,
      } satisfies ProductMatchRequest,
    }),
};

export const retailersApi = {
  list: (skip = 0, limit = 50, activeOnly = true) =>
    apiRequest<RetailerRead[]>('/retailers/', {
      query: { skip, limit, active_only: activeOnly },
    }),
  get: (retailerId: string) =>
    apiRequest<RetailerRead>(`/retailers/${retailerId}`),
  create: (data: RetailerCreate) =>
    apiRequest<RetailerRead>('/retailers/', { method: 'POST', body: data }),
  update: (retailerId: string, data: RetailerUpdate) =>
    apiRequest<RetailerRead>(`/retailers/${retailerId}`, {
      method: 'PATCH',
      body: data,
    }),
  remove: (retailerId: string) =>
    apiRequest<void>(`/retailers/${retailerId}`, { method: 'DELETE' }),
};

export const retailerIntegrationApi = {
  search: (retailerId: string, data: RetailerSearchRequest) =>
    apiRequest<RetailerSearchResponse>(`/retailers/${retailerId}/search`, {
      method: 'POST',
      body: data,
    }),
  ingest: (retailerId: string, data: RetailerIngestRequest) =>
    apiRequest<RetailerIngestResponse>(`/retailers/${retailerId}/ingest`, {
      method: 'POST',
      body: data,
    }),
};

export const listingsApi = {
  list: (skip = 0, limit = 50) =>
    apiRequest<ListingRead[]>('/listings/', { query: { skip, limit } }),
  search: (q: string, limit = 30) =>
    apiRequest<ListingRead[]>('/listings/search', { query: { q, limit } }),
  byProduct: (productId: string) =>
    apiRequest<ListingRead[]>(`/listings/product/${productId}`),
  get: (listingId: string) => apiRequest<ListingRead>(`/listings/${listingId}`),
  create: (data: ListingCreate) =>
    apiRequest<ListingRead>('/listings/', { method: 'POST', body: data }),
  update: (listingId: string, data: ListingUpdate) =>
    apiRequest<ListingRead>(`/listings/${listingId}`, {
      method: 'PATCH',
      body: data,
    }),
  remove: (listingId: string) =>
    apiRequest<void>(`/listings/${listingId}`, { method: 'DELETE' }),
};

export const priceHistoryApi = {
  byListing: (listingId: string, skip = 0, limit = 50) =>
    apiRequest<PriceHistoryRead[]>(`/price-history/listing/${listingId}`, {
      query: { skip, limit },
    }),
  create: (data: PriceHistoryCreate) =>
    apiRequest<PriceHistoryRead>('/price-history/', { method: 'POST', body: data }),
  remove: (historyId: string) =>
    apiRequest<void>(`/price-history/${historyId}`, { method: 'DELETE' }),
};

export const landedCostApi = {
  create: (data: LandedCostEstimateCreate) =>
    apiRequest<LandedCostEstimateRead>('/landed-cost/estimates', {
      method: 'POST',
      body: data,
    }),
  get: (estimateId: string) =>
    apiRequest<LandedCostEstimateRead>(`/landed-cost/estimates/${estimateId}`),
  list: (skip = 0, limit = 20) =>
    apiRequest<LandedCostEstimateListRead>('/landed-cost/estimates', {
      query: { skip, limit },
    }),
  insight: (data: LandedCostInsightCreate) =>
    apiRequest<LandedCostInsightRead>('/landed-cost/insights', {
      method: 'POST',
      body: data,
    }),
};

export const sessionsApi = {
  list: (skip = 0, limit = 50) =>
    apiRequest<ShoppingSessionRead[]>('/shopping-sessions/', {
      query: { skip, limit },
    }),
  get: (sessionId: string) =>
    apiRequest<ShoppingSessionRead>(`/shopping-sessions/${sessionId}`),
  create: (data: ShoppingSessionCreate) =>
    apiRequest<ShoppingSessionRead>('/shopping-sessions/', {
      method: 'POST',
      body: data,
    }),
  updateStatus: (sessionId: string, newStatus: string) =>
    apiRequest<ShoppingSessionRead>(`/shopping-sessions/${sessionId}/status`, {
      method: 'PATCH',
      query: { new_status: newStatus },
    }),
  remove: (sessionId: string) =>
    apiRequest<void>(`/shopping-sessions/${sessionId}`, { method: 'DELETE' }),
};

export const searchResultsApi = {
  bySession: (sessionId: string) =>
    apiRequest<SearchResultRead[]>(`/search-results/session/${sessionId}`),
  create: (data: SearchResultCreate) =>
    apiRequest<SearchResultRead>('/search-results/', {
      method: 'POST',
      body: data,
    }),
  remove: (resultId: string) =>
    apiRequest<void>(`/search-results/${resultId}`, { method: 'DELETE' }),
};

export const wishlistApi = {
  list: () => apiRequest<WishlistItemRead[]>('/wishlist/'),
  add: (data: WishlistItemCreate) =>
    apiRequest<WishlistItemRead>('/wishlist/', { method: 'POST', body: data }),
  remove: (itemId: string) =>
    apiRequest<void>(`/wishlist/${itemId}`, { method: 'DELETE' }),
};

export const notificationsApi = {
  deals: (skip = 0, limit = 100) =>
    apiRequest<DealNotificationListRead>('/notifications/deals', {
      query: { skip, limit },
    }),
  unreadDealCount: () =>
    apiRequest<DealNotificationUnreadCountRead>(
      '/notifications/deals/unread-count',
    ),
  markDealsRead: () =>
    apiRequest<DealNotificationMarkReadRead>('/notifications/deals/read', {
      method: 'PATCH',
    }),
};

export const shippingProfilesApi = {
  list: () => apiRequest<ShippingProfileRead[]>('/shipping-profiles/'),
  getDefault: () =>
    apiRequest<ShippingProfileRead>('/shipping-profiles/default'),
  create: (data: ShippingProfileCreate) =>
    apiRequest<ShippingProfileRead>('/shipping-profiles/', {
      method: 'POST',
      body: data,
    }),
  update: (profileId: string, data: ShippingProfileUpdate) =>
    apiRequest<ShippingProfileRead>(`/shipping-profiles/${profileId}`, {
      method: 'PATCH',
      body: data,
    }),
  setDefault: (profileId: string) =>
    apiRequest<ShippingProfileRead>(`/shipping-profiles/${profileId}/default`, {
      method: 'PATCH',
    }),
  remove: (profileId: string) =>
    apiRequest<void>(`/shipping-profiles/${profileId}`, { method: 'DELETE' }),
};

export const agentRunsApi = {
  bySession: (sessionId: string) =>
    apiRequest<AgentRunRead[]>(`/agent-runs/session/${sessionId}`),
  get: (runId: string) => apiRequest<AgentRunRead>(`/agent-runs/${runId}`),
  steps: (runId: string) =>
    apiRequest<AgentRunStepRead[]>(`/agent-runs/${runId}/steps`),
  create: (data: AgentRunCreate) =>
    apiRequest<AgentRunRead>('/agent-runs/', { method: 'POST', body: data }),
  execute: (runId: string, data: AgentExecutionRequest) =>
    apiRequest<AgentExecutionRead>(`/agent-runs/${runId}/execute`, {
      method: 'POST',
      body: data,
    }),
  remove: (runId: string) =>
    apiRequest<void>(`/agent-runs/${runId}`, { method: 'DELETE' }),
  events: (runId: string, onEvent: (event: TimelineEvent) => void) => {
    // Authenticated fetch-based SSE streaming using the apiRequest wrapper's
    // token management. The apiRequest function automatically includes the
    // Authorization: Bearer header when currentToken is set.

    // Since this is an streaming endpoint that uses readStream instead of
    // standard JSON response, we need to handle it differently.
    // The token will be included via the apiRequest mechanism if configured.

    // For SSE, we directly use fetch but ensure the token is available.
    // If currentToken is not set, the backend will return 401 which will
    // be caught by the caller.

    const abortController = new AbortController();
    const response = await fetch(`/api/v1/agent-runs/${runId}/events`, {
      headers: {
        // The Authorization header will be added by the browser if using
        // credentials: 'include', or we rely on the backend's auth check.
        // Since we use the apiRequest-managed token:
        ...(typeof currentToken !== 'undefined' && currentToken !== null
          ? { Authorization: `Bearer ${currentToken}` }
          : {}),
        Accept: 'text/event-stream',
      },
      signal: abortController.signal,
    });
    if (!response.ok) throw new Error('SSE connection failed');

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let lastEventId = '';

    const parseEvent = (buffer: string[]) => {
      let eventData = '';
      let eventName = '';
      let eventId = '';
      for (const line of buffer) {
        if (line.startsWith('event: ')) {
          eventName = line.slice(7).trim();
        } else if (line.startsWith('id: ')) {
          eventId = line.slice(4).trim();
        } else if (line.startsWith('data: ')) {
          eventData += line.slice(6).trim() + '\n';
        } else if (line === '') {
          if (eventName && eventData) {
            const data = JSON.parse(eventData.trim());
            onEvent({
              id: eventId || Date.now().toString(36) + Math.random().toString(36),
              eventType: eventName,
              timestamp: new Date().toISOString(),
              data,
            });
            lastEventId = eventId;
            buffer.length = 0; // Reset buffer
          }
        }
      }
    };

    // Read stream chunks
    while (true) {
      const {
        done,
        value,
      } = await reader.read();
      if (done) break;
      buffer.push(decoder.decode(value));
      parseEvent(buffer);
    }

    return () => abortController.abort();
  },
};
