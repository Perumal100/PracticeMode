// US-14 review before submitting, and progress with a time estimate on long
// forms. The API is a test double.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../../api/client.js';
import PracticeForm from '../PracticeForm.jsx';
import { timeLeft } from '../QuestionProgress.jsx';

const user = { id: 'u1', displayName: 'Alex', role: 'LEARNER' };
const short = {
  id: 'f1', title: 'Fictional housing application', status: 'APPROVED', categories: [],
  fields: [
    { id: 'name', position: 1, label: 'Full name', input_type: 'text', required: true, validation: {} },
    { id: 'email', position: 2, label: 'Email', input_type: 'email', required: false, validation: {} },
    { id: 'agree', position: 3, label: 'I understand this is practice', input_type: 'checkbox', required: false, validation: {} },
  ],
};
const long = {
  ...short,
  fields: Array.from({ length: 7 }, (_, i) => ({
    id: `q${i + 1}`, position: i + 1, label: `Question label ${i + 1}`, input_type: 'text', required: false, validation: {},
  })),
};

function setup(overrides = {}) {
  const api = {
    getForm: vi.fn().mockResolvedValue(short),
    startAttempt: vi.fn().mockResolvedValue({ id: 'a1', formId: 'f1', status: 'IN_PROGRESS', answers: [] }),
    getAttempt: vi.fn().mockResolvedValue({ id: 'a1', formId: 'f1', status: 'IN_PROGRESS', answers: [], validationFeedback: [] }),
    saveAnswer: vi.fn((attemptId, fieldId, value) => Promise.resolve({ fieldId, value, savedAt: 'x' })),
    completeAttempt: vi.fn().mockResolvedValue({ status: 'COMPLETED', completedAt: 'x', validationFeedback: [] }),
    checkAttempt: vi.fn().mockResolvedValue({ validationFeedback: [] }),
    listMyAttempts: vi.fn().mockRejectedValue(new Error('offline')),
    debounceMs: 0,
    ...overrides,
  };
  render(<PracticeForm formId="f1" user={user} onBack={() => {}} api={api} />);
  return api;
}

async function start() {
  fireEvent.click(await screen.findByRole('button', { name: 'Start practice' }));
  await screen.findByRole('heading', { name: 'Questions' });
}

async function openReview() {
  fireEvent.click(screen.getByRole('button', { name: 'Review answers' }));
  await screen.findByRole('heading', { name: 'Review your answers' });
  await waitFor(() => expect(screen.queryByText('Checking your answers…')).not.toBeInTheDocument());
  return screen.getByRole('list', { name: 'Your answers' });
}

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe('US-14 review before submitting', () => {
  it('AC-01/AC-03: shows every answer with its label, and marks empty ones instead of inventing a value', async () => {
    const api = setup();
    await start();
    fireEvent.change(screen.getByLabelText(/Full name/), { target: { value: 'Alex Morgan' } });
    await screen.findByText('Saved ✓');
    const answers = await openReview();
    const rows = within(answers).getAllByRole('listitem');
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent('Full name');
    expect(rows[0]).toHaveTextContent('Alex Morgan');
    expect(rows[1]).toHaveTextContent('Not answered');
    expect(rows[2]).toHaveTextContent('Not ticked');
    expect(screen.getByText(/No problems found/)).toBeInTheDocument();
    expect(api.checkAttempt).toHaveBeenCalledWith('a1');
    expect(api.completeAttempt).not.toHaveBeenCalled();
  });

  it('highlights the problems the submission would report, without submitting', async () => {
    setup({
      checkAttempt: vi.fn().mockResolvedValue({
        validationFeedback: [{ fieldId: 'email', ruleType: 'FORMAT', errorMessage: 'Enter a valid email address.' }],
      }),
    });
    await start();
    const answers = await openReview();
    expect(screen.getByText('1 answer needs attention before you submit.')).toBeInTheDocument();
    expect(within(answers).getAllByRole('listitem')[1]).toHaveTextContent('Enter a valid email address.');
  });

  it('AC-02: Edit returns to that question and keeps every other answer', async () => {
    setup();
    await start();
    fireEvent.change(screen.getByLabelText(/Full name/), { target: { value: 'Alex' } });
    await screen.findByText('Saved ✓');
    await openReview();
    fireEvent.click(screen.getByRole('button', { name: 'Edit: Email' }));
    await waitFor(() => expect(screen.getByLabelText(/Email/)).toHaveFocus());
    expect(screen.getByLabelText(/Full name/)).toHaveValue('Alex');
    expect(screen.queryByRole('heading', { name: 'Review your answers' })).not.toBeInTheDocument();
  });

  it('submits from the review, and the attempt is then locked', async () => {
    const api = setup();
    await start();
    fireEvent.change(screen.getByLabelText(/Full name/), { target: { value: 'Alex' } });
    await screen.findByText('Saved ✓');
    await openReview();
    fireEvent.click(screen.getByRole('button', { name: 'Submit attempt' }));
    expect(await screen.findByText(/No problems were found/)).toBeInTheDocument();
    expect(api.completeAttempt).toHaveBeenCalledWith('a1');
    expect(screen.getByLabelText(/Full name/)).toBeDisabled();
  });

  it('when the check cannot run, required answers are still checked and the learner is told', async () => {
    setup({ checkAttempt: vi.fn().mockRejectedValue(new ApiError(503, 'CHECK_FAILED', 'x')) });
    await start();
    const answers = await openReview();
    expect(within(answers).getAllByRole('listitem')[0]).toHaveTextContent('This field is required.');
    expect(screen.getByText(/Formats could not be checked just now/)).toBeInTheDocument();
  });

  it('an answer that did not save is shown as a problem', async () => {
    setup({ saveAnswer: vi.fn().mockRejectedValue(new ApiError(503, 'SAVE_FAILED', 'x')) });
    await start();
    fireEvent.change(screen.getByLabelText(/Full name/), { target: { value: 'Alex' } });
    await screen.findByText('Not saved. Retry.');
    const answers = await openReview();
    expect(within(answers).getAllByRole('listitem')[0]).toHaveTextContent('This answer is not saved');
  });
});

describe('progress on long forms', () => {
  it('shows the question number and the time left, using past attempts', async () => {
    setup({ getForm: vi.fn().mockResolvedValue({ ...long, time_estimate: { seconds_per_question: 60, based_on_attempts: 5, scope: 'form' } }) });
    await start();
    expect(screen.getByText('Question 1 of 7')).toBeInTheDocument();
    expect(screen.getByText('· about 7 minutes left')).toBeInTheDocument();
    expect(screen.getByText('Time based on 5 past attempts at this form.')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Question label 1'), { target: { value: 'An answer' } });
    expect(screen.getByText('Question 2 of 7')).toBeInTheDocument();
    expect(screen.getByText('· about 6 minutes left')).toBeInTheDocument();
    expect(screen.getByRole('progressbar', { name: 'Questions answered' })).toHaveAttribute('aria-valuenow', '1');

    fireEvent.focus(screen.getByLabelText('Question label 5'));
    expect(screen.getByText('Question 5 of 7')).toBeInTheDocument();
  });

  it('uses a typical pace until enough learners have finished the form', async () => {
    setup({ getForm: vi.fn().mockResolvedValue({ ...long, time_estimate: null }) });
    await start();
    expect(screen.getByText('· about 4 minutes left')).toBeInTheDocument(); // 7 × 30 seconds
    expect(screen.getByText(/typical estimate/)).toBeInTheDocument();
  });

  it('short forms do not show it', async () => {
    setup();
    await start();
    expect(screen.queryByText(/Question 1 of/)).not.toBeInTheDocument();
  });

  it('words the time left plainly', () => {
    expect(timeLeft(0, 30)).toBe('every question answered');
    expect(timeLeft(1, 30)).toBe('less than a minute left');
    expect(timeLeft(2, 30)).toBe('about 1 minute left');
    expect(timeLeft(10, 45)).toBe('about 8 minutes left');
  });
});
