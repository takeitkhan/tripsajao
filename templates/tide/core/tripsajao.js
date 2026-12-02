/*  Trip Sajao client  -  talks to the Trip Sajao API from a browser.
 *
 *  Uses the browser-safe PUBLIC KEY (starts with web_). It has no secret, so it may sit in this file.
 *  It can only: read properties, prices, events, pages; lock a room or seats for 10 minutes; send event payment proof.
 *  It can never confirm a payment or read bookings. Only the website addresses you listed in the admin may use it.
 *
 *  Every HTTP method is available:  ts.get(path, query)  ts.post(path, body)  ts.put(path, body)  ts.del(path)
 *  (with the public key the server accepts only the calls above, others answer 403).
 */
export class ApiError extends Error {
  constructor(status, detail) { super(typeof detail === 'string' ? detail : 'Something went wrong'); this.status = status; this.detail = detail; }
}

export class TripSajao {
  constructor({ api, key }) {
    if (!api || !key) throw new Error('Set api and key in config.js');
    this.api = api.replace(/\/$/, '') + '/api/v1';
    this.key = key;
  }

  async request(method, path, { query, body, form, headers } = {}) {
    const url = new URL(this.api + path);
    Object.entries(query || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v); });
    const h = { 'X-API-KEY': this.key, ...(headers || {}) };
    let payload;
    if (form) payload = form;                                           // multipart (browser sets the boundary)
    else if (body !== undefined) { h['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
    let res;
    try { res = await fetch(url, { method, headers: h, body: payload }); }
    catch { throw new ApiError(0, 'Cannot reach the booking server. Check your internet and try again.'); }
    if (res.status === 204) return null;
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      let d = data && data.detail;
      if (Array.isArray(d)) d = d.map((x) => (x.loc ? x.loc.slice(1).join('.') + ': ' : '') + x.msg).join('; ');
      throw new ApiError(res.status, d || res.statusText);
    }
    return data;
  }
  get(path, query) { return this.request('GET', path, { query }); }
  post(path, body) { return this.request('POST', path, { body }); }
  put(path, body) { return this.request('PUT', path, { body }); }
  del(path) { return this.request('DELETE', path); }

  // ---- business & content
  company() { return this.get('/cms/company'); }
  async menus() { const r = await this.get('/cms/menu', { limit: 50 }); return r.items.filter((m) => m.status === 'PUBLISHED'); }
  content(type, query) { return this.get('/cms/' + type, { limit: 50, ...query }); }
  contentItem(type, slug) { return this.get(`/cms/${type}/${encodeURIComponent(slug)}`); }

  // ---- stays (hotels, resorts, houseboats)
  properties(query) { return this.get('/properties', { limit: 100, ...query }).then((r) => r.items.filter((p) => !p.is_rate_card)); }
  property(id) { return this.get('/properties/' + id); }
  units(propertyId) { return this.get(`/properties/${propertyId}/units`).then((r) => r.items.filter((u) => u.is_active)); }
  availability(propertyId, checkIn, checkOut, guests = 1) {
    return this.get('/bookings/availability', { property_id: propertyId, check_in: checkIn, check_out: checkOut, guests });
  }
  quote(unitId, checkIn, checkOut) { return this.post('/pricing/quote', { unit_id: unitId, check_in: checkIn, check_out: checkOut }); }
  holdStay({ unitId, checkIn, checkOut, guests, customer }) {
    return this.post('/bookings/hold', { unit_id: unitId, check_in: checkIn, check_out: checkOut, guests, customer });
  }

  // ---- trips & events
  events(query) {      // upcoming, published trips only
    const today = new Date().toISOString().slice(0, 10);
    return this.get('/events', { limit: 50, ...query }).then((r) => r.items.filter((e) => e.status === 'PUBLISHED' && e.starts_on >= today));
  }
  event(slug) { return this.get('/events/' + encodeURIComponent(slug)); }
  packages(query) { return this.get('/packages', { limit: 50, ...query }).then((r) => r.items); }
  holdEvent(eventId, seats, customer) { return this.post(`/events/${eventId}/hold`, { seats, customer }); }
  eventBooking(ref, token) { return this.request('GET', `/event-bookings/status/${ref}`, { headers: { 'X-Booking-Token': token } }); }
  uploadProof(ref, token, file) {
    const form = new FormData(); form.append('file', file);
    return this.request('POST', `/event-bookings/status/${ref}/proof`, { form, headers: { 'X-Booking-Token': token } });
  }
  submitPayment(ref, token, body) { return this.request('POST', `/event-bookings/status/${ref}/payment`, { body, headers: { 'X-Booking-Token': token } }); }
}
