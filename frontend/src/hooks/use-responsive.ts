import { useSyncExternalStore } from 'react';
import { Dimensions, Platform } from 'react-native';

const DESKTOP_BREAKPOINT = 960;

function subscribe(callback: () => void) {
  const subscription = Dimensions.addEventListener('change', callback);
  return () => subscription.remove();
}

function getIsDesktopSnapshot(): boolean {
  if (Platform.OS !== 'web') return false;
  return Dimensions.get('window').width >= DESKTOP_BREAKPOINT;
}

function getServerSnapshot(): boolean {
  return false;
}

export function useIsDesktopWeb(): boolean {
  return useSyncExternalStore(
    subscribe,
    getIsDesktopSnapshot,
    getServerSnapshot,
  );
}
