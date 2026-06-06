import { test, expect } from '@playwright/test'

test.describe('Unauthenticated smoke tests', () => {
  test('root redirect — GET / redirects to /connect', async ({ page }) => {
    await page.goto('/')
    await page.waitForURL('**/connect', { timeout: 10000 })
    expect(page.url()).toContain('/connect')
  })

  test('connect page loads — /connect renders Connect button and no 500 error', async ({ page }) => {
    await page.goto('/connect')
    expect(page.url()).toContain('/connect')

    const heading = page.locator('h1')
    await expect(heading).toContainText('Health Dashboard', { ignoreCase: true })

    const connectButton = page.locator('a[href="/api/auth/google/start"]')
    await expect(connectButton).toBeVisible()
    await expect(connectButton).toContainText(/Connect|Sign in/i)
  })

  test('privacy page loads — /privacy renders without error and contains "privacy" text', async ({ page }) => {
    await page.goto('/privacy')
    expect(page.url()).toContain('/privacy')

    const privacyHeading = page.locator('h1')
    await expect(privacyHeading).toContainText('Privacy Policy', { ignoreCase: true })

    const mainContent = page.locator('text=We collect health and fitness data')
    await expect(mainContent).toBeVisible({ timeout: 5000 })
  })

  test('privacy page linked from connect — /connect has visible link to /privacy', async ({ page }) => {
    await page.goto('/connect')

    const privacyLink = page.locator('a[href="/privacy"]')
    await expect(privacyLink).toBeVisible()
    await expect(privacyLink).toContainText('Privacy')

    await privacyLink.click()
    await page.waitForURL('**/privacy', { timeout: 10000 })
    expect(page.url()).toContain('/privacy')
  })

  test('OAuth start redirect — clicking Connect button triggers redirect to accounts.google.com', async ({ page }) => {
    await page.goto('/connect')

    const connectButton = page.locator('a[href="/api/auth/google/start"]')
    await expect(connectButton).toBeVisible()

    // waitForURL resolves when Google's auth page loads; .catch keeps the test from hard-failing on timeout
    const navigationPromise = page.waitForURL(/accounts\.google\.com/, { timeout: 10000 }).catch(() => null)
    await connectButton.click()
    await navigationPromise

    expect(page.url()).toContain('accounts.google.com')
  })

  test('404 handling — /nonexistent-page-xyz serves the SPA without a server error', async ({ page }) => {
    const response = await page.goto('/nonexistent-page-xyz', { waitUntil: 'networkidle' })

    // SPA serves index.html for all routes — expect 200 (not 500)
    expect(response?.status()).not.toBe(500)
    expect(response?.status()).not.toBe(502)
    // Page title confirms our app loaded (not HF's error page)
    await expect(page).toHaveTitle('Health Dashboard')
  })
})
