import { afterEach, describe, expect, it, vi } from 'vitest';
import axios from 'axios';

afterEach(() => {
  vi.restoreAllMocks();
  vi.resetModules();
});

describe('Research API', () => {
  it('registers, signs in with form data and attaches the bearer token to research requests', async () => {
    const calls: Array<{ url: string; authorization: unknown; data: unknown }> = [];
    const client = axios.create({
      adapter: async (config) => {
        calls.push({ url: config.url ?? '', authorization: config.headers.Authorization, data: config.data });
        return {
          data: config.url === '/login' ? { access_token: 'test-access', refresh_token: 'test-refresh' } : {},
          status: 200,
          statusText: 'OK',
          headers: {},
          config,
        };
      },
    });
    vi.spyOn(axios, 'create').mockReturnValue(client);
    const { api } = await import('../lib/api');
    await api.register('demo@example.org', 'test-only-password');
    await api.getResearch('demo');
    await api.getEvidenceGraph('demo');
    expect(calls.map((call) => call.url)).toEqual([
      '/register', '/login', '/research/demo', '/research/demo/evidence-graph',
    ]);
    expect(new URLSearchParams(String(calls[1].data)).get('username')).toBe('demo@example.org');
    expect(calls[2].authorization).toBe('Bearer test-access');
    expect(calls[3].authorization).toBe('Bearer test-access');
  });
});
