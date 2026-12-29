export function formatMoney(
  price: string | number | null | undefined,
  currency = 'MAD',
): string {
  if (price === null || price === undefined || price === '') return '—';
  const num = typeof price === 'number' ? price : Number.parseFloat(price);
  if (!Number.isFinite(num)) return `${price} ${currency}`;
  const formatted = new Intl.NumberFormat('en-US', {
    minimumFractionDigits: num % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(num);
  return `${formatted} ${currency.toUpperCase()}`;
}

export function toNumber(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === '') return null;
  const num = typeof value === 'number' ? value : Number.parseFloat(value);
  return Number.isFinite(num) ? num : null;
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatRelativePercent(
  current: number,
  previous: number,
): { label: string; direction: 'down' | 'up' | 'flat' } {
  if (!previous || current === previous) {
    return { label: '0%', direction: 'flat' };
  }
  const pct = ((current - previous) / previous) * 100;
  const rounded = Math.abs(pct).toFixed(1).replace(/\.0$/, '');
  if (pct < 0) return { label: `-${rounded}%`, direction: 'down' };
  return { label: `+${rounded}%`, direction: 'up' };
}

export function formatAvailability(availability: string | null | undefined): string {
  if (!availability) return 'Unknown';
  const low = availability.trim().toLowerCase();
  if (!low || low === 'unknown') return 'Unknown';
  if (low.includes('instock') || low === 'in_stock') return 'In stock';
  if (low.includes('outofstock') || low === 'out_of_stock') return 'Out of stock';
  if (low.includes('preorder') || low === 'pre_order') return 'Pre-order';
  if (low.includes('limited')) return 'Limited stock';
  return availability.replace(/^https?:\/\/schema\.org\//i, '').replace(/_/g, ' ');
}
