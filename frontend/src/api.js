/**
 * Centralized API client for RevOps AI backend.
 * Uses relative paths so Vite proxy and production reverse proxies work transparently.
 */

const API_BASE = import.meta.env.VITE_API_URL || '';

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  const defaultHeaders = {
    'Content-Type': 'application/json',
  };

  const config = {
    ...options,
    headers: {
      ...defaultHeaders,
      ...options.headers,
    },
  };

  const response = await fetch(url, config);
  if (!response.ok) {
    const errorBody = await response.text().catch(() => '');
    throw new Error(`API Error ${response.status}: ${errorBody || response.statusText}`);
  }
  return response.json();
}

export const api = {
  // Health
  getHealth: () => request('/health'),

  // Accounts
  getAccounts: () => request('/api/accounts'),
  importAccounts: (accounts) => request('/api/accounts/import', {
    method: 'POST',
    body: JSON.stringify(accounts),
  }),
  syncHubSpotAccounts: () => request('/api/accounts/sync/hubspot', { method: 'POST' }),

  // Drafts & Generation
  generateDraft: (params) =>
    request('/api/generate', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  listDrafts: (limit = 50) => request(`/api/drafts?limit=${limit}`),
  listAgentRuns: (limit = 20) => request(`/api/agent-runs?limit=${limit}`),
  getAgentRun: (runId) => request(`/api/agent-runs/${runId}`),

  // Curated RAG knowledge base
  listKnowledgeDocuments: () => request('/api/knowledge/documents'),
  createKnowledgeDocument: (document) => request('/api/knowledge/documents', {
    method: 'POST',
    body: JSON.stringify(document),
  }),

  approveDraft: (draftId, feedback = '', reviewer = 'Account Executive') =>
    request(`/api/drafts/${draftId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ feedback, reviewer }),
    }),

  rejectDraft: (draftId, feedback = '', reviewer = 'Account Executive') =>
    request(`/api/drafts/${draftId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ feedback, reviewer }),
    }),

  reviseDraft: (draftId, { subject, body, feedback = '', reviewer = 'Account Executive' }) =>
    request(`/api/drafts/${draftId}/revise`, {
      method: 'POST',
      body: JSON.stringify({ subject, body, feedback, reviewer }),
    }),

  deliverDraft: (draftId, recipientEmail) => request(`/api/drafts/${draftId}/deliver`, {
    method: 'POST',
    body: JSON.stringify({ recipient_email: recipientEmail }),
  }),

  // Events & Webhooks
  getEvents: (limit = 50) => request(`/webhooks/events?limit=${limit}`),

  sendWebhookEvent: (payload) =>
    request('/webhooks/event', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  sendHubSpotWebhook: (payload) =>
    request('/webhooks/hubspot', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
