import { describe, it, expect } from '@jest/globals';
import {
  getCategoryImage,
  getProductImage,
  extractPrimaryCategory,
} from './product-media';

test('getCategoryImage returns correct images', () => {
  // Test each category
  expect(getCategoryImage('electronics.cpu')).toBeDefined();
  expect(getCategoryImage('electronics.gpu')).toBeDefined();
  expect(getCategoryImage('electronics.motherboard')).toBeDefined();
  expect(getCategoryImage('electronics.ram')).toBeDefined();
  expect(getCategoryImage('electronics.ssd')).toBeDefined();
  expect(getCategoryImage('electronics.laptop')).toBeDefined();
  expect(getCategoryImage('electronics.desktop')).toBeDefined();
  expect(getCategoryImage('electronics.monitor')).toBeDefined();
  expect(getCategoryImage('electronics.keyboard')).toBeDefined();
  expect(getCategoryImage('electronics.mouse')).toBeDefined();
  expect(getCategoryImage('electronics.headset')).toBeDefined();
  expect(getCategoryImage('electronics.headphones')).toBeDefined();
  expect(getCategoryImage('electronics.smartphone')).toBeDefined();
  expect(getCategoryImage('unknown')).toBeDefined(); // Fallback
});

test('extractPrimaryCategory correctly maps categories', () => {
  expect(extractPrimaryCategory('electronics.cpu')).toBe('cpu');
  expect(extractPrimaryCategory('electronics.gpu')).toBe('gpu');
  expect(extractPrimaryCategory('electronics.ram')).toBe('ram');
  expect(extractPrimaryCategory('electronics.ssd')).toBe('ssd');
  expect(extractPrimaryCategory('electronics.laptop')).toBe('laptop');
  expect(extractPrimaryCategory('electronics.desktop')).toBe('desktop');
  expect(extractPrimaryCategory('electronics.monitor')).toBe('monitor');
  expect(extractPrimaryCategory('electronics.keyboard')).toBe('keyboard');
  expect(extractPrimaryCategory('electronics.headphones')).toBe('headphone');
  expect(extractPrimaryCategory('electronics.unknown')).toBe('electronics.unknown'); // No match
});

test('getProductImage prioritizes retailer image', () => {
  const product = { name: 'Test', category: 'electronics.cpu', brand: '', imageUrl: 'https://example.com/image.jpg' };
  const img = getProductImage(product, 'https://retailer.com/img.jpg');
  expect(img.uri).toBe('https://retailer.com/img.jpg');
});

test('getProductImage falls back to product-specific image when no retailer image', () => {
  const product = { name: 'Ryzen 9', category: 'electronics.cpu', brand: 'AMD', imageUrl: null };
  const img = getProductImage(product);
  expect(img.uri).toContain('cpu.jpg'); // CPU placeholder
});

test('getProductImage never uses mouse image for CPUs', () => {
  const product = { name: 'Intel i9', category: 'electronics.cpu', brand: 'Intel', imageUrl: null };
  const img = getProductImage(product);
  expect(img.uri).toContain('cpu.jpg');
  expect(img.uri).not.toContain('mouse.jpg');
});

test('Unknown category falls back to accessories', () => {
  const product = { name: 'Unknown', category: 'unknown', brand: 'None', imageUrl: null };
  const img = getProductImage(product);
  expect(img.uri).toContain('cat-accessories.jpg');
});
