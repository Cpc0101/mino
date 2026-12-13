import { test, expect } from '@playwright/test';

test('SHOP-ENTRY', async ({ page }, info) => {
  const target = new URL('/workspace?panel=makershop', process.env.BASE_URL);
  const response = await page.goto(target.href, { waitUntil: 'domcontentloaded' });
  expect(response?.ok()).toBeTruthy();
  await expect(page.locator('section.maker-shop-catalog-bestsellers')).toBeVisible({ timeout: 15000 });
  const actual = new URL(page.url());
  await info.attach('entry', { body: JSON.stringify({ path: actual.pathname, panel: actual.searchParams.get('panel') }), contentType: 'application/json' });
  expect(actual.origin).toBe(target.origin);
  expect(actual.searchParams.get('panel')).toBe('makershop');
});
