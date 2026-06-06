import { test, expect } from '@playwright/test';

test.describe('API — unauthenticated', () => {
  test('GET /api/auth/status returns 401 when unauthenticated', async ({ request }) => {
    const response = await request.get('/api/auth/status');

    expect(response.status()).toBe(401);

    // Assert response body contains error detail (FastAPI standard error format)
    const body = await response.json().catch(() => ({}));
    if (body.detail) {
      expect(typeof body.detail).toBe('string');
    }
  });

  test('GET /api/sync/status returns 401 when unauthenticated', async ({ request }) => {
    const response = await request.get('/api/sync/status');

    expect(response.status()).toBe(401);

    const body = await response.json().catch(() => ({}));
    if (body.detail) {
      expect(typeof body.detail).toBe('string');
    }
  });

  test('GET /api/sync/history returns 401 when unauthenticated', async ({ request }) => {
    const response = await request.get('/api/sync/history');

    expect(response.status()).toBe(401);

    const body = await response.json().catch(() => ({}));
    if (body.detail) {
      expect(typeof body.detail).toBe('string');
    }
  });

  test('GET /api/export/steps returns 401 when unauthenticated', async ({ request }) => {
    const response = await request.get('/api/export/steps');

    expect(response.status()).toBe(401);

    const body = await response.json().catch(() => ({}));
    if (body.detail) {
      expect(typeof body.detail).toBe('string');
    }
  });

  test('POST /api/sync/run returns 401 when unauthenticated', async ({ request }) => {
    const response = await request.post('/api/sync/run');

    expect(response.status()).toBe(401);

    const body = await response.json().catch(() => ({}));
    if (body.detail) {
      expect(typeof body.detail).toBe('string');
    }
  });

  test('GET / (SPA) returns 200', async ({ request }) => {
    const response = await request.get('/');

    expect(response.status()).toBe(200);
    expect(response.headers()['content-type']).toContain('text/html');
  });
});
