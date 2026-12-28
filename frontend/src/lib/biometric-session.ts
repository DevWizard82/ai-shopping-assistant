export function shouldRequireBiometricUnlock(
  preferenceEnabled: boolean,
  hasTrustedValidSession: boolean,
): boolean {
  return preferenceEnabled && hasTrustedValidSession;
}

export function canBiometricallyUnlock(
  preferenceEnabled: boolean,
  hasTrustedValidSession: boolean,
  available: boolean,
  enrolled: boolean,
): boolean {
  return (
    shouldRequireBiometricUnlock(preferenceEnabled, hasTrustedValidSession) &&
    available &&
    enrolled
  );
}

export function biometricFailureMessage(
  result: { success: boolean; error?: string },
  action: 'confirm' | 'unlock',
): string | null {
  if (result.success) return null;
  return result.error ?? `Biometric ${action} was cancelled.`;
}
