export class InvalidApiUrlError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'InvalidApiUrlError';
  }
}

const LOCAL_HOSTNAMES = new Set([
  'localhost',
  '127.0.0.1',
  '0.0.0.0',
  '::1',
  '[::1]',
  '10.0.2.2',
]);

/** Recognized local development hosts, including Expo/Android targets. */
export function isLocalDevelopmentHost(hostname: string): boolean {
  const raw = hostname.toLowerCase();
  const host = raw.replace(/^\[|\]$/g, '');

  if (LOCAL_HOSTNAMES.has(raw) || LOCAL_HOSTNAMES.has(host)) return true;
  if (/^127\./.test(host)) return true;
  if (/^10\./.test(host)) return true;
  if (/^192\.168\./.test(host)) return true;

  const privateRange = /^172\.(\d{1,2})\./.exec(host);
  if (privateRange) {
    const octet = Number(privateRange[1]);
    return octet >= 16 && octet <= 31;
  }
  return false;
}

/**
 * Validate and normalize an API base URL.
 *
 * HTTPS is required except for recognized local development addresses.
 * Credentials, query strings and fragments are rejected/stripped, and a
 * trailing slash is removed.
 */
export function normalizeApiBaseUrl(input: string): string {
  if (typeof input !== 'string' || !input.trim()) {
    throw new InvalidApiUrlError('API URL is required.');
  }

  let url: URL;
  try {
    url = new URL(input.trim());
  } catch {
    throw new InvalidApiUrlError('Enter a valid absolute URL.');
  }

  if (url.protocol !== 'http:' && url.protocol !== 'https:') {
    throw new InvalidApiUrlError('Only http and https API URLs are supported.');
  }
  if (url.username || url.password) {
    throw new InvalidApiUrlError('Remove credentials from the API URL.');
  }
  if (url.protocol === 'http:' && !isLocalDevelopmentHost(url.hostname)) {
    throw new InvalidApiUrlError(
      'HTTPS is required unless the API is on a local development address.',
    );
  }

  const path = url.pathname.replace(/\/+$/, '');
  return `${url.protocol}//${url.host}${path}`;
}

/** Scheme, host and port only: the bearer-token trust boundary. */
export function apiOrigin(baseUrl: string): string {
  const url = new URL(normalizeApiBaseUrl(baseUrl));
  return `${url.protocol}//${url.host}`;
}

export function isSameOrigin(first: string, second: string): boolean {
  return apiOrigin(first) === apiOrigin(second);
}
