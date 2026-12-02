// US-24: a learner reports a problem with a practice form and follows the Form Reviewer's answer.
// Learners can only create and read their own reports; reviewers answer them as change requests.
import { apiRequest } from './client.js';

export function listMyFormReports() {
  return apiRequest('/api/form-reports');
}

export function createFormReport({ formId, fieldId, description }) {
  return apiRequest('/api/form-reports', { method: 'POST', body: { formId, fieldId: fieldId || null, description } });
}
