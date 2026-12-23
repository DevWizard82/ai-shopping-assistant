/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const { paginationBounds } = require('./pagination.ts');

test('reports an empty page without navigation', () => {
  assert.deepEqual(paginationBounds(0, 0, 0, 20), {
    canGoBack: false,
    canGoForward: false,
    firstItem: 0,
    lastItem: 0,
  });
});

test('reports the first partial page', () => {
  assert.deepEqual(paginationBounds(0, 20, 26, 20), {
    canGoBack: false,
    canGoForward: true,
    firstItem: 1,
    lastItem: 20,
  });
});

test('reports the last page', () => {
  assert.deepEqual(paginationBounds(20, 6, 26, 20), {
    canGoBack: true,
    canGoForward: false,
    firstItem: 21,
    lastItem: 26,
  });
});

test('does not offer a next page on an exact multiple', () => {
  const bounds = paginationBounds(20, 20, 40, 20);
  assert.equal(bounds.canGoBack, true);
  assert.equal(bounds.canGoForward, false);
});

test('clamps a negative skip', () => {
  const bounds = paginationBounds(-5, 20, 26, 20);
  assert.equal(bounds.canGoBack, false);
  assert.equal(bounds.firstItem, 1);
});
