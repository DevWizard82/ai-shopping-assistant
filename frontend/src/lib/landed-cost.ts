import type {
  LandedCostInsightCreate,
  LandedCostStatus,
  MoneyRead,
} from '../api/types';

export type LandedCostBadgeTone =
  | 'neutral'
  | 'success'
  | 'danger'
  | 'warning'
  | 'accent';

const STATUS_TONES: Record<LandedCostStatus, LandedCostBadgeTone> = {
  complete: 'success',
  partial: 'warning',
  unavailable: 'danger',
};

const STATUS_LABELS: Record<LandedCostStatus, string> = {
  complete: 'Complete estimate',
  partial: 'Partial estimate',
  unavailable: 'Landed cost unavailable',
};

export function landedCostStatusTone(
  status: LandedCostStatus,
): LandedCostBadgeTone {
  return STATUS_TONES[status] ?? 'neutral';
}

export function landedCostStatusLabel(status: LandedCostStatus): string {
  return STATUS_LABELS[status] ?? status;
}

/** Group the integer part while preserving every fractional digit. */
export function formatDecimalString(value: string): string {
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) return value;
  const negative = value.startsWith('-');
  const unsigned = negative ? value.slice(1) : value;
  const [integer, fraction] = unsigned.split('.');
  const grouped = integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return `${negative ? '-' : ''}${grouped}${
    fraction === undefined ? '' : `.${fraction}`
  }`;
}

export function formatMoneyString(
  money: MoneyRead | null | undefined,
): string {
  if (!money) return '—';
  return `${formatDecimalString(money.amount)} ${money.currency}`;
}

export function estimateListingLabel(estimate: {
  listing_title?: string | null;
  listing_id: string | null;
  product_id?: string | null;
}): string {
  if (estimate.listing_title) return estimate.listing_title;
  if (estimate.listing_id) return `Listing ${estimate.listing_id.slice(0, 8)}…`;
  if (estimate.product_id) {
    return `Removed listing · product ${estimate.product_id.slice(0, 8)}…`;
  }
  return 'Removed listing · snapshot preserved';
}

export function humanizeIdentifier(value: string): string {
  return value
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

export interface LandedCostErrorDescription {
  title: string;
  detail: string;
}

export function landedCostInsightRequest(
  estimateId: string,
  targetListingId: string,
): LandedCostInsightCreate {
  if (!estimateId.trim() || !targetListingId.trim()) {
    throw new Error('estimateId and targetListingId are required');
  }
  return {
    estimate_id: estimateId,
    target_listing_id: targetListingId,
  };
}

export function describeLandedCostError(
  error: unknown,
): LandedCostErrorDescription {
  const record =
    typeof error === 'object' && error !== null
      ? (error as Record<string, unknown>)
      : {};
  const status = typeof record.status === 'number' ? record.status : 0;
  const rawDetail = record.detail;
  const detail =
    typeof rawDetail === 'string'
      ? rawDetail
      : rawDetail && typeof rawDetail === 'object'
        ? typeof (rawDetail as Record<string, unknown>).detail === 'string'
          ? ((rawDetail as Record<string, unknown>).detail as string)
          : JSON.stringify(rawDetail)
        : '';
  const message =
    error instanceof Error
      ? error.message
      : typeof error === 'string'
        ? error
        : '';

  const title =
    status === 401
      ? 'Sign in required'
      : status === 403
        ? 'Access denied'
        : status === 404
          ? 'Estimate or listing not found'
          : status === 422
            ? 'Invalid estimate request'
            : status === 502
              ? 'Exchange rate provider unavailable'
              : status === 0
                ? 'Backend unavailable'
                : 'Landed-cost request failed';

  return { title, detail: detail || message || 'Unknown error' };
}
