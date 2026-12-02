import { t, locale, num } from '../i18n.js';
// Booking Board: a calendar. Rooms (or cabins) down the side, dates across, every booking and hold as a bar.
import { get, patch, streamEvents } from '../api.js';
import { lookups, invalidate } from '../data.js';
import { h, btn, field, inp, sel, modal, badge, emptyState, pageHead, facilityChip, today, addDays, fmtDate, fmtDateTime, money, humanize, debounce, reportError, refreshIcons, toast } from '../ui.js';
import { withDocs } from '../docs.js';
import { openBookingDetail, openNewBooking } from './bookings.js';

let activeStream = null; // only one live stream at a time
const sleep = (ms, signal) => new Promise((res) => { const tm = setTimeout(res, ms); signal?.addEventListener('abort', () => { clearTimeout(tm); res(); }); });
const DAY = 86400000;
const dayIndex = (a, b) => Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / DAY);
const dayDate = (iso) => new Date(iso + 'T00:00:00');
const fmtTime = (iso) => new Date(iso).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' });

export function render(ctx) {
  return h('div', {}, pageHead('Booking Board', 'Every room or cabin on a calendar. Click an empty day to book, or a bar to open the booking.'), withDocs('dashboard', () => manage(ctx)));
}

async function manage(ctx) {
  const props = (await get('/properties', { limit: 200 })).items.filter((p) => p.is_active);
  if (!props.length) return emptyState('No properties yet. Add a property and its rooms or cabins, and they appear here.', h('a', { class: 'btn primary', href: '#/properties' }, 'Add a property'));

  const saved = sessionStorage.getItem('kt.board.property');
  const prop = sel(props.map((p) => [p.id, p.name]), props.some((p) => p.id === saved) ? saved : props[0].id);
  const range = sel([['7', '7 days'], ['14', '14 days'], ['30', '30 days']], sessionStorage.getItem('kt.board.days') || '14');
  const from = inp({ type: 'date', value: addDays(today(), -1) });
  const search = inp({ type: 'search', placeholder: 'Find a room', 'aria-label': 'Find a room' });
  const groupBy = sel([['floor', 'Floor'], ['type', 'Type']], sessionStorage.getItem('kt.board.group') || 'floor');
  const live = h('span', { class: 'live', 'data-state': 'connecting' }, h('i'), h('span', {}, 'Connecting'));
  const board = h('div', {});
  const setLive = (s) => { live.dataset.state = s; live.lastChild.textContent = t({ live: 'Live updates on', offline: 'Reconnecting...', connecting: 'Connecting' }[s]); };
  const collapsed = new Set();
  let data = null;
  let tip = null;

  const hideTip = () => { tip?.remove(); tip = null; };
  function showTip(e, node) {
    hideTip();
    tip = h('div', { class: 'tl-tip', role: 'tooltip' }, node);
    document.body.append(tip);
    const r = e.currentTarget.getBoundingClientRect();
    const w = tip.offsetWidth, hh = tip.offsetHeight;
    tip.style.left = `${Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2))}px`;
    tip.style.top = `${r.top - hh - 8 < 8 ? r.bottom + 8 : r.top - hh - 8}px`;
  }

  async function load() {
    sessionStorage.setItem('kt.board.property', prop.value);
    sessionStorage.setItem('kt.board.days', range.value);
    data = await get(`/dashboard/visual/timeline/${prop.value}`, { start: from.value, days: range.value });
    draw();
  }

  const bookingTip = (b) => h('div', {},
    h('div', { class: 'tl-tip-h' }, h('b', {}, b.guest || (b.charter ? 'Whole boat' : 'Guest')), badge(b.status === 'HOLD' ? 'HOLD' : 'CONFIRMED', b.status === 'HOLD' ? 'On hold' : 'Booked')),
    h('div', { class: 'muted' }, `${fmtDate(b.check_in)} to ${fmtDate(b.check_out)}`),
    h('dl', { class: 'kv' },
      h('dt', {}, 'Booking'), h('dd', {}, b.ref),
      b.phone ? [h('dt', {}, 'Phone'), h('dd', {}, b.phone)] : null,
      h('dt', {}, 'Paid'), h('dd', {}, `${money(b.paid_amount, b.currency)} of ${money(b.total_amount, b.currency)}`),
      b.source === 'MARKETPLACE' ? [h('dt', {}, 'Via'), h('dd', {}, 'Trip Sajao marketplace')] : null,
      b.hold_expires_at ? [h('dt', {}, 'Hold ends'), h('dd', {}, fmtDateTime(b.hold_expires_at))] : null));

  function draw() {
    hideTip();
    const keep = board.querySelector('.tl-scroll');
    const pos = keep ? [keep.scrollLeft, keep.scrollTop] : [0, 0];
    const N = data.days, start = data.start, now = today();
    const days = Array.from({ length: N }, (_, i) => addDays(start, i));
    const isBoat = data.property_type === 'HOUSEBOAT';
    const q = search.value.trim().toLowerCase();

    const bookable = data.units.filter((u) => !u.charter);
    const charterUnit = data.units.find((u) => u.charter);
    const byUnit = new Map();
    for (const b of data.bookings) (byUnit.get(b.unit_id) || byUnit.set(b.unit_id, []).get(b.unit_id)).push(b);
    const charterBookings = charterUnit ? byUnit.get(charterUnit.unit_id) || [] : [];

    // occupied units per night (a charter fills the whole boat)
    const usable = bookable.filter((u) => !u.maintenance).length;
    const occ = days.map((d) => {
      if (charterBookings.some((b) => b.check_in <= d && d < b.check_out)) return usable;
      return bookable.filter((u) => !u.maintenance && (byUnit.get(u.unit_id) || []).some((b) => b.check_in <= d && d < b.check_out)).length;
    });

    const groupOf = (u) => (!isBoat && groupBy.value === 'type' ? humanize(u.unit_type) : u.group);
    const groups = new Map();
    if (charterUnit && (!q || charterUnit.name.toLowerCase().includes(q))) groups.set('Whole-boat charter', [charterUnit]);
    for (const u of bookable) {
      if (q && !u.name.toLowerCase().includes(q)) continue;
      const g = groupOf(u);
      (groups.get(g) || groups.set(g, []).get(g)).push(u);
    }

    // ---- header: months, days, occupancy
    const months = [];
    days.forEach((d, i) => { const k = d.slice(0, 7); if (months.at(-1)?.k !== k) months.push({ k, from: i, n: 0 }); months.at(-1).n++; });
    const head = h('div', { class: 'tl-head' },
      h('div', { class: 'tl-corner' }, h('span', {}, num(String(usable)), ' ', isBoat ? 'cabins' : 'rooms')),
      h('div', { class: 'tl-days', style: { '--n': N } },
        ...months.map((m) => h('div', { class: 'tl-month', style: { gridColumn: `${m.from + 1} / span ${m.n}` } }, dayDate(m.k + '-01').toLocaleDateString(locale(), { month: 'long', year: 'numeric' }))),
        ...days.map((d, i) => {
          const dt = dayDate(d), wk = dt.getDay();
          return h('div', { class: 'tl-day' + (d === now ? ' today' : '') + (wk === 5 || wk === 6 ? ' weekend' : '') + (d < now ? ' past' : ''), style: { gridColumn: i + 1, gridRow: 2 } },
            h('small', {}, dt.toLocaleDateString(locale(), { weekday: 'short' })), h('b', {}, num(String(dt.getDate()))));
        }),
        ...occ.map((n, i) => h('div', { class: 'tl-occ' + (days[i] < now ? ' past' : ''), style: { gridColumn: i + 1, gridRow: 3, '--p': usable ? n / usable : 0 }, title: t('Occupied') }, num(`${n}/${usable}`)))));

    // ---- rows
    const rowFor = (u) => {
      const mine = byUnit.get(u.unit_id) || [];
      const track = h('div', { class: 'tl-track', style: { '--n': N } });
      const blocked = new Array(N).fill(false);
      const bars = [];
      const mark = (b) => { for (let i = Math.max(0, dayIndex(start, b.check_in)); i < Math.min(N, dayIndex(start, b.check_out)); i++) blocked[i] = true; };
      const bar = (b, extra = '') => {
        const s = dayIndex(start, b.check_in), e = dayIndex(start, b.check_out);
        const cl = s < 0, cr = e > N;
        const left = cl ? 0 : s + 0.5, right = cr ? N : e + 0.5;
        const el = h('button', {
          type: 'button', class: `tl-bar ${b.status === 'HOLD' ? 'hold' : 'booked'}${extra}${cl ? ' cl' : ''}${cr ? ' cr' : ''}`,
          style: { left: `${(left / N) * 100}%`, width: `${((right - left) / N) * 100}%` },
          'aria-label': `${b.guest || b.ref}, ${fmtDate(b.check_in)} - ${fmtDate(b.check_out)}`,
          onclick: () => { hideTip(); openBookingDetail(b.booking_id, load); },
          onpointerenter: (ev) => showTip(ev, bookingTip(b)), onpointerleave: hideTip, onfocus: (ev) => showTip(ev, bookingTip(b)), onblur: hideTip,
        }, h('span', { class: 'tl-bar-t' }, extra && !u.charter ? 'Whole boat' : b.guest || b.ref), b.status === 'HOLD' && b.hold_expires_at && !(extra && !u.charter) ? h('small', {}, `${t('until')} ${fmtTime(b.hold_expires_at)}`) : null);
        bars.push(el);
      };
      if (u.maintenance) {
        blocked.fill(true);
        bars.push(h('div', { class: 'tl-bar maint', style: { left: '0', width: '100%' } }, h('span', { class: 'tl-bar-t' }, 'Under maintenance')));
      } else {
        for (const b of mine) { mark(b); bar(b, u.charter ? ' charter' : ''); }
        if (!u.charter) for (const b of charterBookings) { mark(b); bar(b, ' charter'); }
      }
      // empty days: click to book one night, or drag across several
      let sel0 = null;
      const cells = days.map((d, i) => {
        const wk = dayDate(d).getDay();
        const free = !blocked[i] && d >= now;
        return h('div', { class: 'tl-cell' + (d === now ? ' today' : '') + (wk === 5 || wk === 6 ? ' weekend' : '') + (d < now ? ' past' : '') + (free ? ' free' : ''), 'data-i': i,
          onpointerdown: free ? (ev) => { if (ev.button === 0) { sel0 = { a: i, b: i }; paint(); ev.preventDefault(); } } : null,
          onpointerenter: () => { if (sel0 && free && !blocked.slice(Math.min(sel0.a, i), Math.max(sel0.a, i) + 1).some(Boolean)) { sel0.b = i; paint(); } },
        });
      });
      const paint = () => cells.forEach((c, i) => c.classList.toggle('pick', !!sel0 && i >= Math.min(sel0.a, sel0.b) && i <= Math.max(sel0.a, sel0.b)));
      const finish = () => {
        window.removeEventListener('pointerup', finish);
        if (!sel0) return;
        const a = Math.min(sel0.a, sel0.b), b2 = Math.max(sel0.a, sel0.b);
        sel0 = null; paint();
        openNewBooking({ propertyId: prop.value, unitId: u.unit_id, checkIn: days[a], checkOut: addDays(days[b2], 1), onDone: load });
      };
      track.addEventListener('pointerdown', () => window.addEventListener('pointerup', finish), { once: false });
      track.append(...cells, h('div', { class: 'tl-bars' }, ...bars));
      return h('div', { class: 'tl-row' + (u.maintenance ? ' off' : '') },
        h('button', { type: 'button', class: 'tl-label', onclick: () => openUnit(u).catch(reportError) },
          h('b', {}, u.charter ? 'Whole-boat charter' : u.name), h('small', {}, u.charter ? 'Blocks every cabin' : [humanize(u.unit_type), ' · ', 'sleeps', ' ', num(String(u.capacity))])),
        track);
    };

    const body = h('div', { class: 'tl-body' });
    for (const [g, units] of groups) {
      const open = !collapsed.has(g);
      const todayIdx = dayIndex(start, now);
      const busy = units.filter((u) => !u.charter && todayIdx >= 0 && todayIdx < N && (byUnit.get(u.unit_id) || charterBookings).some((b) => b.check_in <= now && now < b.check_out)).length;
      body.append(h('button', { type: 'button', class: 'tl-group', 'aria-expanded': String(open), onclick: () => { open ? collapsed.add(g) : collapsed.delete(g); draw(); } },
        h('span', { class: 'chev' }, open ? '▾' : '▸'), h('b', {}, g), h('small', {}, units[0].charter ? '' : `${num(String(units.length))} · ${t('occupied today')} ${num(String(busy))}`)));
      if (open) body.append(...units.map(rowFor));
    }
    if (!groups.size) body.append(h('div', { class: 'empty' }, 'No room matches your search.'));

    const legend = h('div', { class: 'legend' },
      h('span', {}, h('i', { class: 'sw free' }), 'Empty (click to book)'), h('span', {}, h('i', { class: 'sw booked' }), 'Booked'), h('span', {}, h('i', { class: 'sw hold' }), 'On hold'),
      h('span', {}, h('i', { class: 'sw maint' }), 'Maintenance'), isBoat ? h('span', {}, h('i', { class: 'sw charter' }), 'Whole-boat charter') : null);
    const scroll = h('div', { class: 'tl-scroll' }, h('div', { class: 'tl-grid', style: { '--n': N } }, head, body));
    board.replaceChildren(scroll, legend);
    scroll.scrollLeft = pos[0]; scroll.scrollTop = pos[1];
    refreshIcons();
  }

  async function openUnit(u) {
    const lk = await lookups();
    const unit = lk.units[u.unit_id];
    const actions = [];
    const body = [h('div', { class: 'row' }, badge(u.maintenance ? 'MAINTENANCE' : 'AVAILABLE', u.maintenance ? 'Maintenance' : 'In service'), h('span', { class: 'muted' }, `${humanize(u.unit_type)}, ${t('sleeps')} ${num(String(u.capacity))}`))];
    if (unit?.facilities?.length) body.push(h('div', { class: 'chips' }, unit.facilities.map(facilityChip)));
    if (!u.maintenance) {
      actions.push(btn(u.charter ? 'Book the whole boat' : 'Book this unit', { kind: 'primary', icon: 'plus', onClick: () => { m.close(); return openNewBooking({ propertyId: prop.value, unitId: u.unit_id, checkIn: today(), checkOut: addDays(today(), 1), onDone: load }); } }));
      actions.push(btn('Mark under maintenance', { onClick: async () => { await patch(`/properties/units/${u.unit_id}`, { status: 'MAINTENANCE' }); invalidate(); m.close(); toast('Marked under maintenance'); await load(); } }));
    } else {
      actions.push(btn('Return to service', { kind: 'primary', onClick: async () => { await patch(`/properties/units/${u.unit_id}`, { status: 'AVAILABLE' }); invalidate(); m.close(); toast('Back in service'); await load(); } }));
    }
    const m = modal({ title: u.charter ? 'Whole-boat charter' : u.name, body, actions });
  }

  const reload = () => load().catch(reportError);
  prop.addEventListener('change', reload);
  range.addEventListener('change', reload);
  from.addEventListener('change', () => { if (from.value) reload(); });
  groupBy.addEventListener('change', () => { sessionStorage.setItem('kt.board.group', groupBy.value); if (data) draw(); });
  search.addEventListener('input', debounce(() => { if (data) draw(); }, 150));
  const step = (n) => { from.value = addDays(from.value, n * Number(range.value)); reload(); };
  const groupField = field('Group by', groupBy);
  const syncGroup = () => { groupField.hidden = data?.property_type === 'HOUSEBOAT'; };

  const root = h('div', {},
    h('div', { class: 'toolbar tl-toolbar' }, field('Property', prop), groupField, field('Show', range),
      h('div', { class: 'tl-nav' }, btn('', { icon: 'chevron-left', title: 'Earlier', onClick: () => step(-1) }), btn('Today', { onClick: () => { from.value = addDays(today(), -1); reload(); } }), btn('', { icon: 'chevron-right', title: 'Later', onClick: () => step(1) })),
      field('From', from), field('Find', search), h('div', { style: { marginLeft: 'auto' } }, live)),
    board);
  await load();
  syncGroup();
  prop.addEventListener('change', () => setTimeout(syncGroup, 400));

  // Live updates: reload whenever a hold, booking or release happens anywhere in this business.
  activeStream?.abort();
  const ac = new AbortController();
  activeStream = ac;
  ctx.onLeave(() => { ac.abort(); hideTip(); });
  const schedule = debounce(() => { if (!ac.signal.aborted) load().catch(() => {}); }, 400);
  (async () => {
    while (!ac.signal.aborted) {
      try {
        await get('/auth/me'); // refreshes an expired token before reconnecting
        await streamEvents(() => schedule(), ac.signal, () => setLive('live'));
      } catch { /* fall through to retry */ }
      if (ac.signal.aborted) return;
      setLive('offline');
      await sleep(5000, ac.signal);
    }
  })();
  return root;
}
