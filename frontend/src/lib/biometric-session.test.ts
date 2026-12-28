/* eslint-disable @typescript-eslint/no-require-imports */
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  biometricFailureMessage,
  canBiometricallyUnlock,
  shouldRequireBiometricUnlock,
} = require('./biometric-session.ts');

test('enabled preference locks a trusted, unexpired saved session', () => {
  assert.equal(shouldRequireBiometricUnlock(true, true), true);
});

test('disabled preference does not lock a saved session', () => {
  assert.equal(shouldRequireBiometricUnlock(false, true), false);
});

test('untrusted or expired saved sessions are not restored through biometric unlock', () => {
  assert.equal(shouldRequireBiometricUnlock(true, false), false);
});

test('unsupported or unenrolled devices keep the password fallback available', () => {
  assert.equal(canBiometricallyUnlock(true, true, false, true), false);
  assert.equal(canBiometricallyUnlock(true, true, true, false), false);
  assert.equal(canBiometricallyUnlock(true, true, true, true), true);
});

test('biometric cancellation reports a fallback message', () => {
  assert.equal(
    biometricFailureMessage({ success: false }, 'unlock'),
    'Biometric unlock was cancelled.',
  );
});

test('biometric device errors remain explicit', () => {
  assert.equal(
    biometricFailureMessage(
      { success: false, error: 'Biometric authentication is not available on this device.' },
      'unlock',
    ),
    'Biometric authentication is not available on this device.',
  );
});
