// Partner hub API client. Own token store, so it can be open next to the business console.
const KEY = 'kt.hub.tokens';
export const auth = {
  get tokens() { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } },
  set(t) { try { localStorage.setItem(KEY, JSON.stringify(t)); } catch { /* private mode */ } },
  clear() { try { localStorage.removeItem(KEY); } catch { /* ignore */ } },
};
export class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }
let lostCb = null;
export const onAuthLost = (cb) => { lostCb = cb; };
const describe = (d, fb) => (typeof d === 'string' ? d : Array.isArray(d)
  ? d.map((e) => `${(e.loc || []).filter((x) => x !== 'body' && x !== 'query').join(' > ')}: ${String(e.msg).replace(/^Value error, /, '')}`).join('; ') : fb || 'Request failed');

let refreshing = null;
const refresh = () => (refreshing ||= (async () => {
  const t = auth.tokens;
  if (!t?.refresh_token) throw new ApiError(401, 'Session ended');
  const res = await fetch('/api/v1/partner-hub/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: t.refresh_token }) });
  if (!res.ok) throw new ApiError(401, 'Session ended');
  auth.set(await res.json());
})().finally(() => { refreshing = null; }));

export async function api(method, path, { body, params, anonymous } = {}) {
  const url = new URL('/api/v1/partner-hub' + path, location.origin);
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v);
  const run = () => fetch(url, { method, headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...(!anonymous && auth.tokens ? { Authorization: 'Bearer ' + auth.tokens.access_token } : {}) }, body: body !== undefined ? JSON.stringify(body) : undefined });
  let res = await run();
  if (res.status === 401 && !anonymous && auth.tokens?.refresh_token) {
    try { await refresh(); } catch { auth.clear(); lostCb?.(); throw new ApiError(401, 'Your session ended. Sign in again.'); }
    res = await run();
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, describe(data?.detail, res.statusText));
  return data;
};
export const get = (p, params) => api('GET', p, { params });
export const post = (p, body = {}) => api('POST', p, { body });
export const patch = (p, body) => api('PATCH', p, { body });
export const del = (p) => api('DELETE', p);

export async function signIn(email, password) { auth.set(await api('POST', '/login', { body: { email: email.trim(), password }, anonymous: true })); }
export async function signUp(body) { auth.set(await api('POST', '/signup', { body, anonymous: true })); }
export async function signOut() {
  const t = auth.tokens; auth.clear();
  if (t?.refresh_token) { try { await api('POST', '/logout', { body: { refresh_token: t.refresh_token }, anonymous: true }); } catch { /* ignore */ } }
}
