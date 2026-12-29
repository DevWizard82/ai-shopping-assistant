import { Platform } from 'react-native';

import { apiOrigin } from '@/lib/origin';

export const DEFAULT_API_BASE_URL =
  process.env.EXPO_PUBLIC_API_URL?.replace(/\/+$/, '') ||
  'http://localhost:8000/api/v1';

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

interface ValidationErrorItem {
  loc?: (string | number)[];
  msg?: string;
}

function formatFastApiError(payload: unknown, fallbackStatus: number): string {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === 'string') {
      return detail;
    }
    if (Array.isArray(detail)) {
      const messages = detail.map((item: ValidationErrorItem) => {
        const field = Array.isArray(item.loc)
          ? item.loc.filter((part) => part !== 'body').join('.')
          : '';
        return field ? `${field}: ${item.msg ?? 'Invalid value'}` : (item.msg ?? 'Invalid value');
      });
      if (messages.length > 0) {
        return messages.join(' · ');
      }
    }
  }
  return `Request failed with status ${fallbackStatus}`;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  token?: string | null;
  baseUrl?: string;
}

let currentBaseUrl = DEFAULT_API_BASE_URL;
let currentToken: string | null = null;
let currentTokenOrigin: string | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function configureApiClient(config: {
  baseUrl?: string;
  token?: string | null;
  tokenOrigin?: string | null;
  onUnauthorized?: (() => void) | null;
}) {
  if (config.baseUrl !== undefined) {
    currentBaseUrl = config.baseUrl.replace(/\/+$/, '');
  }
  if (config.token !== undefined) {
    currentToken = config.token;
  }
  if (config.tokenOrigin !== undefined) {
    currentTokenOrigin = config.tokenOrigin;
  }
  if (config.onUnauthorized !== undefined) {
    unauthorizedHandler = config.onUnauthorized;
  }
}

export function getApiBaseUrl(): string {
  return currentBaseUrl;
}

export function getApiToken(): string | null {
  return currentToken;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    method = 'GET',
    body,
    query,
    token = currentToken,
    baseUrl = currentBaseUrl,
  } = options;

  const cleanBase = baseUrl.replace(/\/+$/, '');
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const url = new URL(`${cleanBase}${cleanPath}`);

  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') {
        url.searchParams.set(key, String(value));
      }
    }
  }

  const requestOrigin = apiOrigin(cleanBase);
  if ((token || currentTokenOrigin) && currentTokenOrigin !== requestOrigin) {
    throw new ApiError(
      'API origin changed; sign in again before sending authenticated requests.',
      0,
    );
  }

  const headers: Record<string, string> = {
    Accept: 'application/json',
  };

  if (Platform.OS === 'web' && (cleanPath === '/auth/login' || cleanPath === '/auth/google')) {
    headers['X-Auth-Cookie'] = '1';
  }

  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(url.toString(), {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: Platform.OS === 'web' ? 'include' : undefined,
      // Never follow a redirect with an Authorization header attached.
      // React Native may ignore this option; a 3xx is then rejected below.
      redirect: 'error',
    });
  } catch (err) {
    const corsHint =
      Platform.OS === 'web'
        ? ' (Check that the backend is running and allows CORS from this origin.)'
        : ' (Check that the backend is reachable from this device.)';
    const message =
      err instanceof Error ? `${err.message}${corsHint}` : `Network error${corsHint}`;
    throw new ApiError(message, 0);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let payload: unknown = null;
  const contentType = response.headers.get('content-type') ?? '';
  if (contentType.includes('application/json')) {
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
  } else {
    try {
      const text = await response.text();
      payload = text ? { detail: text } : null;
    } catch {
      payload = null;
    }
  }

  if (response.status >= 300 && response.status < 400) {
    throw new ApiError('API redirected; refusing to forward credentials.', response.status);
  }

  if (!response.ok) {
    if (
      response.status === 401 &&
      !cleanPath.startsWith('/auth/') &&
      (token || currentTokenOrigin) &&
      unauthorizedHandler
    ) {
      unauthorizedHandler();
    }
    throw new ApiError(
      formatFastApiError(payload, response.status),
      response.status,
      payload,
    );
  }

  return payload as T;
}
