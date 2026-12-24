/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  describeLandedCostError,
  estimateListingLabel,
  formatDecimalString,
  formatMoneyString,
  humanizeIdentifier,
  landedCostInsightRequest,
  landedCostStatusLabel,
  landedCostStatusTone,
} = require('./landed-cost.ts');

test('formats decimal strings without converting to floating point', () => {
  assert.equal(
    formatDecimalString('1234.683456789012345678'),
    '1,234.683456789012345678',
  );
  assert.equal(formatDecimalString('0.000000000000000001'), '0.000000000000000001');
  assert.equal(formatDecimalString('-1234567.5'), '-1,234,567.5');
  assert.equal(formatDecimalString('999'), '999');
  assert.equal(formatDecimalString('not-a-number'), 'not-a-number');
});

test('formats money strings exactly', () => {
  assert.equal(
    formatMoneyString({ amount: '1999.9900', currency: 'MAD' }),
    '1,999.9900 MAD',
  );
  assert.equal(formatMoneyString(null), '—');
});

test('maps landed-cost status labels and tones', () => {
  assert.equal(landedCostStatusLabel('complete'), 'Complete estimate');
  assert.equal(landedCostStatusTone('complete'), 'success');
  assert.equal(landedCostStatusLabel('partial'), 'Partial estimate');
  assert.equal(landedCostStatusTone('partial'), 'warning');
  assert.equal(landedCostStatusLabel('unavailable'), 'Landed cost unavailable');
  assert.equal(landedCostStatusTone('unavailable'), 'danger');
});

test('uses persisted listing snapshots instead of assuming the listing exists', () => {
  assert.equal(
    estimateListingLabel({
      listing_title: 'Samsung Galaxy S25 offer',
      listing_id: '11111111-1111-1111-1111-111111111111',
    }),
    'Samsung Galaxy S25 offer',
  );
  assert.equal(
    estimateListingLabel({
      listing_id: '11111111-1111-1111-1111-111111111111',
    }),
    'Listing 11111111…',
  );
  assert.equal(
    estimateListingLabel({
      listing_id: null,
      product_id: '22222222-2222-2222-2222-222222222222',
    }),
    'Removed listing · product 22222222…',
  );
  assert.equal(
    estimateListingLabel({ listing_id: null }),
    'Removed listing · snapshot preserved',
  );
});

test('humanizes backend identifiers', () => {
  assert.equal(humanizeIdentifier('customs_duty'), 'Customs Duty');
  assert.equal(humanizeIdentifier('same_product'), 'Same Product');
});

test('builds an insight request with only the two server-resolved ids', () => {
  assert.deepEqual(landedCostInsightRequest('estimate-1', 'listing-1'), {
    estimate_id: 'estimate-1',
    target_listing_id: 'listing-1',
  });
  assert.throws(() => landedCostInsightRequest('', 'listing-1'));
});

test('describes API errors by status', () => {
  assert.equal(describeLandedCostError({ status: 401 }).title, 'Sign in required');
  assert.equal(describeLandedCostError({ status: 403 }).title, 'Access denied');
  assert.equal(
    describeLandedCostError({ status: 404 }).title,
    'Estimate or listing not found',
  );
  assert.equal(
    describeLandedCostError({ status: 422 }).title,
    'Invalid estimate request',
  );
  assert.equal(
    describeLandedCostError({ status: 502 }).title,
    'Exchange rate provider unavailable',
  );
  assert.equal(describeLandedCostError({ status: 0 }).title, 'Backend unavailable');
  assert.equal(
    describeLandedCostError({ status: 422, detail: { detail: 'bad input' } }).detail,
    'bad input',
  );
});
