import type { ImageSource } from 'expo-image';

import type { ProductRead } from '@/api';

const CAT_AUDIO_IMG = require('../../assets/images/editorial/cat-audio.jpg');
const CAT_ACCESSORIES_IMG = require('../../assets/images/editorial/cat-accessories.jpg');
const CAT_MONITORS_IMG = require('../../assets/images/editorial/cat-monitors.jpg');
const PROD_HEADPHONES_IMG = require('../../assets/images/editorial/prod-headphones.jpg');
const PROD_MOUSE_IMG = require('../../assets/images/editorial/prod-mouse.jpg');
const PROD_MONITOR_IMG = require('../../assets/images/editorial/prod-monitor.jpg');

export const EDITORIAL_IMAGES = {
  catAudio: CAT_AUDIO_IMG as ImageSource,
  catAccessories: CAT_ACCESSORIES_IMG as ImageSource,
  catMonitors: CAT_MONITORS_IMG as ImageSource,
  prodHeadphones: PROD_HEADPHONES_IMG as ImageSource,
  prodMouse: PROD_MOUSE_IMG as ImageSource,
  prodMonitor: PROD_MONITOR_IMG as ImageSource,
};

export function getCategoryImage(category: string): ImageSource {
  const key = category.toLowerCase();
  if (
    key.includes('audio') ||
    key.includes('headphone') ||
    key.includes('sound')
  ) {
    return CAT_AUDIO_IMG;
  }
  if (
    key.includes('monitor') ||
    key.includes('display') ||
    key.includes('screen')
  ) {
    return CAT_MONITORS_IMG;
  }
  return CAT_ACCESSORIES_IMG;
}

export function getProductImage(
  product?: Pick<ProductRead, 'name' | 'category' | 'brand'> | null,
  imageUrl?: string | null,
): ImageSource {
  if (imageUrl && /^https?:\/\//i.test(imageUrl)) {
    return { uri: imageUrl };
  }
  if (!product) return PROD_HEADPHONES_IMG;
  const hay =
    `${product.name} ${product.category ?? ''} ${product.brand ?? ''}`.toLowerCase();
  if (
    hay.includes('headphone') ||
    hay.includes('audio') ||
    hay.includes('xm5') ||
    hay.includes('sony') ||
    hay.includes('airpod') ||
    hay.includes('earbud')
  ) {
    return PROD_HEADPHONES_IMG;
  }
  if (
    hay.includes('monitor') ||
    hay.includes('display') ||
    hay.includes('ultrafine') ||
    hay.includes('screen') ||
    hay.includes('lg') ||
    hay.includes('laptop')
  ) {
    return PROD_MONITOR_IMG;
  }
  return PROD_MOUSE_IMG;
}

export function getShortModelName(
  product: Pick<ProductRead, 'name' | 'brand'>,
): string {
  if (product.brand) {
    const escaped = product.brand.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const regex = new RegExp(`^${escaped}\\s+`, 'i');
    const stripped = product.name.replace(regex, '').trim();
    if (stripped.length > 0) return stripped;
  }
  return product.name;
}
