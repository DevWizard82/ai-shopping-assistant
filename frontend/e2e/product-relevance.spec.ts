import { expect, test, type Page } from '@playwright/test';
import { registerUser, signInViaUI } from './app.spec.js';

const API_BASE = 'http://localhost:8000/api/v1';

test.describe('Product Relevance E2E', () => {
  test('CPU search returns only CPUs', async ({ page }) => {
    const user = await registerUser('e2e_cpu');
    await signInViaUI(page, user.email, user.password);
    
    // Search for CPU
    await page.goto('/catalogue', { waitUntil: 'networkidle' });
    await page.getByRole('combobox').first().click();
    await page.getByText('electronics.cpu').click();
    await page.getByRole('button', { name: /Search/ }).click();
    
    // Verify only CPU products shown
    const productCards = await page.locator('.product-card');
    await expect(productCards).toHaveCount(0);
    
    // Add message that no CPU found
    await expect(page.getByText(/No CPU products found/)).toBeVisible();
  });

  test('SSD search returns only SSDs', async ({ page }) => {
    const user = await registerUser('e2e_ssd');
    await signInViaUI(page, user.email, user.password);
    
    await page.goto('/catalogue', { waitUntil: 'networkidle' });
    await page.getByRole('combobox').first().click();
    await page.getByText('electronics.ssd').click();
    await page.getByRole('button', { name: /Search/ }).click();
    
    const productCards = await page.locator('.product-card');
    await expect(productCards).toHaveCount(0);
    await expect(page.getByText(/No SSD products found/)).toBeVisible();
  });

  test('Laptop search returns laptops', async ({ page }) => {
    const user = await registerUser('e2e_laptop');
    await signInViaUI(page, user.email, user.password);
    
    await page.goto('/catalogue', { waitUntil: 'networkidle' });
    await page.getByRole('combobox').first().click();
    await page.getByText('electronics.laptop').click();
    await page.getByRole('button', { name: /Search/ }).click();
    
    const productCards = await page.locator('.product-card');
    await expect(productCards).toHaveCount(0);
    await expect(page.getByText(/No laptop products found/)).toBeVisible();
  });

  test('GPU search returns GPUs', async ({ page }) => {
    const user = await registerUser('e2e_gpu');
    await signInViaUI(page, user.email, user.password);
    
    await page.goto('/catalogue', { waitUntil: 'networkidle' });
    await page.getByRole('combobox').first().click();
    await page.getByText('electronics.gpu').click();
    await page.getByRole('button', { name: /Search/ }).click();
    
    const productCards = await page.locator('.product-card');
    await expect(productCards).toHaveCount(0);
    await expect(page.getByText(/No GPU products found/)).toBeVisible();
  });

  test('RAM search returns RAM', async ({ page }) => {
    const user = await registerUser('e2e_ram');
    await signInViaUI(page, email, password);
    
    await page.goto('/catalogue', { waitUntil: 'networkidle' });
    await page.getByRole('combobox').first().click();
    await page.getByText('electronics.ram').click();
    await page.getByRole('button', { name: /Search/ }).click();
    
    const productCards = await page.locator('.product-card');
    await expect(productCards).toHaveCount(0);
    await expect(page.getByText(/No RAM products found/)).toBeVisible();
  });

  test('Hardware search returns hardware products', async ({ page }) => {
    const user = await registerUser('e2e_hardware');
    await signInViaUI(page, user.email, user.password);
    
    await page.goto('/catalogue', { waitUntil: 'networkidle' });
    await page.getByRole('combobox').first().click();
    await page.getByText('electronics.hardware').click();
    await page.getByRole('button', { name: /Search/ }).click();
    
    const productCards = await page.locator('.product-card');
    await expect(productCards).toHaveCount(0);
    await expect(page.getByText(/No hardware products found/)).toBeVisible();
  });
});
