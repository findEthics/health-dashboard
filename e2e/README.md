# Health Dashboard E2E Tests

End-to-end tests for the Health Dashboard using Playwright.

## Setup and Running Tests

```bash
cd e2e
npm install
npx playwright test
```

## Available Scripts

- `npm test` — Run all tests (Chromium and Firefox)
- `npm run test:ui` — Run tests with Playwright UI mode
- `npm run test:debug` — Run tests in debug mode
- `npm run test:chromium` — Run tests in Chromium only
- `npm run test:firefox` — Run tests in Firefox only

## Configuration

Tests are configured to run against: `https://findethics-health-dashboard.hf.space`

- Timeout: 30 seconds
- Screenshot on failure: enabled
- Browsers: Chromium and Firefox
- CI: no retries; local: 1 retry

See `playwright.config.ts` for full configuration details.
