// Importing a PDF form. The API is a test double.
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, apiRequest } from '../../../api/client.js';
import ImportPdf from '../ImportPdf.jsx';

const pdf = (name = 'w9.pdf', size = 1000) => {
  const file = new File(['%PDF-1.7'], name, { type: name.endsWith('.pdf') ? 'application/pdf' : 'text/plain' });
  Object.defineProperty(file, 'size', { value: size });
  return file;
};
const imported = {
  id: 'f9', title: 'Form W-9 (Rev. March 2024)',
  import_report: {
    method: 'fillable', pages: 6, questions: 17, xfa: true, labelSources: { xfa: 16, nearby: 1 },
    unlabelled: 0, skipped: [{ name: 'sig', reason: 'signature' }], skippedCount: 1,
  },
};

function setup(importPdfForm = vi.fn().mockResolvedValue(imported)) {
  const onOpen = vi.fn();
  render(<ImportPdf onOpen={onOpen} api={{ importPdfForm }} />);
  return { importPdfForm, onOpen };
}

function fill({ file = pdf(), link = 'https://www.irs.gov/pub/irs-pdf/fw9.pdf' } = {}) {
  fireEvent.change(screen.getByLabelText('PDF form'), { target: { files: [file] } });
  fireEvent.change(screen.getByLabelText('Link to the official form'), { target: { value: link } });
}

afterEach(() => vi.restoreAllMocks());

describe('Import a PDF form', () => {
  it('imports the PDF and reports how its questions were read', async () => {
    const { importPdfForm, onOpen } = setup();
    fill();
    fireEvent.change(screen.getByLabelText(/Categories/), { target: { value: 'Tax, Employment' } });
    fireEvent.click(screen.getByRole('button', { name: 'Import PDF' }));
    expect(await screen.findByText('Form W-9 (Rev. March 2024) is ready for review')).toBeVisible();
    expect(importPdfForm).toHaveBeenCalledWith(expect.objectContaining({
      sourceUrl: 'https://www.irs.gov/pub/irs-pdf/fw9.pdf', title: '', categories: 'Tax, Employment',
    }));
    expect(screen.getByText(/17 questions read from 6 pages, from its fillable fields/)).toBeVisible();
    expect(screen.getByText(/printed captions/)).toBeVisible();
    expect(screen.getByText(/1 field was left out \(signature\)/)).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Open in review' }));
    expect(onOpen).toHaveBeenCalledWith('f9');
  });

  it('warns when the questions came from the page layout or have no label', async () => {
    setup(vi.fn().mockResolvedValue({ ...imported, import_report: { ...imported.import_report, method: 'layout', xfa: false, unlabelled: 2 } }));
    fill();
    fireEvent.click(screen.getByRole('button', { name: 'Import PDF' }));
    expect(await screen.findByText(/no fillable fields. Check every question carefully/)).toBeVisible();
    expect(screen.getByText(/2 questions have no label in the PDF/)).toBeVisible();
  });

  it('needs a PDF and a link before importing, and explains what is wrong', () => {
    const { importPdfForm } = setup();
    expect(screen.getByRole('button', { name: 'Import PDF' })).toBeDisabled();
    fill({ file: pdf('notes.txt'), link: 'irs.gov' });
    expect(screen.getByText('Choose a PDF file.')).toBeVisible();
    expect(screen.getByText(/Enter a full link/)).toBeVisible();
    fill({ file: pdf('big.pdf', 5 * 1024 * 1024) });
    expect(screen.getByText('This PDF is larger than 4 MB.')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Import PDF' })).toBeDisabled();
    expect(importPdfForm).not.toHaveBeenCalled();
  });

  it('shows why a PDF could not be read', async () => {
    setup(vi.fn().mockRejectedValue(new ApiError(422, 'SCANNED_PDF', 'This PDF is a scanned image, so it has no fillable fields or text to read.')));
    fill();
    fireEvent.click(screen.getByRole('button', { name: 'Import PDF' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('scanned image');
  });
});

describe('apiRequest with a file', () => {
  it('sends FormData as it is, with the CSRF token and without a JSON content type', async () => {
    document.cookie = 'csrftoken=abc';
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"id":"f9"}', { status: 201 }));
    const body = new FormData();
    body.append('file', pdf());
    await apiRequest('/api/review/forms/pdf', { method: 'POST', body });
    const [, init] = fetchMock.mock.calls[0];
    expect(init.body).toBe(body);
    expect(init.headers['Content-Type']).toBeUndefined();
    expect(init.headers['X-CSRFToken']).toBe('abc');
  });
});
