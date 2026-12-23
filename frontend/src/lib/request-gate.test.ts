/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const { createRequestGate } = require('./request-gate.ts');

test('only the most recently activated request may apply its response', () => {
  const gate = createRequestGate();
  gate.activate('product-a');
  gate.activate('product-b');

  assert.equal(gate.isActive('product-a'), false);
  assert.equal(gate.isActive('product-b'), true);

  gate.deactivate();
  assert.equal(gate.isActive('product-b'), false);
});

test('reactivating a request makes it current again', () => {
  const gate = createRequestGate();
  gate.activate('product-a');
  gate.activate('product-b');
  gate.activate('product-a');

  assert.equal(gate.isActive('product-a'), true);
  assert.equal(gate.isActive('product-b'), false);
});
