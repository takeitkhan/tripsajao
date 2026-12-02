import { get, post, put, del } from '../api.js';
import { h, raw, icon, refreshIcons, btn, reportError, field, fieldBox, inp, area, sel, modal, confirmDialog, tabs, table, badge, pageHead, fmtDateTime, toLocalInput, toast, slugify } from '../ui.js';
import { mediaEditor, kvEditor } from '../components.js';
import { mediaField } from '../media.js';
import { withDocs } from '../docs.js';
import { t } from '../i18n.js';

const csv = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);
const iso = (v) => (v ? new Date(v).toISOString() : null);

// Each builder returns { nodes, get() } for the type-specific payload fields.
const BUILDERS = {
  blog: (p = {}) => {
    const body = area({ rows: 10, value: p.body_markdown || '', placeholder: 'Write in Markdown' });
    const excerpt = inp({ value: p.excerpt || '', maxlength: 300 }); const cover = mediaField({ value: p.cover_image || '' });
    const tags = inp({ value: (p.tags || []).join(', ') }); const author = inp({ value: p.author || '' });
    return { nodes: [field('Post', body, 'Markdown is supported.'), h('div', { class: 'form-grid' }, field('Short summary', excerpt), fieldBox('Cover image', cover.el), field('Tags', tags, 'Separate with commas'), field('Author', author))],
      get: () => ({ body_markdown: body.value, excerpt: excerpt.value.trim() || null, cover_image: cover.get() || null, tags: csv(tags.value), author: author.value.trim() || null }) };
  },
  event: (p = {}) => {
    const starts = inp({ type: 'datetime-local', value: toLocalInput(p.starts_at) }); const ends = inp({ type: 'datetime-local', value: toLocalInput(p.ends_at) });
    const venue = inp({ value: p.venue || '' }); const cover = mediaField({ value: p.cover_image || '' }); const reg = inp({ value: p.registration_url || '', placeholder: 'https://...' });
    const desc = area({ rows: 6, value: p.description || '' });
    return { nodes: [h('div', { class: 'form-grid' }, field('Starts', starts), field('Ends', ends), field('Venue', venue), fieldBox('Cover image', cover.el), field('Registration link', reg)), field('Description', desc)],
      get: () => { if (!starts.value) throw new Error('Choose when the event starts.'); return { starts_at: iso(starts.value), ends_at: iso(ends.value), venue: venue.value.trim() || null, description: desc.value.trim() || null, cover_image: cover.get() || null, registration_url: reg.value.trim() || null }; } };
  },
  gallery: (p = {}) => {
    const media = mediaEditor(p.items || [{ type: 'photo', url: '', caption: '' }]);
    return { nodes: [h('div', {}, h('div', { class: 'field-label', style: { marginBottom: '8px' } }, 'Photos and videos'), media.el)],
      get: () => { const items = media.get(); if (!items.length) throw new Error('Add at least one photo or video.'); return { items }; } };
  },
  page: (p = {}) => {
    const body = area({ rows: 10, value: p.body_markdown || '' }); const st = inp({ value: p.seo_title || '' }); const sd = inp({ value: p.seo_description || '' });
    return { nodes: [field('Page content', body, 'Markdown is supported.'), h('div', { class: 'form-grid' }, field('Search title', st), field('Search description', sd))],
      get: () => ({ body_markdown: body.value, seo_title: st.value.trim() || null, seo_description: sd.value.trim() || null }) };
  },
  menu: (p = {}) => {
    const position = sel([['main', 'Main menu (top of the page)'], ['footer', 'Footer menu'], ['other', 'Somewhere else']], p.position || 'main');
    const items = (p.items || []).map((i) => ({ label: i.label || '', url: i.url || '', new_tab: !!i.new_tab, children: (i.children || []).map((c) => ({ label: c.label || '', url: c.url || '', new_tab: !!c.new_tab })) }));
    const list = h('div', { class: 'menu-edit' }); let drag = null;
    const tool = (ic, label, onClick, disabled) => h('button', { class: 'icon-btn', type: 'button', 'aria-label': t(label), title: t(label), disabled, onclick: onClick }, icon(ic));
    const mv = (arr, i, d) => { const [x] = arr.splice(i, 1); arr.splice(i + d, 0, x); draw(); };
    function row(it, arr, i, sub) {
      const label = inp({ value: it.label, maxlength: 80, placeholder: 'Link name', 'aria-label': t('Link name') }); label.addEventListener('input', () => { it.label = label.value; });
      const url = inp({ value: it.url, maxlength: 500, placeholder: '/about or https://...', 'aria-label': t('Address') }); url.addEventListener('input', () => { it.url = url.value; });
      const tab = h('input', { type: 'checkbox', checked: it.new_tab, onchange: () => { it.new_tab = tab.checked; } });
      const grip = h('span', { class: 'menu-grip', title: t('Drag to reorder'), 'aria-hidden': 'true' }, icon('grip-vertical'));
      const rowEl = h('div', { class: 'menu-row' + (sub ? ' sub' : ''), draggable: 'false' }, grip, label, url, h('label', { class: 'menu-tab' }, tab, t('New tab')),
        h('div', { class: 'edit-tools' }, tool('arrow-up', 'Move up', () => mv(arr, i, -1), i === 0), tool('arrow-down', 'Move down', () => mv(arr, i, 1), i === arr.length - 1),
          sub ? null : tool('corner-down-right', 'Add a sub-link', () => { it.children.push({ label: '', url: '', new_tab: false }); draw(); }),
          tool('trash-2', 'Remove', () => { arr.splice(i, 1); draw(); })));
      // Drag by the grip; rows can only be dropped within the same list (top level or the same parent's sub-links).
      grip.addEventListener('pointerdown', () => { rowEl.draggable = true; });
      rowEl.addEventListener('dragstart', (e) => { drag = { arr, i }; rowEl.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', ''); });
      rowEl.addEventListener('dragend', () => { drag = null; rowEl.draggable = false; rowEl.classList.remove('dragging'); list.querySelectorAll('.drop-above,.drop-below').forEach((n) => n.classList.remove('drop-above', 'drop-below')); });
      rowEl.addEventListener('dragover', (e) => {
        if (!drag || drag.arr !== arr) return; e.preventDefault();
        const after = e.clientY > rowEl.getBoundingClientRect().top + rowEl.offsetHeight / 2;
        rowEl.classList.toggle('drop-below', after); rowEl.classList.toggle('drop-above', !after);
      });
      rowEl.addEventListener('dragleave', () => rowEl.classList.remove('drop-above', 'drop-below'));
      rowEl.addEventListener('drop', (e) => {
        if (!drag || drag.arr !== arr) return; e.preventDefault();
        const after = e.clientY > rowEl.getBoundingClientRect().top + rowEl.offsetHeight / 2;
        const [x] = arr.splice(drag.i, 1); let to = i + (after ? 1 : 0); if (drag.i < to) to -= 1; arr.splice(to, 0, x); drag = null; draw();
      });
      return rowEl;
    }
    function draw() {
      list.replaceChildren(...items.flatMap((it, i) => [row(it, items, i, false), ...it.children.map((c, j) => row(c, it.children, j, true))]));
      if (!items.length) list.append(h('p', { class: 'muted' }, t('No links yet. Add a link or a page below.')));
      refreshIcons();
    }
    const pages = sel([['', 'Add a page...']], '');
    get('/cms/page', { limit: 200 }).then((r) => r.items.forEach((x) => pages.append(h('option', { value: x.slug }, x.title)))).catch(() => {});
    pages.addEventListener('change', () => { const o = pages.selectedOptions[0]; if (pages.value) { items.push({ label: o.textContent, url: '/' + pages.value, new_tab: false, children: [] }); draw(); } pages.value = ''; });
    draw();
    return { nodes: [h('div', { class: 'form-grid' }, field('Where it shows', position, 'The name above (for example Main menu or Footer - Company) is how you tell menus apart.')),
      h('div', {}, h('div', { class: 'field-label', style: { marginBottom: '8px' } }, t('Links, in order')), list,
        h('div', { class: 'row', style: { marginTop: '8px' } }, btn('Add link', { kind: 'sm', icon: 'plus', onClick: () => { items.push({ label: '', url: '', new_tab: false, children: [] }); draw(); } }), pages)),
      h('p', { class: 'muted' }, t('A page link is written as /page-address. Your website decides how page addresses look, so change it if yours is different.'))],
    get: () => {
      const all = items.flatMap((i) => [i, ...i.children]);
      if (all.some((x) => !x.label.trim() || !x.url.trim())) throw new Error(t('Every link needs a name and an address.'));
      const clean = (x) => ({ label: x.label.trim(), url: x.url.trim(), new_tab: !!x.new_tab });
      return { position: position.value, items: items.map((i) => ({ ...clean(i), children: i.children.map(clean) })) };
    } };
  },
  announcement: (p = {}) => {
    const msg = area({ rows: 3, value: p.message || '' }); const sev = sel([['info', 'Information'], ['warning', 'Warning'], ['critical', 'Urgent']], p.severity || 'info');
    const from = inp({ type: 'datetime-local', value: toLocalInput(p.starts_at) }); const to = inp({ type: 'datetime-local', value: toLocalInput(p.ends_at) });
    return { nodes: [field('Message', msg), h('div', { class: 'form-grid' }, field('Style', sev), field('Show from', from), field('Show until', to))],
      get: () => ({ message: msg.value.trim(), severity: sev.value, starts_at: iso(from.value), ends_at: iso(to.value) }) };
  },
};

// Events are not listed here: trips are published from packages under Events. The cms 'event' type still works through the API.
const SECTIONS = {
  company: ['Company', 'Your business details shown on your website: name, logo, contact, address and social links.'],
  blog: ['Blog posts', 'Articles for your website blog.', 'blog post'],
  gallery: ['Galleries', 'Photo and video galleries for your website.', 'gallery'],
  page: ['Pages', 'Pages such as About us, Terms or Contact.', 'page'],
  announcement: ['Announcements', 'Short notices shown across your website.', 'announcement'],
  menu: ['Menus', 'The main menu and footer menus of your website. Make as many menus as you need.', 'menu'],
};
export const SECTION_LIST = Object.entries(SECTIONS).map(([id, v]) => ({ id, label: v[0] }));

function openEditor(type, noun, item, onSaved) {
  const title = inp({ value: item?.title || '', maxlength: 300 });
  const slug = inp({ value: item?.slug || '', maxlength: 150, placeholder: 'auto from the title' });
  let touched = !!item;
  slug.addEventListener('input', () => { touched = true; });
  title.addEventListener('input', () => { if (!touched) slug.value = slugify(title.value); });
  const status = sel([['DRAFT', 'Draft (hidden from your website)'], ['PUBLISHED', 'Published']], item?.status || 'DRAFT');
  const b = BUILDERS[type](item?.payload || {});
  const m = modal({
    title: item ? `Edit ${noun}` : `New ${noun}`, wide: true,
    body: [h('div', { class: 'form-grid' }, field('Title', title), field('Web address name', slug), field('Status', status)), ...b.nodes],
    actions: [btn('Cancel', { onClick: () => m.close() }),
      btn(item ? 'Save changes' : 'Create', { kind: 'primary', onClick: async () => {
        const body = { title: title.value.trim(), slug: slug.value.trim() || undefined, status: status.value, payload: b.get() };
        if (item) await put(`/cms/${type}/${item.id}`, body); else await post(`/cms/${type}`, body);
        toast('Saved', 'ok'); m.close(); onSaved();
      } })],
  });
}

function contentList(type, label, noun, canWrite) {
  const root = h('div'); const holder = h('div');
  async function load() {
    holder.replaceChildren(h('div', { class: 'spinner' }));
    const page = await get(`/cms/${type}`, { limit: 200 });
    holder.replaceChildren(table([
      { label: 'Title', render: (i) => h('b', {}, raw(i.title)) },
      { label: 'Address', render: (i) => h('code', {}, i.slug) },
      ...(type === 'menu' ? [{ label: 'Where it shows', render: (i) => t({ main: 'Main menu', footer: 'Footer menu', other: 'Somewhere else' }[i.payload.position] || 'Main menu') }, { label: 'Links', render: (i) => String((i.payload.items || []).length) }] : []),
      { label: 'Status', render: (i) => badge(i.status, i.status === 'PUBLISHED' ? 'Published' : 'Draft') },
      { label: 'Updated', render: (i) => fmtDateTime(i.updated_at) },
      { label: '', render: (i) => canWrite ? h('div', { class: 'actions' }, btn('Edit', { kind: 'sm', onClick: () => openEditor(type, noun, i, () => load().catch(reportError)) }),
        btn('Delete', { kind: 'sm danger', onClick: async () => { if (await confirmDialog(`Delete "${i.title}"? This cannot be undone.`, { confirmText: 'Delete', danger: true })) { await del(`/cms/${type}/${i.id}`); toast('Deleted', 'ok'); await load(); } } })) : null },
    ], page.items, { empty: `No ${label.toLowerCase()} yet. Published items appear on your website through the API.` }));
  }
  root.append(canWrite ? h('div', { class: 'toolbar' }, h('div', { style: { marginLeft: 'auto' } }, btn(`New ${noun}`, { kind: 'primary', icon: 'plus', onClick: () => openEditor(type, noun, null, () => load().catch(reportError)) }))) : null, holder);
  return load().then(() => root);
}

async function companyTab(canWrite) {
  const c = await get('/cms/company');
  const f = {
    name: inp({ value: c.name || '' }), tagline: inp({ value: c.tagline || '' }), logo_url: mediaField({ value: c.logo_url || '' }),
    email: inp({ type: 'email', value: c.email || '' }), phone: inp({ value: c.phone || '' }), address: inp({ value: c.address || '' }),
    currency: inp({ value: c.currency || '', maxlength: 3, placeholder: 'USD' }), timezone: inp({ value: c.timezone || '', placeholder: 'Asia/Dhaka' }),
  };
  const social = kvEditor(c.social || {}, 'Network, e.g. facebook');
  const panel = (title, hint, ...kids) => h('section', { class: 'panel' }, h('div', {}, h('h3', { style: { margin: 0 } }, title), hint ? h('div', { class: 'hint' }, hint) : null), ...kids);
  return h('div', { class: 'stack', style: { maxWidth: '1000px' } },
    h('div', { class: 'panels' },
      panel('Brand', 'How your business is named on your website.', field('Business name', f.name), field('Tagline', f.tagline, 'A short line shown under the name.'), fieldBox('Logo', f.logo_url.el)),
      panel('Contact', 'Where guests can reach you.', field('Email', f.email), field('Phone', f.phone), field('Address', f.address))),
    h('div', { class: 'panels' },
      panel('Money and time', 'Used for prices and for dates on bookings.', h('div', { class: 'form-grid' }, field('Currency', f.currency, 'Three letters, for example BDT.'), field('Time zone', f.timezone, 'For example Asia/Dhaka.'))),
      panel('Social links', 'Add the pages guests can follow.', social.el)),
    canWrite ? h('div', {}, btn('Save company info', { kind: 'primary', onClick: async () => {
      const body = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, (el.get ? el.get() : el.value.trim()) || null]));
      if (body.currency) body.currency = body.currency.toUpperCase();
      await put('/cms/company', { ...body, social: social.get() }); toast('Company info saved', 'ok');
      document.dispatchEvent(new CustomEvent('kt:company', { detail: { name: body.name, logo: body.logo_url } }));
    } })) : null);
}

export function render(ctx) {
  const canWrite = ctx.can('cms:write');
  const id = SECTIONS[ctx.params.section] ? ctx.params.section : 'company';
  const [label, sub, noun] = SECTIONS[id];
  return h('div', {}, pageHead(label, sub), withDocs('cms', () => (id === 'company' ? companyTab(canWrite) : contentList(id, label, noun, canWrite))));
}
