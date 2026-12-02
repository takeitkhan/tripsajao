/*  Trip Sajao ready-made website engine.
 *  A template supplies the look (index.html markup + theme.css) and config.js. This file supplies the pages and the booking flow.
 *
 *  Hooks a template can use in index.html:
 *    [data-ts="brand"]        business name / logo          [data-ts="tagline"]   tagline
 *    [data-ts="menu-main"]    main menu (links + dropdowns)  [data-ts="menu-footer"]  footer menus
 *    [data-ts="contact"]      phone / email / address         [data-ts="social"]    social links
 *    [data-ts="announce"]     announcement banner              [data-ts="view"]      the page that changes
 *    <template id="home">     home page; inside use  <div data-ts-section="stays|trips|blog|gallery|search|about" data-limit="6">
 */
import { TripSajao } from './tripsajao.js';

const CFG = Object.assign({ lang: 'en', currency: 'BDT', homeLimit: 6 }, window.TS_CONFIG || {});
const ts = new TripSajao({ api: CFG.api, key: CFG.key });
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const view = () => $('[data-ts="view"]');

// ------------------------------------------------------------------ text, safe html
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safeUrl = (u) => (/^(https?:|mailto:|tel:|\/|#)/i.test(u || '') ? u : '#');
function md(src = '') {                      // tiny, safe markdown: headings, bold, italic, links, lists, paragraphs
  const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, a, u) => `<a href="${esc(safeUrl(u.replace(/&amp;/g, '&')))}" rel="noopener">${a}</a>`);
  return src.split(/\n{2,}/).map((b) => {
    b = b.trim(); if (!b) return '';
    const h = b.match(/^(#{1,3})\s+(.*)$/); if (h) return `<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`;
    if (/^[-*]\s/.test(b)) return '<ul>' + b.split('\n').map((l) => `<li>${inline(l.replace(/^[-*]\s+/, ''))}</li>`).join('') + '</ul>';
    return `<p>${inline(b).replace(/\n/g, '<br>')}</p>`;
  }).join('');
}

const STR = {
  en: { stays: 'Stays', trips: 'Trips', blog: 'Blog', gallery: 'Gallery', home: 'Home', search: 'Find a stay', checkIn: 'Check-in', checkOut: 'Check-out', guests: 'Guests',
    searchBtn: 'Search', seeAll: 'See all', from: 'from', night: 'night', nights: 'nights', perNight: 'per night', reserve: 'Reserve', bookTrip: 'Book seats', seats: 'Seats', left: 'left',
    soldOut: 'Sold out', available: 'Available', unavailable: 'Not available for these dates', pickDates: 'Choose your dates to see prices', rooms: 'Rooms & cabins', amenities: 'What is included',
    name: 'Full name', email: 'Email', phone: 'Phone', notes: 'Anything we should know?', cancel: 'Cancel', continue: 'Continue', total: 'Total', deposit: 'Deposit to pay now', holdMsg: 'Held for you for',
    minutes: 'minutes', ref: 'Booking reference', payNow: 'How to pay', itinerary: 'Plan', included: 'Included', notIncluded: 'Not included', pickup: 'Pickup', empty: 'Nothing here yet.',
    notFound: 'We could not find that page.', back: 'Back', day: 'Day', upload: 'Upload payment screenshot', method: 'Paid with', amount: 'Amount paid', trx: 'Transaction ID',
    sender: 'Sender number', submitPay: 'I have paid', status: 'Status', pendingCheck: 'We received your payment details. The team will check and confirm by email.', expired: 'The hold ran out. Please book again.',
    contactUs: 'Contact us', readMore: 'Read more', upcoming: 'Upcoming trips', packagesT: 'Trip packages', holdStayDone: 'Your room is held. Pay the deposit to confirm it.', contactToPay: 'Call or message us with the reference to pay the deposit',
    people: 'people', loading: 'Loading…', error: 'Something went wrong', needFields: 'Please fill in your name and email.', day2: 'Days', startsOn: 'Starts', price: 'Price', whyUs: 'About us', ok: 'OK', copy: 'Copy', due: 'Balance due', st_HOLD: 'Waiting for payment', st_PAYMENT_SUBMITTED: 'Checking payment', st_CONFIRMED: 'Confirmed', st_CANCELLED: 'Cancelled', st_EXPIRED: 'Expired' },
  bn: { stays: 'থাকার জায়গা', trips: 'ট্রিপ', blog: 'ব্লগ', gallery: 'গ্যালারি', home: 'হোম', search: 'থাকার জায়গা খুঁজুন', checkIn: 'চেক-ইন', checkOut: 'চেক-আউট', guests: 'অতিথি',
    searchBtn: 'খুঁজুন', seeAll: 'সব দেখুন', from: 'শুরু', night: 'রাত', nights: 'রাত', perNight: 'প্রতি রাত', reserve: 'রিজার্ভ করুন', bookTrip: 'সিট বুক করুন', seats: 'সিট', left: 'বাকি',
    soldOut: 'সিট শেষ', available: 'খালি আছে', unavailable: 'এই তারিখে খালি নেই', pickDates: 'দাম দেখতে তারিখ বেছে নিন', rooms: 'রুম ও কেবিন', amenities: 'যা যা আছে',
    name: 'পুরো নাম', email: 'ইমেইল', phone: 'ফোন', notes: 'আমাদের কিছু জানানোর আছে?', cancel: 'বাতিল', continue: 'এগিয়ে যান', total: 'মোট', deposit: 'এখন যে অগ্রিম দিতে হবে', holdMsg: 'আপনার জন্য ধরে রাখা হয়েছে',
    minutes: 'মিনিট', ref: 'বুকিং রেফারেন্স', payNow: 'কীভাবে টাকা দেবেন', itinerary: 'ভ্রমণসূচি', included: 'যা অন্তর্ভুক্ত', notIncluded: 'যা অন্তর্ভুক্ত নয়', pickup: 'পিকআপ', empty: 'এখনো কিছু নেই।',
    notFound: 'পাতাটি পাওয়া যায়নি।', back: 'ফিরে যান', day: 'দিন', upload: 'পেমেন্টের স্ক্রিনশট দিন', method: 'যেভাবে দিয়েছেন', amount: 'কত টাকা দিয়েছেন', trx: 'ট্রানজাকশন আইডি',
    sender: 'যে নম্বর থেকে পাঠিয়েছেন', submitPay: 'আমি টাকা দিয়েছি', status: 'অবস্থা', pendingCheck: 'আপনার পেমেন্টের তথ্য পেয়েছি। আমাদের টিম যাচাই করে ইমেইলে জানাবে।', expired: 'সময় শেষ। আবার বুক করুন।',
    contactUs: 'যোগাযোগ', readMore: 'আরও পড়ুন', upcoming: 'আসন্ন ট্রিপ', packagesT: 'ট্রিপ প্যাকেজ', holdStayDone: 'আপনার রুম ধরে রাখা হয়েছে। অগ্রিম দিয়ে নিশ্চিত করুন।', contactToPay: 'অগ্রিম দিতে রেফারেন্সসহ আমাদের ফোন বা মেসেজ করুন',
    people: 'জন', loading: 'লোড হচ্ছে…', error: 'কিছু একটা ভুল হয়েছে', needFields: 'নাম ও ইমেইল দিন।', day2: 'দিন', startsOn: 'শুরু', price: 'দাম', whyUs: 'আমাদের সম্পর্কে', ok: 'ঠিক আছে', copy: 'কপি', due: 'বাকি টাকা', st_HOLD: 'পেমেন্টের অপেক্ষায়', st_PAYMENT_SUBMITTED: 'পেমেন্ট যাচাই হচ্ছে', st_CONFIRMED: 'নিশ্চিত', st_CANCELLED: 'বাতিল', st_EXPIRED: 'মেয়াদ শেষ' },
};
let lang = (() => { try { return localStorage.getItem('ts.lang') || CFG.lang; } catch { return CFG.lang; } })();
const L = (k) => (STR[lang] || STR.en)[k] ?? STR.en[k] ?? k;
const money = (n, cur) => new Intl.NumberFormat(lang === 'bn' ? 'bn-BD' : 'en-BD', { style: 'currency', currency: cur || CFG.currency, maximumFractionDigits: 0 }).format(Number(n));
const dateFmt = (d) => new Date(d + (String(d).length === 10 ? 'T00:00' : '')).toLocaleDateString(lang === 'bn' ? 'bn-BD' : 'en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const todayISO = (add = 0) => { const d = new Date(); d.setDate(d.getDate() + add); return d.toISOString().slice(0, 10); };
const nightsBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 864e5);

// ------------------------------------------------------------------ state
const S = { company: {}, menus: [], properties: null };
const slugOf = (s) => String(s || '').toLowerCase();
async function allProperties() { return (S.properties ||= await ts.properties()); }
const cover = (p) => (p.metadata?.media || []).find((m) => m.type !== 'video')?.url || '';
const typeLabel = (t) => ({ HOTEL: 'Hotel', RESORT: 'Resort', HOUSEBOAT: 'Houseboat' }[t] || t);

// ------------------------------------------------------------------ cards (templates style these classes)
const stayCard = (p, extra = '', q = '') => `<a class="card card-stay" href="#/stay/${esc(p.slug)}${esc(q)}">
  <div class="card-img" style="background-image:url('${esc(cover(p))}')"><span class="chip">${esc(typeLabel(p.type))}</span></div>
  <div class="card-body"><h3>${esc(p.name)}</h3><p class="muted">${esc(p.location || p.city || '')}</p>${extra}</div></a>`;
const tripCard = (e) => `<a class="card card-trip" href="#/trip/${esc(e.slug)}">
  <div class="card-img" style="background-image:url('${esc(e.cover_image || '')}')"><span class="chip">${esc(dateFmt(e.starts_on))}</span></div>
  <div class="card-body"><h3>${esc(e.title)}</h3><p class="muted">${esc(e.location || '')}${e.ends_on ? ' · ' + (nightsBetween(e.starts_on, e.ends_on) + 1) + ' ' + L('day2') : ''}</p>
  <p class="price">${esc(money(e.price, e.currency))}<small> / ${L('people') === 'people' ? 'person' : 'জন'}</small></p></div></a>`;
const postCard = (b) => `<a class="card card-post" href="#/blog/${esc(b.slug)}">
  ${b.payload?.cover_image ? `<div class="card-img" style="background-image:url('${esc(b.payload.cover_image)}')"></div>` : ''}
  <div class="card-body"><h3>${esc(b.title)}</h3><p class="muted">${esc(b.payload?.excerpt || '')}</p></div></a>`;
const grid = (html, cls = '') => `<div class="grid ${cls}">${html || `<p class="muted">${L('empty')}</p>`}</div>`;
const loading = () => { view().innerHTML = `<p class="loading">${L('loading')}</p>`; };
const fail = (e) => { view().innerHTML = `<div class="notice error"><p>${esc(e?.message || L('error'))}</p></div>`; };

// ------------------------------------------------------------------ chrome: brand, menus, footer
function href(url) {
  if (/^https?:|^mailto:|^tel:|^#/.test(url)) return url;
  if (url === '/' || url === '') return '#/';
  const m = url.match(/^\/([^/?#]+)(?:\/(.*))?$/); if (!m) return '#/';
  if (['stays', 'trips', 'blog', 'gallery'].includes(m[1])) return '#/' + m[1];
  return '#/page/' + m[1];
}
const linkHtml = (l) => `<a href="${esc(href(l.url))}"${l.new_tab ? ' target="_blank" rel="noopener"' : ''}>${esc(l.label)}</a>`;
function drawChrome() {
  const c = S.company, name = c.name || 'Travel';
  document.title = name + (c.tagline ? ' - ' + c.tagline : '');
  $$('[data-ts="brand"]').forEach((el) => { el.innerHTML = (c.logo_url ? `<img src="${esc(c.logo_url)}" alt="">` : '') + `<span>${esc(name)}</span>`; });
  $$('[data-ts="tagline"]').forEach((el) => { el.textContent = c.tagline || ''; });
  const main = S.menus.find((m) => m.payload.position === 'main');
  const mainItems = main ? main.payload.items : [{ label: L('stays'), url: '/stays' }, { label: L('trips'), url: '/trips' }, { label: L('blog'), url: '/blog' }];
  $$('[data-ts="menu-main"]').forEach((el) => {
    el.innerHTML = mainItems.map((i) => (i.children?.length
      ? `<div class="has-sub">${linkHtml(i)}<div class="sub">${i.children.map(linkHtml).join('')}</div></div>` : linkHtml(i))).join('');
  });
  $$('[data-ts="menu-footer"]').forEach((el) => {
    el.innerHTML = S.menus.filter((m) => m.payload.position === 'footer').map((m) => `<div class="fmenu"><h4>${esc(m.title.replace(/^Footer\s*[-–]\s*/i, ''))}</h4>${m.payload.items.map(linkHtml).join('')}</div>`).join('');
  });
  $$('[data-ts="contact"]').forEach((el) => {
    el.innerHTML = [c.phone && `<a href="tel:${esc(c.phone)}">${esc(c.phone)}</a>`, c.email && `<a href="mailto:${esc(c.email)}">${esc(c.email)}</a>`, c.address && `<span>${esc(c.address)}</span>`].filter(Boolean).join('');
  });
  $$('[data-ts="social"]').forEach((el) => { el.innerHTML = Object.entries(c.social || {}).map(([k, u]) => `<a href="${esc(safeUrl(u))}" target="_blank" rel="noopener">${esc(k)}</a>`).join(''); });
  $$('[data-ts="lang"]').forEach((el) => { el.textContent = lang === 'bn' ? 'EN' : 'বাংলা'; el.onclick = () => { lang = lang === 'bn' ? 'en' : 'bn'; try { localStorage.setItem('ts.lang', lang); } catch { /* private mode */ } drawChrome(); route(); }; });
  $$('[data-i18n]').forEach((el) => { el.textContent = L(el.dataset.i18n); });
}
async function drawAnnounce() {
  const el = $('[data-ts="announce"]'); if (!el) return;
  try {
    const now = Date.now();
    const a = (await ts.content('announcement', { limit: 5 })).items.filter((x) => x.status === 'PUBLISHED' && (!x.payload.starts_at || Date.parse(x.payload.starts_at) <= now) && (!x.payload.ends_at || Date.parse(x.payload.ends_at) >= now))[0];
    el.hidden = !a; if (a) { el.className = 'announce ' + (a.payload.severity || 'info'); el.textContent = a.payload.message; }
  } catch { el.hidden = true; }
}

// ------------------------------------------------------------------ search box (used on home and the stays page)
function searchBox(onGo, vals = {}) {
  return `<form class="searchbox" data-search>
    <label>${L('checkIn')}<input type="date" name="in" min="${todayISO()}" value="${esc(vals.in || '')}" required></label>
    <label>${L('checkOut')}<input type="date" name="out" min="${todayISO(1)}" value="${esc(vals.out || '')}" required></label>
    <label>${L('guests')}<input type="number" name="guests" min="1" max="20" value="${esc(vals.guests || 2)}"></label>
    <button class="btn" type="submit">${L('searchBtn')}</button></form>`;
}
function wireSearch(root, go) {
  const f = $('[data-search]', root); if (!f) return;
  f.in.addEventListener('change', () => { if (!f.out.value || f.out.value <= f.in.value) { const d = new Date(f.in.value); d.setDate(d.getDate() + 1); f.out.value = d.toISOString().slice(0, 10); } f.out.min = f.in.value; });
  f.addEventListener('submit', (e) => { e.preventDefault(); go({ in: f.in.value, out: f.out.value, guests: f.guests.value }); });
}
const qs = (o) => '?' + new URLSearchParams(Object.entries(o).filter(([, v]) => v)).toString();

// ------------------------------------------------------------------ pages
async function home() {
  const tpl = $('#home');
  view().innerHTML = tpl ? tpl.innerHTML : '';
  const jobs = $$('[data-ts-section]', view()).map(async (el) => {
    const kind = el.dataset.tsSection, limit = Number(el.dataset.limit) || CFG.homeLimit;
    try {
      if (kind === 'search') { el.innerHTML = searchBox(); wireSearch(el, (v) => { location.hash = '#/stays' + qs(v); }); }
      else if (kind === 'stays') el.innerHTML = grid((await allProperties()).slice(0, limit).map((p) => stayCard(p)).join(''));
      else if (kind === 'trips') {
        const ev = (await ts.events({ limit })).slice(0, limit);
        el.innerHTML = grid(ev.map(tripCard).join(''));
      } else if (kind === 'blog') el.innerHTML = grid((await ts.content('blog', { limit })).items.filter((b) => b.status === 'PUBLISHED').map(postCard).join(''));
      else if (kind === 'gallery') {
        const g = (await ts.content('gallery', { limit: 3 })).items.filter((x) => x.status === 'PUBLISHED').flatMap((x) => x.payload.items || []).filter((m) => m.type !== 'video').slice(0, limit);
        el.innerHTML = `<div class="gallery">${g.map((m) => `<img loading="lazy" src="${esc(m.url)}" alt="${esc(m.caption || '')}">`).join('')}</div>`;
      } else if (kind === 'about') el.innerHTML = md(S.company.tagline || '');
      else if (kind === 'types') {
        const types = [...new Set((await allProperties()).map((p) => p.type))];
        el.innerHTML = `<div class="types">${types.map((t) => `<a href="#/stays?type=${t}">${esc(typeLabel(t))}</a>`).join('')}</div>`;
      }
    } catch { el.innerHTML = ''; }
    if (['stays', 'trips', 'blog', 'gallery'].includes(kind) && !el.querySelector('.card, .gallery img')) el.closest('section')?.remove();   // nothing to show: hide the whole block
  });
  await Promise.all(jobs);
}

async function stays(params) {
  loading();
  const all = await allProperties();
  const type = params.get('type'), inD = params.get('in'), outD = params.get('out'), guests = Number(params.get('guests')) || 1;
  const types = [...new Set(all.map((p) => p.type))];
  let list = type ? all.filter((p) => p.type === type) : all;
  let extra = {};
  if (inD && outD && outD > inD) {
    const res = await Promise.all(list.map((p) => ts.availability(p.id, inD, outD, guests).then((u) => [p.id, u]).catch(() => [p.id, []])));
    res.forEach(([id, u]) => { extra[id] = u; });
    list = list.filter((p) => extra[p.id].length);
  }
  const tabs = `<nav class="filters"><a class="${!type ? 'on' : ''}" href="#/stays${qs({ in: inD, out: outD, guests: params.get('guests') })}">${L('seeAll')}</a>${types.map((t) => `<a class="${type === t ? 'on' : ''}" href="#/stays${qs({ type: t, in: inD, out: outD, guests: params.get('guests') })}">${esc(typeLabel(t))}</a>`).join('')}</nav>`;
  view().innerHTML = `<section class="page"><h1>${L('stays')}</h1>${searchBox(null, { in: inD, out: outD, guests })}${tabs}${grid(list.map((p) => {
    const u = extra[p.id]; const keep = inD && outD ? qs({ in: inD, out: outD, guests: params.get('guests') }) : ''; const best = u && u.length ? u.map((x) => Number(x.total)).sort((a, b) => a - b)[0] : null;
    return stayCard(p, best != null ? `<p class="price">${L('from')} ${esc(money(best, u[0].currency))}<small> / ${nightsBetween(inD, outD)} ${L('nights')}</small></p><p class="ok">${u.length} ${L('available')}</p>` : '', keep);
  }).join(''))}</section>`;
  wireSearch(view(), (v) => { location.hash = '#/stays' + qs({ ...v, type }); });
}

async function stay(slug, params) {
  loading();
  const p = (await allProperties()).find((x) => x.slug === slug);
  if (!p) return notFound();
  const [units] = await Promise.all([ts.units(p.id)]);
  const media = (p.metadata?.media || []);
  const am = p.metadata?.amenities || [];
  const inD = params.get('in') || '', outD = params.get('out') || '', guests = params.get('guests') || 2;
  view().innerHTML = `<article class="page detail">
    <a class="back" href="#/stays">← ${L('back')}</a>
    <header><h1>${esc(p.name)}</h1><p class="muted">${esc(typeLabel(p.type))} · ${esc(p.location || p.city || '')}</p></header>
    <div class="hero-gallery">${media.filter((m) => m.type !== 'video').slice(0, 5).map((m, i) => `<img class="g${i}" src="${esc(m.url)}" alt="">`).join('')}</div>
    <div class="cols"><div class="main">${md(p.metadata?.description || '')}${p.getting_there ? `<h3>${L('pickup')}</h3><p>${esc(p.getting_there)}</p>` : ''}
      ${am.length ? `<h3>${L('amenities')}</h3><ul class="amenities">${am.map((a) => `<li>${a.type === 'svg' ? `<img src="${esc(a.icon)}" alt="">` : ''}${esc(a.name)}</li>`).join('')}</ul>` : ''}</div>
    <aside class="side"><h3>${L('rooms')}</h3>${searchBox(null, { in: inD, out: outD, guests })}<div id="units"></div></aside></div></article>`;
  const box = $('#units');
  const draw = async (v) => {
    if (!(v.in && v.out && v.out > v.in)) { box.innerHTML = units.map((u) => unitRow(u, null)).join('') + `<p class="muted">${L('pickDates')}</p>`; wireUnits(p, null); return; }
    box.innerHTML = `<p class="loading">${L('loading')}</p>`;
    try {
      const av = await ts.availability(p.id, v.in, v.out, Number(v.guests) || 1);
      const free = new Map(av.map((a) => [a.unit_id, a]));
      box.innerHTML = units.map((u) => unitRow(u, free.get(u.id) || false, v)).join('');
      wireUnits(p, v);
    } catch (e) { box.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
  };
  wireSearch(view(), (v) => { history.replaceState(null, '', '#/stay/' + slug + qs(v)); draw(v); });
  draw({ in: inD, out: outD, guests });
}
function unitRow(u, a, v) {
  const price = a ? `<p class="price">${esc(money(a.total, a.currency))}<small> / ${nightsBetween(v.in, v.out)} ${L('nights')}</small></p>` : '';
  const state = a === null ? '' : a ? `<button class="btn" data-reserve="${esc(u.id)}">${L('reserve')}</button>` : `<span class="muted">${L('unavailable')}</span>`;
  return `<div class="unit"><div><strong>${esc(u.unit_name)}</strong><p class="muted">${u.capacity} ${L('guests').toLowerCase()}</p>
    <p class="tags">${(u.facilities || []).slice(0, 4).map((f) => `<span>${esc(f.name)}</span>`).join('')}</p></div><div class="unit-r">${price}${state}</div></div>`;
}
function wireUnits(p, v) {
  $$('[data-reserve]').forEach((b) => b.addEventListener('click', () => reserveModal(p, b.dataset.reserve, v)));
}

// ------------------------------------------------------------------ dialogs
function dialog(html, { wide = false } = {}) {
  const d = document.createElement('dialog'); d.className = 'ts-dialog' + (wide ? ' wide' : '');
  d.innerHTML = `<div class="dlg">${html}</div>`; document.body.append(d); d.showModal();
  d.addEventListener('close', () => d.remove());
  d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  return d;
}
const customerFields = (phoneReq = false) => `<label>${L('name')}<input name="name" required maxlength="120" autocomplete="name"></label>
  <label>${L('email')}<input name="email" type="email" required autocomplete="email"></label>
  <label>${L('phone')}<input name="phone" type="tel" maxlength="40" autocomplete="tel"${phoneReq ? ' required' : ''}></label>
  <label>${L('notes')}<textarea name="notes" rows="2" maxlength="1000"></textarea></label>`;
const customerOf = (f) => ({ name: f.name.value.trim(), email: f.email.value.trim(), phone: f.phone.value.trim() || null, notes: f.notes.value.trim() || null });

function reserveModal(p, unitId, v) {
  const unit = $$('.unit').find((x) => $('[data-reserve]', x)?.dataset.reserve === unitId);
  const d = dialog(`<h2>${esc(p.name)}</h2><p class="muted">${dateFmt(v.in)} → ${dateFmt(v.out)} · ${nightsBetween(v.in, v.out)} ${L('nights')}</p>
    <form>${customerFields()}<p class="err" hidden></p><div class="row"><button type="button" class="btn ghost" data-close>${L('cancel')}</button><button class="btn" type="submit">${L('reserve')}</button></div></form>`);
  $('[data-close]', d).onclick = () => d.close();
  $('form', d).addEventListener('submit', async (e) => {
    e.preventDefault(); const f = e.target, err = $('.err', f), btn = $('[type=submit]', f); err.hidden = true; btn.disabled = true;
    try {
      const h = await ts.holdStay({ unitId, checkIn: v.in, checkOut: v.out, guests: Number(v.guests) || 1, customer: customerOf(f) });
      const c = S.company; const wa = (c.phone || '').replace(/[^\d]/g, '');
      d.querySelector('.dlg').innerHTML = `<h2>${L('holdStayDone')}</h2>
        <dl class="facts"><dt>${L('ref')}</dt><dd><strong>${esc(h.booking_ref)}</strong></dd><dt>${L('total')}</dt><dd>${esc(money(h.total_amount, h.currency))}</dd>
        <dt>${L('deposit')}</dt><dd>${esc(money(h.deposit_amount, h.currency))}</dd><dt>${L('holdMsg')}</dt><dd><span data-count>${Math.round(h.seconds_remaining / 60)}</span> ${L('minutes')}</dd></dl>
        <p>${L('contactToPay')}:</p><p class="contactline">${c.phone ? `<a href="tel:${esc(c.phone)}">${esc(c.phone)}</a>` : ''}${wa ? ` <a href="https://wa.me/${wa}?text=${encodeURIComponent(h.booking_ref)}" target="_blank" rel="noopener">WhatsApp</a>` : ''}${c.email ? ` <a href="mailto:${esc(c.email)}?subject=${encodeURIComponent(h.booking_ref)}">${esc(c.email)}</a>` : ''}</p>
        <div class="row"><button class="btn" data-close>${L('ok')}</button></div>`;
      $('[data-close]', d).onclick = () => d.close();
      const end = Date.parse(h.hold_expires_at), cnt = $('[data-count]', d);
      const t = setInterval(() => { if (!d.isConnected) return clearInterval(t); cnt.textContent = Math.max(0, Math.ceil((end - Date.now()) / 60000)); }, 15000);
    } catch (x) { err.textContent = x.message; err.hidden = false; btn.disabled = false; }
  });
}

// ------------------------------------------------------------------ trips
const BK = { save(ref, token) { try { localStorage.setItem('ts.bk.' + ref, token); } catch { /* ignore */ } }, get(ref) { try { return localStorage.getItem('ts.bk.' + ref); } catch { return null; } } };

async function trips() {
  loading();
  const [ev, pk] = await Promise.all([ts.events({ limit: 50 }), ts.packages({ limit: 50 }).catch(() => [])]);
  const upcoming = ev;
  view().innerHTML = `<section class="page"><h1>${L('upcoming')}</h1>${grid(upcoming.map(tripCard).join(''))}
    ${pk.length ? `<h2>${L('packagesT')}</h2>${grid(pk.map((x) => `<div class="card card-pkg"><div class="card-img" style="background-image:url('${esc(x.cover_image || '')}')"></div><div class="card-body"><h3>${esc(x.title)}</h3><p class="muted">${esc(x.location || '')} · ${x.duration_days} ${L('day2')}</p><p class="price">${L('from')} ${esc(money(x.starting_price, x.currency))}</p></div></div>`).join(''))}` : ''}</section>`;
}

async function trip(slug) {
  loading();
  const e = await ts.event(slug);
  const left = e.seats_left ?? e.seats_available ?? null;
  view().innerHTML = `<article class="page detail"><a class="back" href="#/trips">← ${L('back')}</a>
    <header><h1>${esc(e.title)}</h1><p class="muted">${esc(e.location || '')} · ${dateFmt(e.starts_on)}${e.ends_on ? ' → ' + dateFmt(e.ends_on) : ''}</p></header>
    ${e.cover_image ? `<img class="cover" src="${esc(e.cover_image)}" alt="">` : ''}
    <div class="cols"><div class="main">${md(e.description || e.summary || '')}
      ${(e.itinerary || []).length ? `<h3>${L('itinerary')}</h3><ol class="itin">${e.itinerary.map((d) => `<li><strong>${L('day')} ${d.day}: ${esc(d.title)}</strong><p>${esc(d.details || '')}</p></li>`).join('')}</ol>` : ''}
      ${(e.inclusions || []).length ? `<h3>${L('included')}</h3><ul class="ticks">${e.inclusions.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      ${(e.exclusions || []).length ? `<h3>${L('notIncluded')}</h3><ul class="crosses">${e.exclusions.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      ${e.pickup_location ? `<h3>${L('pickup')}</h3><p>${esc(e.pickup_location)}</p>` : ''}</div>
    <aside class="side"><p class="price big">${esc(money(e.price, e.currency))}<small> / ${lang === 'bn' ? 'জন' : 'person'}</small></p>
      ${left !== null ? `<p class="${left > 0 ? 'ok' : 'muted'}">${left > 0 ? left + ' ' + L('left') : L('soldOut')}</p>` : ''}
      <button class="btn" data-book ${left === 0 ? 'disabled' : ''}>${L('bookTrip')}</button></aside></div></article>`;
  $('[data-book]').onclick = () => tripModal(e, left);
}
function tripModal(e, left) {
  const d = dialog(`<h2>${esc(e.title)}</h2><form><label>${L('seats')}<input type="number" name="seats" min="1" max="${Math.min(left || 10, 10)}" value="1"></label>${customerFields(true)}
    <p class="err" hidden></p><div class="row"><button type="button" class="btn ghost" data-close>${L('cancel')}</button><button class="btn" type="submit">${L('continue')}</button></div></form>`);
  $('[data-close]', d).onclick = () => d.close();
  $('form', d).addEventListener('submit', async (ev) => {
    ev.preventDefault(); const f = ev.target, err = $('.err', f), btn = $('[type=submit]', f); err.hidden = true; btn.disabled = true;
    try {
      const h = await ts.holdEvent(e.id, Number(f.seats.value) || 1, customerOf(f));
      BK.save(h.booking_ref, h.token); d.close(); location.hash = '#/booking/' + h.booking_ref;
    } catch (x) { err.textContent = x.message; err.hidden = false; btn.disabled = false; }
  });
}

async function booking(ref) {
  loading();
  const token = BK.get(ref);
  if (!token) { view().innerHTML = `<div class="notice"><p>${L('notFound')}</p></div>`; return; }
  let b; try { b = await ts.eventBooking(ref, token); } catch (e) { return fail(e); }
  const due = Number(b.balance_due);
  const methods = b.payment_methods || [];
  const pay = b.status === 'HOLD' ? `<form class="paybox"><h3>${L('payNow')}</h3>
      <label>${L('upload')}<input type="file" name="file" accept="image/*" required></label>
      <label>${L('method')}<select name="method">${methods.map((m) => `<option>${esc(m)}</option>`).join('') || '<option>bKash</option>'}</select></label>
      <label>${L('amount')}<input type="number" name="amount" min="1" max="${due}" value="${due}" required></label>
      <label>${L('trx')}<input name="trx" maxlength="80"></label><label>${L('sender')}<input name="sender" maxlength="80"></label>
      <p class="err" hidden></p><button class="btn" type="submit">${L('submitPay')}</button></form>` : '';
  const msg = { PAYMENT_SUBMITTED: L('pendingCheck'), EXPIRED: L('expired') }[b.status] || '';
  view().innerHTML = `<section class="page narrow"><h1>${esc(b.event_title)}</h1>
    <dl class="facts"><dt>${L('ref')}</dt><dd><strong>${esc(b.booking_ref)}</strong></dd><dt>${L('status')}</dt><dd><span class="chip">${esc(L('st_' + b.status))}</span></dd><dt>${L('seats')}</dt><dd>${b.seats}</dd>
    <dt>${L('total')}</dt><dd>${esc(money(b.total_amount, b.currency))}</dd>${due > 0 ? `<dt>${L('due')}</dt><dd>${esc(money(due, b.currency))}</dd>` : ''}
    ${b.hold_expires_at ? `<dt>${L('holdMsg')}</dt><dd data-count></dd>` : ''}</dl>${msg ? `<p class="notice">${msg}</p>` : ''}${pay}</section>`;
  const cnt = $('[data-count]'); if (cnt && b.hold_expires_at) { const end = Date.parse(b.hold_expires_at); const tick = () => { const s = Math.max(0, Math.round((end - Date.now()) / 1000)); cnt.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; if (!s) booking(ref); }; tick(); const t = setInterval(() => { if (!cnt.isConnected) clearInterval(t); else tick(); }, 1000); }
  const f = $('.paybox'); if (!f) return;
  f.addEventListener('submit', async (ev) => {
    ev.preventDefault(); const err = $('.err', f), btn = $('[type=submit]', f); err.hidden = true; btn.disabled = true;
    try {
      await ts.uploadProof(ref, token, f.file.files[0]);
      await ts.submitPayment(ref, token, { method: f.method.value, amount: f.amount.value, trx_id: f.trx.value.trim() || null, sender: f.sender.value.trim() || null });
      booking(ref);
    } catch (x) { err.textContent = x.message; err.hidden = false; btn.disabled = false; }
  });
}

// ------------------------------------------------------------------ blog, pages, gallery
async function blogList() { loading(); const r = (await ts.content('blog')).items.filter((b) => b.status === 'PUBLISHED'); view().innerHTML = `<section class="page"><h1>${L('blog')}</h1>${grid(r.map(postCard).join(''))}</section>`; }
async function blogPost(slug) {
  loading(); const b = await ts.contentItem('blog', slug);
  view().innerHTML = `<article class="page narrow"><a class="back" href="#/blog">← ${L('back')}</a>${b.payload.cover_image ? `<img class="cover" src="${esc(b.payload.cover_image)}" alt="">` : ''}<h1>${esc(b.title)}</h1><p class="muted">${esc(b.payload.author || '')}</p><div class="prose">${md(b.payload.body_markdown)}</div></article>`;
}
async function pageView(slug) {
  loading(); const p = await ts.contentItem('page', slug);
  view().innerHTML = `<article class="page narrow"><h1>${esc(p.title)}</h1><div class="prose">${md(p.payload.body_markdown)}</div></article>`;
  document.title = (p.payload.seo_title || p.title) + ' - ' + (S.company.name || '');
}
async function galleryView() {
  loading(); const g = (await ts.content('gallery')).items.filter((x) => x.status === 'PUBLISHED');
  view().innerHTML = `<section class="page"><h1>${L('gallery')}</h1>${g.length ? g.map((x) => `<h3>${esc(x.title)}</h3><div class="gallery">${(x.payload.items || []).filter((m) => m.type !== 'video').map((m) => `<img loading="lazy" src="${esc(m.url)}" alt="${esc(m.caption || '')}">`).join('')}</div>`).join('') : `<p class="muted">${L('empty')}</p>`}</section>`;
}
const notFound = () => { view().innerHTML = `<div class="notice"><h2>404</h2><p>${L('notFound')}</p><p><a href="#/">${L('home')}</a></p></div>`; };

// ------------------------------------------------------------------ router
async function route() {
  const [path, query = ''] = location.hash.replace(/^#/, '').split('?'); const params = new URLSearchParams(query);
  const seg = path.split('/').filter(Boolean); const arg = decodeURIComponent(seg[1] || '');
  scrollTo(0, 0); $$('dialog.ts-dialog').forEach((d) => d.close());
  document.body.dataset.route = seg[0] || 'home';
  try {
    switch (seg[0]) {
      case undefined: return await home();
      case 'stays': return await stays(params);
      case 'stay': return await stay(arg, params);
      case 'trips': return await trips();
      case 'trip': return await trip(arg);
      case 'booking': return await booking(arg);
      case 'blog': return arg ? await blogPost(arg) : await blogList();
      case 'gallery': return await galleryView();
      case 'page': return await pageView(arg);
      default: return notFound();
    }
  } catch (e) { if (e.status === 404) notFound(); else fail(e); }
}

async function start() {
  try { [S.company, S.menus] = await Promise.all([ts.company().catch(() => ({})), ts.menus().catch(() => [])]); } catch { /* chrome falls back */ }
  drawChrome(); drawAnnounce(); route();
  allProperties().then((ps) => { const img = ps.map(cover).find(Boolean); if (img) $$('[data-ts="hero-image"]').forEach((el) => { el.style.backgroundImage = `url('${img.replace(/'/g, '%27')}')`; }); }).catch(() => {});
  addEventListener('hashchange', route);
}
start();
