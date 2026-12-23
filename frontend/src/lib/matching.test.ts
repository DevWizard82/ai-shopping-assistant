/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  directionLabel,
  directionTone,
  outcomeLabel,
  outcomeTone,
  relationLabel,
  relationTone,
} = require('./matching.ts');

test('labels and tones every product relation', () => {
  const relations = [
    ['same_product', 'Same product', 'success'],
    ['same_family_different_variant', 'Same family · different variant', 'warning'],
    ['different_family', 'Different family', 'danger'],
    ['uncertain', 'Uncertain · review', 'warning'],
    ['conflict', 'Conflict · review', 'danger'],
  ];
  for (const [relation, label, tone] of relations) {
    assert.equal(relationLabel(relation), label);
    assert.equal(relationTone(relation), tone);
  }
});

test('labels and tones every match outcome', () => {
  const outcomes = [
    ['match', 'Match', 'success'],
    ['possible_match', 'Possible match', 'warning'],
    ['no_match', 'No match', 'neutral'],
    ['insufficient_information', 'Insufficient information', 'warning'],
    ['conflict', 'Conflict', 'danger'],
  ];
  for (const [outcome, label, tone] of outcomes) {
    assert.equal(outcomeLabel(outcome), label);
    assert.equal(outcomeTone(outcome), tone);
  }
});

test('labels and tones every signal direction', () => {
  assert.equal(directionLabel('supports'), 'Supports');
  assert.equal(directionTone('supports'), 'success');
  assert.equal(directionLabel('opposes'), 'Opposes');
  assert.equal(directionTone('opposes'), 'danger');
  assert.equal(directionLabel('neutral'), 'Neutral');
  assert.equal(directionTone('neutral'), 'neutral');
});
