# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: app.spec.ts >> AI Shopping Assistant E2E >> wishlist persists across reload and removal works
- Location: e2e/app.spec.ts:93:3

# Error details

```
Test timeout of 90000ms exceeded.
```

```
Error: locator.click: Test timeout of 90000ms exceeded.
Call log:
  - waiting for getByRole('button', { name: /Add to list/i }).first()

```

# Page snapshot

```yaml
- generic [ref=f1e5]:
  - generic [ref=f1e12]:
    - generic [ref=f1e13]:
      - generic [ref=f1e14]:
        - generic [ref=f1e15]: Explore Deals
        - generic [ref=f1e16]: Compare live retail offers, estimate landed costs in MAD, and inspect price & estimate history
      - generic [ref=f1e17]:
        - generic [ref=f1e18] [cursor=pointer]: Search & Filters
        - button "Switch to dark mode" [ref=f1e22] [cursor=pointer]
    - generic [ref=f1e24]:
      - generic [ref=f1e26]:
        - generic [ref=f1e27] [cursor=pointer]: Deals (12)
        - generic [ref=f1e29] [cursor=pointer]: Offers (12)
        - generic [ref=f1e31] [cursor=pointer]: My Estimates
      - textbox "Filter by name, brand, or store..." [ref=f1e40]
    - generic [ref=f1e41]:
      - generic [ref=f1e42]:
        - generic [ref=f1e43]:
          - generic [ref=f1e44]: 12 ITEMS
          - generic [ref=f1e45] [cursor=pointer]: All
          - generic [ref=f1e47] [cursor=pointer]: electronics.hardware
        - generic [ref=f1e49]:
          - generic "List view" [ref=f1e50] [cursor=pointer]
          - generic "Grid view" [ref=f1e52] [cursor=pointer]
      - generic [ref=f1e58]:
        - generic [ref=f1e59] [cursor=pointer]: All brands
        - generic [ref=f1e61] [cursor=pointer]: ASUS
        - generic [ref=f1e63] [cursor=pointer]: Kingston
        - generic [ref=f1e65] [cursor=pointer]: MSI
        - generic [ref=f1e67] [cursor=pointer]: Samsung
        - generic [ref=f1e69] [cursor=pointer]: Team Group
        - generic [ref=f1e71] [cursor=pointer]: Relevance
        - generic [ref=f1e73] [cursor=pointer]: "Price: Low → High"
        - generic [ref=f1e75] [cursor=pointer]: "Price: High → Low"
      - generic [ref=f1e77]:
        - textbox "Min price (MAD)" [ref=f1e81]
        - textbox "Max price (MAD)" [ref=f1e85]
      - generic [ref=f1e86]:
        - generic [ref=f1e87]:
          - generic [ref=f1e88]:
            - generic [ref=f1e91]: electronics.hardware
            - generic "Save to list" [ref=f1e93] [cursor=pointer]
          - generic [ref=f1e96]:
            - generic [ref=f1e97]: Samsung
            - generic [ref=f1e98]: SSD 990 EVO M.2 PCIe NVMe 1TB
            - generic [ref=f1e99]:
              - generic [ref=f1e100]: 1,099 MAD
              - generic [ref=f1e101]: 1 store
          - generic [ref=f1e102]: Compare & MAD cost
        - generic [ref=f1e105]:
          - generic [ref=f1e106]:
            - generic [ref=f1e109]: electronics.hardware
            - generic "Save to list" [ref=f1e111] [cursor=pointer]
          - generic [ref=f1e114]:
            - generic [ref=f1e115]: Samsung
            - generic [ref=f1e116]: SSD 990 PRO M.2 PCIe NVMe 1TB avec dissipateur
            - generic [ref=f1e117]:
              - generic [ref=f1e118]: 1,549 MAD
              - generic [ref=f1e119]: 1 store
          - generic [ref=f1e120]: Compare & MAD cost
        - generic [ref=f1e123]:
          - generic [ref=f1e124]:
            - generic [ref=f1e127]: electronics.hardware
            - generic "Save to list" [ref=f1e129] [cursor=pointer]
          - generic [ref=f1e132]:
            - generic [ref=f1e133]: Kingston
            - generic [ref=f1e134]: SSD NV2 1TB M.2 NVMe
            - generic [ref=f1e135]:
              - generic [ref=f1e136]: 749 MAD
              - generic [ref=f1e137]: 1 store
          - generic [ref=f1e138]: Compare & MAD cost
        - generic [ref=f1e141]:
          - generic [ref=f1e142]:
            - generic [ref=f1e145]: electronics.hardware
            - generic "Save to list" [ref=f1e147] [cursor=pointer]
          - generic [ref=f1e150]:
            - generic [ref=f1e151]: ASUS
            - generic [ref=f1e152]: GeForce RTX 4060 Dual OC Edition 8Go GDDR6
            - generic [ref=f1e153]:
              - generic [ref=f1e154]: 4,299 MAD
              - generic [ref=f1e155]: 1 store
          - generic [ref=f1e156]: Compare & MAD cost
        - generic [ref=f1e159]:
          - generic [ref=f1e160]:
            - generic [ref=f1e163]: electronics.hardware
            - generic "Save to list" [ref=f1e165] [cursor=pointer]
          - generic [ref=f1e168]:
            - generic [ref=f1e169]: ASUS
            - generic [ref=f1e170]: TUF Gaming GeForce RTX 4060 Ti OC Edition 8Go GDDR6
            - generic [ref=f1e171]:
              - generic [ref=f1e172]: 6,890 MAD
              - generic [ref=f1e173]: 1 store
          - generic [ref=f1e174]: Compare & MAD cost
        - generic [ref=f1e177]:
          - generic [ref=f1e178]:
            - generic [ref=f1e181]: electronics.hardware
            - generic "Save to list" [ref=f1e183] [cursor=pointer]
          - generic [ref=f1e186]:
            - generic [ref=f1e187]: MSI
            - generic [ref=f1e188]: GeForce RTX 4060 Ti GAMING X TRIO 8Go GDDR6
            - generic [ref=f1e189]:
              - generic [ref=f1e190]: 6,990 MAD
              - generic [ref=f1e191]: 1 store
          - generic [ref=f1e192]: Compare & MAD cost
        - generic [ref=f1e195]:
          - generic [ref=f1e196]:
            - generic [ref=f1e199]: electronics.hardware
            - generic "Save to list" [ref=f1e201] [cursor=pointer]
          - generic [ref=f1e204]:
            - generic [ref=f1e205]: MSI
            - generic [ref=f1e206]: GeForce RTX 4060 Ti GAMING X 8Go GDDR6
            - generic [ref=f1e207]:
              - generic [ref=f1e208]: 6,699 MAD
              - generic [ref=f1e209]: 1 store
          - generic [ref=f1e210]: Compare & MAD cost
        - generic [ref=f1e213]:
          - generic [ref=f1e214]:
            - generic [ref=f1e217]: electronics.hardware
            - generic "Save to list" [ref=f1e219] [cursor=pointer]
          - generic [ref=f1e222]:
            - generic [ref=f1e223]: Samsung
            - generic [ref=f1e224]: SSD 980 M.2 PCIe NVMe 1TB
            - generic [ref=f1e225]:
              - generic [ref=f1e226]: 1,099 MAD
              - generic [ref=f1e227]: 1 store
          - generic [ref=f1e228]: Compare & MAD cost
        - generic [ref=f1e231]:
          - generic [ref=f1e232]:
            - generic [ref=f1e235]: electronics.hardware
            - generic "Save to list" [ref=f1e237] [cursor=pointer]
          - generic [ref=f1e240]:
            - generic [ref=f1e241]: Samsung
            - generic [ref=f1e242]: SSD 980 PRO M.2 PCIe NVMe 1TB
            - generic [ref=f1e243]:
              - generic [ref=f1e244]: 1,399 MAD
              - generic [ref=f1e245]: 1 store
          - generic [ref=f1e246]: Compare & MAD cost
        - generic [ref=f1e249]:
          - generic [ref=f1e250]:
            - generic [ref=f1e253]: electronics.hardware
            - generic "Save to list" [ref=f1e255] [cursor=pointer]
          - generic [ref=f1e258]:
            - generic [ref=f1e259]: Team Group
            - generic [ref=f1e260]: TeamGroup MP33 PRO M.2 PCIe NVMe 1TB
            - generic [ref=f1e261]:
              - generic [ref=f1e262]: 1,799 MAD
              - generic [ref=f1e263]: 1 store
          - generic [ref=f1e264]: Compare & MAD cost
        - generic [ref=f1e267]:
          - generic [ref=f1e268]:
            - generic [ref=f1e271]: electronics.hardware
            - generic "Save to list" [ref=f1e273] [cursor=pointer]
          - generic [ref=f1e276]:
            - generic [ref=f1e277]: Kingston
            - generic [ref=f1e278]: SSD NV3 1TB M.2 NVMe
            - generic [ref=f1e279]:
              - generic [ref=f1e280]: 1,899 MAD
              - generic [ref=f1e281]: 1 store
          - generic [ref=f1e282]: Compare & MAD cost
        - generic [ref=f1e285]:
          - generic [ref=f1e286]:
            - generic [ref=f1e289]: electronics.hardware
            - generic "Save to list" [ref=f1e291] [cursor=pointer]
          - generic [ref=f1e294]:
            - generic [ref=f1e295]: Samsung
            - generic [ref=f1e296]: SSD 990 PRO M.2 PCIe NVMe 1TB
            - generic [ref=f1e297]:
              - generic [ref=f1e298]: 3,199 MAD
              - generic [ref=f1e299]: 1 store
          - generic [ref=f1e300]: Compare & MAD cost
  - navigation "Primary navigation" [ref=f1e303]:
    - generic [ref=f1e304]:
      - link "Home" [ref=f1e305] [cursor=pointer]:
        - /url: /
      - link "Explore" [ref=f1e311] [cursor=pointer]:
        - /url: ""
      - link "Ask AI" [ref=f1e313] [cursor=pointer]:
        - /url: /sessions
      - link "My List" [ref=f1e319] [cursor=pointer]:
        - /url: /wishlist
      - link "Profile" [ref=f1e325] [cursor=pointer]:
        - /url: /account
```

# Test source

```ts
  1   | import { expect, test, type Page } from '@playwright/test';
  2   | 
  3   | const API_BASE = 'http://localhost:8000/api/v1';
  4   | 
  5   | async function registerUser(prefix: string) {
  6   |   const email = `${prefix}_${Date.now()}_${Math.floor(Math.random() * 1000)}@example.com`;
  7   |   const password = 'TestUser2026!';
  8   |   const fullName = 'Playwright Shopper';
  9   |   const res = await fetch(`${API_BASE}/auth/register`, {
  10  |     method: 'POST',
  11  |     headers: { 'Content-Type': 'application/json' },
  12  |     body: JSON.stringify({ email, password, full_name: fullName }),
  13  |   });
  14  |   expect(res.status).toBe(201);
  15  |   return { email, password, fullName };
  16  | }
  17  | 
  18  | async function signInViaUI(page: Page, email: string, password: string) {
  19  |   await page.goto('/sign-in', { waitUntil: 'networkidle' });
  20  |   await page.locator('input').nth(0).fill(email);
  21  |   await page.locator('input').nth(1).fill(password);
  22  |   await page.getByRole('button', { name: /sign in/i }).first().click();
  23  |   await expect(page).toHaveURL(/\/$/);
  24  | }
  25  | 
  26  | test.describe('AI Shopping Assistant E2E', () => {
  27  |   test('authentication survives reload and logout clears session', async ({ page }) => {
  28  |     const consoleErrors: string[] = [];
  29  |     const failedResponses: string[] = [];
  30  |     page.on('console', (msg) => {
  31  |       if (msg.type() === 'error') consoleErrors.push(msg.text());
  32  |     });
  33  |     page.on('response', (res) => {
  34  |       if (res.status() >= 400) failedResponses.push(`${res.status()} ${res.url()}`);
  35  |     });
  36  | 
  37  |     const user = await registerUser('e2e_auth');
  38  |     await signInViaUI(page, user.email, user.password);
  39  | 
  40  |     // Navigate to account & verify authenticated
  41  |     await page.goto('/account', { waitUntil: 'networkidle' });
  42  |     await expect(page.getByText(user.email)).toBeVisible();
  43  | 
  44  |     // Reload and verify session persists
  45  |     await page.reload({ waitUntil: 'networkidle' });
  46  |     await expect(page.getByText(user.email)).toBeVisible();
  47  | 
  48  |     // Navigate to protected pages
  49  |     await page.goto('/wishlist', { waitUntil: 'networkidle' });
  50  |     await expect(page.getByText(/My List/i).first()).toBeVisible();
  51  | 
  52  |     await page.goto('/notifications', { waitUntil: 'networkidle' });
  53  |     await expect(page.getByText(/Deal notifications/i).first()).toBeVisible();
  54  | 
  55  |     // Explicit logout via account page
  56  |     await page.goto('/account', { waitUntil: 'networkidle' });
  57  |     await page.getByRole('button', { name: /sign out/i }).first().click();
  58  |     await expect(page.getByText(/Sign in/i).first()).toBeVisible();
  59  | 
  60  |     // Reload and verify still logged out
  61  |     await page.reload({ waitUntil: 'networkidle' });
  62  |     await page.goto('/wishlist', { waitUntil: 'networkidle' });
  63  |     await expect(page.getByText(/Sign in to save your shopping list/i)).toBeVisible();
  64  | 
  65  |     expect(consoleErrors).toEqual([]);
  66  |     expect(failedResponses).toEqual([]);
  67  |   });
  68  | 
  69  |   test('homepage and catalog display real UltraPC products with working filters', async ({ page }) => {
  70  |     const user = await registerUser('e2e_catalog');
  71  |     await signInViaUI(page, user.email, user.password);
  72  | 
  73  |     // Homepage shows real products (e.g. Samsung SSD or RTX 4060 from UltraPC)
  74  |     await page.goto('/', { waitUntil: 'networkidle' });
  75  |     await expect(page.getByText(/MAD/i).first()).toBeVisible();
  76  |     await expect(page.getByText(/Populate demo market/i)).toHaveCount(0);
  77  | 
  78  |     // Open product detail modal by clicking a product card
  79  |     await page.getByText(/Samsung|Kingston|TeamGroup|ASUS/i).first().click();
  80  |     await expect(page.getByText(/UltraPC/i).first()).toBeVisible();
  81  | 
  82  |     // Catalog search & sort
  83  |     await page.goto('/catalog', { waitUntil: 'networkidle' });
  84  |     const searchInput = page.getByPlaceholder('Filter by name, brand, or store...');
  85  |     await searchInput.fill('990 PRO');
  86  |     await expect(page.getByText(/990 PRO/i).first()).toBeVisible();
  87  | 
  88  |     await searchInput.fill('');
  89  |     await page.getByText('Price: Low → High').click();
  90  |     await expect(page.getByText(/ITEM/i).first()).toBeVisible();
  91  |   });
  92  | 
  93  |   test('wishlist persists across reload and removal works', async ({ page }) => {
  94  |     const user = await registerUser('e2e_wishlist');
  95  |     await signInViaUI(page, user.email, user.password);
  96  | 
  97  |     await page.goto('/catalog', { waitUntil: 'networkidle' });
  98  |     const addBtn = page.getByRole('button', { name: /Add to list/i }).first();
> 99  |     await addBtn.click();
      |                  ^ Error: locator.click: Test timeout of 90000ms exceeded.
  100 |     await expect(page.getByRole('button', { name: /On my list/i }).first()).toBeVisible();
  101 | 
  102 |     await page.goto('/wishlist', { waitUntil: 'networkidle' });
  103 |     await expect(page.getByText(/UltraPC/i).first()).toBeVisible();
  104 | 
  105 |     // Reload wishlist and verify item persists
  106 |     await page.reload({ waitUntil: 'networkidle' });
  107 |     await expect(page.getByText(/UltraPC/i).first()).toBeVisible();
  108 | 
  109 |     // Remove item and verify removal persists after reload
  110 |     await page.getByLabel('Remove from list').first().click();
  111 |     await page.reload({ waitUntil: 'networkidle' });
  112 |     await expect(page.getByLabel('Remove from list')).toHaveCount(0);
  113 |   });
  114 | 
  115 |   test('AI sessions executes live UltraPC 1TB NVMe SSD comparison and persists across reload', async ({ page }) => {
  116 |     const consoleErrors: string[] = [];
  117 |     const failedResponses: string[] = [];
  118 |     page.on('console', (msg) => {
  119 |       if (msg.type() === 'error') consoleErrors.push(msg.text());
  120 |     });
  121 |     page.on('response', (res) => {
  122 |       if (res.status() >= 400) failedResponses.push(`${res.status()} ${res.url()}`);
  123 |     });
  124 | 
  125 |     const user = await registerUser('e2e_agent');
  126 |     await signInViaUI(page, user.email, user.password);
  127 | 
  128 |     await page.goto('/sessions', { waitUntil: 'networkidle' });
  129 |     const prompt =
  130 |       'Find me a 1 TB NVMe SSD. Search UltraPC and compare available products. Show me their actual prices, specifications, product images and direct retailer links. Identify the cheapest option and recommend the best overall value.';
  131 | 
  132 |     const input = page.locator('textarea, input[type="text"]').last();
  133 |     await input.fill(prompt);
  134 |     await page.getByRole('button', { name: /send|run|submit|start|ask/i }).last().click();
  135 | 
  136 |     // Wait for real agent response mentioning MAD and UltraPC
  137 |     await expect(page.getByText(/1,099 MAD|1099 MAD/i).first()).toBeVisible({
  138 |       timeout: 60_000,
  139 |     });
  140 |     await expect(page.getByText(/UltraPC/i).first()).toBeVisible();
  141 | 
  142 |     // Verify product images rendered
  143 |     const imgCount = await page.locator('img').count();
  144 |     expect(imgCount).toBeGreaterThan(0);
  145 | 
  146 |     // Reload and verify conversation and execution history survive
  147 |     await page.reload({ waitUntil: 'networkidle' });
  148 |     await expect(page.getByText(/1 TB NVMe SSD/i).first()).toBeVisible();
  149 |     await expect(page.getByText(/MAD/i).first()).toBeVisible();
  150 | 
  151 |     expect(consoleErrors).toEqual([]);
  152 |     expect(failedResponses).toEqual([]);
  153 |   });
  154 | });
  155 | 
```