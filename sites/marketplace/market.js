// Trip Sajao marketplace: browse agencies' stays and trips, book with a name and a phone, pay the agency by hand, send a screenshot.
const API = '/api/v1/public/market';
const $ = (s, r = document) => r.querySelector(s);
const store = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* optional */ } } };

/* ---------------- language ---------------- */
let lang = store.get('ts.lang') || 'bn';
const BN = {
  'Resorts': 'রিসোর্ট', 'Hotels': 'হোটেল', 'Houseboats': 'হাউজবোট', 'Events & tours': 'ইভেন্ট ও ট্যুর', 'All': 'সব',
  'Run a travel business? List it on Trip Sajao': 'ট্রাভেল ব্যবসা চালান? Trip Sajao-তে তালিকাভুক্ত হোন',
  'Stays and trips, booked straight from the people who run them': 'যাঁরা চালান, তাঁদের কাছ থেকেই সরাসরি বুক করুন স্টে ও ট্রিপ',
  'Pick a resort, hotel, houseboat or group trip. Book with only your name and phone number. No account needed.': 'রিসোর্ট, হোটেল, হাউজবোট বা গ্রুপ ট্রিপ বেছে নিন। শুধু নাম ও ফোন নম্বর দিয়ে বুক করুন। কোনো অ্যাকাউন্ট লাগবে না।',
  'Search by place or name': 'জায়গা বা নাম দিয়ে খুঁজুন', 'Search': 'খুঁজুন',
  'How booking works': 'বুকিং যেভাবে হয়',
  'Choose and hold': 'বেছে নিন ও আটকে রাখুন', 'Pick dates or seats and give your name and phone. We hold it for 30 minutes.': 'তারিখ বা সিট বেছে নাম ও ফোন দিন। আমরা ৩০ মিনিট আটকে রাখব।',
  'Pay the agency': 'এজেন্সিকে টাকা দিন', 'Send money by bKash or bank to the number we show. Your money goes straight to the agency.': 'আমরা যে নম্বর দেখাব সেখানে বিকাশ বা ব্যাংকে টাকা পাঠান। টাকা সরাসরি এজেন্সির কাছে যায়।',
  'Send the screenshot': 'স্ক্রিনশট পাঠান', 'Upload the payment screenshot. The agency checks it and confirms your booking.': 'পেমেন্টের স্ক্রিনশট দিন। এজেন্সি যাচাই করে আপনার বুকিং নিশ্চিত করবে।',
  'Available now': 'এখন বুক করা যায়', 'Nothing matches yet. Try another place or clear the filter.': 'এখনো কিছু মেলেনি। অন্য জায়গা চেষ্টা করুন বা ফিল্টার সরান।',
  'Could not load. Please try again.': 'লোড করা যায়নি। আবার চেষ্টা করুন।',
  'from': 'শুরু', 'per night': 'প্রতি রাত', 'per person': 'জনপ্রতি', 'rooms': 'রুম', 'seats left': 'সিট বাকি', 'Sold out': 'সব সিট শেষ',
  'Resort': 'রিসোর্ট', 'Hotel': 'হোটেল', 'Houseboat': 'হাউজবোট', 'Event': 'ইভেন্ট', 'Trip': 'ট্রিপ',
  'Verified by Trip Sajao': 'ট্রিপ সাজাও যাচাইকৃত', 'Verified by referral': 'রেফারেলে যাচাইকৃত', 'How to get there': 'কীভাবে যেতে হয়',
  'Home': 'হোম', 'Back': 'ফিরে যান', 'About this place': 'এই জায়গা সম্পর্কে', 'What you get': 'যা পাবেন', 'Rooms and cabins': 'রুম ও কেবিন',
  'Check-in': 'চেক-ইন', 'Check-out': 'চেক-আউট', 'Guests': 'অতিথি', 'Find rooms': 'রুম খুঁজুন', 'Pick your dates to see what is free.': 'কোন রুম খালি দেখতে তারিখ বেছে নিন।',
  'Nothing is free for these dates. Try other dates.': 'এই তারিখে কিছু খালি নেই। অন্য তারিখ দেখুন।', 'up to': 'সর্বোচ্চ', 'guests': 'জন', 'nights': 'রাত', 'night': 'রাত',
  'Your name': 'আপনার নাম', 'Phone number': 'ফোন নম্বর', 'Email (optional)': 'ইমেইল (ঐচ্ছিক)', 'Note for the agency (optional)': 'এজেন্সির জন্য কিছু জানাতে চাইলে (ঐচ্ছিক)',
  'Hold this room for 30 minutes': 'এই রুম ৩০ মিনিটের জন্য আটকে রাখুন', 'Total': 'মোট', 'Choose a room first.': 'আগে একটি রুম বেছে নিন।',
  'Seats': 'সিট', 'Book these seats': 'এই সিটগুলো বুক করুন', 'Hold seats for 30 minutes': '৩০ মিনিটের জন্য সিট আটকে রাখুন',
  'Names of the other travellers (one per line, optional)': 'অন্য যাত্রীদের নাম (প্রতি লাইনে একটি, ঐচ্ছিক)',
  'Itinerary': 'ভ্রমণসূচি', 'Included': 'যা অন্তর্ভুক্ত', 'Not included': 'যা অন্তর্ভুক্ত নয়', 'Pickup': 'যেখান থেকে যাত্রা', 'Things to bring': 'যা সঙ্গে আনবেন', 'Good to know': 'জেনে রাখুন',
  'Dates': 'তারিখ', 'Price': 'দাম', 'Booked with': 'বুক হচ্ছে', 'Your booking': 'আপনার বুকিং', 'Booking code': 'বুকিং কোড',
  'Held for you': 'আপনার জন্য আটকে আছে', 'Waiting for the agency': 'এজেন্সির যাচাইয়ের অপেক্ষায়', 'Confirmed': 'নিশ্চিত', 'Cancelled': 'বাতিল', 'Expired': 'সময় শেষ', 'Payment rejected': 'পেমেন্ট গ্রহণ হয়নি',
  'Time left to pay': 'পেমেন্টের বাকি সময়', 'Step 1. Send the money': 'ধাপ ১. টাকা পাঠান', 'Send at least': 'কমপক্ষে পাঠান', 'to hold it. You can pay the full amount too.': 'আটকে রাখতে। চাইলে পুরো টাকাও দিতে পারেন।',
  'Send the money here:': 'টাকা পাঠান এখানে:', 'Step 2. Upload the screenshot': 'ধাপ ২. স্ক্রিনশট দিন', 'Step 3. Tell us what you paid': 'ধাপ ৩. কত দিয়েছেন জানান',
  'Add screenshot': 'স্ক্রিনশট যোগ করুন', 'Uploading...': 'আপলোড হচ্ছে...', 'Screenshot added.': 'স্ক্রিনশট যোগ হয়েছে।', 'Screenshots added:': 'যোগ হওয়া স্ক্রিনশট:',
  'How did you pay?': 'কীভাবে পাঠিয়েছেন?', 'Amount you sent': 'কত টাকা পাঠিয়েছেন', 'Transaction ID (optional)': 'ট্রানজ্যাকশন আইডি (ঐচ্ছিক)', 'Number you sent from (optional)': 'যে নম্বর থেকে পাঠিয়েছেন (ঐচ্ছিক)', 'Note (optional)': 'নোট (ঐচ্ছিক)',
  'I have paid': 'আমি টাকা পাঠিয়েছি', 'Bank transfer': 'ব্যাংক ট্রান্সফার', 'Other': 'অন্য',
  'Thank you. The agency will check the money and confirm. You do not need to do anything else. Keep this page.': 'ধন্যবাদ। এজেন্সি টাকা যাচাই করে নিশ্চিত করবে। আপনাকে আর কিছু করতে হবে না। এই পাতাটি রেখে দিন।',
  'Your booking is confirmed.': 'আপনার বুকিং নিশ্চিত হয়েছে।', 'Still to pay': 'বাকি আছে', 'Pay the rest to the agency directly.': 'বাকি টাকা সরাসরি এজেন্সিকে দিন।',
  'Send another payment': 'আরেকটি পেমেন্ট জানান', 'Paid so far': 'এ পর্যন্ত দেওয়া', 'Total price': 'মোট দাম',
  'The time is over and this was released. You can book again.': 'সময় শেষ হয়েছে, তাই এটি ছেড়ে দেওয়া হয়েছে। আপনি আবার বুক করতে পারেন।', 'This booking was cancelled.': 'এই বুকিং বাতিল হয়েছে।',
  'The agency could not find your payment:': 'এজেন্সি আপনার পেমেন্ট খুঁজে পায়নি:', 'Please check and send the details again.': 'অনুগ্রহ করে দেখে আবার তথ্য পাঠান।',
  'Save this page. It is the only way back to your booking:': 'এই পাতার লিংকটি রেখে দিন। বুকিংয়ে ফেরার এটাই একমাত্র উপায়:', 'Copy link': 'লিংক কপি', 'Copied': 'কপি হয়েছে',
  'Booking not found. Check the link you saved.': 'বুকিং পাওয়া যায়নি। আপনার সংরক্ষিত লিংকটি দেখুন।', 'Find something to book': 'বুক করার মতো কিছু খুঁজুন',
  'Please fill in your name and a phone number.': 'আপনার নাম ও ফোন নম্বর দিন।', 'Something went wrong. Please try again.': 'কিছু একটা ভুল হয়েছে। আবার চেষ্টা করুন।',
  'Waiting...': 'অপেক্ষা করুন...', 'Pick a screenshot first.': 'আগে একটি স্ক্রিনশট দিন।', 'Your payment details are sent.': 'আপনার পেমেন্টের তথ্য পাঠানো হয়েছে।',
  'Trip Sajao puts agencies and guests together. Your money goes to the agency, not to us.': 'Trip Sajao এজেন্সি ও অতিথিকে এক জায়গায় আনে। আপনার টাকা এজেন্সির কাছে যায়, আমাদের কাছে নয়।',
  'Agency': 'এজেন্সি', 'Everything this agency lists on Trip Sajao.': 'এই এজেন্সি Trip Sajao-তে যা যা রেখেছে।', 'Agency not found.': 'এজেন্সি পাওয়া যায়নি।', 'Not found.': 'পাওয়া যায়নি।',
  'Reviewed by 20+ guests': '২০+ অতিথির রিভিউ', 'Guest reviews': 'অতিথিদের রিভিউ', 'No reviews yet.': 'এখনো কোনো রিভিউ নেই।', 'Only guests who stayed or travelled can write reviews.': 'শুধু যাঁরা থেকেছেন বা ভ্রমণ করেছেন তাঁরাই রিভিউ লিখতে পারেন।',
  'How was your stay?': 'আপনার থাকা কেমন ছিল?', 'How was the trip?': 'ভ্রমণটি কেমন ছিল?', 'Your rating': 'আপনার রেটিং', 'Your review (optional)': 'আপনার রিভিউ (ঐচ্ছিক)', 'Send review': 'রিভিউ পাঠান',
  'Thank you. Your review is now public.': 'ধন্যবাদ। আপনার রিভিউ এখন সবাই দেখতে পাবে।', 'Your review': 'আপনার রিভিউ', 'Reply from': 'উত্তর দিয়েছেন', 'Choose a rating first.': 'আগে একটি রেটিং বেছে নিন।', 'reviews': 'টি রিভিউ',
  'Show more': 'আরও দেখুন', 'This review was hidden by the agency.': 'এই রিভিউ এজেন্সি লুকিয়ে রেখেছে।',
};
const t = (s) => (lang === 'bn' ? (BN[s] ?? s) : s);
const locale = () => (lang === 'bn' ? 'bn-BD' : 'en-GB');

/* ---------------- helpers ---------------- */
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  const add = (c) => { if (c == null || c === false) return; if (Array.isArray(c)) c.forEach(add); else el.append(c.nodeType ? c : document.createTextNode(String(c))); };
  kids.forEach(add);
  return el;
}
const svg = (inner) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 48 48'); s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor'); s.setAttribute('stroke-width', '2.4'); s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round'); s.innerHTML = inner; return s; };
const ICON = {
  resort: '<path d="M6 40V24l18-12 18 12v16"/><path d="M18 40V28h12v12"/>', hotel: '<rect x="10" y="6" width="28" height="36" rx="2"/><path d="M17 14h4M27 14h4M17 22h4M27 22h4M17 30h4M27 30h4M21 42v-6h6v6"/>',
  houseboat: '<path d="M4 30h40l-6 10H10z"/><path d="M12 30v-8h24v8M20 22v-6h8v6"/>', events: '<path d="M6 16h36v6a4 4 0 0 0 0 8v6H6v-6a4 4 0 0 0 0-8z"/><path d="M30 16v20" stroke-dasharray="3 4"/>',
};
const money = (v, cur = 'BDT') => { const n = Number(v); if (!Number.isFinite(n)) return '-'; const s = n.toLocaleString(locale(), { maximumFractionDigits: 0 }); return cur === 'BDT' ? `৳${s}` : `${cur} ${s}`; };
const dt = (d) => (d ? new Date(String(d).slice(0, 10) + 'T00:00:00').toLocaleDateString(locale(), { day: 'numeric', month: 'short', year: 'numeric' }) : '');
const nights = (a, b) => Math.round((new Date(b + 'T00:00:00') - new Date(a + 'T00:00:00')) / 86400000);
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const plusDays = (iso, n) => { const d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + n); return isoDay(d); };
function routeArt() {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('class', 'route'); s.setAttribute('viewBox', '0 0 1200 140'); s.setAttribute('preserveAspectRatio', 'none'); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = '<path d="M-20 100C150 40 250 120 430 70S650 10 800 60 1010 110 1230 30" fill="none" stroke="#F2A93B" stroke-width="3" stroke-dasharray="4 10" stroke-linecap="round"/>';
  return s;
}
const KIND_LABEL = { resort: 'Resort', hotel: 'Hotel', houseboat: 'Houseboat', events: 'Trip', event: 'Trip' };

function toast(msg, bad) { const el = $('#toast'); el.textContent = msg; el.className = 'toast' + (bad ? ' bad' : ''); el.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { el.hidden = true; }, 3800); }

async function api(path, { method = 'GET', body, token, form } = {}) {
  const headers = {};
  if (token) headers['X-Booking-Token'] = token;
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch(API + path, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) });
  let data = null; try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === 'string' ? d : Array.isArray(d) ? d.map((e) => String(e.msg).replace(/^Value error, /, '')).join('. ') : 'Request failed';
    const err = new Error(msg); err.status = res.status; throw err;
  }
  return data;
}

/* ---------------- cross-site links ---------------- */
// The marketplace is the bare domain (tripsajao.com) in production, marketplace.<domain> in dev setups; the business site is business.<domain>.
const siteBase = (name) => {
  const host = location.host.replace(/^(marketplace|www)\./, '');
  return /^(localhost|127\.|\[)/.test(host) || !host.includes('.') ? '' : `${location.protocol}//${name}.${host}`;
};
function chrome() {
  $('#nav').replaceChildren(...[['', 'All'], ['resort', 'Resorts'], ['hotel', 'Hotels'], ['houseboat', 'Houseboats'], ['events', 'Events & tours']].map(([k, l]) => h('a', { href: k ? `#/?kind=${k}` : '#/', 'data-kind': k }, t(l))));
  $('#lang').textContent = lang === 'bn' ? 'EN' : 'বাং';
  document.documentElement.lang = lang;
  for (const id of ['biz', 'biz2']) { const a = $('#' + id); a.textContent = t('Run a travel business? List it on Trip Sajao'); a.href = siteBase('business') + '/'; }
  $('#foot-t').textContent = t('Trip Sajao puts agencies and guests together. Your money goes to the agency, not to us.');
}
$('#lang').addEventListener('click', () => { lang = lang === 'bn' ? 'en' : 'bn'; store.set('ts.lang', lang); chrome(); route(); });

/* ---------------- cards ---------------- */
const VERIFIED = { TRIP_SAJAO: 'Verified by Trip Sajao', REFERRAL: 'Verified by referral' };
function sticker(v, small) {
  if (!VERIFIED[v]) return null;
  const ic = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  ic.setAttribute('viewBox', '0 0 24 24'); ic.setAttribute('fill', 'none'); ic.setAttribute('stroke', 'currentColor'); ic.setAttribute('stroke-width', '2.2'); ic.setAttribute('stroke-linecap', 'round'); ic.setAttribute('stroke-linejoin', 'round');
  ic.innerHTML = '<path d="M12 2l2.4 2.1 3.2-.3 1 3 2.8 1.6-.9 3.1.9 3.1-2.8 1.6-1 3-3.2-.3L12 22l-2.4-2.1-3.2.3-1-3-2.8-1.6.9-3.1-.9-3.1L5.4 7.8l1-3 3.2.3z"/><path d="m8.6 12.2 2.4 2.4 4.4-4.6"/>';
  return h('span', { class: `sticker ${v === 'TRIP_SAJAO' ? 'ts' : 'ref'}${small ? ' sm' : ''}` }, ic, t(VERIFIED[v]));
}

const STAR = '\u2605';
function revBadge(n) {
  if (!n) return null;
  const ic = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  ic.setAttribute('viewBox', '0 0 24 24'); ic.setAttribute('fill', 'currentColor');
  ic.innerHTML = '<path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.3 6.1 20.5l1.2-6.5L2.5 9.4l6.6-.9z"/>';
  return h('span', { class: 'sticker rev' }, ic, t('Reviewed by 20+ guests'));
}
/** Rating line: ★ 4.8 (12 reviews) */
const rate = (x) => (x.reviews ? h('span', { class: 'rate' }, h('b', {}, `${STAR} ${Number(x.rating).toFixed(1)}`), ` (${x.reviews} ${lang === 'bn' || x.reviews > 1 ? t('reviews') : 'review'})`) : null);

function card(i) {
  const href = i.type === 'event' ? `#/e/${i.agency_slug}/${i.slug}` : `#/p/${i.agency_slug}/${i.id}`;
  const sold = i.type === 'event' && i.seats_left === 0;
  return h('a', { class: `card k-${i.kind}`, href },
    h('div', { class: 'ph' }, i.image ? h('img', { src: i.image, alt: '', loading: 'lazy' }) : svg(ICON[i.kind] || ICON.resort), h('span', { class: 'tag' }, t(KIND_LABEL[i.kind] || 'Resort')), sticker(i.verified, true)),
    h('div', { class: 'cb' }, h('h3', {}, i.name), h('div', { class: 'by' }, [i.location, i.agency].filter(Boolean).join(' · ')), i.reviews ? h('div', { class: 'by' }, rate(i), i.reviewed_badge ? ' ' : null, i.reviewed_badge ? h('span', { class: 'rv-mini' }, t('Reviewed by 20+ guests')) : null) : null,
      i.type === 'event' ? h('div', { class: 'by' }, `${dt(i.starts_on)}${i.ends_on && i.ends_on !== i.starts_on ? ' - ' + dt(i.ends_on) : ''}`) : null,
      h('div', { class: 'pr' }, sold ? h('span', { style: { color: 'var(--bad)' } }, t('Sold out')) : i.from_price ? [h('small', {}, t('from') + ' '), money(i.from_price, i.currency), ' ', h('small', {}, i.type === 'event' ? t('per person') : t('per night'))] : '',
        i.type === 'event' && i.seats_left != null && i.seats_left > 0 && i.seats_left <= 8 ? h('small', { style: { marginLeft: '8px', color: 'var(--event)' } }, `${i.seats_left} ${t('seats left')}`) : null)));
}
const skeleton = () => h('div', { class: 'skeleton' });

/* ---------------- home ---------------- */
async function home(q) {
  const kind = q.get('kind') || '', text = q.get('q') || '';
  const input = h('input', { class: 'in', type: 'search', value: text, placeholder: t('Search by place or name'), 'aria-label': t('Search by place or name'), maxlength: 80 });
  const go = (k, s) => { const p = new URLSearchParams(); if (k) p.set('kind', k); if (s) p.set('q', s); location.hash = '#/' + (p.toString() ? '?' + p : ''); };
  const results = h('div', {}, skeleton());
  const kinds = [['', 'All'], ['resort', 'Resorts'], ['hotel', 'Hotels'], ['houseboat', 'Houseboats'], ['events', 'Events & tours']];
  const view = h('div', {},
    h('section', { class: 'hero' }, routeArt(),
      h('div', { class: 'wrap' }, h('h1', {}, t('Stays and trips, booked straight from the people who run them')), h('p', {}, t('Pick a resort, hotel, houseboat or group trip. Book with only your name and phone number. No account needed.')),
        h('form', { class: 'search', onsubmit: (e) => { e.preventDefault(); go(kind, input.value.trim()); } }, input, h('button', { class: 'btn', type: 'submit' }, t('Search'))),
        h('div', { class: 'chips' }, kinds.map(([k, l]) => h('button', { class: 'chip', type: 'button', 'aria-pressed': String(k === kind), onclick: () => go(k, input.value.trim()) }, t(l)))))),
    h('section', { class: 'sec' }, h('div', { class: 'wrap' }, h('h2', {}, t('Available now')), results)),
    h('section', { class: 'sec', style: { paddingTop: 0 } }, h('div', { class: 'wrap' }, h('h2', {}, t('How booking works')), h('div', { class: 'steps' },
      [['Choose and hold', 'Pick dates or seats and give your name and phone. We hold it for 30 minutes.'], ['Pay the agency', 'Send money by bKash or bank to the number we show. Your money goes straight to the agency.'], ['Send the screenshot', 'Upload the payment screenshot. The agency checks it and confirms your booking.']]
        .map(([a, b], n) => h('div', { class: 'step' }, h('i', {}, n + 1), h('b', {}, t(a)), h('span', {}, t(b))))))));
  load();
  async function load() {
    try {
      const d = await api(`/listings?${new URLSearchParams({ ...(kind ? { kind } : {}), ...(text ? { q: text } : {}), limit: 60 })}`);
      results.replaceChildren(d.items.length ? h('div', { class: 'grid' }, d.items.map(card)) : h('div', { class: 'empty' }, t('Nothing matches yet. Try another place or clear the filter.')));
    } catch { results.replaceChildren(h('div', { class: 'empty' }, t('Could not load. Please try again.'))); }
  }
  return view;
}

async function agencyPage(slug) {
  const d = await api(`/agencies/${encodeURIComponent(slug)}`);
  return h('div', { class: 'wrap' }, h('div', { class: 'crumb' }, h('a', { href: '#/' }, t('Home')), ' / ', d.name),
    h('div', { class: 'sec' }, h('h1', { style: { fontSize: 'clamp(28px,4vw,42px)' } }, d.name), d.about ? h('p', { class: 'sub' }, d.about) : h('p', { class: 'sub' }, t('Everything this agency lists on Trip Sajao.')),
      d.items.length ? h('div', { class: 'grid' }, d.items.map(card)) : h('div', { class: 'empty' }, t('Nothing matches yet. Try another place or clear the filter.'))));
}

/* ---------------- property ---------------- */
function gallery(photos, kind) {
  if (!photos.length) return h('div', { class: `gal one k-${kind}`, style: { display: 'grid', placeItems: 'center', color: '#fff' } }, svg(ICON[kind] || ICON.resort));
  const g = h('div', { class: 'gal' + (photos.length < 3 ? ' one' : ''), style: { background: 'var(--ink)' } }, photos.slice(0, 3).map((u) => h('img', { src: u, alt: '' })));
  return g;
}
const field = (label, control, hint) => h('label', { class: 'f' }, label, control, hint ? h('small', {}, hint) : null);

async function propertyPage(slug, pid) {
  const p = await api(`/${encodeURIComponent(slug)}/properties/${encodeURIComponent(pid)}`);
  pageTitle = `${p.name} | Trip Sajao`;
  const kind = p.type;
  const day = isoDay(new Date());
  let ci = '', co = '', guests = 2, avail = null, chosen = null;
  const ciEl = h('input', { class: 'in', type: 'date', min: day, 'aria-label': t('Check-in') });
  const coEl = h('input', { class: 'in', type: 'date', min: plusDays(day, 1), 'aria-label': t('Check-out') });
  const gEl = h('input', { class: 'in', type: 'number', min: 1, max: 20, value: 2, 'aria-label': t('Guests') });
  const list = h('div', { class: 'units' }, h('p', { class: 'muted' }, t('Pick your dates to see what is free.')));
  const formBox = h('div', {});
  const err = h('div', { class: 'err', role: 'alert' });
  const sideMsg = h('div', {});

  async function find() {
    ci = ciEl.value; co = coEl.value; guests = Number(gEl.value) || 1; chosen = null; formBox.replaceChildren();
    if (!ci || !co || co <= ci) { list.replaceChildren(h('p', { class: 'muted' }, t('Pick your dates to see what is free.'))); return; }
    list.replaceChildren(skeleton());
    try { avail = await api(`/${encodeURIComponent(slug)}/properties/${encodeURIComponent(pid)}/availability?${new URLSearchParams({ check_in: ci, check_out: co, guests })}`); } catch (e) { list.replaceChildren(h('div', { class: 'err' }, e.message)); return; }
    drawUnits();
  }
  function drawUnits() {
    if (!avail.length) { list.replaceChildren(h('div', { class: 'note' }, t('Nothing is free for these dates. Try other dates.'))); return; }
    list.replaceChildren(...avail.map((u) => h('div', { class: 'unit', 'aria-pressed': String(chosen?.unit_id === u.unit_id) },
      h('button', { type: 'button', onclick: () => { chosen = u; drawUnits(); drawForm(); } }, h('span', {}, h('b', {}, u.unit_name), h('small', { class: 'muted' }, `${t('up to')} ${u.capacity} ${t('guests')}`)),
        h('span', { class: 'tot' }, money(u.total, u.currency), h('small', { class: 'muted', style: { display: 'block', fontWeight: 500 } }, `${nights(ci, co)} ${t(nights(ci, co) === 1 ? 'night' : 'nights')}`))))));
  }
  function drawForm() {
    if (!chosen) { formBox.replaceChildren(); return; }
    const name = h('input', { class: 'in', autocomplete: 'name', maxlength: 200 }), phone = h('input', { class: 'in', type: 'tel', autocomplete: 'tel', maxlength: 40, inputmode: 'tel' });
    const email = h('input', { class: 'in', type: 'email', autocomplete: 'email', maxlength: 200 }), notes = h('textarea', { class: 'in', maxlength: 1000, rows: 2 });
    const go = h('button', { class: 'btn wide', type: 'submit' }, t('Hold this room for 30 minutes'));
    formBox.replaceChildren(h('form', { style: { display: 'grid', gap: '12px' }, onsubmit: async (e) => {
      e.preventDefault(); err.textContent = '';
      if (name.value.trim().length < 2 || phone.value.trim().length < 6) { err.textContent = t('Please fill in your name and a phone number.'); return; }
      go.disabled = true;
      try {
        const r = await api(`/${encodeURIComponent(slug)}/rooms/book`, { method: 'POST', body: { unit_id: chosen.unit_id, check_in: ci, check_out: co, guests, name: name.value.trim(), phone: phone.value.trim(), email: email.value.trim() || null, notes: notes.value.trim() || null } });
        location.hash = `#/b/room/${slug}/${r.booking_ref}/${r.token}`;
      } catch (ex) { err.textContent = ex.message; if (ex.status === 409) find(); } finally { go.disabled = false; }
    } },
    h('div', { class: 'sum' }, h('div', {}, h('span', {}, chosen.unit_name), h('span', {}, `${dt(ci)} - ${dt(co)}`)), h('div', { class: 't' }, h('span', {}, t('Total')), h('span', {}, money(chosen.total, chosen.currency)))),
    field(t('Your name'), name), field(t('Phone number'), phone), field(t('Email (optional)'), email), field(t('Note for the agency (optional)'), notes), go, err));
  }
  [ciEl, coEl, gEl].forEach((e) => e.addEventListener('change', () => { if (e === ciEl && ciEl.value && (!coEl.value || coEl.value <= ciEl.value)) coEl.value = plusDays(ciEl.value, 1); coEl.min = ciEl.value ? plusDays(ciEl.value, 1) : plusDays(day, 1); find(); }));
  const reviewsSlot = await reviewsBlock(`/${encodeURIComponent(slug)}/properties/${encodeURIComponent(pid)}/reviews`);
  const from = p.units.map((u) => Number(u.weekday_price)).filter((n) => n > 0);
  return h('div', { class: `wrap k-${kind}` }, h('div', { class: 'crumb' }, h('a', { href: '#/' }, t('Home')), ' / ', h('a', { href: `#/a/${p.agency_slug}` }, p.agency)),
    h('div', { class: 'det' },
      h('div', {}, gallery(p.photos, kind), h('h1', {}, p.name), sticker(p.verified), p.reviewed_badge ? [' ', revBadge(p.reviews)] : null, p.reviews ? h('div', { class: 'by' }, rate(p)) : null,
        h('div', { class: 'meta' }, h('span', {}, t(KIND_LABEL[kind] || 'Resort')), p.location ? h('span', {}, p.location) : null, h('span', {}, `${t('Booked with')} ${p.agency}`)),
        p.description ? h('div', { class: 'block' }, h('h2', {}, t('About this place')), h('p', { style: { whiteSpace: 'pre-wrap' } }, p.description)) : null,
        p.getting_there ? h('div', { class: 'block' }, h('h2', {}, t('How to get there')), h('p', { style: { whiteSpace: 'pre-wrap' } }, p.getting_there)) : null,
        p.amenities.length ? h('div', { class: 'block' }, h('h2', {}, t('What you get')), h('div', { class: 'am' }, p.amenities.map((a) => h('span', {}, typeof a === 'string' ? a : a.name)))) : null,
        h('div', { class: 'block' }, h('h2', {}, t('Rooms and cabins')), h('div', { class: 'units' }, p.units.map((u) => h('div', { class: 'unit' }, h('span', {}, h('b', {}, u.name), h('small', { class: 'muted' }, `${t('up to')} ${u.capacity} ${t('guests')}`)), h('span', { class: 'tot' }, u.weekday_price ? money(u.weekday_price, p.currency) : '-')))))), reviewsSlot,
      h('aside', { class: 'side' }, h('div', { class: 'price' }, from.length ? [h('small', {}, t('from') + ' '), money(Math.min(...from), p.currency), ' ', h('small', {}, t('per night'))] : ''),
        h('div', { class: 'two' }, field(t('Check-in'), ciEl), field(t('Check-out'), coEl)), field(t('Guests'), gEl), list, formBox, sideMsg)));
}

/* ---------------- event ---------------- */
async function reviewsBlock(path) {
  const box = h('div', { class: 'block' }, h('h2', {}, t('Guest reviews')));
  let shown = 0;
  const list = h('div', { class: 'rvs' });
  const more = h('button', { class: 'btn sm line', type: 'button', hidden: true }, t('Show more'));
  async function load() {
    const d = await api(`${path}?limit=6&offset=${shown}`);
    if (shown === 0) {
      if (!d.reviews) { box.append(h('p', { class: 'muted' }, t('No reviews yet.')), h('p', { class: 'muted' }, t('Only guests who stayed or travelled can write reviews.'))); return; }
      box.append(h('div', { class: 'rv-sum' }, h('div', { class: 'big' }, `${STAR} ${Number(d.rating).toFixed(1)}`), h('div', {}, h('div', {}, `${d.reviews} ${lang === 'bn' || d.reviews > 1 ? t('reviews') : 'review'}`), d.reviewed_badge ? revBadge(d.reviews) : null),
        h('div', { class: 'spread' }, Object.entries(d.spread).map(([k, n]) => h('div', {}, `${k}${STAR}`, h('i', {}, h('u', { style: { width: `${Math.round((n / d.reviews) * 100)}%` } })), String(n))))), list, more);
    }
    list.append(...d.items.map((r) => h('div', { class: 'rv' }, h('div', { class: 'rv-h' }, h('b', {}, r.guest), ' ', h('span', { class: 'rate' }, STAR.repeat(r.rating)), h('small', { class: 'muted' }, ` ${dt(r.date)}`)),
      r.comment ? h('p', {}, r.comment) : null, r.reply ? h('div', { class: 'rv-reply' }, h('b', {}, `${t('Reply from')} ${r.agency}`), h('p', {}, r.reply)) : null)));
    shown += d.items.length; more.hidden = shown >= d.reviews;
  }
  more.addEventListener('click', () => load().catch(() => {}));
  try { await load(); } catch { /* reviews are optional: the page works without them */ }
  return box;
}

const asText = (x) => (typeof x === 'string' ? x : x && typeof x === 'object' ? [x.title || x.name || x.day, x.details || x.description || x.text].filter(Boolean).join(': ') : String(x ?? ''));

async function eventPage(slug, evslug) {
  const e = await api(`/${encodeURIComponent(slug)}/events/${encodeURIComponent(evslug)}`);
  pageTitle = `${e.title} | Trip Sajao`;
  const left = e.seats_left, sold = left === 0;
  const seats = h('input', { class: 'in', type: 'number', min: 1, max: left == null ? 50 : Math.max(left, 1), value: 1, 'aria-label': t('Seats') });
  const name = h('input', { class: 'in', autocomplete: 'name', maxlength: 200 }), phone = h('input', { class: 'in', type: 'tel', autocomplete: 'tel', maxlength: 40, inputmode: 'tel' });
  const email = h('input', { class: 'in', type: 'email', autocomplete: 'email', maxlength: 200 }), others = h('textarea', { class: 'in', rows: 2, maxlength: 1500 });
  const total = h('span', {}, money(e.price, e.currency));
  seats.addEventListener('input', () => { total.textContent = money(Number(e.price) * (Number(seats.value) || 1), e.currency); });
  const err = h('div', { class: 'err', role: 'alert' });
  const go = h('button', { class: 'btn wide', type: 'submit', disabled: sold }, t('Hold seats for 30 minutes'));
  const form = h('form', { style: { display: 'grid', gap: '12px' }, onsubmit: async (ev) => {
    ev.preventDefault(); err.textContent = '';
    if (name.value.trim().length < 2 || phone.value.trim().length < 6) { err.textContent = t('Please fill in your name and a phone number.'); return; }
    go.disabled = true;
    try {
      const r = await api(`/${encodeURIComponent(slug)}/events/${encodeURIComponent(evslug)}/book`, { method: 'POST', body: { seats: Number(seats.value) || 1, name: name.value.trim(), phone: phone.value.trim(), email: email.value.trim() || null, guest_names: others.value.split('\n').map((s) => s.trim()).filter(Boolean).slice(0, 49) } });
      location.hash = `#/b/event/${slug}/${r.booking_ref}/${r.token}`;
    } catch (x) { err.textContent = x.message; } finally { go.disabled = sold; }
  } }, field(t('Seats'), seats), field(t('Your name'), name), field(t('Phone number'), phone), field(t('Email (optional)'), email), field(t('Names of the other travellers (one per line, optional)'), others),
  h('div', { class: 'sum' }, h('div', { class: 't' }, h('span', {}, t('Total')), total)), go, err);
  const reviewsSlot = await reviewsBlock(`/${encodeURIComponent(slug)}/events/${encodeURIComponent(evslug)}/reviews`);
  const photos = [e.cover_image, ...(e.photos || []).map((p) => (typeof p === 'string' ? p : p?.url))].filter(Boolean);
  const listBlock = (title, arr) => (arr && arr.length ? h('div', { class: 'block' }, h('h2', {}, t(title)), h('ul', { class: 'list' }, arr.map((x) => h('li', {}, asText(x))))) : null);
  return h('div', { class: 'wrap k-events' }, h('div', { class: 'crumb' }, h('a', { href: '#/' }, t('Home')), ' / ', h('a', { href: `#/a/${e.agency_slug}` }, e.agency)),
    h('div', { class: 'det' },
      h('div', {}, gallery(photos, 'events'), h('h1', {}, e.title), e.reviewed_badge ? [revBadge(e.reviews), ' '] : null, e.reviews ? h('div', { class: 'by' }, rate(e)) : null,
        h('div', { class: 'meta' }, h('span', {}, `${dt(e.starts_on)}${e.ends_on !== e.starts_on ? ' - ' + dt(e.ends_on) : ''}`), e.location ? h('span', {}, e.location) : null, h('span', {}, `${t('Booked with')} ${e.agency}`),
          left != null ? h('span', { style: { color: sold ? 'var(--bad)' : 'var(--event)' } }, sold ? t('Sold out') : `${left} ${t('seats left')}`) : null),
        e.summary ? h('p', { style: { marginTop: '14px', fontSize: '18px' } }, e.summary) : null,
        e.description ? h('div', { class: 'block' }, h('h2', {}, t('About this place')), h('p', { style: { whiteSpace: 'pre-wrap' } }, e.description)) : null,
        e.pickup_location ? h('div', { class: 'block' }, h('h2', {}, t('Pickup')), h('p', {}, e.pickup_location)) : null,
        (e.itinerary || []).length ? h('div', { class: 'block' }, h('h2', {}, t('Itinerary')), h('div', { class: 'itin' }, e.itinerary.map((d, i) => h('div', {}, typeof d === 'object' && d ? [h('b', {}, d.title || d.day || `${i + 1}`), asText({ details: d.details || d.description || d.text })] : asText(d))))) : null,
        reviewsSlot, listBlock('Included', e.inclusions), listBlock('Not included', e.exclusions), listBlock('Things to bring', e.essentials), listBlock('Good to know', [...(e.warnings || []), ...(e.health_rules || [])])),
      h('aside', { class: 'side' }, h('div', { class: 'price' }, money(e.price, e.currency), ' ', h('small', {}, t('per person'))), form)));
}

/* ---------------- booking page ---------------- */
const METHODS = ['bKash', 'Nagad', 'Rocket', 'Bank transfer', 'Other'];
const bkState = (b) => ({ HOLD: ['warn', 'Held for you'], PAYMENT_SUBMITTED: ['info', 'Waiting for the agency'], CONFIRMED: ['ok', 'Confirmed'], CANCELLED: ['bad', 'Cancelled'], EXPIRED: ['', 'Expired'] }[b] || ['', b]);

async function bookingPage(type, slug, ref, token) {
  const base = type === 'room' ? `/${encodeURIComponent(slug)}/rooms/${encodeURIComponent(ref)}` : `/${encodeURIComponent(slug)}/event-bookings/${encodeURIComponent(ref)}`;
  const root = h('div', { class: 'wrap' });
  const draft = { method: 'bKash', amount: '', trx: '', sender: '', note: '' };
  let b = null, sig = '', tick = null, poll = null, lastLeft = null, leftAt = 0, uploading = false;
  const signature = (x) => [x.status, x.review?.done, x.review?.can_review, x.review?.reply, x.payment?.status, x.paid_amount, x.proofs, (x.payments || []).map((p) => p.status).join(','), x.balance_due].join('|');
  const secs = () => (lastLeft == null ? null : Math.max(lastLeft - Math.floor((Date.now() - leftAt) / 1000), 0));
  const clock = h('div', { class: 'timer', role: 'timer' });
  const showClock = () => { const s = secs(); clock.textContent = s == null ? '' : `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; };

  async function fetchIt() {
    b = await api(base, { token });
    lastLeft = b.seconds_left ?? null; leftAt = Date.now();
    if (!draft.amount) draft.amount = String(Math.round(Number(b.balance_due)));
  }
  function paymentState() {
    if (type === 'room') return b.payment?.status || null;
    const last = (b.payments || []).slice(-1)[0];
    return last?.status || null;
  }
  function lastReason() { return type === 'room' ? b.payment?.reason : (b.payments || []).filter((p) => p.status === 'REJECTED').slice(-1)[0]?.reason; }

  function draw() {
    const [kind, label] = bkState(b.status);
    const title = type === 'room' ? `${b.property} - ${b.unit}` : b.event_title;
    const open = ['HOLD', 'CONFIRMED'].includes(b.status);
    const waiting = b.status === 'PAYMENT_SUBMITTED' || (type === 'room' && b.status === 'HOLD' && b.payment?.status === 'SUBMITTED');
    const rejected = paymentState() === 'REJECTED';
    const due = Number(b.balance_due);
    const link = location.href;
    const kids = [h('div', { class: 'bk' },
      h('h1', {}, t('Your booking')),
      h('div', { class: 'tkt' },
        h('div', { class: 'tkt-h' }, h('div', {}, h('div', { class: 'muted', style: { color: '#9FB1C6', fontSize: '13px' } }, t('Booking code')), h('div', { class: 'ref' }, b.booking_ref)), h('span', { class: 'badge ' + (waiting ? 'info' : kind) }, t(waiting ? 'Waiting for the agency' : label))),
        h('div', { class: 'tkt-b' }, h('dl', { class: 'kv' },
          h('dt', {}, b.agency), h('dd', {}, title),
          type === 'room' ? [h('dt', {}, t('Dates')), h('dd', {}, `${dt(b.check_in)} - ${dt(b.check_out)}`), h('dt', {}, t('Guests')), h('dd', {}, String(b.guests))]
            : [h('dt', {}, t('Dates')), h('dd', {}, `${dt(b.starts_on)}${b.ends_on !== b.starts_on ? ' - ' + dt(b.ends_on) : ''}`), h('dt', {}, t('Seats')), h('dd', {}, String(b.seats))],
          h('dt', {}, t('Total price')), h('dd', {}, money(b.total_amount, b.currency)), h('dt', {}, t('Paid so far')), h('dd', {}, money(b.paid_amount, b.currency)),
          due > 0 && b.status !== 'CANCELLED' && b.status !== 'EXPIRED' ? [h('dt', {}, t('Still to pay')), h('dd', {}, money(due, b.currency))] : null))),
      b.status === 'HOLD' && !waiting && b.seconds_left != null ? h('div', { class: 'note' }, h('div', { style: { fontWeight: 600 } }, t('Time left to pay')), clock) : null,
      b.status === 'CONFIRMED' ? h('div', { class: 'note ok' }, t('Your booking is confirmed.'), due > 0 ? ` ${t('Pay the rest to the agency directly.')}` : '') : null,
      b.status === 'EXPIRED' ? h('div', { class: 'note' }, t('The time is over and this was released. You can book again.'), ' ', h('a', { href: '#/' }, t('Find something to book'))) : null,
      b.status === 'CANCELLED' ? h('div', { class: 'note bad' }, t('This booking was cancelled.')) : null,
      rejected && open ? h('div', { class: 'note bad' }, t('The agency could not find your payment:'), ' ', h('b', {}, lastReason() || ''), ' ', t('Please check and send the details again.')) : null,
      waiting ? h('div', { class: 'note info' }, t('Thank you. The agency will check the money and confirm. You do not need to do anything else. Keep this page.')) : null,
      reviewBox(),
      open && !waiting && due > 0 ? payForm() : null,
      open && b.status === 'CONFIRMED' && due > 0 && !waiting ? null : null,
      h('div', { class: 'pay' }, h('div', { style: { fontWeight: 600 } }, t('Save this page. It is the only way back to your booking:')),
        h('div', { class: 'savelink' }, h('input', { class: 'in', readonly: true, value: link, 'aria-label': 'Link', onfocus: (e) => e.target.select() }),
          h('button', { class: 'btn sm line', type: 'button', onclick: async (e) => { try { await navigator.clipboard.writeText(link); e.target.textContent = t('Copied'); } catch { /* user can copy by hand */ } } }, t('Copy link')))))];
    root.replaceChildren(...kids);
    showClock();
  }

  function reviewBox() {
    const r = b.review;
    if (!r || (!r.can_review && !r.done)) return null;
    if (r.done) return h('div', { class: 'pay' }, h('h2', {}, t('Your review')), h('div', { class: 'rate' }, STAR.repeat(r.rating)), r.comment ? h('p', {}, r.comment) : null,
      r.hidden ? h('div', { class: 'muted' }, t('This review was hidden by the agency.')) : null,
      r.reply ? h('div', { class: 'rv-reply' }, h('b', {}, `${t('Reply from')} ${b.agency}`), h('p', {}, r.reply)) : null);
    let stars = 0;
    const picker = h('div', { class: 'picker', role: 'radiogroup', 'aria-label': t('Your rating') }, [1, 2, 3, 4, 5].map((n) => h('button', { type: 'button', class: 'star', 'aria-label': `${n}`, onclick: () => { stars = n; [...picker.children].forEach((c, i) => c.classList.toggle('on', i < n)); } }, STAR)));
    const text = h('textarea', { class: 'in', rows: 3, maxlength: 2000 }); const msg = h('div', { class: 'err', role: 'alert' });
    return h('div', { class: 'pay' }, h('h2', {}, t(type === 'room' ? 'How was your stay?' : 'How was the trip?')),
      h('form', { style: { display: 'grid', gap: '12px' }, onsubmit: async (ev) => {
        ev.preventDefault(); msg.textContent = '';
        if (!stars) { msg.textContent = t('Choose a rating first.'); return; }
        try { await api(`${base}/review`, { method: 'POST', token, body: { rating: stars, comment: text.value.trim() || null } }); toast(t('Thank you. Your review is now public.')); await refresh(true); } catch (x) { msg.textContent = x.message; }
      } }, field(t('Your rating'), picker), field(t('Your review (optional)'), text), h('button', { class: 'btn', type: 'submit' }, t('Send review')), msg));
  }

  function payForm() {
    const methods = type === 'event' && b.payment_methods?.length ? b.payment_methods : METHODS;
    const method = h('select', { class: 'in' }, methods.map((m) => h('option', { value: m, selected: m === draft.method }, m === 'Bank transfer' || m === 'Other' ? t(m) : m)));
    if (!methods.includes(draft.method)) draft.method = methods[0];
    method.value = draft.method;
    const amount = h('input', { class: 'in', type: 'number', min: 1, step: '1', value: draft.amount, inputmode: 'numeric' });
    const trx = h('input', { class: 'in', maxlength: 80, value: draft.trx }), sender = h('input', { class: 'in', maxlength: 80, value: draft.sender, inputmode: 'tel' }), note = h('input', { class: 'in', maxlength: 300, value: draft.note });
    method.addEventListener('change', () => { draft.method = method.value; }); amount.addEventListener('input', () => { draft.amount = amount.value; });
    trx.addEventListener('input', () => { draft.trx = trx.value; }); sender.addEventListener('input', () => { draft.sender = sender.value; }); note.addEventListener('input', () => { draft.note = note.value; });
    const file = h('input', { type: 'file', accept: 'image/*', hidden: true });
    const msg = h('div', { class: 'err', role: 'alert' });
    const shots = h('div', { class: 'muted' }, b.proofs ? `${t('Screenshots added:')} ${b.proofs}` : '');
    file.addEventListener('change', async () => {
      if (!file.files[0]) return;
      msg.textContent = ''; shots.textContent = t('Uploading...'); uploading = true;
      const fd = new FormData(); fd.append('file', file.files[0]);
      try { const r = await api(`${base}/proof`, { method: 'POST', token, form: fd }); b.proofs = r.proofs; shots.textContent = `${t('Screenshots added:')} ${r.proofs}`; toast(t('Screenshot added.')); }
      catch (e) { shots.textContent = ''; msg.textContent = e.message; } finally { uploading = false; file.value = ''; }
    });
    const send = h('button', { class: 'btn wide', type: 'submit' }, t('I have paid'));
    const min = type === 'room' ? Number(b.minimum_to_confirm) : 0;
    return h('div', { class: 'pay' },
      h('h2', {}, t('Step 1. Send the money')),
      b.pay_to ? [h('div', {}, t('Send the money here:')), h('div', { class: 'payto' }, b.pay_to)] : null,
      type === 'room' && b.status === 'HOLD' && min > 0 ? h('div', { class: 'muted' }, `${t('Send at least')} ${money(min, b.currency)} ${t('to hold it. You can pay the full amount too.')}`) : null,
      h('h2', {}, t('Step 2. Upload the screenshot')), h('div', {}, h('button', { class: 'btn line', type: 'button', onclick: () => file.click() }, t('Add screenshot')), file, ' ', shots),
      h('form', { style: { display: 'grid', gap: '12px' }, onsubmit: async (e) => {
        e.preventDefault(); msg.textContent = '';
        if (!b.proofs) { msg.textContent = t('Pick a screenshot first.'); return; }
        send.disabled = true;
        try { await api(`${base}/payment`, { method: 'POST', token, body: { method: draft.method, amount: String(Number(draft.amount)), trx_id: draft.trx.trim() || null, sender: draft.sender.trim() || null, note: draft.note.trim() || null } }); toast(t('Your payment details are sent.')); await refresh(true); }
        catch (ex) { msg.textContent = ex.message; } finally { send.disabled = false; }
      } },
      h('h2', {}, t('Step 3. Tell us what you paid')), field(t('How did you pay?'), method), field(t('Amount you sent'), amount), field(t('Transaction ID (optional)'), trx), field(t('Number you sent from (optional)'), sender), field(t('Note (optional)'), note), send, msg));
  }

  async function refresh(force) {
    try { await fetchIt(); } catch (e) { root.replaceChildren(h('div', { class: 'bk' }, h('div', { class: 'note bad' }, t('Booking not found. Check the link you saved.')), h('a', { class: 'btn', href: '#/' }, t('Find something to book')))); stop(); return; }
    const s = signature(b);
    if (force || s !== sig) { sig = s; draw(); }
  }
  function stop() { clearInterval(tick); clearInterval(poll); }
  await refresh(true);
  tick = setInterval(() => { if (!document.body.contains(root)) { stop(); return; } showClock(); }, 1000);
  poll = setInterval(() => { if (!document.body.contains(root)) { stop(); return; } if (!uploading && !document.activeElement?.matches?.('input,select,textarea')) refresh(false); }, 12000);
  return root;
}

/* ---------------- router ---------------- */
let seq = 0, pageTitle = null;
async function route() {
  const mine = ++seq;
  pageTitle = null;
  const [path, qs] = (location.hash.slice(1) || '/').split('?');
  const seg = path.split('/').filter(Boolean).map(decodeURIComponent);
  const view = $('#view');
  const q = new URLSearchParams(qs || '');
  for (const a of $('#nav').querySelectorAll('a')) { const on = !seg.length && (a.dataset.kind || '') === (q.get('kind') || ''); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); }
  view.replaceChildren(h('div', { class: 'wrap' }, skeleton()));
  try {
    let node;
    if (!seg.length) node = await home(q);
    else if (seg[0] === 'a' && seg[1]) node = await agencyPage(seg[1]);
    else if (seg[0] === 'p' && seg[2]) node = await propertyPage(seg[1], seg[2]);
    else if (seg[0] === 'e' && seg[2]) node = await eventPage(seg[1], seg[2]);
    else if (seg[0] === 'b' && seg[4]) node = await bookingPage(seg[1], seg[2], seg[3], seg[4]);
    else { location.hash = '#/'; return; }
    if (mine !== seq) return;
    view.replaceChildren(node);
    const titles = { p: 'Trip Sajao', e: 'Trip Sajao', b: 'Your booking - Trip Sajao' };
    document.title = pageTitle || titles[seg[0]] || 'Trip Sajao - book resorts, hotels, houseboats and trips';
    if (seg.length) window.scrollTo(0, 0);
  } catch (e) {
    if (mine !== seq) return;
    view.replaceChildren(h('div', { class: 'wrap' }, h('div', { class: 'empty' }, e.status === 404 ? t('Not found.') : t('Could not load. Please try again.'), ' ', h('a', { href: '#/' }, t('Find something to book')))));
  }
}
window.addEventListener('hashchange', route);
chrome();
route();
