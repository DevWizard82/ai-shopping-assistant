import * as WebBrowser from 'expo-web-browser';

/**
 * Completes an Expo WebBrowser auth redirect from the popup that received it.
 * Safe to call on every web route: missing openers or inactive sessions are ignored.
 */
export function completeWebAuthSession(): void {
  try {
    WebBrowser.maybeCompleteAuthSession();
  } catch {
    // The callback window has no opener or no active auth session.
  }
}
