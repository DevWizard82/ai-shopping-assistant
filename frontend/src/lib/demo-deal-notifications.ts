import type { DealNotificationRead } from '@/api';
import { storage } from '@/lib/storage';

export type DemoDealProduct = {
  id: string;
  name: string;
  price: number;
  was?: number;
  currency?: string;
};

export type DemoDealNotification = DealNotificationRead & { is_demo: true };

const storageKey = (userId: string) => `aisa_demo_deal_alerts:${userId}`;

export function getDemoDealNotifications(
  userId: string,
): DemoDealNotification[] {
  try {
    const value = storage.getItem(storageKey(userId));
    if (!value) return [];
    const parsed: unknown = JSON.parse(value);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is DemoDealNotification =>
        typeof item === 'object' &&
        item !== null &&
        'is_demo' in item &&
        item.is_demo === true,
    );
  } catch {
    return [];
  }
}

export function addDemoDealNotification(
  userId: string,
  product: DemoDealProduct,
): void {
  if (product.was === undefined || product.was <= product.price) return;

  const notification: DemoDealNotification = {
    id: `demo-${product.id}-${Date.now()}`,
    product_id: product.id,
    listing_id: null,
    product_name: product.name,
    listing_title: 'Explore demo deal',
    retailer_name: 'Demo offer',
    listing_url: '',
    previous_price: String(product.was),
    current_price: String(product.price),
    currency: product.currency ?? 'MAD',
    is_read: false,
    created_at: new Date().toISOString(),
    is_demo: true,
  };

  storage.setItem(
    storageKey(userId),
    JSON.stringify([notification, ...getDemoDealNotifications(userId)]),
  );
}

export function getUnreadDemoDealCount(userId: string): number {
  return getDemoDealNotifications(userId).filter((item) => !item.is_read).length;
}

export function markDemoDealNotificationsRead(userId: string): void {
  const items = getDemoDealNotifications(userId);
  storage.setItem(
    storageKey(userId),
    JSON.stringify(items.map((item) => ({ ...item, is_read: true }))),
  );
}
