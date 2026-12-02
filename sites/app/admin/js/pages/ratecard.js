// Rate card: a printable price sheet (rooms, photos, rates) for a place that is not on Trip Sajao, to send to a client as a PDF.
import { t } from '../i18n.js';
import { get } from '../api.js';
import { h, raw, btn, modal, money, fmtDate, facilityChip } from '../ui.js';
import { placeText } from './properties.js';

function printNode(node) {
  const root = h('div', { id: 'quote-root' }, node.cloneNode(true));
  document.body.append(root); document.body.classList.add('quote-print');
  const clean = () => { document.body.classList.remove('quote-print'); root.remove(); window.removeEventListener('afterprint', clean); };
  window.addEventListener('afterprint', clean);
  try { window.print(); } finally { setTimeout(clean, 1500); }
}

const photosOf = (media, n) => (media || []).filter((x) => x.type !== 'video' && x.url).slice(0, n);

function cardNode(b, prop, units, priceOf) {
  const rc = prop.rate_card || {}; const meta = prop.metadata || {};
  const hero = photosOf(meta.media, 3);
  const place = placeText(prop);
  return h('div', { class: 'quote doc ratecard' },
    h('div', { class: 'quote-head' }, b.logo_url ? h('img', { src: b.logo_url, alt: '', class: 'quote-logo' }) : null,
      h('div', {}, h('div', { class: 'quote-co' }, raw(b.legal_name || b.name || '')),
        h('div', { class: 'quote-addr' }, raw([b.address, b.phone, b.email].filter(Boolean).join('\n'))))),
    h('h2', { class: 'quote-title' }, 'Room rates'),
    h('h3', { class: 'rc-name' }, raw(prop.name)),
    place ? h('div', { class: 'muted' }, raw(place)) : null,
    rc.valid_until ? h('div', { class: 'rc-valid' }, `${t('Rates valid until')} `, h('b', {}, fmtDate(rc.valid_until))) : null,
    hero.length ? h('div', { class: 'rc-hero' }, hero.map((p) => h('img', { src: p.url, alt: '' }))) : null,
    meta.description ? h('p', { class: 'quote-notes' }, raw(meta.description)) : null,
    prop.getting_there ? h('p', { class: 'quote-notes' }, h('b', {}, `${t('How to get there')}: `), raw(prop.getting_there)) : null,
    ...units.map((u) => {
      const p = priceOf[u.id]; const ph = photosOf(u.media, 3);
      return h('div', { class: 'rc-room' },
        h('div', { class: 'rc-room-top' }, h('div', {}, h('b', { class: 'rc-room-name' }, raw(u.unit_name)), h('div', { class: 'muted' }, `${t('Sleeps')} ${u.capacity}`)),
          p ? h('div', { class: 'rc-price' }, h('div', {}, h('span', { class: 'muted' }, `${t('Weekday')} `), h('b', {}, money(p.weekday_price, p.currency))), h('div', {}, h('span', { class: 'muted' }, `${t('Weekend')} `), h('b', {}, money(p.weekend_price, p.currency))), h('div', { class: 'muted' }, 'per night'))
            : h('div', { class: 'muted' }, 'Ask for the rate')),
        ph.length ? h('div', { class: 'rc-photos' }, ph.map((x) => h('img', { src: x.url, alt: '' }))) : null,
        (u.facilities || []).length ? h('div', { class: 'chips' }, u.facilities.map(facilityChip)) : null);
    }),
    rc.inclusions ? h('div', { class: 'rc-block' }, h('b', {}, 'What the rate includes'), h('div', { class: 'quote-notes' }, raw(rc.inclusions))) : null,
    rc.terms ? h('div', { class: 'rc-block' }, h('b', {}, 'Terms'), h('div', { class: 'quote-notes' }, raw(rc.terms))) : null,
    rc.notes ? h('div', { class: 'rc-block' }, h('div', { class: 'quote-notes' }, raw(rc.notes))) : null,
    h('div', { class: 'rc-foot muted' }, `${t('To book, contact')} ${b.name || ''}${b.phone ? ' - ' + b.phone : ''}`));
}

export async function openRateCard(prop) {
  const [b, units] = await Promise.all([get('/business'), get(`/properties/${prop.id}/units`, { limit: 200 }).then((r) => r.items)]);
  const prices = await Promise.all(units.map((u) => get(`/pricing/units/${u.id}`).catch(() => null)));
  const node = cardNode(b, prop, units, Object.fromEntries(units.map((u, i) => [u.id, prices[i]])));
  const m = modal({ title: 'Rate card', wide: true, body: [h('p', { class: 'muted' }, 'This is what your client gets. Choose "Save as PDF" in the print window to make the PDF file.'), h('div', { class: 'quote-preview' }, node)],
    actions: [btn('Close', { onClick: () => m.close() }), btn('Print or save as PDF', { kind: 'primary', icon: 'printer', onClick: () => printNode(node) })] });
}
