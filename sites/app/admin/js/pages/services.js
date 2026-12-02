// Get Website and Get Mobile Apps: the price list for what we build, a request form, and our replies.
import { get, post } from '../api.js';
import { h, btn, field, inp, area, modal, table, badge, pageHead, money, fmtDate, toast, icon } from '../ui.js';
import { t, getLang } from '../i18n.js';
import { withDocs } from '../docs.js';

const STATUS = { NEW: ['warn', 'Received'], IN_PROGRESS: ['info', 'We are working on it'], DONE: ['ok', 'Done'], CANCELLED: ['', 'Cancelled'] };
const KIND_NAME = { WEBSITE_LAUNCH: 'Trip Launch', WEBSITE_CUSTOM: 'Trip Custom', MODULE: 'Custom Module', MOBILE_APP: 'Mobile App' };
const bdt = (n) => { try { return new Intl.NumberFormat(getLang() === 'bn' ? 'bn-BD' : 'en-BD', { style: 'currency', currency: 'BDT', maximumFractionDigits: 0 }).format(Number(n)); } catch { return `BDT ${Number(n)}`; } };

function packageCard({ kind, title, tag, price, priceNote, points, cta, onAsk, featured }) {
  return h('div', { class: 'pkg' + (featured ? ' featured' : '') },
    h('div', {}, h('h3', {}, title), h('p', { class: 'muted', style: { margin: '4px 0 0' } }, tag)),
    h('div', { class: 'pkg-price' }, h('b', {}, price), h('span', { class: 'muted' }, priceNote)),
    h('ul', { class: 'pkg-points' }, points.map((p) => h('li', {}, icon('check'), p))),
    btn(cta, { kind: 'primary', onClick: onAsk }));
}

function askModal(kind, { title, intro, withDomain, withTemplate, notesLabel, notesHint }, onDone) {
  const name = inp({ maxlength: 200, autocomplete: 'name', required: true });
  const phone = inp({ type: 'tel', maxlength: 40, autocomplete: 'tel', required: true });
  const email = inp({ type: 'email', maxlength: 320, autocomplete: 'email' });
  const domain = inp({ maxlength: 200, placeholder: 'yourbusiness.com' });
  const template = inp({ maxlength: 200, placeholder: 'The one you like, or leave empty and we will help you choose' });
  const notes = area({ rows: 4, maxlength: 3000, placeholder: notesHint });
  const m = modal({ title, body: [h('p', { class: 'muted' }, intro),
    h('div', { class: 'form-grid' }, field('Your name', name), field('Phone (we will call you)', phone), field('Email (optional)', email),
      withDomain ? field('Domain you want, or already own', domain) : null, withTemplate ? field('Template', template) : null),
    field(notesLabel, notes)],
  actions: [btn('Cancel', { onClick: () => m.close() }), btn('Send request', { kind: 'primary', onClick: async () => {
    if (name.value.trim().length < 2 || phone.value.trim().length < 6) throw new Error(t('Write your name and phone number so we can reach you.'));
    await post('/services/requests', { kind, contact_name: name.value.trim(), contact_phone: phone.value.trim(), contact_email: email.value.trim() || null,
      domain: domain.value.trim() || null, template: template.value.trim() || null, notes: notes.value.trim() || null });
    toast(t('Request sent. We will call you soon.'), 'ok'); m.close(); await onDone();
  } })] });
}

async function myRequests(kinds, reload) {
  const rows = (await get('/services/requests')).filter((r) => kinds.includes(r.kind));
  if (!rows.length) return null;
  return h('div', {}, h('h2', { class: 'section' }, 'Your requests'), table([
    { label: 'Package', render: (r) => h('b', {}, t(KIND_NAME[r.kind])) },
    { label: 'Price', render: (r) => h('div', {}, `${r.kind === 'MODULE' ? t('Starting from') + ' ' : ''}${bdt(r.price_one_time)}`, r.price_yearly ? h('div', { class: 'muted' }, `+ ${bdt(r.price_yearly)} ${t('per year')}`) : null) },
    { label: 'What you asked', render: (r) => h('span', { style: { whiteSpace: 'pre-wrap' } }, [r.details_json.domain, r.details_json.template, r.details_json.notes].filter(Boolean).join('\n') || '-') },
    { label: 'Status', render: (r) => badge(STATUS[r.status][0], t(STATUS[r.status][1])) },
    { label: 'Our reply', render: (r) => r.platform_note || h('span', { class: 'muted' }, '-') },
    { label: 'Date', render: (r) => fmtDate(r.created_at) },
    { label: '', render: (r) => (r.status === 'NEW' ? btn('Cancel request', { kind: 'sm', onClick: async () => { await post(`/services/requests/${r.id}/cancel`); toast(t('Request cancelled'), 'ok'); await reload(); } }) : null) },
  ], rows));
}

// ------------------------------------------------------------------------------------------ Get Website
async function website() {
  const root = h('div', { class: 'stack' });
  const cat = Object.fromEntries((await get('/services/catalog')).map((c) => [c.kind, c]));
  const draw = async () => {
    const mine = await myRequests(['WEBSITE_LAUNCH', 'WEBSITE_CUSTOM', 'MODULE'], draw);
    root.replaceChildren(
      h('p', { class: 'muted' }, t('Run your own website on your own domain, with the rooms, prices, events and content you already manage here. We set everything up for you.')),
      h('div', { class: 'pkg-grid' },
        packageCard({ kind: 'WEBSITE_LAUNCH', title: 'Trip Launch', tag: 'A ready website, live fast', price: bdt(cat.WEBSITE_LAUNCH.one_time), priceNote: `${t('one time')} + ${bdt(cat.WEBSITE_LAUNCH.yearly)} ${t('per year for domain and hosting')}`,
          points: ['Choose from our ready templates', 'We buy and set up your domain and hosting', 'SSL (the padlock) included', 'Reads your rooms, prices, events and content automatically'], cta: 'Request Trip Launch',
          onAsk: () => askModal('WEBSITE_LAUNCH', { title: 'Trip Launch', intro: 'Tell us how to reach you and the template you like. We will call you to finish the setup.', withDomain: true, withTemplate: true, notesLabel: 'Anything else (optional)', notesHint: 'Your business name, colours, what to show on the first page' }, draw) }),
        packageCard({ kind: 'WEBSITE_CUSTOM', featured: true, title: 'Trip Custom', tag: 'A website designed for your brand', price: bdt(cat.WEBSITE_CUSTOM.one_time), priceNote: `${t('one time')} + ${bdt(cat.WEBSITE_CUSTOM.yearly)} ${t('per year for domain and hosting')}`,
          points: ['Designed around your brand and your guests', 'We buy and set up your domain and hosting', 'SSL (the padlock) included', 'Reads your rooms, prices, events and content automatically'], cta: 'Request Trip Custom',
          onAsk: () => askModal('WEBSITE_CUSTOM', { title: 'Trip Custom', intro: 'Tell us how to reach you and what you want your website to feel like. We will call you to plan the design.', withDomain: true, notesLabel: 'What you want (optional)', notesHint: 'Websites you like, colours, pages you need' }, draw) }),
        packageCard({ kind: 'MODULE', title: 'Custom Module', tag: 'Something the system does not do yet', price: `${t('Starting from')} ${bdt(cat.MODULE.one_time)}`, priceNote: t('per module, one time'),
          points: ['We build a new part inside Trip Sajao for your business', 'Tell us what you need; we confirm the exact price before we start', 'Works with your existing bookings, guests and accounts'], cta: 'Request a module',
          onAsk: () => askModal('MODULE', { title: 'Custom Module', intro: 'Describe what you need. We will call you and confirm the exact price before we start.', notesLabel: 'What should the module do?', notesHint: 'For example: a tour guide roster with daily assignments' }, draw) })),
      h('p', { class: 'muted' }, t('Domain and hosting renew every year. If your website\'s visitors grow beyond the hosting plan, you move to a bigger plan.')),
      mine ?? '');
  };
  await draw();
  return root;
}

export function renderWebsite() {
  return h('div', {}, pageHead('Get Website', 'A website on your own domain, run from the data you manage here.'), withDocs('services', website));
}

// ------------------------------------------------------------------------------------------ Get Mobile Apps
async function app() {
  const root = h('div', { class: 'stack' });
  const cat = (await get('/services/catalog')).find((c) => c.kind === 'MOBILE_APP');
  const draw = async () => {
    const mine = await myRequests(['MOBILE_APP'], draw);
    root.replaceChildren(
      h('p', { class: 'muted' }, t('Want your own mobile app? We build it for you, connected to the data you manage here.')),
      h('div', { class: 'pkg-grid single' }, packageCard({ kind: 'MOBILE_APP', featured: true, title: 'Mobile App', tag: 'An app for your business', price: bdt(cat.one_time), priceNote: t('one time'),
        points: ['Made for your business and your guests', 'Connected to your rooms, prices, bookings and events', 'We build it and guide you through publishing'], cta: 'Request the mobile app',
        onAsk: () => askModal('MOBILE_APP', { title: 'Mobile App', intro: 'Tell us how to reach you and what the app should do. We will call you to plan it.', notesLabel: 'What should the app do?', notesHint: 'For example: guests browse rooms and book, staff check bookings' }, draw) })),
      mine ?? '');
  };
  await draw();
  return root;
}

export function renderApp() {
  return h('div', {}, pageHead('Get Mobile Apps', 'A mobile app for your business, built by us.'), withDocs('services', app));
}
