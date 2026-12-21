/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const { attributeStateTone, formatAttributeScalar } = require('./normalized.ts');

test('formats every scalar kind returned by the normalized product API', () => {
  assert.equal(
    formatAttributeScalar({ kind: 'text', original: 'Sony', display: 'Sony', match_key: 'sony' }),
    'Sony',
  );
  assert.equal(
    formatAttributeScalar({ kind: 'quantity', unit: 'g', amount: '250' }),
    '250 g',
  );
  assert.equal(
    formatAttributeScalar({ kind: 'attribute_measure', unit: 'W', amount: '30' }),
    '30 W',
  );
  assert.equal(formatAttributeScalar({ kind: 'boolean', value: true }), 'Yes');
  assert.equal(
    formatAttributeScalar({ kind: 'categorical', vocabulary: 'color', canonical: 'black', original: 'Noir' }),
    'black',
  );
  assert.equal(
    formatAttributeScalar({ kind: 'display_resolution', short_side_px: 1080, long_side_px: 1920, original: '1920x1080' }),
    '1080×1920 px',
  );
  assert.equal(formatAttributeScalar({ kind: 'gtin', value: '0123456789012', original: '0123456789012' }), '0123456789012');
  assert.equal(
    formatAttributeScalar({ kind: 'mpn', value: 'WH1000XM5', manufacturer_scope: 'Sony', original: 'WH1000XM5' }),
    'WH1000XM5 (Sony)',
  );
  assert.equal(
    formatAttributeScalar({ kind: 'version', major: 5, minor: 1, patch: null }),
    '5.1',
  );
  assert.equal(
    formatAttributeScalar({
      kind: 'operating_system',
      family: 'android',
      version: { kind: 'version', major: 14, minor: null, patch: null },
      original: 'Android 14',
    }),
    'android 14',
  );
});

test('maps every normalization state to a badge tone', () => {
  assert.equal(attributeStateTone('explicit'), 'success');
  assert.equal(attributeStateTone('extracted'), 'accent');
  assert.equal(attributeStateTone('manual'), 'success');
  assert.equal(attributeStateTone('missing'), 'neutral');
  assert.equal(attributeStateTone('unknown'), 'neutral');
  assert.equal(attributeStateTone('ambiguous'), 'warning');
  assert.equal(attributeStateTone('conflicting'), 'danger');
});
