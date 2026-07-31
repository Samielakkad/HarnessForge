import { expect, test } from '@playwright/test'

test('runs and inspects the deterministic fixture', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Home' })).toBeVisible()
  await page.getByRole('button', { name: 'Try the sample No setup needed' }).click()

  await expect(page).toHaveURL(/\/runs\/[0-9a-f-]+$/)
  await expect(page.locator('.status', { hasText: 'completed' }).first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Checks' })).toBeVisible()
  await expect(page.getByText('PASS', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: /Download the final patch/ })).toBeVisible()

  await page.getByRole('button', { name: 'Prepare contribution' }).click()
  await expect(page.getByText('Prepared locally. No branch or pull request was created remotely.')).toBeVisible()

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
  expect(overflow).toBe(false)
})

test('mobile navigation exposes primary workflows without horizontal overflow', async ({ page }, testInfo) => {
  test.skip(!testInfo.project.name.startsWith('mobile'), 'mobile-only layout assertion')
  await page.goto('/')
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await expect(page.getByRole('link', { name: 'Experiments' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Evaluations' })).toBeVisible()

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
  expect(overflow).toBe(false)
})
