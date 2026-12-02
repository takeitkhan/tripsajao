// Guest reviews: what guests wrote after a confirmed, finished booking. Reply in public, or hide one that breaks the rules.
import { t } from '../i18n.js';
import { get, post, patch, del } from '../api.js';
import { h, raw, btn, field, inp, area, sel, modal, table, badge, pageHead, figures, fmtDate, toast, reportError } from '../ui.js';
import { withDocs } from '../docs.js';

const STAR = '★';
const stars = (n) => h('span', { class: 'stars', title: `${n} / 5` }, STAR.repeat(n), h('span', { class: 'off' }, STAR.repeat(5 - n)));

function replyModal(r, done) {
  const text = area({ rows: 4, maxlength: 1000, value: r.reply || '', placeholder: 'Thank the guest, or say what you will improve. Everyone can read this.' });
  const m = modal({ title: 'Reply to this review', body: [h('p', {}, stars(r.rating), ' ', h('b', {}, raw(r.guest_name || '')), r.comment ? h('div', { class: 'muted' }, raw(r.comment)) : null), field('Your reply', text, 'It is shown under the review on the marketplace.')],
    actions: [btn('Cancel', { onClick: () => m.close() }), r.reply ? btn('Remove reply', { kind: 'ghost', onClick: async () => { await del(`/reviews/${r.id}/reply`); toast('Saved', 'ok'); m.close(); done(); } }) : null,
      btn('Post reply', { kind: 'primary', onClick: async () => { if (!text.value.trim()) return; await post(`/reviews/${r.id}/reply`, { reply: text.value.trim() }); toast('Saved', 'ok'); m.close(); done(); } })] });
}

function hideModal(r, done) {
  const why = inp({ maxlength: 300, placeholder: 'For example: abusive words, not about this stay' });
  const m = modal({ title: 'Hide this review', body: [h('p', { class: 'muted' }, 'A hidden review is not shown to the public and does not count in the rating or in the 20-review sticker. You can show it again any time.'), field('Why (only you see this)', why)],
    actions: [btn('Cancel', { onClick: () => m.close() }), btn('Hide review', { kind: 'danger', onClick: async () => { await patch(`/reviews/${r.id}`, { status: 'HIDDEN', reason: why.value.trim() || null }); toast('Saved', 'ok'); m.close(); done(); } })] });
}

async function manage(canWrite) {
  const root = h('div'); const top = h('div'); const holder = h('div');
  const kind = sel([['', 'Properties and events'], ['PROPERTY', 'Properties'], ['EVENT', 'Events']], '');
  const status = sel([['', 'Shown and hidden'], ['PUBLISHED', 'Shown'], ['HIDDEN', 'Hidden']], '');
  const rating = sel([['', 'Any rating'], ['5', '5 stars'], ['4', '4 stars'], ['3', '3 stars'], ['2', '2 stars'], ['1', '1 star']], '');
  const un = h('label', { class: 'check' }, h('input', { type: 'checkbox' }), t('Not answered yet'));
  let page = 0; const limit = 20;
  const q = () => ({ kind: kind.value || undefined, status: status.value || undefined, rating: rating.value || undefined, unanswered: un.querySelector('input').checked || undefined });
  async function load() {
    const [ov, list] = await Promise.all([get('/reviews/overview'), get('/reviews', { ...q(), limit, offset: page * limit })]);
    const again = () => load().catch(reportError);
    top.replaceChildren(figures([{ value: ov.average == null ? '-' : `${STAR} ${ov.average.toFixed(1)}`, label: 'Average rating' }, { value: String(ov.count), label: 'Reviews shown' }, { value: String(ov.hidden), label: 'Hidden' }]),
      ov.places.length ? h('div', { style: { margin: '14px 0' } }, h('h3', {}, 'How each place stands'), table([
        { label: 'Name', render: (p) => h('b', {}, raw(p.name)) }, { label: 'Type', render: (p) => t(p.kind === 'EVENT' ? 'Event' : 'Property') },
        { label: 'Rating', render: (p) => h('span', {}, h('b', {}, `${STAR} ${p.average.toFixed(1)}`)) }, { label: 'Reviews', class: 'num', render: (p) => p.count },
        { label: 'Sticker', render: (p) => (p.badge ? h('span', { class: 'sticker rev' }, icon20(), t('Reviewed by 20+ guests')) : h('span', { class: 'muted' }, `${t('{} more for the sticker').replace('{}', String(ov.badge_at - p.count))}`)) }], ov.places)) : null);
    holder.replaceChildren(table([
      { label: 'Date', render: (r) => fmtDate(r.created_at) }, { label: 'For', render: (r) => h('div', {}, h('b', {}, raw(r.target_name)), h('div', { class: 'muted' }, t(r.kind === 'EVENT' ? 'Event' : 'Property'))) },
      { label: 'Guest', render: (r) => h('div', {}, raw(r.guest_name || '-'), r.booking_ref ? h('div', { class: 'muted' }, r.booking_ref) : null) },
      { label: 'Review', render: (r) => h('div', {}, stars(r.rating), r.comment ? h('div', {}, raw(r.comment)) : null, r.reply ? h('div', { class: 'review-reply' }, h('b', {}, t('Your reply')), ' ', raw(r.reply)) : null) },
      { label: 'Status', render: (r) => (r.status === 'HIDDEN' ? h('span', {}, badge('CANCELLED', t('Hidden')), r.hidden_reason ? h('div', { class: 'muted' }, raw(r.hidden_reason)) : null) : badge('PUBLISHED', t('Shown'))) },
      { label: '', render: (r) => (!canWrite ? null : h('div', { class: 'actions' }, btn(r.reply ? 'Edit reply' : 'Reply', { kind: 'sm', onClick: () => replyModal(r, again) }),
        r.status === 'HIDDEN' ? btn('Show', { kind: 'sm', onClick: async () => { await patch(`/reviews/${r.id}`, { status: 'PUBLISHED' }); toast('Saved', 'ok'); again(); } }) : btn('Hide', { kind: 'sm ghost', onClick: () => hideModal(r, again) }))) }],
    list.items, { empty: 'No reviews yet. Guests can review after a confirmed booking ends.' }),
    h('div', { class: 'toolbar', style: { marginTop: '12px' } }, btn('Newer', { disabled: page === 0, onClick: () => { page--; again(); } }), h('span', { class: 'muted' }, `${list.total} ${t('reviews')}`),
      btn('Older', { disabled: (page + 1) * limit >= list.total, onClick: () => { page++; again(); } })));
  }
  const reload = () => { page = 0; load().catch(reportError); };
  [kind, status, rating].forEach((c) => c.addEventListener('change', reload)); un.querySelector('input').addEventListener('change', reload);
  root.append(top, h('div', { class: 'toolbar' }, field('Show', kind), field('Status', status), field('Rating', rating), h('div', { style: { alignSelf: 'end' } }, un)), holder);
  await load();
  return root;
}

function icon20() {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('fill', 'currentColor');
  s.innerHTML = '<path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.3 6.1 20.5l1.2-6.5L2.5 9.4l6.6-.9z"/>'; return s;
}

export function render(ctx) {
  return h('div', {}, pageHead('Reviews', 'What guests say after a confirmed, finished booking. Reply in public or hide one that breaks the rules.'), withDocs('reviews', () => manage(ctx.can('reviews:write'))));
}
