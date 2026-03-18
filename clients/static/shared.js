/**
 * Shared API client utilities for Transport Booking Platform.
 * Provides auth, fetch wrapper, and WebSocket helpers.
 */

const API_BASE = window.API_BASE || 'http://localhost:8000';

/* ── Token Management ── */
const Auth = {
  getToken() { return localStorage.getItem('access_token'); },
  setToken(token) { localStorage.setItem('access_token', token); },
  getUser() {
    const u = localStorage.getItem('user');
    return u ? JSON.parse(u) : null;
  },
  setUser(user) { localStorage.setItem('user', JSON.stringify(user)); },
  clear() { localStorage.removeItem('access_token'); localStorage.removeItem('user'); },
  isLoggedIn() { return !!this.getToken(); },
};

/* ── Fetch Wrapper ── */
async function apiFetch(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  const token = Auth.getToken();
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
  const res = await fetch(url, { ...opts, headers });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw { status: res.status, detail: data?.detail || res.statusText };
  return data;
}

/* ── Auth API ── */
async function apiLogin(email, password) {
  const data = await apiFetch('/api/users/auth/login', {
    method: 'POST', body: JSON.stringify({ email, password }),
  });
  Auth.setToken(data.access_token);
  Auth.setUser(data.user);
  return data;
}

async function apiRegister(payload) {
  return apiFetch('/api/users/users/', { method: 'POST', body: JSON.stringify(payload) });
}

async function apiLogout() {
  try { await apiFetch('/api/users/auth/logout', { method: 'POST' }); } catch {}
  Auth.clear();
}

/* ── WebSocket Helper ── */
function connectWS(path, onMessage, onError) {
  const wsBase = API_BASE.replace(/^http/, 'ws');
  const token = Auth.getToken();
  const url = `${wsBase}${path}${token ? '?token=' + token : ''}`;
  const ws = new WebSocket(url);
  ws.onmessage = (e) => { try { onMessage(JSON.parse(e.data)); } catch { onMessage(e.data); } };
  ws.onerror = (e) => { if (onError) onError(e); };
  return ws;
}

/* ── UI Helpers ── */
function showSection(sectionId, navBtns, sections) {
  sections.forEach(s => s.classList.remove('active'));
  navBtns.forEach(b => b.classList.remove('active'));
  const sec = document.getElementById(sectionId);
  if (sec) sec.classList.add('active');
  const btn = document.querySelector(`[data-section="${sectionId}"]`);
  if (btn) btn.classList.add('active');
}

function showAlert(container, msg, type = 'info') {
  const div = document.createElement('div');
  div.className = `alert alert-${type}`;
  div.textContent = msg;
  container.prepend(div);
  setTimeout(() => div.remove(), 4000);
}

function renderStars(rating) {
  const full = Math.floor(rating);
  const half = rating - full >= 0.5 ? 1 : 0;
  return '★'.repeat(full) + (half ? '½' : '') + '☆'.repeat(5 - full - half);
}
