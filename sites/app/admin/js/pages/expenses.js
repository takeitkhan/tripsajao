// Expenses: every taka the business spends, with a category and (optionally) the property or trip it belongs to.
import { t } from '../i18n.js';
import { get, post, patch } from '../api.js';
import { lookups } from '../data.js';
import { h, raw, btn, field, inp, sel, modal, table, badge, pageHead, figures, money, fmtDate, today, toast, reportError, confirmDialog } from '../ui.js';
import { withDocs } from '../docs.js';
import { mediaField } from '../media.js';

let cats = null;
async function categories() { return (cats ||= await get('/expenses/categories')); }
const places = async () => {
  const lk = await lookups();
  let ev = [];
  try { ev = (await get('/events', { limit: 200 })).items; } catch { /* no event access */ }
  return { props: lk.propertyList, events: ev };
};

/** Add or correct an expense. `e` is null for a new one. */
export async function openExpense(e, done) {
  const all = await categories(); const pl = await places();
  const cat = all.filter((a) => a.type === 'EXPENSE'), accs = all.filter((a) => a.type === 'ASSET');
  const date = inp({ type: 'date', value: e?.expense_date || today() }), category = sel(cat.map((c) => [c.id, t(c.name)]), e?.category_id || cat[0]?.id);
  const amount = inp({ type: 'number', min: '0.01', step: '0.01', value: e?.amount || '' }), payee = inp({ maxlength: 200, value: e?.payee || '', placeholder: 'Who was paid' });
  const desc = inp({ maxlength: 300, value: e?.description || '', placeholder: 'What it was for' });
  const where = sel([['', 'Not for one place (general)'], ...pl.props.map((p) => [`p:${p.id}`, p.name]), ...pl.events.map((v) => [`e:${v.id}`, `${t('Trip')}: ${v.title}`])],
    e?.property_id ? `p:${e.property_id}` : e?.event_id ? `e:${e.event_id}` : '');
  const from = sel([['', 'Not paid yet (a bill)'], ...accs.map((a) => [a.id, t(a.name)])], e ? (e.paid_from_id || '') : accs[0]?.id);
  const ref = inp({ maxlength: 120, value: e?.reference || '', placeholder: 'Optional' }); const receipt = mediaField({ value: e?.receipt_url || '' });
  const m = modal({ title: e ? 'Edit expense' : 'Add expense', wide: true, body: [h('div', { class: 'form-grid' }, field('Date', date), field('Category', category), field('Amount', amount), field('Paid to', payee),
    field('What it was for', desc), field('Which property or trip', where, 'Choose one to see its profit and loss'),
    e ? null : field('Paid from', from, 'Leave as a bill if you will pay later'), field('Reference or bill number', ref)), field('Photo of the receipt', receipt.el)],
  actions: [btn('Cancel', { onClick: () => m.close() }), btn('Save', { kind: 'primary', onClick: async () => {
    const w = where.value;
    const body = { expense_date: date.value, category_id: category.value, amount: Number(amount.value).toFixed(2), payee: payee.value.trim() || null, description: desc.value.trim() || null,
      property_id: w.startsWith('p:') ? w.slice(2) : null, event_id: w.startsWith('e:') ? w.slice(2) : null, reference: ref.value.trim() || null, receipt_url: receipt.get() || null };
    if (e) await patch(`/expenses/${e.id}`, body); else await post('/expenses', { ...body, paid_from_id: from.value || null });
    toast('Saved', 'ok'); m.close(); done?.();
  } })] });
}

function payBill(e, done) {
  return categories().then((all) => {
    const accs = all.filter((a) => a.type === 'ASSET'); const from = sel(accs.map((a) => [a.id, t(a.name)]), accs[0]?.id); const on = inp({ type: 'date', value: today() });
    const m = modal({ title: 'Pay this bill', body: [h('p', {}, h('b', {}, raw(e.payee || e.description || ''))), h('div', { class: 'form-grid' }, field('Paid from', from), field('Paid on', on))],
      actions: [btn('Cancel', { onClick: () => m.close() }), btn('Mark as paid', { kind: 'primary', onClick: async () => { await post(`/expenses/${e.id}/pay`, { paid_from_id: from.value, paid_on: on.value }); toast('Saved', 'ok'); m.close(); done(); } })] });
  });
}

function voidExpense(e, done) {
  const reason = inp({ maxlength: 300, placeholder: 'For example: entered twice' });
  const m = modal({ title: 'Cancel this expense', body: [h('p', { class: 'muted' }, 'The money goes back in your books. The entry stays on record, marked cancelled.'), field('Why', reason)],
    actions: [btn('Keep it', { onClick: () => m.close() }), btn('Cancel expense', { kind: 'danger', onClick: async () => { await post(`/expenses/${e.id}/void`, { reason: reason.value.trim() }); toast('Cancelled', 'ok'); m.close(); done(); } })] });
}

async function manage(canWrite) {
  const root = h('div'); const holder = h('div'); const cat = await categories(); const pl = await places();
  const month = today().slice(0, 7);
  const from = inp({ type: 'date', value: `${month}-01` }), to = inp({ type: 'date', value: today() });
  const category = sel([['', 'All categories'], ...cat.filter((c) => c.type === 'EXPENSE').map((c) => [c.id, t(c.name)])], '');
  const state = sel([['', 'All'], ['paid', 'Paid'], ['unpaid', 'Bills not paid yet'], ['void', 'Cancelled']], '');
  const where = sel([['', 'Everywhere'], ...pl.props.map((p) => [`p:${p.id}`, p.name]), ...pl.events.map((v) => [`e:${v.id}`, `${t('Trip')}: ${v.title}`])], '');
  const search = inp({ type: 'search', placeholder: 'Search', 'aria-label': 'Search' });
  let page = 0; const limit = 25;
  const q = () => ({ start: from.value, end: to.value, category_id: category.value || undefined, state: state.value || undefined, q: search.value.trim() || undefined,
    property_id: where.value.startsWith('p:') ? where.value.slice(2) : undefined, event_id: where.value.startsWith('e:') ? where.value.slice(2) : undefined });
  async function load() {
    const [list, tot] = await Promise.all([get('/expenses', { ...q(), limit, offset: page * limit }), get('/expenses/totals', q())]);
    const again = () => load().catch(reportError);
    holder.replaceChildren(figures([{ value: money(tot.total, list.items[0]?.currency || 'BDT'), label: 'Spent in this period' }, { value: money(tot.unpaid, list.items[0]?.currency || 'BDT'), label: 'Bills not paid yet' },
      ...tot.by_category.slice(0, 2).map((c) => ({ value: money(c.amount, list.items[0]?.currency || 'BDT'), label: t(c.category) }))]),
    table([{ label: 'Date', render: (e) => fmtDate(e.expense_date) }, { label: 'Category', render: (e) => raw(t(e.category)) },
      { label: 'Details', render: (e) => h('div', {}, h('b', {}, raw(e.payee || e.description || '-')), e.payee && e.description ? h('div', { class: 'muted' }, raw(e.description)) : null) },
      { label: 'For', render: (e) => raw(e.property_name || (e.event_title ? `${t('Trip')}: ${e.event_title}` : '-')) },
      { label: 'Amount', class: 'num', render: (e) => money(e.amount, e.currency) },
      { label: 'Status', render: (e) => (e.status === 'VOID' ? badge('CANCELLED', t('Cancelled')) : e.paid ? h('span', {}, badge('PAID', t('Paid')), ' ', h('span', { class: 'muted' }, raw(t(e.paid_from || '')))) : badge('PENDING', t('Not paid yet'))) },
      { label: '', render: (e) => (!canWrite || e.status === 'VOID' ? null : h('div', { class: 'actions' },
        !e.paid ? btn('Pay', { kind: 'sm primary', onClick: () => payBill(e, again) }) : null, btn('Edit', { kind: 'sm', onClick: () => openExpense(e, again) }), btn('Cancel', { kind: 'sm ghost', onClick: () => voidExpense(e, again) }))) }],
    list.items, { empty: 'No expenses in this period.', onRowClick: canWrite ? (e) => e.status !== 'VOID' && openExpense(e, again) : undefined }),
    h('div', { class: 'toolbar', style: { marginTop: '12px' } }, btn('Newer', { disabled: page === 0, onClick: () => { page--; again(); } }), h('span', { class: 'muted' }, `${list.total} ${t('expenses')}`),
      btn('Older', { disabled: (page + 1) * limit >= list.total, onClick: () => { page++; again(); } })));
  }
  const reload = () => { page = 0; load().catch(reportError); };
  [from, to, category, state, where].forEach((c) => c.addEventListener('change', reload));
  search.addEventListener('input', () => { clearTimeout(search._t); search._t = setTimeout(reload, 300); });
  root.append(h('div', { class: 'toolbar' }, field('From', from), field('To', to), field('Category', category), field('Status', state), field('For', where), field('Find', search),
    canWrite ? h('div', { style: { marginLeft: 'auto' } }, btn('Add expense', { icon: 'plus', kind: 'primary', onClick: () => openExpense(null, reload) })) : null), holder);
  await load();
  return root;
}

export function render(ctx) {
  return h('div', {}, pageHead('Expenses', 'Everything you spend, by category and by property or trip.'), withDocs('expenses', () => manage(ctx.can('expenses:write'))));
}
