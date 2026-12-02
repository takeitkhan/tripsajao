# Trip Sajao ready-made websites

Four plain HTML + JavaScript websites. No build step, no server code. Upload the folder to any hosting (cPanel, Netlify, GitHub Pages, S3).

| Template | For | Look |
|---|---|---|
| **voyage** | Travel agency | Full-photo hero, big type, trips first, stays second |
| **compass** | Travel agency | Bright yellow, bold outlines, search first |
| **haven** | Resort / hotel owner | Quiet and elegant, serif type, rooms first |
| **tide** | Houseboat / lake owner | Deep blue, wave edges, boats first |

## Set up in 3 steps
1. In the admin, open **API access > Website key**. Press *Create website key* and add your website address (for example `https://www.mytrips.com`).
2. Open `config.js` in the template folder. Put your server address in `api` and the website key in `key`.
3. Upload the folder to your hosting. Done.

Everything else (name, logo, menus, pages, blog, gallery, announcement, properties, rooms, prices, trips) comes from your Trip Sajao account, so changes in the admin show on the website at once.

To change words on the home page (for example the headline), edit `index.html` inside `<template id="home">`. To change colours and fonts, edit `theme.css`.

## What visitors can do
Browse stays and trips, search dates and see live prices, hold a room for 10 minutes, book trip seats, upload a payment screenshot, read the blog and pages, and switch English / বাংলা.

## About the website key
It starts with `web_`, has no secret, and is safe in public files. It can only read what visitors see, hold a room or seats, and send event payment proof. It cannot confirm payments or read bookings, and it only works from the website addresses you list in the admin.

## Every HTTP method
`core/tripsajao.js` exposes `ts.get / ts.post / ts.put / ts.del`. With the website key the server allows only the visitor calls above and answers 403 for the rest (that is by design, so nobody can misuse a key that is visible in the browser). For admin work, use your server with the key and secret.

## Pack for download
`./build.sh` creates `dist/<template>.zip` for each template.

## Known limits (first version)
- Stay bookings are held for 10 minutes and show the business phone and the booking reference. The team confirms the booking after payment. Paying with a screenshot from the website works for trips today; it is next for stays.
- Partner short links (`/go/code`) do not carry over to a website on another domain yet.
