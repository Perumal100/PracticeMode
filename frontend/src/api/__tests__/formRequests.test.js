import { afterEach, describe, expect, it, vi } from 'vitest';
import { requestForm } from '../formRequests.js';

afterEach(() => vi.restoreAllMocks());

describe('requestForm', () => {
  it('sends a link as JSON', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"requestId":"r1"}', { status: 201 }));
    await requestForm({ url: 'https://example.test/form', note: 'Hi' });
    const [, init] = fetch.mock.calls[0];
    expect(JSON.parse(init.body)).toEqual({ url: 'https://example.test/form', note: 'Hi' });
  });

  it('sends a PDF as multipart form data with its link and note', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"requestId":"r1"}', { status: 201 }));
    const file = new File(['%PDF-1.7'], 'claim.pdf', { type: 'application/pdf' });
    await requestForm({ url: 'https://agency.example.gov/claim.pdf', note: '', file });
    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe('/api/form-requests');
    expect(init.body).toBeInstanceOf(FormData);
    expect([init.body.get('file').name, init.body.get('url'), init.body.get('note')]).toEqual(['claim.pdf', 'https://agency.example.gov/claim.pdf', '']);
    expect(init.headers['Content-Type']).toBeUndefined();
  });
});
