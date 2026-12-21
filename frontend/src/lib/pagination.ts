export interface PaginationBounds {
  canGoBack: boolean;
  canGoForward: boolean;
  firstItem: number;
  lastItem: number;
}

export function paginationBounds(
  skip: number,
  itemCount: number,
  total: number,
  limit: number,
): PaginationBounds {
  const safeSkip = Math.max(0, skip);
  return {
    canGoBack: safeSkip > 0,
    canGoForward: safeSkip + limit < total,
    firstItem: itemCount > 0 ? safeSkip + 1 : 0,
    lastItem: itemCount > 0 ? Math.min(safeSkip + itemCount, total) : 0,
  };
}
