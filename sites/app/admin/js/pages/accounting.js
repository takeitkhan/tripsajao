// Accounts in plain words: where the money is, who owes whom, what was earned and spent. The double-entry books sit underneath.
import { t } from '../i18n.js';
import { get, post, put, patch, download } from '../api.js';
import { lookups, invalidate, perms } from '../data.js';
import { h, raw, btn, field, inp, area, sel, modal, table, tabs, badge, emptyState, pageHead, figures, statRow, money, fmtDate, isoDate, today, toast, humanize, reportError } from '../ui.js';
import { withDocs } from '../docs.js';
import { openExpense } from './expenses.js';
import { openBookingMoney } from './invoices.js';

let CUR = 'BDT';
const M = (v) => money(v, CUR);

// ---------- period picker: a preset (this month, last month ...) plus two dates
export function periodBar(onChange, { initial = 'month' } = {}) {
  const now = new Date();
  const first = (y, m) => isoDate(new Date(y, m, 1));
  const last = (y, m) => isoDate(new Date(y, m + 1, 0));
  const PRESETS = {
    month: () => [first(now.getFullYear(), now.getMonth()), today()],
    last: () => [first(now.getFullYear(), now.getMonth() - 1), last(now.getFullYear(), now.getMonth() - 1)],
    year: () => [first(now.getFullYear(), 0), today()],
    all: () => ['2000-01-01', today()],
  };
  const preset = sel([['month', 'This month'], ['last', 'Last month'], ['year', 'This year'], ['all', 'Everything'], ['custom', 'Choose dates']], initial);
  const from = inp({ type: 'date' }), to = inp({ type: 'date' });
  const apply = () => { if (preset.value !== 'custom') [from.value, to.value] = PRESETS[preset.value](); };
  apply();
  preset.addEventListener('change', () => { apply(); onChange(); });
  from.addEventListener('change', () => { preset.value = 'custom'; onChange(); });
  to.addEventListener('change', () => { preset.value = 'custom'; onChange(); });
  return { el: [field('Period', preset), field('From', from), field('To', to)], get: () => ({ start: from.value, end: to.value }) };
}

const cell = (label, value, kind) => h('div', { class: 'acc-row' + (kind ? ' ' + kind : '') }, h('span', {}, label), h('b', {}, value));

// ---------- Summary
async function overview(canWrite) {
  const root = h('div');
  const pb = periodBar(() => load().catch(reportError));
  async function load() {
    const s = await get('/accounting/summary', pb.get());
    CUR = s.currency;
    const max = Math.max(...s.sales_by_day.map((d) => Number(d.amount)), 1);
    root.replaceChildren(
      h('div', { class: 'toolbar' }, pb.el, canWrite ? h('div', { style: { marginLeft: 'auto', display: 'flex', gap: '8px', flexWrap: 'wrap' } },
        btn('Add expense', { icon: 'plus', kind: 'primary', onClick: () => openExpense(null, () => load().catch(reportError)) }),
        btn('Move money', { icon: 'arrow-left-right', onClick: () => moveMoney(s.money, () => load().catch(reportError)) }),
        btn('Other income', { icon: 'hand-coins', onClick: () => otherIncome(s.money, () => load().catch(reportError)) })) : null),
      figures([{ value: M(s.cash_total), label: 'Money in hand' }, { value: M(s.guests_owe), label: 'Guests owe you' }, { value: M(s.you_owe), label: 'You owe' },
        { value: M(s.profit), label: 'Profit in this period' }]),
      h('div', { class: 'panels' },
        h('section', { class: 'panel' }, h('div', { class: 'panel-head' }, h('h3', { style: { margin: 0 } }, 'Where your money is'),
          canWrite ? btn('Opening balance', { kind: 'sm', onClick: () => openingBalance(s.money, () => load().catch(reportError)) }) : null),
        s.money.map((m) => cell(t(m.name), M(m.balance))), cell('Total', M(s.cash_total), 'total')),
        h('section', { class: 'panel' }, h('h3', { style: { margin: 0 } }, 'What you owe'),
          cell('Partner commissions', M(s.owe_partners)), cell('Agency Partner commissions', M(s.owe_resellers)), cell('Bills not paid yet', M(s.owe_bills)),
          cell('VAT to pay', M(s.owe_vat)), cell('Trip Sajao marketplace fees', M(s.owe_market)), cell('Held for cancelled bookings', M(s.held_for_guests)), cell('Total', M(s.you_owe), 'total'))),
      h('div', { class: 'panels' },
        h('section', { class: 'panel' }, h('h3', { style: { margin: 0 } }, 'Earned and spent'), cell('Earned', M(s.income), 'good'), cell('Spent', M(s.expenses)), cell('Profit', M(s.profit), 'total'),
          h('div', { class: 'hint' }, 'Money counts as earned when a booking is confirmed, and as spent when you record it.')),
        h('section', { class: 'panel' }, h('h3', { style: { margin: 0 } }, 'Sales by day'),
          s.sales_by_day.length ? h('div', { class: 'bars', role: 'img', 'aria-label': t('Sales by day') }, s.sales_by_day.map((d) =>
            h('div', { class: 'bar', title: `${fmtDate(d.date)}: ${M(d.amount)}`, style: { '--h': `${Math.max(4, (Number(d.amount) / max) * 100)}%` } }))) : emptyState('No sales in this period yet.'))));
  }
  await load();
  return root;
}

function accountSelect(list, withBill = false) {
  const opts = list.map((m) => [m.id, t(m.name)]);
  return sel(withBill ? [['', 'Not paid yet (a bill)'], ...opts] : opts, withBill ? '' : opts[0]?.[0]);
}

function moveMoney(list, done) {
  const from = accountSelect(list), to = accountSelect(list.slice().reverse()), amount = inp({ type: 'number', min: '0.01', step: '0.01' }), note = inp({ maxlength: 200, placeholder: 'Optional' });
  const m = modal({ title: 'Move money', body: [h('p', { class: 'muted' }, 'For example: cash you took to the bank, or money sent to your bKash.'),
    h('div', { class: 'form-grid' }, field('From', from), field('To', to), field('Amount', amount), field('Note', note))],
  actions: [btn('Cancel', { onClick: () => m.close() }), btn('Move money', { kind: 'primary', onClick: async () => {
    await post('/accounting/transfers', { from_id: from.value, to_id: to.value, amount: Number(amount.value).toFixed(2), note: note.value.trim() || null });
    toast('Done', 'ok'); m.close(); done();
  } })] });
}

function otherIncome(list, done) {
  const acc = accountSelect(list), amount = inp({ type: 'number', min: '0.01', step: '0.01' }), note = inp({ maxlength: 200, placeholder: 'For example: sponsorship from a brand' });
  const m = modal({ title: 'Other income', body: [h('p', { class: 'muted' }, 'Money you received that is not a booking.'),
    h('div', { class: 'form-grid' }, field('Received into', acc), field('Amount', amount), field('What it was for', note))],
  actions: [btn('Cancel', { onClick: () => m.close() }), btn('Save', { kind: 'primary', onClick: async () => {
    await post('/accounting/other-income', { account_id: acc.value, amount: Number(amount.value).toFixed(2), note: note.value.trim() });
    toast('Saved', 'ok'); m.close(); done();
  } })] });
}

function openingBalance(list, done) {
  const acc = accountSelect(list), amount = inp({ type: 'number', min: '0.01', step: '0.01' }), on = inp({ type: 'date', value: today() });
  const m = modal({ title: 'Opening balance', body: [h('p', { class: 'muted' }, 'The money you already had in an account on the day you started using Trip Sajao. Enter it once for each account.'),
    h('div', { class: 'form-grid' }, field('Account', acc), field('Amount', amount), field('As of', on))],
  actions: [btn('Cancel', { onClick: () => m.close() }), btn('Save', { kind: 'primary', onClick: async () => {
    await post('/accounting/opening-balance', { account_id: acc.value, amount: Number(amount.value).toFixed(2), on: on.value });
    toast('Saved', 'ok'); m.close(); done();
  } })] });
}

// ---------- Profit and loss
async function profitLoss() {
  const root = h('div'); const lk = await lookups();
  const pb = periodBar(() => load().catch(reportError));
  const where = sel([['', 'Whole business'], ...lk.propertyList.map((p) => [`p:${p.id}`, p.name])], '');
  try { (await get('/events', { limit: 200 })).items.forEach((e) => where.append(h('option', { value: `e:${e.id}` }, raw(`${t('Trip')}: ${e.title}`)))); } catch { /* no event access */ }
  where.addEventListener('change', () => load().catch(reportError));
  const rows = (list) => list.map((r) => cell(t(r.name), M(r.amount)));
  async function load() {
    const w = where.value;
    const q = { ...pb.get(), ...(w.startsWith('p:') ? { property_id: w.slice(2) } : {}), ...(w.startsWith('e:') ? { event_id: w.slice(2) } : {}) };
    const pl = await get('/accounting/profit-loss', q);
    root.replaceChildren(
      h('div', { class: 'toolbar' }, pb.el, field('For', where), h('div', { style: { marginLeft: 'auto' } }, btn('Download for Excel', { icon: 'download', onClick: () => download('/accounting/export/profit-loss', q, 'profit-loss.csv') }))),
      figures([{ value: M(pl.total_income), label: 'Earned' }, { value: M(pl.total_expenses), label: 'Spent' }, { value: M(pl.profit), label: 'Profit' },
        ...(pl.margin_percent !== null ? [{ value: `${Number(pl.margin_percent)}%`, label: 'Profit margin' }] : [])]),
      h('div', { class: 'panels' },
        h('section', { class: 'panel' }, h('h3', { style: { margin: 0 } }, 'Earned'), pl.income.length ? rows(pl.income) : h('div', { class: 'muted' }, 'Nothing earned in this period.'), cell('Total earned', M(pl.total_income), 'total')),
        h('section', { class: 'panel' }, h('h3', { style: { margin: 0 } }, 'Spent'), pl.expenses.length ? rows(pl.expenses) : h('div', { class: 'muted' }, 'Nothing spent in this period.'), cell('Total spent', M(pl.total_expenses), 'total'))),
      pl.by_place.length ? h('div', {}, h('h3', {}, 'Property by property, trip by trip'), table([
        { label: 'Name', render: (r) => h('b', {}, raw(r.name)) }, { label: 'Type', render: (r) => (r.kind === 'event' ? 'Trip or event' : r.kind === 'property' ? 'Property' : '-') },
        { label: 'Earned', class: 'num', render: (r) => M(r.income) }, { label: 'Spent', class: 'num', render: (r) => M(r.expenses) },
        { label: 'Profit', class: 'num', render: (r) => h('b', { class: Number(r.profit) < 0 ? 'neg' : '' }, M(r.profit)) },
      ], pl.by_place)) : null);
  }
  await load();
  return root;
}

// ---------- Money accounts and statements
async function moneyAccounts(canWrite) {
  const root = h('div');
  async function list() {
    const accs = (await get('/accounting/accounts')).filter((a) => a.is_active);
    const pb = periodBar(() => {}, { initial: 'month' });
    const body = h('div');
    const addBtn = canWrite ? btn('Add an account', { icon: 'plus', kind: 'primary', onClick: () => addAccount(() => list().catch(reportError)) }) : null;
    root.replaceChildren(h('div', { class: 'toolbar' }, h('p', { class: 'muted', style: { margin: 0 } }, 'Tap an account to see every line, like a bank statement.'), h('div', { style: { marginLeft: 'auto' } }, addBtn)), body);
    const groups = [['Money', (a) => a.type === 'ASSET' && ['CASH', 'BANK', 'MOBILE'].includes(a.kind)], ['Owed to you', (a) => a.type === 'ASSET' && !['CASH', 'BANK', 'MOBILE'].includes(a.kind)],
      ['You owe', (a) => a.type === 'LIABILITY'], ['Earned', (a) => a.type === 'INCOME'], ['Spent', (a) => a.type === 'EXPENSE'], ['Owner\'s money', (a) => a.type === 'EQUITY']];
    for (const [label, test] of groups) {
      const rows = accs.filter(test);
      if (!rows.length) continue;
      body.append(h('h3', {}, label), table([{ label: 'Code', render: (a) => a.code }, { label: 'Account', render: (a) => h('b', {}, raw(t(a.name))) },
        { label: 'Balance', class: 'num', render: (a) => M(a.balance) },
        { label: '', render: (a) => canWrite && !a.is_system ? h('div', { class: 'actions' }, btn('Rename', { kind: 'sm', onClick: () => renameAccount(a, () => list().catch(reportError)) }), btn('Hide', { kind: 'sm', onClick: async () => { await patch(`/accounting/accounts/${a.id}`, { is_active: false }); list().catch(reportError); } })) : null }],
      rows, { onRowClick: (a) => showStatement(a) }));
    }
  }
  function showStatement(a) {
    const holder = h('div');
    const pb = periodBar(() => draw().catch(reportError), { initial: 'month' });
    const m = modal({ title: t(a.name), wide: true, body: [h('div', { class: 'toolbar' }, pb.el), holder], actions: [btn('Close', { onClick: () => m.close() })] });
    async function draw() {
      const st = await get(`/accounting/accounts/${a.id}/statement`, pb.get());
      const credit = ['LIABILITY', 'EQUITY', 'INCOME'].includes(a.type);
      holder.replaceChildren(statRow([['Balance at start', M(st.opening)], ['Balance at end', M(st.closing), '', `Now ${M(st.account.balance)}`]]),
        table([{ label: 'Date', render: (l) => fmtDate(l.date) }, { label: 'What happened', render: (l) => raw(l.memo) },
          { label: credit ? 'Out' : 'In', class: 'num', render: (l) => (Number(credit ? l.debit : l.debit) > 0 ? M(l.debit) : '') }, { label: credit ? 'In' : 'Out', class: 'num', render: (l) => (Number(l.credit) > 0 ? M(l.credit) : '') },
          { label: 'Balance', class: 'num', render: (l) => M(l.balance) }], st.lines, { empty: 'No activity in this period.' }));
    }
    draw().catch(reportError);
  }
  await list();
  return root;
}

function addAccount(done) {
  const kind = sel([['MOBILE', 'bKash, Nagad or other mobile wallet'], ['BANK', 'Bank account'], ['CASH', 'Cash box']], 'MOBILE'), name = inp({ maxlength: 120, placeholder: 'For example: City Bank, bKash 017...' });
  const m = modal({ title: 'Add a money account', body: [h('p', { class: 'muted' }, 'Another place where you keep money. You can then choose it when you receive or spend money.'), h('div', { class: 'form-grid' }, field('Kind', kind), field('Name', name))],
    actions: [btn('Cancel', { onClick: () => m.close() }), btn('Add', { kind: 'primary', onClick: async () => { await post('/accounting/accounts', { name: name.value.trim(), type: 'ASSET', kind: kind.value }); toast('Added', 'ok'); m.close(); done(); } })] });
}

function renameAccount(a, done) {
  const name = inp({ value: a.name, maxlength: 120 });
  const m = modal({ title: 'Rename account', body: [field('Name', name)], actions: [btn('Cancel', { onClick: () => m.close() }),
    btn('Save', { kind: 'primary', onClick: async () => { await patch(`/accounting/accounts/${a.id}`, { name: name.value.trim() }); toast('Saved', 'ok'); m.close(); done(); } })] });
}

// ---------- Guests owe you / You owe
async function receivables() {
  const r = await get('/accounting/receivables');
  const root = h('div', {}, h('div', { class: 'toolbar' }, h('div', { style: { marginLeft: 'auto' } }, btn('Download for Excel', { icon: 'download', onClick: () => download('/accounting/export/receivables', {}, 'guests-owe-you.csv') }))),
    figures([{ value: M(r.total), label: 'Guests owe you' }, { value: String(r.rows.length), label: 'Open bookings' }]));
  root.append(table([{ label: 'Booking', render: (x) => h('b', {}, x.ref) }, { label: 'Guest', render: (x) => raw(x.name) }, { label: 'Where', render: (x) => raw(x.where) }, { label: 'Date', render: (x) => fmtDate(x.date) },
    { label: 'Total', class: 'num', render: (x) => M(x.total) }, { label: 'Paid', class: 'num', render: (x) => M(x.paid) }, { label: 'Still owed', class: 'num', render: (x) => h('b', {}, M(x.due)) },
    { label: 'Booked', render: (x) => (x.days > 0 ? `${x.days} ${t('days ago')}` : t('Today')) }],
  r.rows, { empty: 'Nobody owes you money. Every confirmed booking is paid in full.', onRowClick: (x) => openBookingMoney(x.kind, { id: x.id, booking_ref: x.ref }, () => {}) }));
  return root;
}

async function payables(canWrite) {
  const p = await get('/accounting/payables');
  const LABEL = { partner: 'Partner commission', bill: 'Bill to pay', vat_payable: 'VAT', reseller_payable: 'Agency Partners', market_payable: 'Trip Sajao', held: 'Cancelled booking' };
  return h('div', {}, figures([{ value: M(p.total), label: 'You owe' }]), table([
    { label: 'What', render: (x) => h('b', {}, LABEL[x.kind] ? t(LABEL[x.kind]) : humanize(x.kind)) }, { label: 'Who', render: (x) => raw(x.kind === 'held' || x.kind === 'bill' || x.kind === 'partner' ? x.name : t(x.name)) },
    { label: 'Note', render: (x) => (x.note ? t(x.note) : '') }, { label: 'Amount', class: 'num', render: (x) => M(x.amount) },
    { label: '', render: (x) => (x.kind === 'held' && canWrite ? btn('Refund or keep', { kind: 'sm primary', onClick: () => openBookingMoney(x.booking_type || 'booking', { id: x.id, booking_ref: x.name.split(' ')[0] }, () => {}) }) : null) }],
  p.rows, { empty: 'You do not owe anything right now.' }));
}

// ---------- VAT
async function vat() {
  const pb = periodBar(() => load().catch(reportError), { initial: 'year' });
  const root = h('div'); const holder = h('div');
  root.append(h('div', { class: 'toolbar' }, pb.el), holder);
  async function load() {
    const v = await get('/accounting/vat', pb.get());
    holder.replaceChildren(Number(v.vat_percent) > 0 ? h('div', { class: 'callout' }, `${t('Your prices include VAT of')} ${Number(v.vat_percent)}%.${v.bin ? ` BIN ${v.bin}.` : ''}`) :
      h('div', { class: 'callout warn' }, 'VAT is switched off. If you must charge VAT, set the rate under Settings. It applies to bookings made from then on.'),
    figures([{ value: M(v.total_vat), label: 'VAT collected' }]),
    table([{ label: 'Month', render: (r) => r.month }, { label: 'Sales without VAT', class: 'num', render: (r) => M(r.sales_excluding_vat) }, { label: 'VAT', class: 'num', render: (r) => h('b', {}, M(r.vat)) }], v.rows, { empty: 'No VAT collected in this period.' }));
  }
  await load();
  return root;
}

// ---------- Books: trial balance + journal
async function books() {
  const root = h('div');
  const tb = await get('/accounting/trial-balance');
  const pb = periodBar(() => draw().catch(reportError), { initial: 'month' });
  const search = inp({ type: 'search', placeholder: 'Search', 'aria-label': 'Search' });
  const holder = h('div');
  let offset = 0; const limit = 50;
  async function draw() {
    const list = await get('/accounting/journal', { ...pb.get(), q: search.value.trim() || undefined, limit, offset });
    holder.replaceChildren(table([{ label: 'Date', render: (e) => fmtDate(e.date) }, { label: 'What happened', render: (e) => h('div', {}, h('b', {}, raw(e.memo)), h('div', { class: 'muted' }, e.lines.map((l) => `${Number(l.debit) > 0 ? t('In') : t('Out')} ${t(l.account)}`).join('  |  '))) },
      { label: 'Amount', class: 'num', render: (e) => M(e.lines.reduce((s, l) => s + Number(l.debit), 0)) }, { label: 'Entry', render: (e) => `#${e.seq}` }], list, { empty: 'No entries in this period.' }),
    h('div', { class: 'toolbar', style: { marginTop: '12px' } }, btn('Newer', { disabled: offset === 0, onClick: () => { offset = Math.max(0, offset - limit); draw().catch(reportError); } }),
      btn('Older', { disabled: list.length < limit, onClick: () => { offset += limit; draw().catch(reportError); } })));
  }
  search.addEventListener('input', () => { offset = 0; clearTimeout(search._t); search._t = setTimeout(() => draw().catch(reportError), 300); });
  root.append(h('div', { class: tb.balanced ? 'callout ok' : 'callout bad' }, tb.balanced ? 'The books balance. Every taka that came in is matched by where it came from.' : 'The books do not balance. Press "Update books" in Settings, then tell support if it stays.'),
    h('div', { class: 'toolbar' }, pb.el, field('Find', search), h('div', { style: { marginLeft: 'auto' } }, btn('Download for Excel', { icon: 'download', onClick: () => download('/accounting/export/journal', pb.get(), 'journal.csv') }))), holder,
    h('h3', {}, 'Trial balance'), table([{ label: 'Code', render: (r) => r.code }, { label: 'Account', render: (r) => raw(t(r.name)) }, { label: 'Debit', class: 'num', render: (r) => M(r.debit) }, { label: 'Credit', class: 'num', render: (r) => M(r.credit) }],
      [...tb.rows, { code: '', name: t('Total'), debit: tb.total_debit, credit: tb.total_credit }]));
  await draw();
  return root;
}

// ---------- Settings
async function settings(canWrite) {
  const s = await get('/accounting/settings');
  const vatI = inp({ type: 'number', min: '0', max: '100', step: '0.01', value: s.vat_percent, disabled: !canWrite });
  const note = area({ rows: 3, maxlength: 500, value: s.invoice_note || '', placeholder: 'For example: Payment by bKash 017... Thank you for travelling with us.', disabled: !canWrite });
  return h('div', { class: 'stack', style: { maxWidth: '720px' } },
    h('section', { class: 'panel' }, h('div', {}, h('h3', { style: { margin: 0 } }, 'VAT and invoices'), h('div', { class: 'hint' }, 'Your prices already include VAT. The VAT inside each price is shown on invoices and counted in the VAT report.')),
      h('div', { class: 'form-grid' }, field('VAT rate (%)', vatI, 'Use 0 if you do not charge VAT. A change applies to bookings made from now on.'), field('Business BIN', inp({ value: s.bin || '', disabled: true }), 'Change it in Business profile.')),
      field('Note printed on every invoice', note),
      canWrite ? h('div', {}, btn('Save', { kind: 'primary', onClick: async () => { await put('/accounting/settings', { vat_percent: Number(vatI.value || 0), invoice_note: note.value.trim() || null }); toast('Saved', 'ok'); } })) : null),
    canWrite ? h('section', { class: 'panel' }, h('div', {}, h('h3', { style: { margin: 0 } }, 'Update books'), h('div', { class: 'hint' }, 'Bookings, payments, commissions and expenses are added to the books by themselves. If you ever suspect something is missing (for example after bringing in old bookings), press this. It never counts anything twice.')),
      h('div', {}, btn('Update books', { icon: 'refresh-cw', onClick: async (_e, b) => { const r = await post('/accounting/sync'); toast(`${t('Books are up to date')} (${r.bookings + r.event_bookings} ${t('bookings checked')})`, 'ok'); } }))) : null);
}

export function render(ctx) {
  const w = ctx.can('accounting:write');
  const manage = () => tabs([
    { id: 'overview', label: 'Summary', render: () => overview(w) }, { id: 'pl', label: 'Profit and loss', render: profitLoss }, { id: 'accounts', label: 'Money accounts', render: () => moneyAccounts(w) },
    { id: 'recv', label: 'Guests owe you', render: receivables }, { id: 'pay', label: 'You owe', render: () => payables(w) }, { id: 'vat', label: 'VAT', render: vat },
    { id: 'books', label: 'Books', render: books }, { id: 'settings', label: 'Settings', render: () => settings(w) },
  ], { initial: 'overview' });
  return h('div', {}, pageHead('Accounts', 'Where your money is, who owes whom, and what you earned and spent.'), withDocs('accounting', manage));
}
