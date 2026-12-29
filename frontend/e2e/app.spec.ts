import { expect, test, type Page } from '@playwright/test';

const API_BASE = 'http://localhost:8000/api/v1';

async function registerUser(prefix: string) {
  const email = `${prefix}_${Date.now()}_${Math.floor(Math.random() * 1000)}@example.com`;
  const password = 'TestUser2026!';
  const fullName = 'Playwright Shopper';
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, full_name: fullName }),
  });
  expect(res.status).toBe(201);
  return { email, password, fullName };
}

async function signInViaUI(page: Page, email: string, password: string) {
  await page.goto('/sign-in', { waitUntil: 'networkidle' });
  await page.locator('input').nth(0).fill(email);
  await page.locator('input').nth(1).fill(password);
  await page.getByRole('button', { name: /sign in/i }).first().click();
  await expect(page).toHaveURL(/\/$/);
}

test.describe('AI Shopping Assistant E2E', () => {
  test('authentication survives reload and logout clears session', async ({ page }) => {
    const consoleErrors: string[] = [];
    const failedResponses: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('response', (res) => {
      if (res.status() >= 400) failedResponses.push(`${res.status()} ${res.url()}`);
    });

    const user = await registerUser('e2e_auth');
    await signInViaUI(page, user.email, user.password);

    // Navigate to account & verify authenticated
    await page.goto('/account', { waitUntil: 'networkidle' });
    await expect(page.getByText(user.email)).toBeVisible();

    // Reload and verify session persists
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.getByText(user.email)).toBeVisible();

    // Navigate to protected pages
    await page.goto('/wishlist', { waitUntil: 'networkidle' });
    await expect(page.getByText(/My List/i).first()).toBeVisible();

    await page.goto('/notifications', { waitUntil: 'networkidle' });
    await expect(page.getByText(/Deal notifications/i).first()).toBeVisible();

    // Explicit logout via account page
    await page.goto('/account', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: /sign out/i }).first().click();
    await expect(page.getByText(/Sign in/i).first()).toBeVisible();

    // Reload and verify still logged out
    await page.reload({ waitUntil: 'networkidle' });
    await page.goto('/wishlist', { waitUntil: 'networkidle' });
    await expect(page.getByText(/Sign in to save your shopping list/i)).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(failedResponses).toEqual([]);
  });

  test('homepage and catalog display real UltraPC products with working filters', async ({ page }) => {
    const user = await registerUser('e2e_catalog');
    await signInViaUI(page, user.email, user.password);

    // Homepage shows real products (e.g. Samsung SSD or RTX 4060 from UltraPC)
    await page.goto('/', { waitUntil: 'networkidle' });
    await expect(page.getByText(/MAD/i).first()).toBeVisible();
    await expect(page.getByText(/Populate demo market/i)).toHaveCount(0);

    // Open product detail modal by clicking a product card
    await page.getByText(/Samsung|Kingston|TeamGroup|ASUS/i).first().click();
    await expect(page.getByText(/UltraPC/i).first()).toBeVisible();

    // Catalog search & sort
    await page.goto('/catalog', { waitUntil: 'networkidle' });
    const searchInput = page.getByPlaceholder('Filter by name, brand, or store...');
    await searchInput.fill('990 PRO');
    await expect(page.getByText(/990 PRO/i).first()).toBeVisible();

    await searchInput.fill('');
    await page.getByText('Price: Low → High').click();
    await expect(page.getByText(/ITEM/i).first()).toBeVisible();
  });

  test('wishlist persists across reload and removal works', async ({ page }) => {
    const user = await registerUser('e2e_wishlist');
    await signInViaUI(page, user.email, user.password);

    await page.goto('/catalog', { waitUntil: 'networkidle' });
    const addBtn = page.getByRole('button', { name: /Add to list/i }).first();
    await addBtn.click();
    await expect(page.getByRole('button', { name: /On my list/i }).first()).toBeVisible();

    await page.goto('/wishlist', { waitUntil: 'networkidle' });
    await expect(page.getByText(/UltraPC/i).first()).toBeVisible();

    // Reload wishlist and verify item persists
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.getByText(/UltraPC/i).first()).toBeVisible();

    // Remove item and verify removal persists after reload
    await page.getByLabel('Remove from list').first().click();
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.getByLabel('Remove from list')).toHaveCount(0);
  });

  test('AI sessions executes live UltraPC 1TB NVMe SSD comparison and persists across reload', async ({ page }) => {
    const consoleErrors: string[] = [];
    const failedResponses: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('response', (res) => {
      if (res.status() >= 400) failedResponses.push(`${res.status()} ${res.url()}`);
    });

    const user = await registerUser('e2e_agent');
    await signInViaUI(page, user.email, user.password);

    await page.goto('/sessions', { waitUntil: 'networkidle' });
    const prompt =
      'Find me a 1 TB NVMe SSD. Search UltraPC and compare available products. Show me their actual prices, specifications, product images and direct retailer links. Identify the cheapest option and recommend the best overall value.';

    const input = page.locator('textarea, input[type="text"]').last();
    await input.fill(prompt);
    await page.getByRole('button', { name: /send|run|submit|start|ask/i }).last().click();

    // Wait for real agent response mentioning MAD and UltraPC
    await expect(page.getByText(/1,099 MAD|1099 MAD/i).first()).toBeVisible({
      timeout: 60_000,
    });
    await expect(page.getByText(/UltraPC/i).first()).toBeVisible();

    // Verify product images rendered
    const imgCount = await page.locator('img').count();
    expect(imgCount).toBeGreaterThan(0);

    // Reload and verify conversation and execution history survive
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.getByText(/1 TB NVMe SSD/i).first()).toBeVisible();
    await expect(page.getByText(/MAD/i).first()).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(failedResponses).toEqual([]);
  });
});
