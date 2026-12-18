import { describe, expect, it, vi } from 'vitest';
import { printReport, reportFilename, reportJson, reportMarkdown } from '../lib/report-export';

const run = {
  id: 'run-123',
  question: 'What was verified?',
  mode: 'deep',
  status: 'partial',
  created_at: '2026-12-18T00:00:00Z',
  completed_at: null,
  report: {
    title: 'Evidence report',
    executive_summary: 'A qualified finding.',
    key_findings: ['Supported claim [1]'],
    references: [{ title: 'Source', url: 'https://example.org/paper', doi: '10.1/test' }],
    limitations: ['Evidence gap'],
    metadata: { model: 'example' },
  },
};

describe('report exports', () => {
  it('includes status, qualifying limitations, findings, and full reference details', () => {
    const markdown = reportMarkdown(run);
    expect(markdown).toContain('**Status:** partial');
    expect(markdown).toContain('Evidence gap');
    expect(markdown).toContain('Supported claim');
    expect(markdown).toContain('https://example.org/paper');
    expect(markdown).toContain('10.1/test');
    expect(markdown).toContain('Not recorded');
    expect(markdown).toContain('example');
  });
  it('preserves the complete report and run status verbatim in JSON', () => {
    expect(JSON.parse(reportJson(run))).toEqual(run);
  });
  it('escapes embedded markup and link syntax in Markdown', () => {
    const value = reportMarkdown({ ...run, report: { title: '<script>alert(1)</script>', executive_summary: '![x](file:///etc/passwd)' } });
    expect(value).not.toContain('<script>');
    expect(value).not.toContain('![x](');
    expect(value).toContain('&lt;script&gt;');
  });
  it('supports legacy string reports and sparse reports', () => {
    expect(reportMarkdown({ ...run, report: 'Legacy report' })).toContain('Legacy report');
    expect(reportMarkdown({ ...run, report: {} })).toContain('No references were returned.');
  });
  it('prints untrusted report text as text nodes only, without fetching resources', () => {
    const items: Array<{ tag: string; textContent: string }> = [];
    const print = vi.fn();
    const document = {
      title: '',
      createElement: (tag: string) => ({ tag, textContent: '' }),
      head: { appendChild: vi.fn() },
      body: { appendChild: (element: { tag: string; textContent: string }) => items.push(element) },
    };
    const popup = { document, opener: {}, focus: vi.fn(), print };
    vi.stubGlobal('window', { open: () => popup });
    try {
      const payload = '<img src="file:///etc/passwd" onerror="alert(1)">';
      expect(printReport({ ...run, report: { executive_summary: payload } })).toBe(true);
      expect(items.some(item => item.tag === 'pre' && item.textContent === payload)).toBe(true);
      expect(items.map(item => item.tag)).not.toContain('img');
      expect(popup.opener).toBeNull();
      expect(print).toHaveBeenCalledOnce();
    } finally {
      vi.unstubAllGlobals();
    }
  });
  it('uses only safe filename characters and handles an empty identifier', () => {
    expect(reportFilename('../run\n"123', 'md')).toBe('research-run123.md');
    expect(reportFilename('!!!', 'json')).toBe('research-report.json');
  });
});
