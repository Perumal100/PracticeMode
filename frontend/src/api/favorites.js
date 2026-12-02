// US-21: a learner's favourite practice forms, kept on their account.
import { apiRequest } from './client.js';

export function listFavorites() {
  return apiRequest('/api/favorites');
}

export function addFavorite(formId) {
  return apiRequest(`/api/forms/${encodeURIComponent(formId)}/favorite`, { method: 'PUT' });
}

export function removeFavorite(formId) {
  return apiRequest(`/api/forms/${encodeURIComponent(formId)}/favorite`, { method: 'DELETE' });
}
