import { get, post, patch, del } from '../api.js';
import { invalidate } from '../data.js';
import { h, btn, field, inp, sel, area, check, modal, table, badge, tabs, pageHead, figures, money, fmtDate, fmtDateTime, humanize, toast, copyBtn, confirmDialog, emptyState } from '../ui.js';
import { t } from '../i18n.js';
import { withDocs } from '../docs.js';

const commissionText = (p) => (p.commission_type === 'PERCENT' ? `${Number(p.commission_value)}% of each booking` : `${Number(p.commission_value).toFixed(2)} flat per booking`);

function openPartnerModal(p, onSaved) {
  const name = inp({ value: p?.name || '', maxlength: 200 });
  const email = inp({ type: 'email', value: p?.email || '', disabled: !!p });
  const pass = inp({ type: 'password', minlength: 10, autocomplete: 'new-password' });
  const type = sel([['B2B', 'Sales partner (B2B)'], ['MOU', 'MoU partner']], p?.partner_type || 'B2B', { disabled: !!p });
  const ctype = sel([['PERCENT', 'Percent of booking total'], ['FLAT', 'Fixed amount per booking']], p?.commission_type || 'PERCENT');
  const cval = inp({ type: 'number', min: 0, step: '0.01', value: p?.commission_value ?? 10 });
  const code = inp({ value: p?.vanity_code || '', maxlength: 32, placeholder: 'Leave blank for a random code' });
  const active = p ? check('Partner can sign in and earn commission', p.is_active) : null;
  const m = modal({
    title: p ? `Edit ${p.name}` : 'New partner',
    body: [
      h('div', { class: 'form-grid' }, field('Name', name), field('Email', email, p ? 'Email cannot change.' : null), p ? null : field('Temporary password', pass, 'At least 10 characters. Share it with the partner.'),
        field('Partner type', type), field('Commission', ctype), field('Commission value', cval, 'Applies to future bookings only.'), field('Short link code', code, 'Letters, numbers, - and _ (4 to 32). Visitors never see the partner name.')),
      active,
    ],
    actions: [
      btn('Cancel', { onClick: () => m.close() }),
      btn(p ? 'Save changes' : 'Create partner', { kind: 'primary', onClick: async () => {
        if (p) await patch(`/partners/${p.id}`, { name: name.value.trim(), commission_type: ctype.value, commission_value: Number(cval.value).toFixed(2), vanity_code: code.value.trim() || undefined, is_active: active.querySelector('input').checked });
        else await post('/partners', { name: name.value.trim(), email: email.value.trim(), password: pass.value, partner_type: type.value, commission_type: ctype.value, commission_value: Number(cval.value).toFixed(2), ...(code.value.trim() ? { vanity_code: code.value.trim() } : {}) });
        invalidate(); toast(p ? 'Partner saved' : 'Partner created', 'ok'); m.close(); onSaved?.();
      } }),
    ],
  });
}

async function openLedger(p) {
  const m = modal({ title: `${p.name} - ledger`, wide: true, body: h('div', { class: 'spinner' }) });
  try {
    const s = await get(`/partners/${p.id}/ledger`, { limit: 200 });
    m.setBody([
      figures([
        { value: money(s.total_credit), label: 'Commission earned' }, { value: money(s.total_debit), label: 'Paid out or reversed' },
        { value: money(s.closing_balance), label: 'Balance' }, { value: money(s.available_for_payout), label: 'Available for payout' }]),
      table([
        { label: 'Date', render: (e) => fmtDateTime(e.created_at) },
        { label: 'Type', render: (e) => humanize(e.transaction_type) },
        { label: 'Note', render: (e) => e.note || '-' },
        { label: 'Credit', class: 'num', render: (e) => (Number(e.credit) ? money(e.credit) : '') },
        { label: 'Debit', class: 'num', render: (e) => (Number(e.debit) ? money(e.debit) : '') },
        { label: 'Balance', class: 'num', render: (e) => money(e.balance) },
      ], s.entries, { empty: 'No ledger entries yet. Commission appears when a booking from this partner is paid.' }),
    ]);
  } catch (e) { m.close(); throw e; }
}

export function render() {
  return h('div', {}, pageHead('B2B Partners', 'B2B sales and MoU partners, their short links and what you owe them.'), withDocs('partners', manage));
}

async function manage(ctx) {
  const canWrite = !ctx || ctx.can('partners:write');
  const tb = tabs([
    { id: 'list', label: 'Partners', render: () => listTab() },
    { id: 'apps', label: 'Applications', render: () => applicationsTab(canWrite, () => tb.refresh()) },
  ], { initial: sessionStorage.getItem('kt.partners.tab') || 'list' });
  tb.addEventListener('click', (e) => { const b = e.target.closest('[role=tab]'); if (b) sessionStorage.setItem('kt.partners.tab', ['list', 'apps'][[...b.parentNode.children].indexOf(b)]); });
  return tb;
}

async function listTab() {
  const root = h('div');
  const holder = h('div');
  async function load() {
    const page = await get('/partners', { limit: 200 });
    holder.replaceChildren(table([
      { label: 'B2B Partner', render: (p) => h('div', {}, h('b', {}, p.name), h('div', { class: 'muted' }, p.email)) },
      { label: 'Type', render: (p) => (p.partner_type === 'MOU' ? 'MoU' : 'Sales (B2B)') },
      { label: 'Commission', render: (p) => (p.account_id ? h('span', { class: 'muted' }, t('Set for each property (see Applications)')) : commissionText(p)) },
      { label: 'Short link', render: (p) => h('div', { class: 'row' }, h('code', {}, `/go/${p.vanity_code}`), copyBtn(p.short_link, 'Copy link'), p.market_link ? copyBtn(p.market_link, 'Copy Trip Sajao link') : null) },
      { label: 'Status', render: (p) => badge(p.is_active ? 'PUBLISHED' : 'DRAFT', p.is_active ? 'Active' : 'Disabled') },
      { label: '', render: (p) => h('div', { class: 'actions' }, btn('Ledger', { kind: 'sm', onClick: () => openLedger(p) }), btn('Edit', { kind: 'sm', onClick: () => openPartnerModal(p, load) })) },
    ], page.items, { empty: 'No partners yet. Add one and share their short link. Bookings that follow the link are credited to them automatically.' }));
  }
  root.append(
    h('div', { class: 'callout', style: { marginBottom: '18px' } }, 'A short link sets a private tracking cookie, then sends the visitor to a clean page with no tracking code in the address. The booking they make later is credited to the partner automatically.'),
    h('div', { class: 'toolbar' }, h('div', { style: { marginLeft: 'auto' } }, btn('New partner', { kind: 'primary', icon: 'plus', onClick: () => openPartnerModal(null, load) }))), holder);
  await load();
  return root;
}


// ------------------------------------------------------------ applications from partners who signed up on the partner hub
const PROFILE = [['name', 'Name'], ['company', 'Company'], ['phone', 'Phone'], ['email', 'Email'], ['about', 'About'], ['joined', 'On Trip Sajao since']];
const applicantBox = (a) => (a ? h('dl', { class: 'kv-list' }, PROFILE.filter(([k]) => a[k]).map(([k, label]) => [h('dt', {}, t(label)), h('dd', {}, String(a[k]))])) : null);
const rate = (a) => (a.commission_type === 'PERCENT' ? `${Number(a.commission_value)}%` : money(a.commission_value));

function approveModal(a, onDone) {
  const ctype = sel([['PERCENT', 'Percent of booking total'], ['FLAT', 'Fixed amount per booking']], 'PERCENT');
  const cval = inp({ type: 'number', min: 0, step: '0.01', value: 10 });
  const m = modal({ title: `${t('Approve')}: ${a.applicant?.name || ''}`, body: [
    h('p', { class: 'muted' }, `${t('Property')}: ${a.property_name}`), applicantBox(a.applicant), a.message ? h('p', {}, h('i', {}, `\u201c${a.message}\u201d`)) : null,
    h('div', { class: 'form-grid' }, field('Commission', ctype), field('Commission value', cval, 'Applies to bookings made after you approve. Each booking keeps the commission it was made with.'))],
  actions: [btn('Cancel', { onClick: () => m.close() }), btn('Approve and set commission', { kind: 'primary', onClick: async () => {
    await post(`/partner-applications/${a.id}/approve`, { commission_type: ctype.value, commission_value: Number(cval.value).toFixed(2) });
    toast('Approved. The partner can now sell this property.', 'ok'); m.close(); await onDone();
  } })] });
}

function rejectModal(a, onDone) {
  const reason = area({ rows: 3, maxlength: 300, placeholder: 'Why (optional, the partner will see it)' });
  const m = modal({ title: `${t('Decline')}: ${a.applicant?.name || ''}`, body: [field('Reason', reason)],
    actions: [btn('Cancel', { onClick: () => m.close() }), btn('Decline', { kind: 'danger', onClick: async () => { await post(`/partner-applications/${a.id}/reject`, { reason: reason.value.trim() || null }); toast('Declined'); m.close(); await onDone(); } })] });
}

async function applicationsTab(canWrite, reload) {
  const rows = await get('/partner-applications');
  const signup = `${location.origin}/partner/`;
  const pending = rows.filter((r) => r.status === 'PENDING');
  const rest = rows.filter((r) => r.status !== 'PENDING');
  const who = (a) => h('div', {}, h('b', {}, a.applicant?.name || '-'), h('div', { class: 'muted' }, [a.applicant?.company, a.applicant?.phone].filter(Boolean).join(' - ')), h('div', { class: 'muted' }, a.applicant?.email || ''));
  const cols = (actions) => [
    { label: 'Partner', render: who }, { label: 'Property', render: (a) => h('div', {}, h('b', {}, a.property_name), h('div', { class: 'muted' }, a.city || '')) },
    { label: 'Message', render: (a) => a.message || h('span', { class: 'muted' }, '-') },
    { label: 'Date', render: (a) => fmtDate(a.decided_at || a.created_at) },
    ...actions];
  return h('div', { class: 'stack' },
    h('div', { class: 'callout' }, t('Anyone can sign up as a partner here and apply for the properties you opened to partners. You read their details, then approve with a commission for that property or decline.'),
      h('div', { class: 'row', style: { marginTop: '8px' } }, h('code', {}, signup), copyBtn(signup, 'Copy link'))),
    pending.length ? h('div', {}, h('h2', { class: 'section' }, 'Waiting for your answer'), table(cols([{ label: '', render: (a) => (canWrite ? h('div', { class: 'row' },
      btn('Approve', { kind: 'primary sm', onClick: () => approveModal(a, reload) }), btn('Decline', { kind: 'sm', onClick: () => rejectModal(a, reload) })) : null) }]), pending))
      : emptyState(t('No applications waiting'), h('div', { class: 'muted' }, t('Turn on "Open to partners" for a property so partners can find it.'))),
    rest.length ? h('div', {}, h('h2', { class: 'section' }, 'Decided'), table(cols([
      { label: 'Status', render: (a) => badge({ APPROVED: 'ok', REJECTED: 'bad', WITHDRAWN: '' }[a.status], t({ APPROVED: 'Approved', REJECTED: 'Declined', WITHDRAWN: 'Withdrawn' }[a.status])) },
      { label: 'Commission', render: (a) => (a.status === 'APPROVED' ? h('b', {}, rate(a)) : '-') },
      { label: '', render: (a) => (canWrite && a.status === 'APPROVED' ? btn('Stop selling', { kind: 'sm danger', onClick: async () => {
        if (await confirmDialog(t('This partner will not be credited for new bookings of this property. Bookings already made keep their commission.'), { confirmText: 'Stop selling', danger: true })) { await del(`/partner-applications/${a.id}/access`); toast('Stopped'); await reload(); }
      } }) : null) }]), rest)) : null);
}
