/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  InvalidApiUrlError,
  apiOrigin,
  isLocalDevelopmentHost,
  isSameOrigin,
  normalizeApiBaseUrl,
} = require('./origin.ts');

test('accepts HTTPS URLs and preserves the API path', () => {
  assert.equal(
    normalizeApiBaseUrl('https://api.example.com/api/v1/'),
    'https://api.example.com/api/v1',
  );
  assert.equal(
    apiOrigin('https://api.example.com/api/v1'),
    'https://api.example.com',
  );
});

test('permits HTTP only on recognized local development hosts', () => {
  for (const host of [
    'localhost',
    '127.0.0.1',
    '10.0.2.2',
    '192.168.1.20',
    '172.20.1.5',
    '[::1]',
  ]) {
    assert.equal(isLocalDevelopmentHost(host), true, host);
    assert.equal(normalizeApiBaseUrl(`http://${host}:8000/api/v1`), `http://${host}:8000/api/v1`);
  }

  assert.equal(isLocalDevelopmentHost('example.com'), false);
  assert.throws(
    () => normalizeApiBaseUrl('http://example.com/api/v1'),
    InvalidApiUrlError,
  );
});

test('rejects unsupported protocols, credentials and malformed URLs', () => {
  for (const value of [
    'ftp://example.com/api',
    'https://user:pass@example.com/api',
    'not-a-url',
    '',
    '   ',
  ]) {
    assert.throws(() => normalizeApiBaseUrl(value), InvalidApiUrlError, value);
  }
});

test('strips query strings, fragments and trailing slashes', () => {
  assert.equal(
    normalizeApiBaseUrl('https://example.com/api/v1/?a=1#frag'),
    'https://example.com/api/v1',
  );
});

test('compares origins, not paths', () => {
  assert.equal(
    isSameOrigin('https://example.com/api/v1', 'https://example.com/other'),
    true,
  );
  assert.equal(
    isSameOrigin('https://example.com/api/v1', 'https://example.com:8443/api/v1'),
    false,
  );
});
