// Trip Sajao marketplace: ask to be listed, see the fee owed to Trip Sajao and check the guests who book there.
import { get, post } from '../api.js';
import { h, raw, btn, field, area, inp, table, badge, pageHead, figures, money, fmtDateTime, toast, confirmDialog, emptyState } from '../ui.js';

export const marketUrl = (slug) => (/^app\./.test(location.host) ? `${location.protocol}//marketplace.${location.host.slice(4)}/#/a/${slug}` : `${location.origin}/marketplace/#/a/${slug}`);
const cur = 'BDT';

export function render() {
  const root = h('div', {}, pageHead('Trip Sajao marketplace', 'Let guests find and book your stays and events on tripsajao.com. Guests pay you directly; Trip Sajao earns a small fee on the money you confirm.'));
  const body = h('div', {});
  root.append(body);
  const load = async () => { body.replaceChildren(draw(await get('/market/me'), load)); };
  load().catch((e) => body.replaceChildren(h('div', { class: 'callout bad' }, e.message)));
  return root;
}

function joinForm(s, reload, label) {
  const blurb = area({ rows: 2, maxlength: 400, value: s.blurb || '', placeholder: 'One or two lines about you, shown on your page' });
  const pay = area({ rows: 2, maxlength: 600, value: s.pay_info || '', placeholder: 'For example: bKash 01XXXXXXXXX (personal). Bank: ...' });
  return h('div', { class: 'card', style: { padding: '16px', maxWidth: '640px' } },
    field('About your business', blurb), field('Where should guests send money?', pay, 'Guests see this after they book. They pay you, not Trip Sajao.'),
    h('div', { class: 'actions', style: { marginTop: '10px' } }, btn(label, { kind: 'primary', onClick: async () => {
      if (pay.value.trim().length < 5) { toast('Tell guests where to send the money', 'error'); return; }
      await post('/market/me/join', { blurb: blurb.value.trim() || null, pay_info: pay.value.trim() });
      toast('Saved', 'ok'); reload();
    } })));
}

function draw(s, reload) {
  const d = s.dues;
  if (s.status === 'NONE') {
    return h('div', {},
      h('div', { class: 'callout' }, h('b', {}, 'How it works. '), 'You choose to be listed. Trip Sajao checks and approves your listing. Guests book with only a name and phone, pay you by bKash or bank, and send a screenshot. You confirm the money here. Trip Sajao then earns a percent of the confirmed money, and you pay it by hand when Trip Sajao sends a claim.'),
      joinForm(s, reload, 'Ask to be listed on Trip Sajao'));
  }
  const parts = [];
  if (s.status === 'PENDING') parts.push(h('div', { class: 'callout warn' }, 'Waiting for Trip Sajao to approve your listing. You can still change the details below.'));
  if (s.status === 'SUSPENDED') parts.push(h('div', { class: 'callout bad' }, 'Trip Sajao has paused your listing. Existing bookings stay as they are. Please contact Trip Sajao.'));
  if (s.status === 'APPROVED') {
    parts.push(h('div', { class: 'callout ok' }, 'You are listed on Trip Sajao. ', h('a', { href: marketUrl(s.slug), target: '_blank', rel: 'noopener' }, 'Open your page'), '. Your published events and active properties with priced rooms appear there.'));
  }
  parts.push(figures([
    { value: `${Number(s.fee_percent)}%`, label: 'Trip Sajao fee' },
    { value: money(d.accrued, cur), label: 'Fee on confirmed money' },
    { value: money(d.outstanding, cur), label: 'Asked for, not paid yet' },
    { value: money(d.paid, cur), label: 'Already paid' },
    { value: money(d.unclaimed, cur), label: 'Not yet asked for' },
  ]));
  parts.push(h('h3', { style: { margin: '18px 0 8px' } }, 'Claims from Trip Sajao'));
  parts.push(table([
    { label: 'Raised', render: (c) => fmtDateTime(c.created_at) },
    { label: 'Amount', class: 'num', render: (c) => money(c.amount, c.currency) },
    { label: 'Note', render: (c) => raw(c.note || '-') },
    { label: 'Status', render: (c) => badge(c.status === 'OPEN' ? 'PENDING' : c.status, c.status === 'OPEN' ? 'Please pay' : undefined) },
    { label: 'Paid', render: (c) => (c.paid_at ? h('span', {}, fmtDateTime(c.paid_at), c.reference ? h('div', { class: 'muted' }, raw(c.reference)) : null) : '-') },
  ], s.claims, { empty: 'No claims yet. Trip Sajao will send one when fees add up.' }));
  parts.push(h('h3', { style: { margin: '18px 0 8px' } }, 'Bookings from Trip Sajao'));
  parts.push(table([
    { label: 'Booked', render: (b) => fmtDateTime(b.created_at) },
    { label: 'Code', render: (b) => h('b', {}, raw(b.booking_ref)) },
    { label: 'Guest', render: (b) => h('div', {}, raw(b.guest || '-'), h('div', { class: 'muted' }, raw(b.phone || ''))) },
    { label: 'Type', render: (b) => h('span', {}, b.kind === 'event' ? 'Event' : 'Room') },
    { label: 'Paid / total', class: 'num', render: (b) => raw(`${money(b.paid_amount, b.currency)} / ${money(b.total_amount, b.currency)}`) },
    { label: 'Fee', class: 'num', render: (b) => money(b.fee, b.currency) },
    { label: 'Status', render: (b) => badge(b.status === 'PAYMENT_SUBMITTED' ? 'PAYMENT_SUBMITTED' : b.status, b.status === 'PAYMENT_SUBMITTED' ? 'To check' : undefined) },
  ], s.bookings, { empty: 'No guest has booked through Trip Sajao yet.' }));
  if (s.status !== 'SUSPENDED') {
    parts.push(h('h3', { style: { margin: '18px 0 8px' } }, 'Your details on Trip Sajao'));
    parts.push(joinForm(s, reload, 'Save details'));
    parts.push(h('div', { style: { marginTop: '16px' } }, btn('Stop being listed', { kind: 'danger', onClick: async () => {
      if (!(await confirmDialog('Guests will no longer find you on Trip Sajao. Bookings already made stay as they are, and the fee on them is still due.', { confirmText: 'Stop being listed', danger: true, title: 'Leave the marketplace?' }))) return;
      await post('/market/me/leave', {}); toast('You are no longer listed', 'ok'); reload();
    } })));
  }
  return h('div', {}, parts);
}
