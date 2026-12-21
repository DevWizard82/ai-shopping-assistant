/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  describeIntegrationError,
  ingestionStatusTone,
} = require('./retailer-integration.ts');

test('maps ingestion item statuses to badge tones', () => {
  assert.equal(ingestionStatusTone('succeeded'), 'success');
  assert.equal(ingestionStatusTone('in_progress'), 'warning');
  assert.equal(ingestionStatusTone('failed'), 'danger');
});

test('recognises an unavailable retailer adapter', () => {
  const described = describeIntegrationError({
    status: 422,
    detail: { detail: 'retailer has no adapter configured: 1234' },
  });
  assert.equal(described.adapterUnavailable, true);
  assert.equal(described.title, 'Retailer adapter unavailable');
  assert.equal(described.detail, 'retailer has no adapter configured: 1234');
});

test('recognises curator-only ingestion failures', () => {
  const described = describeIntegrationError({
    status: 403,
    detail: 'Curator or admin access required',
  });
  assert.equal(described.forbidden, true);
  assert.equal(described.title, 'Curator or admin access required');
});

test('falls back to the error message for network failures', () => {
  const described = describeIntegrationError(new Error('Network request failed'));
  assert.equal(described.title, 'Retailer request failed');
  assert.equal(described.detail, 'Network request failed');
});
