import type { ImageSource } from 'expo-image';

import type { ProductRead } from '@/api';

// ============ LOCAL EDITORIAL IMAGE LIBRARY ============
// All assets are original illustrations, properly licensed, optimized for mobile.
// These provide category-specific placeholders when retailer images are unavailable.

const CAT_AUDIO_IMG = require('../../assets/images/editorial/cat-audio.jpg');
const CAT_ACCESSORIES_IMG = require('../../assets/images/editorial/cat-accessories.jpg');
const CAT_MONITORS_IMG = require('../../assets/images/editorial/cat-monitors.jpg');

// Computer component placeholders
const PROD_CPU_IMG = require('../../assets/images/editorial/computer_components/cpu.jpg');
const PROD_GPU_IMG = require('../../assets/images/editorial/computer_components/gpu.jpg');
const PROD_MOTHERBOARD_IMG = require('../../assets/images/editorial/computer_components/motherboard.jpg');
const PROD_RAM_IMG = require('../../assets/images/editorial/computer_components/ram.jpg');
const PROD_SSD_IMG = require('../../assets/images/editorial/computer_components/ssd.jpg');
const PROD_HDD_IMG = require('../../assets/images/editorial/computer_components/hdd.jpg');

// Computer placeholders
const PROD_LAPTOP_IMG = require('../../assets/images/editorial/computers/laptops.jpg');
const PROD_DESKTOP_IMG = require('../../assets/images/editorial/computers/desktop.jpg');

// Peripheral placeholders
const PROD_MONITOR_IMG = require('../../assets/images/editorial/peripherals/monitor.jpg');
const PROD_KEYBOARD_IMG = require('../../assets/images/editorial/peripherals/keyboard.jpg');
const PROD_MOUSE_IMG = require('../../assets/images/editorial/peripherals/mouse.jpg');
const PROD_HEADSET_IMG = require('../../assets/images/editorial/peripherals/headset.jpg');
const PROD_HEADPHONES_IMG = require('../../assets/images/editorial/peripherals/headphones.jpg');
const PROD_SPEAKER_IMG = require('../../assets/images/editorial/peripherals/speaker.jpg');

// Other electronics placeholders
const PROD_SMARTPHONE_IMG = require('../../assets/images/editorial/other_electronics/smartphone.jpg');
const PROD_TABLET_IMG = require('../../assets/images/editorial/other_electronics/tablet.jpg');

// ============ EDITORIAL IMAGES MAP ============
export const EDITORIAL_IMAGES = {
  catAudio: CAT_AUDIO_IMG as ImageSource,
  catAccessories: CAT_ACCESSORIES_IMG as ImageSource,
  catMonitors: CAT_MONITORS_IMG as ImageSource,
  prodHeadphones: PROD_HEADPHONES_IMG as ImageSource,
  prodMouse: PROD_MOUSE_IMG as ImageSource,
  prodMonitor: PROD_MONITOR_IMG as ImageSource,
  prodCpu: PROD_CPU_IMG as ImageSource,
  prodGpu: PROD_GPU_IMG as ImageSource,
  prodMotherboard: PROD_MOTHERBOARD_IMG as ImageSource,
  prodRam: PROD_RAM_IMG as ImageSource,
  prodSsd: PROD_SSD_IMG as ImageSource,
  prodHdd: PROD_HDD_IMG as ImageSource,
  prodLaptop: PROD_LAPTOP_IMG as ImageSource,
  prodDesktop: PROD_DESKTOP_IMG as ImageSource,
  prodMonitor: PROD_MONITOR_IMG as ImageSource,
  prodKeyboard: PROD_KEYBOARD_IMG as ImageSource,
  prodHeadset: PROD_HEADSET_IMG as ImageSource,
  prodSmartphone: PROD_SMARTPHONE_IMG as ImageSource,
  prodTablet: PROD_TABLET_IMG as ImageSource,
};

// ============ CATEGORY IMAGE RESOLVER ============
/**
 * Returns the appropriate category-specific image for a given category key.
 * Uses typed mappings - never falls back to mouse image for unknown categories.
 */
export function getCategoryImage(category: string): ImageSource {
  const key = category.toLowerCase();

  // Computer components
  if (
    key.includes('cpu') ||
    key.includes('processor') ||
    key.includes('core') ||
    key.includes('ryzen') ||
    key.includes('intel')
  ) {
    return PROD_CPU_IMG;
  }
  if (
    key.includes('gpu') ||
    key.includes('graphics') ||
    key.includes('videocard') ||
    key.includes('nvidia') ||
    key.includes('amd')
  ) {
    return PROD_GPU_IMG;
  }
  if (key.includes('motherboard')) {
    return PROD_MOTHERBOARD_IMG;
  }
  if (key.includes('ram') || key.includes('memory')) {
    return PROD_RAM_IMG;
  }
  if (key.includes('ssd') || key.includes('nvme') || key.includes('storage')) {
    return PROD_SSD_IMG;
  }
  if (key.includes('hdd')) {
    return PROD_HDD_IMG;
  }

  // Computers
  if (key.includes('laptop') || key.includes('notebook')) {
    return PROD_LAPTOP_IMG;
  }
  if (key.includes('desktop') || key.includes('pc') || key.includes('tower')) {
    return PROD_DESKTOP_IMG;
  }

  // Peripherals
  if (key.includes('monitor') || key.includes('display') || key.includes('screen')) {
    return PROD_MONITOR_IMG;
  }
  if (key.includes('keyboard')) {
    return PROD_KEYBOARD_IMG;
  }
  if (key.includes('mouse') || key.includes('gaming mouse')) {
    return PROD_MOUSE_IMG;
  }
  if (key.includes('headset')) {
    return PROD_HEADSET_IMG;
  }
  if (key.includes('headphone') || key.includes('earbud')) {
    return PROD_HEADPHONES_IMG;
  }
  if (key.includes('speaker')) {
    return PROD_SPEAKER_IMG;
  }

  // Other electronics
  if (key.includes('smartphone') || key.includes('mobile')) {
    return PROD_SMARTPHONE_IMG;
  }
  if (key.includes('tablet')) {
    return PROD_TABLET_IMG;
  }

  // Default neutral category image
  return CAT_ACCESSORIES_IMG;
}

/**
 * Returns the appropriate product-specific image for a product.
 * Priority: retailer image > product-specific local > category image > neutral fallback
 */
export function getProductImage(
  product?: Pick<ProductRead, 'name' | 'category' | 'brand' | 'imageUrl'> | null,
  imageUrl?: string | null,
): ImageSource {
  // Priority 1: Use provided image URL if valid http/https
  if (imageUrl && /^https?:\/\//i.test(imageUrl)) {
    return { uri: imageUrl };
  }

  // Priority 2: Use product's own imageUrl if valid http/https
  if (product?.imageUrl && /^https?:\/\//i.test(product.imageUrl)) {
    return { uri: product.imageUrl };
  }

  // Priority 3: No product data - return neutral default
  if (!product) return PROD_HEADPHONES_IMG as ImageSource;

  const hay =
    `${product.name} ${product.category ?? ''} ${product.brand ?? ''}`.toLowerCase();

  // Priority 4: Product-specific image based on name/category recognition
  // CPUs
  if (
    hay.includes('cpu') ||
    hay.includes('processor') ||
    hay.includes('ryzen') ||
    hay.includes('intel') ||
    hay.includes('core')
  ) {
    return PROD_CPU_IMG as ImageSource;
  }

  // GPUs
  if (
    hay.includes('gpu') ||
    hay.includes('graphics') ||
    hay.includes('videocard') ||
    hay.includes('nvidia') ||
    hay.includes('radeon') ||
    hay.includes('geforce') ||
    hay.includes('rtx') ||
    hay.includes('amd')
  ) {
    return PROD_GPU_IMG as ImageSource;
  }

  // Motherboards
  if (hay.includes('motherboard')) {
    return PROD_MOTHERBOARD_IMG as ImageSource;
  }

  // RAM
  if (hay.includes('ram') || hay.includes('memory') || hay.includes('ddr')) {
    return PROD_RAM_IMG as ImageSource;
  }

  // SSDs
  if (hay.includes('ssd') || hay.includes('nvme') || hay.includes('storage')) {
    return PROD_SSD_IMG as ImageSource;
  }

  // HDDs
  if (hay.includes('hdd')) {
    return PROD_HDD_IMG as ImageSource;
  }

  // Laptops
  if (
    hay.includes('laptop') ||
    hay.includes('notebook') ||
    hay.includes('gaming laptop') ||
    hay.includes('ultrabook')
  ) {
    return PROD_LAPTOP_IMG as ImageSource;
  }

  // Desktops
  if (hay.includes('desktop') || hay.includes('pc') || hay.includes('tower')) {
    return PROD_DESKTOP_IMG as ImageSource;
  }

  // Monitors
  if (
    hay.includes('monitor') ||
    hay.includes('display') ||
    hay.includes('screen') ||
    hay.includes('ultrafine')
  ) {
    return PROD_MONITOR_IMG as ImageSource;
  }

  // Keyboards
  if (hay.includes('keyboard')) {
    return PROD_KEYBOARD_IMG as ImageSource;
  }

  // Mice
  if (hay.includes('mouse')) {
    return PROD_MOUSE_IMG as ImageSource;
  }

  // Headsets
  if (hay.includes('headset')) {
    return PROD_HEADSET_IMG as ImageSource;
  }

  // Headphones
  if (
    hay.includes('headphone') ||
    hay.includes('earbud') ||
    hay.includes('xm5') ||
    hay.includes('sony') ||
    hay.includes('airpod')
  ) {
    return PROD_HEADPHONES_IMG as ImageSource;
  }

  // Speakers
  if (hay.includes('speaker')) {
    return PROD_SPEAKER_IMG as ImageSource;
  }

  // Smartphones
  if (hay.includes('smartphone') || hay.includes('mobile') || hay.includes('phone')) {
    return PROD_SMARTPHONE_IMG as ImageSource;
  }

  // Tablets
  if (hay.includes('tablet')) {
    return PROD_TABLET_IMG as ImageSource;
  }

  // Fallback: use category-appropriate image, never mouse for unrelated products
  return getCategoryImage(product.category ?? '') as ImageSource;
}

// ============ UTILITY ============
export function extractPrimaryCategory(productCategory: string): string {
  const key = productCategory.toLowerCase();

  if (
    key.includes('cpu') ||
    key.includes('processor')
  ) {
    return 'cpu';
  }
  if (key.includes('gpu')) {
    return 'gpu';
  }
  if (key.includes('motherboard')) {
    return 'motherboard';
  }
  if (key.includes('ram')) {
    return 'ram';
  }
  if (key.includes('ssd') || key.includes('nvme')) {
    return 'ssd';
  }
  if (key.includes('hdd')) {
    return 'hdd';
  }
  if (key.includes('laptop')) {
    return 'laptop';
  }
  if (key.includes('desktop')) {
    return 'desktop';
  }
  if (key.includes('monitor')) {
    return 'monitor';
  }
  if (key.includes('keyboard')) {
    return 'keyboard';
  }
  if (key.includes('headphone') || key.includes('headset')) {
    return 'headphone';
  }
  return productCategory;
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
