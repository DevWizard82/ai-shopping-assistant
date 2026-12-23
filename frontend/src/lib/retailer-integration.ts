import type { IngestionItemStatus } from '../api/types';

export type IntegrationBadgeTone =
  | 'neutral'
  | 'success'
  | 'danger'
  | 'warning'
  | 'accent';

export interface IntegrationErrorDescription {
  title: string;
  detail: string;
  adapterUnavailable: boolean;
  forbidden: boolean;
}

const STATUS_TONES: Record<IngestionItemStatus, IntegrationBadgeTone> = {
  succeeded: 'success',
  in_progress: 'warning',
  failed: 'danger',
};

export function ingestionStatusTone(
  status: IngestionItemStatus,
): IntegrationBadgeTone {
  return STATUS_TONES[status] ?? 'neutral';
}

export function describeIntegrationError(
  error: unknown,
): IntegrationErrorDescription {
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
  const text = detail || message || 'Unknown retailer integration error';

  const adapterUnavailable = /adapter/i.test(text);
  const forbidden = status === 403 || /curator|admin access/i.test(text);

  const title = adapterUnavailable
    ? 'Retailer adapter unavailable'
    : forbidden
      ? 'Curator or admin access required'
      : status === 404
        ? 'Retailer not found'
        : status === 502
          ? 'Retailer search failed'
          : 'Retailer request failed';

  return { title, detail: text, adapterUnavailable, forbidden };
}
