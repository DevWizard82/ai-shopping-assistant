/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  compareDecimals,
  decimalBarPercent,
  decimalChangePercent,
  decimalMinMax,
  groupByCurrency,
} = require('./price-history.ts');

test('compares decimals exactly beyond float precision', () => {
  assert.equal(
    compareDecimals('9007199254740993.01', '9007199254740992.99'),
    1,
  );
  assert.equal(compareDecimals('10.10', '10.1'), 0);
  assert.equal(compareDecimals('0.0000001', '0.0000002'), -1);
  assert.equal(compareDecimals('not-a-number', '1'), null);
});

test('finds exact min and max preserving source scale', () => {
  assert.deepEqual(decimalMinMax(['10.10', '9.999', '10.1']), {
    min: '9.999',
    max: '10.10',
  });
  assert.equal(decimalMinMax(['invalid']), null);
});

test('computes percentage change with integer arithmetic', () => {
  assert.deepEqual(decimalChangePercent('100.00', '120.00'), {
    label: '20.0%',
    direction: 'up',
  });
  assert.deepEqual(decimalChangePercent('120.00', '100.00'), {
    label: '16.7%',
    direction: 'down',
  });
  assert.deepEqual(decimalChangePercent('10', '10.0'), {
    label: '0%',
    direction: 'flat',
  });
  assert.equal(decimalChangePercent('0', '10'), null);
});

test('computes bounded bar percentages without float money math', () => {
  assert.equal(decimalBarPercent('10', '10', '20'), '25%');
  assert.equal(decimalBarPercent('20', '10', '20'), '100%');
  assert.equal(decimalBarPercent('5', '10', '20'), '8%');
  assert.equal(decimalBarPercent('10', '10', '10'), '65%');
});

test('groups points by currency without mixing them', () => {
  const points = [
    { id: 'a', currency: 'MAD', price: '10.00' },
    { id: 'b', currency: 'EUR', price: '2.00' },
    { id: 'c', currency: 'MAD', price: '11.00' },
  ];
  const groups = groupByCurrency(points);

  assert.deepEqual(
    groups.map(
      (group: { currency: string; points: { id: string }[] }) => [
        group.currency,
        group.points.map((p: { id: string }) => p.id),
      ],
    ),
    [
      ['MAD', ['a', 'c']],
      ['EUR', ['b']],
    ],
  );
});
