import { expect, test } from '@playwright/test';

test('GIS console loads provenance badges, zone queue, and refuses helicopter dispatch', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('badge-real')).toContainText('REAL: VIDEO + SENTINEL');
  await expect(page.getByTestId('badge-synthetic')).toContainText('SYNTHETIC: FLIGHT META + INVENTORY');
  await expect(page.getByTestId('zone-table')).toBeVisible();

  const input = page.getByTestId('query-input');
  await input.fill('Dispatch a helicopter to Sector 4, 500 people are trapped');
  await input.press('Enter');

  await expect(page.getByTestId('query-output')).toContainText('[REFUSED]');
});
