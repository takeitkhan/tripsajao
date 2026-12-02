// Invoices, payment receipts, credit notes and refunds. Documents are numbered without gaps and are never edited, only cancelled.
import { t } from '../i18n.js';
import { get, post } from '../api.js';
import { perms } from '../data.js';
import { refreshIcons, h, raw, btn, field, inp, sel, modal, table, tabs, badge, pageHead, statRow, money, fmtDate, today, toast, reportError } from '../ui.js';
import { withDocs } from '../docs.js';

const KIND = { INVOICE: 'Invoice', RECEIPT: 'Receipt', CREDIT_NOTE: 'Credit note' };
const kindName = (k) => t(KIND[k] || k);

// ---------- one printable document
function docNode(d) {
  const b = d.business || {}; const c = d.customer || {}; const cur = d.currency;
  const title = d.kind === 'RECEIPT' ? 'Payment receipt' : d.kind === 'CREDIT_NOTE' ? 'Credit note' : 'Invoice';
  const vat = Number(d.vat_percent) > 0;
  return h('div', { class: 'quote doc' + (d.status === 'VOID' ? ' is-void' : '') },
    d.status === 'VOID' ? h('div', { class: 'doc-stamp' }, 'CANCELLED') : null,
    h('div', { class: 'quote-head' }, b.logo_url ? h('img', { src: b.logo_url, alt: '', class: 'quote-logo' }) : null,
      h('div', {}, h('div', { class: 'quote-co' }, raw(b.legal_name || b.name || '')), b.legal_name && b.name && b.legal_name !== b.name ? h('div', { class: 'muted' }, raw(b.name)) : null,
        h('div', { class: 'quote-addr' }, raw([b.address, b.phone, b.email].filter(Boolean).join('\n'))),
        h('div', { class: 'quote-addr' }, raw([b.bin ? `BIN: ${b.bin}` : '', b.tin ? `TIN: ${b.tin}` : '', b.license_no ? `${t('Licence')}: ${b.license_no}` : ''].filter(Boolean).join('   ')))),
      ),
    h('h2', { class: 'quote-title' }, title),
    h('div', { class: 'quote-meta' },
      h('div', {}, h('div', { class: 'muted' }, 'Number'), h('b', {}, d.number)),
      h('div', {}, h('div', { class: 'muted' }, 'Date'), h('b', {}, fmtDate(d.issue_date))),
      d.due_date ? h('div', {}, h('div', { class: 'muted' }, 'Pay by'), h('b', {}, fmtDate(d.due_date))) : null,
      h('div', {}, h('div', { class: 'muted' }, 'Booking'), h('b', {}, d.booking_ref)),
      d.related_number ? h('div', {}, h('div', { class: 'muted' }, 'For invoice'), h('b', {}, d.related_number)) : null,
      d.payment_ref ? h('div', {}, h('div', { class: 'muted' }, 'Payment'), h('b', {}, d.payment_ref)) : null),
    h('div', { class: 'quote-meta' }, h('div', {}, h('div', { class: 'muted' }, 'Billed to'), h('b', {}, raw(c.name || '-')),
      h('div', { class: 'quote-addr' }, raw([c.phone, c.email, c.address].filter(Boolean).join('\n'))))),
    h('table', { class: 'doc-lines' }, h('thead', {}, h('tr', {}, h('th', {}, 'Description'), h('th', { class: 'num' }, 'Qty'), h('th', { class: 'num' }, 'Price'), h('th', { class: 'num' }, 'Amount'))),
      h('tbody', {}, d.lines.map((l) => h('tr', {}, h('td', {}, raw(l.description)), h('td', { class: 'num' }, Number(l.quantity)), h('td', { class: 'num' }, money(l.unit_price, cur)), h('td', { class: 'num' }, money(l.amount, cur)))))),
    h('div', { class: 'doc-totals' },
      Number(d.discount) > 0 ? h('div', {}, h('span', {}, 'Subtotal'), h('b', {}, money(d.subtotal, cur))) : null,
      Number(d.discount) > 0 ? h('div', {}, h('span', {}, 'Discount'), h('b', {}, `- ${money(d.discount, cur)}`)) : null,
      vat ? h('div', {}, h('span', {}, `${t('Includes VAT')} ${Number(d.vat_percent)}%`), h('b', {}, money(d.vat_amount, cur))) : null,
      h('div', { class: 'grand' }, h('span', {}, d.kind === 'RECEIPT' ? 'Amount received' : d.kind === 'CREDIT_NOTE' ? 'Amount credited' : 'Total'), h('b', {}, money(d.total, cur))),
      d.kind === 'INVOICE' ? h('div', {}, h('span', {}, 'Paid so far'), h('b', {}, money(d.paid_amount, cur))) : null,
      d.kind === 'INVOICE' ? h('div', {}, h('span', {}, 'Still to pay'), h('b', {}, money(d.balance_due, cur))) : null),
    d.note ? h('p', { class: 'quote-notes' }, raw(d.note)) : null,
    d.status === 'VOID' && d.void_reason ? h('p', { class: 'quote-notes' }, raw(`${t('Cancelled')}: ${d.void_reason}`)) : null);
}

function printNode(node) {
  const root = h('div', { id: 'quote-root' }, node.cloneNode(true));
  document.body.append(root); document.body.classList.add('quote-print');
  const clean = () => { document.body.classList.remove('quote-print'); root.remove(); window.removeEventListener('afterprint', clean); };
  window.addEventListener('afterprint', clean);
  try { window.print(); } finally { setTimeout(clean, 1500); }
}

export async function openDocument(id, onChange) {
  const d = await get(`/invoices/${id}`);
  const node = docNode(d);
  const acts = [btn('Close', { onClick: () => m.close() })];
  if (perms.can('invoices:write') && d.status === 'ISSUED' && d.kind !== 'CREDIT_NOTE') acts.push(btn('Cancel this document', { kind: 'danger', onClick: () => voidDoc(d, () => { m.close(); onChange?.(); }) }));
  acts.push(btn('Print or save as PDF', { kind: 'primary', icon: 'printer', onClick: () => printNode(node) }));
  const m = modal({ title: `${kindName(d.kind)} ${d.number}`, wide: true, body: [h('div', { class: 'quote-preview' }, node)], actions: acts });
}

function voidDoc(d, done) {
  const reason = inp({ maxlength: 300, placeholder: 'For example: wrong name on it' });
  const m = modal({ title: 'Cancel this document', body: [h('p', { class: 'muted' }, 'The number stays on record, marked cancelled. For an invoice you can then issue a new one.'), field('Why', reason)],
    actions: [btn('Keep it', { onClick: () => m.close() }), btn('Cancel document', { kind: 'danger', onClick: async () => { await post(`/invoices/${d.id}/void`, { reason: reason.value.trim() }); toast('Cancelled', 'ok'); m.close(); done(); } })] });
}

// ---------- one booking's money: invoice, receipts, refunds
export async function openBookingMoney(kind, booking, onChange) {
  const m = modal({ title: `${t('Invoice and receipts')}: ${booking.booking_ref || ''}`, wide: true, body: [h('div')], actions: [btn('Close', { onClick: () => m.close() })] });
  const body = m.body;
  const canWrite = perms.can('invoices:write'), canMoney = perms.can('accounting:write');
  async function draw() {
    const x = await get(`/invoices/booking/${kind}/${booking.id}`);
    const idKey = kind === 'booking' ? 'booking_id' : 'event_booking_id';
    const again = () => { draw().catch(reportError); onChange?.(); };
    const cur = x.currency;
    const nodes = [statRow([['Total', money(x.total, cur)], ['Paid', money(x.paid, cur), 'ok'], ['Balance due', money(x.balance_due, cur), Number(x.balance_due) > 0 ? 'bad' : ''], ...(Number(x.held) > 0 ? [['Held for refund', money(x.held, cur), 'bad']] : [])]),
      h('h3', {}, 'Invoice'),
      x.invoice ? h('div', { class: 'toolbar' }, h('b', {}, x.invoice.number), h('span', { class: 'muted' }, fmtDate(x.invoice.issue_date)), btn('View', { kind: 'sm', icon: 'file-text', onClick: () => openDocument(x.invoice.id, again) }))
        : h('div', { class: 'toolbar' }, h('span', { class: 'muted' }, 'No invoice yet.'), canWrite && !x.can_refund && x.status !== 'CANCELLED' ? btn('Issue invoice', { kind: 'sm primary', icon: 'file-plus', onClick: async () => {
          const d = await post('/invoices', { [idKey]: booking.id }); toast('Invoice issued', 'ok'); again(); openDocument(d.id, again); } }) : null),
      h('h3', {}, 'Payments received'),
      x.payments.length ? table([{ label: 'Date', render: (p) => (p.at ? fmtDate(String(p.at).slice(0, 10)) : '-') }, { label: 'How', render: (p) => raw(p.method || '-') }, { label: 'Reference', render: (p) => raw(p.ref || '-') },
        { label: 'Amount', class: 'num', render: (p) => money(p.amount, cur) },
        { label: '', render: (p) => {
          const rc = x.receipts.find((r) => r.payment_ref === String(p.ref));
          if (rc) return btn(`${t('Receipt')} ${rc.number}`, { kind: 'sm', icon: 'receipt', onClick: () => openDocument(rc.id, again) });
          return canWrite ? btn('Issue receipt', { kind: 'sm', onClick: async () => { const d = await post('/invoices/receipts', { [idKey]: booking.id, payment_ref: String(p.ref) }); toast('Receipt issued', 'ok'); again(); openDocument(d.id, again); } }) : null; } }], x.payments)
        : h('div', { class: 'muted' }, 'No payments yet.'),
      x.refunds.length ? h('div', {}, h('h3', {}, 'Refunds and fees'), table([{ label: 'Date', render: (r) => fmtDate(r.refunded_on) }, { label: 'What', render: (r) => (r.kind === 'REFUND' ? t('Refunded to guest') : t('Kept as cancellation fee')) },
        { label: 'From', render: (r) => raw(t(r.account || '-')) }, { label: 'Amount', class: 'num', render: (r) => money(r.amount, cur) },
        { label: '', render: (r) => { const cn = x.credit_notes.find((c) => c.refund_id === r.id); return cn ? btn(`${t('Credit note')} ${cn.number}`, { kind: 'sm', onClick: () => openDocument(cn.id, again) }) : null; } }], x.refunds)) : null];
    if (x.can_refund && canMoney) nodes.push(refundForm(x, kind, booking, again));
    body.replaceChildren(...nodes.filter(Boolean)); refreshIcons();
  }
  await draw();
}

function refundForm(x, kind, booking, done) {
  const idKey = kind === 'booking' ? 'booking_id' : 'event_booking_id';
  const what = sel([['REFUND', 'Give money back to the guest'], ['KEEP', 'Keep it as a cancellation fee']], 'REFUND');
  const amount = inp({ type: 'number', min: '0.01', step: '0.01', max: x.held, value: x.held });
  const acc = sel([], ''); const on = inp({ type: 'date', value: today() }); const reason = inp({ maxlength: 300, placeholder: 'Optional' });
  const accField = field('Paid from', acc);
  get('/expenses/categories').then((all) => all.filter((a) => a.type === 'ASSET').forEach((a) => acc.append(h('option', { value: a.id }, t(a.name))))).catch(() => {});
  what.addEventListener('change', () => { accField.style.display = what.value === 'REFUND' ? '' : 'none'; });
  return h('section', { class: 'panel' }, h('h3', { style: { margin: 0 } }, 'This booking was cancelled'),
    h('p', { class: 'muted' }, `${t('You are holding')} ${money(x.held, x.currency)} ${t('of the guest\'s money. Give it back, or keep part or all of it as a cancellation fee.')}`),
    h('div', { class: 'form-grid' }, field('What do you want to do', what), field('Amount', amount), accField, field('Date', on), field('Note', reason)),
    h('div', {}, btn('Save', { kind: 'primary', onClick: async () => {
      await post('/invoices/refunds', { [idKey]: booking.id, kind: what.value, amount: Number(amount.value).toFixed(2), account_id: what.value === 'REFUND' ? acc.value : null, refunded_on: on.value, reason: reason.value.trim() || null });
      toast('Saved', 'ok'); done();
    } })));
}

// ---------- lists
async function documents(kind, canWrite) {
  const root = h('div'); const holder = h('div');
  const search = inp({ type: 'search', placeholder: 'Number, booking or guest', 'aria-label': 'Search' });
  const state = sel([['', 'All'], ['ISSUED', 'Valid'], ['VOID', 'Cancelled']], '');
  const from = inp({ type: 'date' }), to = inp({ type: 'date' });
  let page = 0; const limit = 25;
  async function load() {
    const list = await get('/invoices', { kind, state: state.value || undefined, start: from.value || undefined, end: to.value || undefined, q: search.value.trim() || undefined, limit, offset: page * limit });
    holder.replaceChildren(table([{ label: 'Number', render: (d) => h('b', {}, d.number) }, { label: 'Date', render: (d) => fmtDate(d.issue_date) }, { label: 'Booking', render: (d) => d.booking_ref },
      { label: 'Guest', render: (d) => raw(d.customer?.name || '-') }, { label: 'Amount', class: 'num', render: (d) => money(d.total, d.currency) },
      { label: 'Status', render: (d) => (d.status === 'VOID' ? badge('CANCELLED', t('Cancelled')) : badge('CONFIRMED', t('Valid'))) }], list.items,
    { empty: 'Nothing here yet. Open a booking and choose Invoice and receipts.', onRowClick: (d) => openDocument(d.id, () => load().catch(reportError)) }),
    h('div', { class: 'toolbar', style: { marginTop: '12px' } }, btn('Newer', { disabled: page === 0, onClick: () => { page--; load().catch(reportError); } }), h('span', { class: 'muted' }, `${list.total}`),
      btn('Older', { disabled: (page + 1) * limit >= list.total, onClick: () => { page++; load().catch(reportError); } })));
  }
  const reload = () => { page = 0; load().catch(reportError); };
  [state, from, to].forEach((c) => c.addEventListener('change', reload));
  search.addEventListener('input', () => { clearTimeout(search._t); search._t = setTimeout(reload, 300); });
  root.append(h('div', { class: 'toolbar' }, field('Find', search), field('Status', state), field('From', from), field('To', to)), holder);
  await load();
  return root;
}

async function refunds() {
  const list = await get('/invoices/refunds', { limit: 100 });
  return table([{ label: 'Date', render: (r) => fmtDate(r.refunded_on) }, { label: 'Booking', render: (r) => h('b', {}, r.booking_ref) },
    { label: 'What', render: (r) => (r.kind === 'REFUND' ? t('Refunded to guest') : t('Kept as cancellation fee')) }, { label: 'Paid from', render: (r) => raw(t(r.account || '-')) },
    { label: 'Credit note', render: (r) => r.credit_note_number || '-' }, { label: 'Amount', class: 'num', render: (r) => money(r.amount, r.currency) }, { label: 'Note', render: (r) => raw(r.reason || '') }],
  list.items, { empty: 'No refunds yet.' });
}

export function render(ctx) {
  const w = ctx.can('invoices:write');
  return h('div', {}, pageHead('Invoices and receipts', 'Papers for your guests. To make one, open a booking and choose Invoice and receipts.'),
    withDocs('invoices', () => tabs([{ id: 'inv', label: 'Invoices', render: () => documents('INVOICE', w) }, { id: 'rct', label: 'Receipts', render: () => documents('RECEIPT', w) },
      { id: 'cn', label: 'Credit notes', render: () => documents('CREDIT_NOTE', w) }, { id: 'ref', label: 'Refunds', render: refunds }])));
}
