export interface RequestGate<T> {
  activate(id: T): void;
  deactivate(): void;
  isActive(id: T): boolean;
}

/**
 * Tracks the request that currently owns a shared UI area. Responses from an
 * older request are ignored after the user switches context.
 */
export function createRequestGate<T>(): RequestGate<T> {
  let active: T | null = null;
  return {
    activate(id: T) {
      active = id;
    },
    deactivate() {
      active = null;
    },
    isActive(id: T) {
      return active === id;
    },
  };
}
