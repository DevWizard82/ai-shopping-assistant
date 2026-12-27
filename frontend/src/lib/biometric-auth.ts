/**
 * Native biometric authentication (fingerprint / Face ID) via expo-local-authentication.
 * Web returns unavailable; no secrets are stored here.
 */
import { Platform } from 'react-native';

export type BiometricSupport = {
  available: boolean;
  enrolled: boolean;
  label: string;
};

const DEFAULT_LABEL = 'Fingerprint / Face ID';

async function getLocalAuthentication() {
  if (Platform.OS === 'web') return null;
  try {
    // Dynamic import keeps web bundles from pulling the native module.
    return await import('expo-local-authentication');
  } catch {
    return null;
  }
}

export function biometricLabelFromTypes(
  types: number[],
  LocalAuthentication: {
    AuthenticationType: { FINGERPRINT: number; FACIAL_RECOGNITION: number; IRIS: number };
  },
): string {
  const { FINGERPRINT, FACIAL_RECOGNITION, IRIS } = LocalAuthentication.AuthenticationType;
  if (types.includes(FACIAL_RECOGNITION)) return 'Face ID';
  if (types.includes(FINGERPRINT)) return Platform.OS === 'ios' ? 'Touch ID' : 'Fingerprint';
  if (types.includes(IRIS)) return 'Iris';
  return DEFAULT_LABEL;
}

export async function getBiometricSupport(): Promise<BiometricSupport> {
  const LocalAuthentication = await getLocalAuthentication();
  if (!LocalAuthentication) {
    return { available: false, enrolled: false, label: DEFAULT_LABEL };
  }

  try {
    const [hasHardware, enrolled, types] = await Promise.all([
      LocalAuthentication.hasHardwareAsync(),
      LocalAuthentication.isEnrolledAsync(),
      LocalAuthentication.supportedAuthenticationTypesAsync(),
    ]);
    const label = biometricLabelFromTypes(types, LocalAuthentication);
    return { available: hasHardware, enrolled, label };
  } catch {
    return { available: false, enrolled: false, label: DEFAULT_LABEL };
  }
}

export async function authenticateBiometric(promptMessage: string): Promise<{
  success: boolean;
  error?: string;
}> {
  const LocalAuthentication = await getLocalAuthentication();
  if (!LocalAuthentication) {
    return { success: false, error: 'Biometric authentication is not available on this device.' };
  }

  try {
    const result = await LocalAuthentication.authenticateAsync({
      promptMessage,
      cancelLabel: 'Cancel',
      disableDeviceFallback: false,
      fallbackLabel: 'Use passcode',
    });

    if (result.success) return { success: true };

    // User cancelled or dismissed - not an error to surface loudly.
    if (result.error === 'user_cancel' || result.error === 'system_cancel' || result.error === 'app_cancel') {
      return { success: false };
    }

    if (result.error === 'not_enrolled') {
      return { success: false, error: 'No fingerprint or face is enrolled on this device.' };
    }
    if (result.error === 'not_available') {
      return { success: false, error: 'Biometric authentication is not available on this device.' };
    }
    if (result.error === 'lockout') {
      return { success: false, error: 'Too many attempts. Try again later or use your password.' };
    }

    return { success: false, error: 'Biometric authentication failed. Try again.' };
  } catch {
    return { success: false, error: 'Biometric authentication could not be started.' };
  }
}
