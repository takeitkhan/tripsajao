// Partner portal: what a sales / MoU partner sees after signing in.
import { get, post, del } from '../api.js';
import { t } from '../i18n.js';
import { h, btn, field, inp, area, sel, modal, tabs, table, badge, pageHead, figures, money, fmtDate, fmtDateTime, humanize, toast, copyBtn } from '../ui.js';
import { detailsText } from './payouts.js';
import { partnerBenefits } from './info.js';

let portalTabs;

export function render() {
  portalTabs = tabs([
    { id: 'overview', label: 'Overview', render: overview },
    { id: 'bookings', label: 'Bookings', render: bookings },
    { id: 'ledger', label: 'Statement', render: ledger },
    { id: 'payouts', label: 'Payouts', render: payouts },
    { id: 'find', label: 'Find properties', render: findProperties },
    { id: 'applied', label: 'My applications', render: myApplications },
    { id: 'info', label: 'What you get', render: partnerBenefits },
  ]);
  return h('div', {}, pageHead('My dashboard', 'Your bookings, commission and payouts.'), portalTabs);
}

function shareBox(d) {
  // One link per place a guest can book: the agency's own website and (when live) tripsajao.com. Add /<property> to send guests to one property.
  const props = d.properties || [];
  const pick = props.length ? sel([['', t('All properties')], ...props.map((p) => [p.slug, p.name])], '') : null;
  const row = (label, base) => {
    const code = h('span', {}, base);
    const upd = () => { code.textContent = pick && pick.value ? `${base}/${pick.value}` : base; };
    if (pick) pick.addEventListener('change', upd);
    return h('div', { style: { marginTop: '10px' } }, h('div', { class: 'muted' }, t(label)),
      h('div', { class: 'secret' }, code, btn('Copy', { onClick: () => { try { navigator.clipboard.writeText(code.textContent); toast(t('Copied.'), 'ok'); } catch (e) { /* ignore */ } } })));
  };
  return h('div', { class: 'callout' }, h('b', {}, t('Your short links.') + ' '), t('Guests who open one and book are credited to you for 30 days.'),
    pick ? h('div', { style: { marginTop: '10px' } }, h('div', { class: 'muted' }, t('Send guests to')), pick) : null,
    row('On the agency website', d.short_link), d.market_link ? row('On Trip Sajao', d.market_link) : null);
}

async function overview() {
  const d = await get('/partners/me/dashboard');
  return h('div', { class: 'stack' },
    figures([{ value: d.confirmed_bookings, label: 'Confirmed bookings' }, { value: money(d.gross_sales), label: 'Sales' }, { value: money(d.commission_earned), label: 'Commission earned' },
      { value: money(d.paid_out), label: 'Paid out' }, { value: money(d.available_for_payout), label: 'Available to withdraw' }]),
    shareBox(d),
    h('p', { class: 'muted' }, `You can request a payout once ${money(d.min_payout)} or more is available. Amounts already requested are set aside: ${money(d.reserved_for_payouts)}.`));
}

async function bookings() {
  const page = await get('/partners/me/bookings', { limit: 100 });
  return table([
    { label: 'Reference', render: (b) => h('b', {}, b.booking_ref) },
    { label: 'Stay', render: (b) => `${fmtDate(b.check_in)} to ${fmtDate(b.check_out)}` },
    { label: 'Total', class: 'num', render: (b) => money(b.total_amount) },
    { label: 'Paid', class: 'num', render: (b) => money(b.paid_amount) },
    { label: 'Your commission', class: 'num', render: (b) => money(b.commission_amount) },
    { label: 'Status', render: (b) => badge(b.status) },
  ], page.items, { empty: 'No bookings yet. Share your short link to start earning.' });
}

async function ledger() {
  const s = await get('/partners/me/ledger', { limit: 200 });
  return h('div', { class: 'stack' },
    figures([{ value: money(s.total_credit), label: 'Earned' }, { value: money(s.total_debit), label: 'Paid or reversed' }, { value: money(s.closing_balance), label: 'Balance' }]),
    table([
      { label: 'Date', render: (e) => fmtDateTime(e.created_at) }, { label: 'Type', render: (e) => humanize(e.transaction_type) }, { label: 'Note', render: (e) => e.note || '-' },
      { label: 'Credit', class: 'num', render: (e) => (Number(e.credit) ? money(e.credit) : '') }, { label: 'Debit', class: 'num', render: (e) => (Number(e.debit) ? money(e.debit) : '') },
      { label: 'Balance', class: 'num', render: (e) => money(e.balance) },
    ], s.entries, { empty: 'Your statement is empty until a booking you referred is paid.' }));
}

function requestModal(available, onDone) {
  const amount = inp({ type: 'number', min: '0.01', step: '0.01', value: available });
  const method = sel([['BANK', 'Bank transfer'], ['MOBILE_WALLET', 'Mobile wallet'], ['MANUAL', 'Other']], 'BANK');
  const holder = inp({ maxlength: 200 }); const number = inp({ maxlength: 60 }); const bank = inp({ maxlength: 120 }); const routing = inp({ maxlength: 60 }); const note = area({ rows: 2, maxlength: 300 });
  const m = modal({
    title: 'Request a payout',
    body: [h('div', { class: 'form-grid' }, field('Amount', amount, `Available: ${money(available)}`), field('Method', method), field('Account holder', holder), field('Account or wallet number', number), field('Bank name', bank), field('Routing code', routing)), field('Note', note)],
    actions: [btn('Cancel', { onClick: () => m.close() }),
      btn('Send request', { kind: 'primary', onClick: async () => {
        await post('/payouts', { amount: Number(amount.value).toFixed(2), payout_details: { method: method.value, account_name: holder.value.trim(), account_number: number.value.trim(), ...(bank.value.trim() ? { bank_name: bank.value.trim() } : {}), ...(routing.value.trim() ? { routing_code: routing.value.trim() } : {}), ...(note.value.trim() ? { note: note.value.trim() } : {}) } });
        toast('Payout requested', 'ok'); m.close(); onDone();
      } })],
  });
}

async function payouts() {
  const [d, page] = await Promise.all([get('/partners/me/dashboard'), get('/payouts', { limit: 100 })]);
  const root = h('div', { class: 'stack' });
  root.append(
    h('div', { class: 'row', style: { justifyContent: 'space-between' } }, h('span', {}, 'Available to withdraw: ', h('b', {}, money(d.available_for_payout))),
      btn('Request payout', { kind: 'primary', onClick: () => requestModal(d.available_for_payout, () => portalTabs.refresh()) })),
    table([
      { label: 'Requested', render: (p) => fmtDateTime(p.created_at) }, { label: 'Amount', class: 'num', render: (p) => money(p.amount) },
      { label: 'Pay to', render: (p) => detailsText(p.payout_details) }, { label: 'Status', render: (p) => badge(p.status) }, { label: 'Note', render: (p) => p.review_note || '' },
    ], page.items, { empty: 'No payout requests yet.' }));
  return root;
}


// ------------------------------------------------------------ apply to sell other businesses' properties
const place = (p) => [p.location, p.city, p.country].filter(Boolean).join(', ');
const priceRange = (units, cur) => { const n = units.map((u) => Number(u.weekday_price)).filter((x) => x > 0); if (!n.length) return '-'; const a = Math.min(...n), b = Math.max(...n); return a === b ? money(a, cur) : `${money(a, cur)} - ${money(b, cur)}`; };
const sticker = (p) => (p.verified ? h('span', { class: 'sticker ' + (p.verified === 'TRIP_SAJAO' ? 'ts' : 'ref') }, p.verified === 'TRIP_SAJAO' ? t('Verified by Trip Sajao') : t('Verified by referral')) : null);

async function findProperties() {
  const holder = h('div', { class: 'stack' });
  const search = inp({ type: 'search', placeholder: 'Search by place or name', 'aria-label': 'Search' });
  const kind = sel([['', 'All kinds'], ['resort', 'Resorts'], ['hotel', 'Hotels'], ['houseboat', 'Houseboats']], '');
  async function load() {
    const d = await get('/partners/me/properties', { q: search.value.trim() || undefined, kind: kind.value || undefined, limit: 100 });
    if (!d.items.length) { holder.replaceChildren(h('p', { class: 'muted' }, t('Properties appear here when their owners open them to partners.'))); return; }
    const groups = new Map();
    d.items.forEach((p) => { if (!groups.has(p.agency_domain)) groups.set(p.agency_domain, []); groups.get(p.agency_domain).push(p); });
    holder.replaceChildren(...[...groups.values()].map((list) => h('div', { class: 'panel' }, h('div', { class: 'panel-head' }, h('h3', {}, list[0].agency)),
      table([
        { label: 'Property', render: (p) => h('div', { class: 'find-prop' }, p.image ? h('img', { src: p.image, alt: '' }) : null, h('div', {}, h('b', {}, p.name), h('div', { class: 'muted' }, place(p)), sticker(p))) },
        { label: 'Rating', render: (p) => (p.reviews ? h('span', {}, h('b', {}, `\u2605 ${p.rating.toFixed(1)}`), ` (${p.reviews})`) : h('span', { class: 'muted' }, '-')) },
        { label: 'Rooms and rates', render: (p) => h('div', {}, `${p.units.length} ${t(p.type === 'houseboat' ? 'cabins' : 'rooms')}`, h('div', { class: 'muted' }, `${t('per night')}: ${priceRange(p.units, p.currency)}`),
          h('details', {}, h('summary', { class: 'muted' }, t('See every room')), h('ul', { class: 'room-list' }, p.units.map((u) => h('li', {}, `${u.name} (${t('up to')} ${u.capacity}): ${u.weekday_price ? money(u.weekday_price, p.currency) : '-'} / ${u.weekend_price ? money(u.weekend_price, p.currency) : '-'}`))))) },
        { label: '', render: (p) => (p.application === 'APPROVED' ? badge('ok', t('You sell this')) : p.application === 'PENDING' ? badge('warn', t('Waiting for the owner'))
          : btn(p.application ? 'Apply again' : 'Apply to sell', { kind: 'primary', onClick: () => applyModal(p, load) })) },
      ], list))));
  }
  let timer; search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => load().catch(() => {}), 300); }); kind.addEventListener('change', () => load().catch(() => {}));
  await load();
  return h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('These properties are open to partners. Apply for the ones you want to sell. The owner reads your details, then says yes and sets your commission for that property.')),
    h('div', { class: 'toolbar' }, field('Find', search), field('Kind', kind)), holder);
}

function applyModal(p, onDone) {
  const note = area({ rows: 4, maxlength: 1000, placeholder: 'Who you sell to, how many guests you can bring (optional)' });
  const m = modal({ title: `${t('Apply to sell')}: ${p.name}`, body: [h('p', { class: 'muted' }, t('The owner will see your name and email, and the message below.')), field('Message', note)],
    actions: [btn('Cancel', { onClick: () => m.close() }), btn('Send application', { kind: 'primary', onClick: async () => {
      await post('/partners/me/applications', { property_id: p.id, message: note.value.trim() || null });
      toast(t('Application sent. The owner will answer soon.'), 'ok'); m.close(); await onDone();
    } })] });
}

async function myApplications() {
  const rows = await get('/partners/me/applications');
  if (!rows.length) return h('p', { class: 'muted' }, t('You have not applied yet'));
  const rate = (a) => (a.commission_type === 'PERCENT' ? `${Number(a.commission_value)}%` : money(a.commission_value));
  return h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('When an owner approves, your commission for that property and your own booking link appear here. Share the link; every stay booked through it is yours.')),
    table([
      { label: 'Property', render: (a) => h('div', {}, h('b', {}, a.property_name), h('div', { class: 'muted' }, [a.agency, a.city].filter(Boolean).join(' - '))) },
      { label: 'Status', render: (a) => badge({ APPROVED: 'ok', PENDING: 'warn', REJECTED: 'bad', WITHDRAWN: '' }[a.status], t({ APPROVED: 'Approved', PENDING: 'Waiting for the owner', REJECTED: 'Declined', WITHDRAWN: 'Withdrawn' }[a.status])) },
      { label: 'Your commission', render: (a) => (a.status === 'APPROVED' ? h('b', {}, rate(a)) : h('span', { class: 'muted' }, a.status === 'REJECTED' && a.reject_reason ? a.reject_reason : '-')) },
      { label: 'Your links', render: (a) => (a.short_link ? h('div', { class: 'stack' }, h('div', { class: 'row' }, h('code', {}, a.short_link), copyBtn(a.short_link)), a.market_link ? h('div', { class: 'row' }, h('code', {}, a.market_link), copyBtn(a.market_link)) : null) : h('span', { class: 'muted' }, '-')) },
      { label: 'Date', render: (a) => fmtDate(a.decided_at || a.created_at) },
      { label: '', render: (a) => (a.status === 'PENDING' ? btn('Withdraw', { onClick: async () => { await del('/partners/me/applications/' + a.id); toast(t('Application withdrawn.'), 'ok'); portalTabs.refresh(); } })
        : a.status === 'APPROVED' ? h('a', { class: 'btn primary', href: `https://${a.agency_domain}/admin/`, target: '_blank', rel: 'noopener' }, t('Open my partner portal')) : null) },
    ], rows),
    h('p', { class: 'muted' }, t('In the partner portal you see your bookings, commission and payouts. Sign in with the same email and password.')));
}
