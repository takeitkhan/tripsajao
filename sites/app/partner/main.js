// Partner hub: anyone can sign up, see the properties owners opened to partners, and apply to sell each one.
import { auth, get, post, patch, del, signIn, signUp, signOut, onAuthLost } from './api.js';
import { h, svg, icon, btn, field, inp, area, sel, badge, table, modal, toast, emptyState, errorBox, spinner, money, fmtDate, refreshIcons, copyBtn } from '/admin/js/ui.js';
import { t, initLang, LANGS, getLang, setLang } from '/admin/js/i18n.js';

const app = document.getElementById('app');
let me = null; let tab = 'find';

const mark = () => svg('svg', { viewBox: '0 0 32 32', 'aria-hidden': 'true' },
  svg('circle', { cx: '16', cy: '16', r: '15', fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-dasharray': '3 4' }),
  svg('path', { d: 'M8 21c4-1 5-8 9-8s3 6 7 5', fill: 'none', stroke: 'currentColor', 'stroke-width': '2.4', 'stroke-linecap': 'round' }),
  svg('circle', { cx: '24', cy: '18', r: '2.6', fill: '#F2A93B' }));
const brand = () => h('div', { class: 'brand' }, mark(), 'Trip Sajao');
const langPicker = () => { const s = h('select', { class: 'lang-pick', 'aria-label': 'Language', onchange: () => setLang(s.value) }, LANGS.map((l) => h('option', { value: l.code, selected: l.code === getLang() }, l.label))); return h('div', { class: 'login-lang' }, s); };
const verified = (p) => (p.verified ? h('span', { class: 'sticker ' + (p.verified === 'TRIP_SAJAO' ? 'ts' : 'ref') }, icon('badge-check'), p.verified === 'TRIP_SAJAO' ? 'Verified by Trip Sajao' : 'Verified by referral') : null);
const priceRange = (units, cur) => { const n = units.map((u) => Number(u.weekday_price)).filter((x) => x > 0); if (!n.length) return '-'; const a = Math.min(...n), b = Math.max(...n); return a === b ? money(a, cur) : `${money(a, cur)} - ${money(b, cur)}`; };
const place = (p) => [p.location, p.city, p.country].filter(Boolean).join(', ');
const errText = (ex) => (ex.status === 429 ? t('Too many attempts. Wait a few minutes and try again.') : t(ex.message));

// ---------------------------------------------------------------- sign in / sign up
function showAuth(mode = 'in', message) {
  const err = h('div', { class: 'callout bad', hidden: !message, role: 'alert' }, message || '');
  const email = inp({ type: 'email', autocomplete: 'username', required: true });
  const pass = inp({ type: 'password', autocomplete: mode === 'in' ? 'current-password' : 'new-password', required: true, minlength: mode === 'in' ? undefined : 10 });
  const name = inp({ maxlength: 200, autocomplete: 'name', required: true });
  const phone = inp({ type: 'tel', maxlength: 40, autocomplete: 'tel' });
  const company = inp({ maxlength: 200, autocomplete: 'organization' });
  const about = area({ rows: 3, maxlength: 1000, placeholder: 'Who you sell to and how (owners read this)' });
  const submit = btn(mode === 'in' ? 'Sign in' : 'Create my account', { kind: 'primary', type: 'submit' });
  const form = h('form', { onsubmit: async (e) => {
    e.preventDefault(); err.hidden = true; submit.disabled = true;
    try {
      if (mode === 'in') await signIn(email.value, pass.value);
      else await signUp({ name: name.value.trim(), email: email.value.trim(), password: pass.value, phone: phone.value.trim() || null, company: company.value.trim() || null, about: about.value.trim() || null });
      await start();
    } catch (ex) { err.textContent = ex.status === 401 ? t('That email or password is not right.') : errText(ex); err.hidden = false; } finally { submit.disabled = false; }
  } }, ...(mode === 'in' ? [] : [field('Your name', name), field('Phone', phone), field('Company (optional)', company)]), field('Email', email), field(mode === 'in' ? 'Password' : 'Password (at least 10 characters)', pass),
  ...(mode === 'in' ? [] : [field('About you (optional)', about)]), err, submit);
  app.replaceChildren(h('div', { class: 'login' }, h('div', { class: 'login-box' }, brand(),
    h('div', {}, h('h1', {}, mode === 'in' ? 'Partner sign-in' : 'Become a partner'),
      h('p', { class: 'muted', style: { margin: '6px 0 0' } }, mode === 'in' ? 'Sell rooms for hotels, resorts and houseboats and earn a commission on every stay.' : 'Free to join. Pick the properties you want to sell and the owner sets your commission when they say yes.')),
    form,
    h('p', { class: 'muted' }, mode === 'in' ? t('New here?') + ' ' : t('Already a partner?') + ' ', h('a', { href: '#', onclick: (e) => { e.preventDefault(); showAuth(mode === 'in' ? 'up' : 'in'); } }, t(mode === 'in' ? 'Create an account' : 'Sign in'))),
    langPicker())));
  (mode === 'in' ? email : name).focus();
}

// ---------------------------------------------------------------- shell
const TABS = [['find', 'Find properties', 'search'], ['apps', 'My applications', 'file-check'], ['me', 'My details', 'user-round']];
function shell() {
  const body = h('main', { class: 'hub-main' });
  const nav = h('nav', { class: 'hub-tabs', role: 'tablist' }, TABS.map(([id, label, ic]) => h('button', { class: 'hub-tab', role: 'tab', 'aria-selected': String(id === tab), type: 'button', onclick: () => { tab = id; shell(); } }, icon(ic), t(label))));
  app.replaceChildren(h('div', { class: 'hub' },
    h('header', { class: 'hub-top' }, brand(), h('div', { class: 'hub-who' }, langPicker(), h('span', { class: 'muted' }, me.email), btn('Sign out', { onClick: async () => { await signOut(); me = null; showAuth('in'); } }))),
    nav, body));
  refreshIcons();
  const page = { find: findPage, apps: appsPage, me: mePage }[tab];
  body.replaceChildren(spinner());
  page().then((n) => { body.replaceChildren(n); refreshIcons(); }).catch((e) => body.replaceChildren(errorBox(e)));
}

// ---------------------------------------------------------------- find properties
async function findPage() {
  const root = h('div', { class: 'stack' }); const holder = h('div', { class: 'stack' });
  const search = inp({ type: 'search', placeholder: 'Search by place or name', 'aria-label': 'Search' });
  const kind = sel([['', 'All kinds'], ['resort', 'Resorts'], ['hotel', 'Hotels'], ['houseboat', 'Houseboats']], '');
  async function load() {
    const d = await get('/properties', { q: search.value.trim() || undefined, kind: kind.value || undefined, limit: 100 });
    if (!d.items.length) { holder.replaceChildren(emptyState(t('Nothing to show yet'), h('div', { class: 'muted' }, t('Properties appear here when their owners open them to partners.')))); return; }
    const groups = new Map();
    d.items.forEach((p) => { if (!groups.has(p.agency_domain)) groups.set(p.agency_domain, []); groups.get(p.agency_domain).push(p); });
    holder.replaceChildren(...[...groups.values()].map((list) => h('div', { class: 'panel' },
      h('div', { class: 'panel-head' }, h('h3', {}, list[0].agency)),
      table([
        { label: 'Property', render: (p) => h('div', { class: 'find-prop' }, p.image ? h('img', { src: p.image, alt: '' }) : null, h('div', {}, h('b', {}, p.name), h('div', { class: 'muted' }, place(p)), verified(p))) },
        { label: 'Rating', render: (p) => (p.reviews ? h('span', {}, h('b', {}, `★ ${p.rating.toFixed(1)}`), ` (${p.reviews})`) : h('span', { class: 'muted' }, '-')) },
        { label: 'Rooms and rates', render: (p) => h('div', {}, `${p.units.length} ${t(p.type === 'houseboat' ? 'cabins' : 'rooms')}`, h('div', { class: 'muted' }, `${t('per night')}: ${priceRange(p.units, p.currency)}`),
          h('details', {}, h('summary', { class: 'muted' }, t('See every room')), h('ul', { class: 'room-list' }, p.units.map((u) => h('li', {}, `${u.name} (${t('up to')} ${u.capacity}): ${u.weekday_price ? money(u.weekday_price, p.currency) : '-'} / ${u.weekend_price ? money(u.weekend_price, p.currency) : '-'}`))))) },
        { label: '', render: (p) => (p.application === 'APPROVED' ? badge('ok', t('You sell this')) : p.application === 'PENDING' ? badge('warn', t('Waiting for the owner'))
          : btn(p.application === 'REJECTED' || p.application === 'WITHDRAWN' ? 'Apply again' : 'Apply to sell', { kind: 'primary', onClick: () => applyModal(p) })) },
      ], list))));
  }
  let timer; search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => load().catch(() => {}), 300); }); kind.addEventListener('change', () => load().catch(() => {}));
  root.append(h('p', { class: 'muted' }, t('These properties are open to partners. Apply for the ones you want to sell. The owner reads your details, then says yes and sets your commission for that property.')), h('div', { class: 'toolbar' }, field('Find', search), field('Kind', kind)), holder);
  root.reload = load;
  await load();
  return root;
}

function applyModal(p) {
  const note = area({ rows: 4, maxlength: 1000, placeholder: 'Who you sell to, how many guests you can bring (optional)' });
  const m = modal({ title: `${t('Apply to sell')}: ${p.name}`, body: [h('p', { class: 'muted' }, t('The owner will see your name, company, phone, email and what you wrote about yourself under My details.')), field('Message', note)],
    actions: [btn('Cancel', { onClick: () => m.close() }), btn('Send application', { kind: 'primary', onClick: async () => {
      await post('/applications', { property_id: p.id, message: note.value.trim() || null });
      toast(t('Application sent. The owner will answer soon.'), 'ok'); m.close(); shell();
    } })] });
}

// ---------------------------------------------------------------- my applications
const termText = (a) => (a.commission_type === 'PERCENT' ? `${Number(a.commission_value)}%` : money(a.commission_value, 'BDT'));
async function appsPage() {
  const rows = await get('/applications');
  if (!rows.length) return emptyState(t('You have not applied yet'), btn('Find properties', { kind: 'primary', onClick: () => { tab = 'find'; shell(); } }));
  return h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('When an owner approves, your commission for that property and your own booking link appear here. Share the link; every stay booked through it is yours.')),
    table([
      { label: 'Property', render: (a) => h('div', {}, h('b', {}, a.property_name), h('div', { class: 'muted' }, [a.agency, a.city].filter(Boolean).join(' - '))) },
      { label: 'Status', render: (a) => badge({ APPROVED: 'ok', PENDING: 'warn', REJECTED: 'bad', WITHDRAWN: '' }[a.status], t({ APPROVED: 'Approved', PENDING: 'Waiting for the owner', REJECTED: 'Declined', WITHDRAWN: 'Withdrawn' }[a.status])) },
      { label: 'Your commission', render: (a) => (a.status === 'APPROVED' ? h('b', {}, termText(a)) : h('span', { class: 'muted' }, a.status === 'REJECTED' && a.reject_reason ? a.reject_reason : '-')) },
      { label: 'Your links', render: (a) => (a.short_link ? h('div', { class: 'stack' }, h('div', { class: 'row' }, h('code', {}, a.short_link), copyBtn(a.short_link)), a.market_link ? h('div', { class: 'row' }, h('code', {}, a.market_link), copyBtn(a.market_link)) : null) : h('span', { class: 'muted' }, '-')) },
      { label: 'Date', render: (a) => fmtDate(a.decided_at || a.created_at) },
      { label: '', render: (a) => (a.status === 'PENDING' ? btn('Withdraw', { onClick: async () => { await del('/applications/' + a.id); toast(t('Application withdrawn.'), 'ok'); shell(); } })
        : a.status === 'APPROVED' ? h('a', { class: 'btn primary', href: `https://${a.agency_domain}/admin/`, target: '_blank', rel: 'noopener' }, t('Open my partner portal')) : null) },
    ], rows),
    h('p', { class: 'muted' }, t('In the partner portal you see your bookings, commission and payouts. Sign in with the same email and password.')));
}

// ---------------------------------------------------------------- my details
async function mePage() {
  const name = inp({ value: me.name, maxlength: 200 }); const phone = inp({ value: me.phone || '', maxlength: 40 });
  const company = inp({ value: me.company || '', maxlength: 200 }); const about = area({ rows: 4, maxlength: 1000, value: me.about || '' });
  about.value = me.about || '';
  return h('form', { class: 'panel stack', style: { maxWidth: '560px' }, onsubmit: async (e) => {
    e.preventDefault();
    me = await patch('/me', { name: name.value.trim(), phone: phone.value.trim() || null, company: company.value.trim() || null, about: about.value.trim() || null });
    toast(t('Saved'), 'ok');
  } }, h('p', { class: 'muted' }, t('Owners read these details before they approve you. Keep them true and up to date.')),
  field('Name', name), field('Email', inp({ value: me.email, disabled: true })), field('Phone', phone), field('Company', company), field('About you', about), btn('Save', { kind: 'primary', type: 'submit' }));
}

async function start() {
  try { me = await get('/me'); } catch (e) { showAuth('in', e.status === 401 ? undefined : e.message); return; }
  shell();
}
onAuthLost(() => showAuth('in', t('Your session ended. Sign in again.')));
(async () => { await initLang(); document.title = t('Trip Sajao partner hub'); if (auth.tokens) await start(); else showAuth('in'); })();
