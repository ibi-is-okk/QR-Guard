const API_BASE = import.meta.env.VITE_API_BASE_URL || '';
export async function scanPayload(payload, models) {
  const response = await fetch(`${API_BASE}/api/scan`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ payload, models }) });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data;
}
export async function getHealth() {
  const response = await fetch(`${API_BASE}/api/health`);
  if (!response.ok) throw new Error('Backend unavailable');
  return response.json();
}

export async function getProviders() {
  const response = await fetch(`${API_BASE}/api/providers`);
  if (!response.ok) throw new Error('Could not load provider configuration');
  return response.json();
}
