/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const { canManageCatalogue } = require('./roles.ts');

test('only curators and admins can manage the catalogue', () => {
  assert.equal(canManageCatalogue('curator'), true);
  assert.equal(canManageCatalogue('admin'), true);
  assert.equal(canManageCatalogue('user'), false);
  assert.equal(canManageCatalogue(null), false);
  assert.equal(canManageCatalogue(undefined), false);
});
