// US-24: a learner reports a problem with a practice form and sees the reviewer's answer. The API is a test double.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import FormReports from '../FormReports.jsx';

const form = { id: 'f1', title: 'Fictional housing application', status: 'APPROVED', fields: [{ id: 'name', position: 1, label: 'Full name' }] };
const report = (overrides = {}) => ({
  id: 'r1', formId: 'f1', formTitle: form.title, fieldLabel: 'Full name', description: 'Asks for a middle name.', status: 'OPEN',
  response: '', resolvedBy: null, createdAt: '2026-12-01T10:00:00Z', updatedAt: '2026-12-01T10:00:00Z', ...overrides,
});

describe('FormReports', () => {
  it('sends a report about one question and lists it', async () => {
    const api = {
      listMyFormReports: vi.fn().mockResolvedValueOnce([]).mockResolvedValue([report()]),
      createFormReport: vi.fn().mockResolvedValue(report()),
    };
    render(<FormReports form={form} api={api} />);
    fireEvent.click(screen.getByRole('button', { name: 'Report a problem' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('Which question?'), { target: { value: 'name' } });
    fireEvent.change(within(dialog).getByLabelText('What is wrong?'), { target: { value: ' Asks for a middle name. ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Send report' }));
    await waitFor(() => expect(api.createFormReport).toHaveBeenCalledWith({ formId: 'f1', fieldId: 'name', description: 'Asks for a middle name.' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Report sent');
    expect(await screen.findByText('Asks for a middle name.')).toBeVisible();
    expect(screen.getByText('Waiting for a reviewer')).toBeVisible();
  });

  it('shows only this form’s reports with the reviewer’s status and note, and no status controls', async () => {
    const api = {
      listMyFormReports: vi.fn().mockResolvedValue([
        report({ status: 'INVESTIGATING', response: 'Checking the real form.', updatedAt: '2026-12-01T11:00:00Z' }),
        report({ id: 'r2', formId: 'other', description: 'Another form.' }),
      ]),
    };
    render(<FormReports form={form} api={api} />);
    expect(await screen.findByText('Being investigated')).toBeVisible();
    expect(screen.getByText(/Checking the real form\./)).toBeVisible();
    expect(screen.queryByText('Another form.')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /resolve|investigat/i })).not.toBeInTheDocument();
  });

  it('shows an updated time only once a report is no longer OPEN', async () => {
    // updatedAt differs from createdAt on both: only the status decides.
    const api = {
      listMyFormReports: vi.fn().mockResolvedValue([
        report({ id: 'open', description: 'New report.', updatedAt: '2026-12-01T10:00:00.000123Z' }),
        report({ id: 'inv', description: 'Being checked.', status: 'INVESTIGATING', response: 'Checking.', updatedAt: '2026-12-01T11:00:00Z' }),
      ]),
    };
    render(<FormReports form={form} api={api} />);
    const items = await screen.findAllByRole('listitem');
    const open = items.find((li) => li.textContent.includes('New report.'));
    const investigating = items.find((li) => li.textContent.includes('Being checked.'));
    expect(open).not.toHaveTextContent(/updated/);
    expect(investigating).toHaveTextContent(/, updated /);
  });

  it('hides the report button when the form can no longer be reported', async () => {
    const api = { listMyFormReports: vi.fn().mockResolvedValue([]) };
    const { container } = render(<FormReports form={form} canReport={false} api={api} />);
    await waitFor(() => expect(api.listMyFormReports).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
