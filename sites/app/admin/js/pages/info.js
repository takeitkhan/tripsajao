// "What you get" pages: a plain list of benefits for the agency owner, the partner and the reseller.
// Text is English; the Bengali version lives in lang/bn.js (English is the key).
import { h, icon, pageHead, tabs } from '../ui.js';

const OWNER = [
  ['shield-check', 'No double booking, ever', 'Every room and cabin is protected by a lock inside the database. Two people can never book the same night, even when a whole boat and its single cabins are sold together.', '/bookings'],
  ['timer', '10-minute hold', 'When a guest starts checkout the room is held for 10 minutes. If the payment does not arrive, it is released automatically.', '/bookings'],
  ['layout-grid', 'Booking Board', 'See every room or cabin on a calendar: available, booked, on hold or in maintenance, with every booking as a bar. Click an empty day to book. Houseboats show a boat-shaped layout.', '/dashboard'],
  ['tag', 'Flexible pricing', 'Weekday, weekend and seasonal prices for every room. Take a deposit (for example 50%) or the full amount.', '/pricing'],
  ['calendar-check', 'Bookings and payments', 'Record payments, confirm or cancel, and always see how much is still due.', '/bookings'],
  ['contact-round', 'Customer list', 'Every guest is saved automatically. Search, add tags, find repeat guests and download a list for Excel.', '/customers'],
  ['calendar-range', 'Events and packages', 'Make ready trip packages with a day-by-day plan, publish events with seats and prices, and take bookings.', '/events'],
  ['calculator', 'Vendors and budgets', 'Keep the rates of resorts, restaurants, guides and transport. The budget calculator works out cost, selling price and price per person, and prints a quotation that never shows your margin.', '/budgets'],
  ['handshake', 'Sales and MoU partners', 'Give partners their own sign-in and short link. Their sales are tracked for 30 days and their commission is worked out for you.', '/partners'],
  ['user-plus', 'Partners sign up and apply', 'Anyone can sign up as a B2B partner on your partner page and apply for each property you opened to partners. You read their details, approve with a commission set for that property, and they get their own booking link.', '/partners'],
  ['share-2', 'Agency Partners', 'Let other businesses sell your rooms on your terms: your commission, your chosen properties and your refund rules. The price and the calendar stay yours. You can also browse other businesses\' open properties and ask to sell them.', '/resellers'],
  ['banknote', 'Payouts and commissions', 'Partner payouts and agency partner commission statements are kept in a book that nobody can edit afterwards.', '/payouts'],
  ['landmark', 'Your accounts in plain words', 'See where your money is (cash, bank, bKash), who owes you, what you owe, and your profit this month. Real double-entry books run quietly underneath, so your accountant is happy too.', '/accounts'],
  ['receipt-text', 'Expenses and bills', 'Record every cost by category and by property or trip, attach a photo of the receipt, and mark bills as paid when you pay them.', '/expenses'],
  ['file-text', 'Invoices, receipts and refunds', 'Print numbered invoices, payment receipts and credit notes with your logo, BIN and VAT. When a booking is cancelled, refund the guest or keep a cancellation fee in two clicks.', '/invoices'],
  ['store', 'Trip Sajao marketplace', 'List your rooms and events on tripsajao.com to reach new guests. The guest pays you directly; you confirm the money and pay only a small platform fee.', '/marketplace'],
  ['map-pin', 'Pick the city, show how to get there', 'Type a few letters and choose your city from a list of Bangladesh districts, popular places and big cities of the world. Add how far you are from a well-known place and how guests reach you.', '/properties'],
  ['badge-check', 'Verified stickers', 'Trip Sajao can put a "Verified by Trip Sajao" or "Verified by referral" sticker on your property. It shows on the marketplace and builds trust.', '/properties'],
  ['file-text', 'Rate card PDF for places not on Trip Sajao', 'Keep rooms, rates and photos of a resort that is not on Trip Sajao, then make a neat price sheet with your logo and send it to a client as a PDF.', '/properties'],
  ['star', 'Real reviews by real guests', 'Only guests with a confirmed booking can review, after their stay or trip ends. Reply in public, hide abusive ones, and earn the "Reviewed by 20+ guests" sticker.', '/reviews'],
  ['store', 'Show your open properties to partners', 'Turn on "Open to partners" for a property and other businesses can see its name, place, photos, reviews and rates, and ask to sell it. You read the applicant\'s business details before you say yes.', '/properties'],
  ['layout-template', 'Ready-made websites', 'Four ready websites in different looks (two for travel agencies, two for resorts and houseboats). Create a website key in API access, put it in config.js, upload the folder to any hosting. Visitors see your stays, trips and pages, hold a room, book trip seats and upload payment proof.', '/access'],
  ['rocket', 'Get Website', 'Want a website on your own domain? Pick Trip Launch (ready template) or Trip Custom (designed for you). We buy and set up the domain, hosting and SSL, and the site shows the rooms, prices, events and content you manage here. Need something extra? Ask for a Custom Module, from \u09f315,000.', '/get-website'],
  ['smartphone', 'Get Mobile Apps', 'We build a mobile app for your business, connected to the data you manage here.', '/get-app'],
  ['globe', 'Your own website', 'Connect your website with an API key: rooms, availability, events, prices and content. Every page has an API documentation tab with ready examples in cURL, JavaScript and Python.', '/access'],
  ['newspaper', 'Website content', 'Manage your company details, gallery, pages, announcements, blog posts and your website menus (main menu and footer menus, drag to reorder) from one place. New agencies start with a ready Main and Footer menu.', '/content'],
  ['user-cog', 'Staff and access', 'Add staff and choose exactly what each person can see or change. Switching someone off signs them out at once.', '/team'],
  ['lock', 'Your data stays yours', 'Every business is kept apart from all others at the database level. No other business can see your guests or prices.', null],
];

const PARTNER = [
  ['link', 'Your own short link', 'You get a clean short link that looks like a normal web address. Share it anywhere.', null],
  ['user-check', 'Automatic credit', 'When a guest opens your link and books within 30 days, the booking is credited to you. No codes to type and nothing to claim.', null],
  ['percent', 'Commission you can see', 'Your commission is fixed when the booking is made, so later changes never touch it. It is earned as the money is received.', null],
  ['layout-dashboard', 'Live dashboard', 'See your confirmed bookings, sales, commission earned, amount paid out and the amount you can withdraw now.', null],
  ['scroll-text', 'Clear statement', 'Every credit and debit is listed in a statement that cannot be edited, so you can always check the numbers.', null],
  ['banknote', 'Payout requests', 'Ask for your money once you reach the minimum. Your request is set aside, then approved and paid, and you can follow each step.', null],
  ['rotate-ccw', 'Fair on cancellations', 'If a booking is cancelled, the commission is reversed clearly in your statement. Nothing happens in secret.', null],
  ['key-round', 'Your own sign-in', 'A separate login only for you. You see your own bookings and never other partners\' figures.', null],
  ['search', 'Find properties and apply', 'Browse the properties owners opened to partners with photos, reviews and rates, and apply from your own portal to sell the ones you want. Each owner sets your commission for that property when they approve.', null],
];

const RESELLER = [
  ['door-open', 'Many owners, one place', 'Sell rooms of several businesses from one screen. Each owner decides which properties you may sell.', '/partner-rooms'],
  ['eye', 'Price and commission up front', 'You see the owner\'s price and your own commission before you book. The price is fixed by the owner.', '/partner-rooms'],
  ['shield-check', 'No double booking', 'Your booking goes straight into the owner\'s calendar, so the same room cannot be sold twice.', null],
  ['timer', '10-minute hold', 'Hold a room for your guest for 10 minutes while you record the payment.', '/partner-rooms'],
  ['wallet', 'Commission statements', 'After check-out your commission is written to a book that cannot be edited. Statements are monthly or per booking. Press "I received it" or "It did not arrive" so everything is on record.', '/commissions'],
  ['rotate-ccw', 'Cancel and refund requests', 'Ask to cancel a future booking. The refund is worked out from the owner\'s rules and sent to the owner for approval. You can take a request back.', '/partner-rooms'],
  ['search', 'Find properties to sell', 'Browse the properties that owners have opened to partners, with photos, reviews and rates, and ask to sell the ones you want. The owner checks your business details first.', '/resellers'],
  ['globe', 'Your own website', 'Create an API key with channel permissions and sell the owners\' rooms on your own website. The API documentation tab has ready examples.', '/access'],
  ['lock', 'Only your own bookings', 'You see only the bookings you made. The owner sees everything; other agency partners see nothing of yours.', null],
  ['building-2', 'Add your own rooms later', 'The same account can also hold your own properties, so you can grow from agency partner to owner without a new login.', '/properties'],
];

const SETS = {
  owner: { items: OWNER, intro: 'Everything you get as an agency owner, in one list. Click a card to open that part.' },
  partner: { items: PARTNER, intro: 'What your sales and MoU partners get. Use this to explain the benefits to a new partner.' },
  reseller: { items: RESELLER, intro: 'What an agency partner gets when selling other businesses\' rooms.' },
};

function benefits(kind, { links = true } = {}) {
  const { items, intro } = SETS[kind];
  return h('div', { class: 'stack' },
    h('p', { class: 'muted' }, intro),
    h('div', { class: 'info-grid' }, items.map(([ic, title, text, go]) => {
      const inner = [h('span', { class: 'info-ic' }, icon(ic)), h('div', {}, h('h3', {}, title), h('p', {}, text))];
      return links && go ? h('a', { class: 'info-card', href: '#' + go }, inner) : h('div', { class: 'info-card' }, inner);
    })));
}

// admin console: owner page with a tab for each kind of person
export function render() {
  return h('div', {}, pageHead('What you get', 'The benefits of Trip Sajao for you, your partners and your agency partners.'),
    tabs([
      { id: 'owner', label: 'For you (agency owner)', render: () => benefits('owner') },
      { id: 'partner', label: 'For B2B partners', render: () => benefits('partner', { links: false }) },
      { id: 'reseller', label: 'For Agency Partners', render: () => benefits('reseller') },
    ]));
}

export const resellerBenefits = () => benefits('reseller');
export const partnerBenefits = () => benefits('partner', { links: false });
