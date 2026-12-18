/** Format an already-authorized report without sending it to any new service. */
export type ExportableReport = Record<string, unknown> | string;

type ReportRun = {
  id: string;
  question: string;
  mode: string;
  status: string;
  created_at: string;
  completed_at: string | null;
  report: ExportableReport;
};

const sections = [
  ['executive_summary', 'Executive summary'],
  ['research_scope', 'Research scope'],
  ['methodology', 'Methodology'],
  ['key_findings', 'Key findings'],
  ['evidence_analysis', 'Evidence analysis'],
  ['contradictory_findings', 'Contradictory findings'],
  ['limitations', 'Limitations'],
  ['conclusion', 'Conclusion'],
] as const;

function textValue(value: unknown): string {
  if (typeof value === 'string') return value;
  if (value === null || value === undefined) return '';
  return typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value);
}

/** Keep generated text literal, not raw HTML or executable Markdown links/images. */
function literal(value: unknown): string {
  return textValue(value).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/([\\`*_{}\[\]()#!|])/g, '\\$1');
}

export function reportFilename(id: string, extension: 'md' | 'json' | 'pdf'): string {
  const safeId = id.replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 80) || 'report';
  return `research-${safeId}.${extension}`;
}

export function reportMarkdown(run: ReportRun): string {
  const data = typeof run.report === 'string' ? null : run.report;
  const title = data && typeof data.title === 'string' ? data.title : 'Research report';
  const lines = [
    `# ${literal(title)}`, '', `**Question:** ${literal(run.question)}`,
    `**Mode:** ${literal(run.mode)}`, `**Status:** ${literal(run.status)}`,
    `**Created:** ${literal(run.created_at)}`,
    `**Completed:** ${literal(run.completed_at) || 'Not recorded'}`, '',
  ];
  if (!data) return [...lines, literal(run.report), ''].join('\n');
  for (const [key, heading] of sections) {
    const value = data[key];
    if (value === null || value === undefined || value === '') continue;
    lines.push(`## ${heading}`, '');
    if (Array.isArray(value)) {
      lines.push(...value.map(item => `- ${literal(item)}`));
    } else lines.push(literal(value));
    lines.push('');
  }
  const references = Array.isArray(data.references) ? data.references : [];
  lines.push('## References', '');
  if (!references.length) lines.push('No references were returned.');
  references.forEach((reference, index) => {
    lines.push(`${index + 1}. ${literal(reference)}`, '');
  });
  for (const [key, heading] of [['appendices', 'Appendices'], ['metadata', 'Report metadata']] as const) {
    if (data[key] !== undefined && data[key] !== null) {
      lines.push('', `## ${heading}`, '', literal(data[key]), '');
    }
  }
  return lines.join('\n').trimEnd() + '\n';
}

export function reportJson(run: ReportRun): string {
  return JSON.stringify({
    id: run.id, question: run.question, mode: run.mode, status: run.status,
    created_at: run.created_at, completed_at: run.completed_at, report: run.report,
  }, null, 2) + '\n';
}

export function downloadReport(run: ReportRun, format: 'md' | 'json'): void {
  const content = format === 'md' ? reportMarkdown(run) : reportJson(run);
  const blob = new Blob([content], {type: format === 'md' ? 'text/markdown;charset=utf-8' : 'application/json;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = reportFilename(run.id, format);
  document.body.appendChild(anchor);
  try { anchor.click(); } finally {
    anchor.remove();
    // Allow browsers time to consume the object URL before revocation.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

/** Print the report in an isolated same-browser document using only text nodes. */
export function printReport(run: ReportRun): boolean {
  const popup = window.open('', '_blank');
  if (!popup) return false;
  popup.opener = null;
  const doc = popup.document;
  doc.title = reportFilename(run.id, 'pdf');
  const style = doc.createElement('style');
  style.textContent = '@page{size:A4;margin:18mm}body{font:12pt/1.55 system-ui,sans-serif;color:#111;background:white;margin:24px}pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}@media print{body{margin:0}}';
  doc.head.appendChild(style);
  const data = typeof run.report === 'string' ? null : run.report;
  const append = (tag: 'h1' | 'h2' | 'pre', value: unknown) => {
    const element = doc.createElement(tag);
    element.textContent = textValue(value);
    doc.body.appendChild(element);
  };
  append('h1', data && typeof data.title === 'string' ? data.title : 'Research report');
  append('pre', `Question: ${run.question}\nMode: ${run.mode}\nStatus: ${run.status}\nCreated: ${run.created_at}\nCompleted: ${run.completed_at ?? 'Not recorded'}`);
  if (data) {
    for (const [key, heading] of sections) {
      if (data[key] === undefined || data[key] === null || data[key] === '') continue;
      append('h2', heading);
      append('pre', Array.isArray(data[key]) ? (data[key] as unknown[]).map(item => `• ${textValue(item)}`).join('\n') : data[key]);
    }
    append('h2', 'References');
    append('pre', Array.isArray(data.references) && data.references.length > 0
      ? data.references.map((reference, i) => `${i + 1}. ${textValue(reference)}`).join('\n\n')
      : 'No references were returned.');
    for (const [key, heading] of [['appendices', 'Appendices'], ['metadata', 'Report metadata']] as const) {
      if (data[key] !== undefined && data[key] !== null) {
        append('h2', heading);
        append('pre', data[key]);
      }
    }
  } else append('pre', run.report);
  popup.focus();
  popup.print();
  return true;
}
