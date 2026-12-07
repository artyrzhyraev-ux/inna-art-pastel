# Inna Art Pastel

Static website for original soft pastel paintings by Inna. Plain HTML/CSS/JS, generated from one data file.
No CMS, no database. Hosting: GitHub Pages (free). Domain: innaartpastel.store, registered at Namecheap.

## How it works

```
content/paintings.json   all paintings + the six collections  ← edit this
content/site.json        site name, domain, email, home page selection, social links
images/originals/        photos: {slug}.jpg, {slug}_detail.jpg, optional {slug}_room.jpg
src/                     CSS, JS, fonts (Lora + Inter, served locally)
php/                     optional PHP form handler for cPanel hosting (not used on GitHub Pages)
scripts/build.py         builds everything into dist/
```

Every push to `main` runs GitHub Actions: it builds the site and publishes it on GitHub Pages.
The contact form is delivered by email through FormSubmit (free, no server needed).

## Add a painting (about 10 minutes)

1. Name the photos by the painting's slug (lowercase, hyphens, no date):
   `sunny-morning.jpg` (whole painting) and `sunny-morning_detail.jpg` (close-up).
   **Width at most 1200 px** — this repository is public, so never upload full-resolution originals here.
   Keep the full-size originals only on your own computer.
   Optional: `sunny-morning_room.jpg` — a real photo in a room. Without it the site draws a framed visualisation.
2. On GitHub open `images/originals/` → **Add file → Upload files** → drop both photos → **Commit**.
3. Open `content/paintings.json` → pencil icon → copy any painting block and change it:

```json
{
  "title": "Sunny Morning",
  "title_ua": "Сонячний ранок",
  "description_ua": "Одне-два речення українською.",
  "slug": "sunny-morning",
  "height_cm": 30,
  "width_cm": 42,
  "material": "Soft and extra-soft dry pastel on paper",
  "material_ua": "Суха м’яка та екстрам’яка пастель на папері",
  "year": 2026,
  "price": null,
  "currency": "EUR",
  "show_price": false,
  "status": "available",
  "collection": "fields-and-meadows",
  "description": "One or two sentences in English.",
  "featured": false
}
```

4. **Commit changes**. In 3–5 minutes the pages `/paintings/sunny-morning/` (English) and `/uk/paintings/sunny-morning/` (Ukrainian) are live.

If something is wrong (duplicate slug, missing photo, unknown collection, two featured paintings)
the build stops and the live site stays as it was — see the red ❌ in the **Actions** tab.

### Common changes

| What | Where |
|---|---|
| Change the home page hero painting | move `"featured": true` to another painting (exactly one) |
| Mark as sold / reserved | `"status": "sold"` or `"reserved"` |
| Show a price | `"price": 350, "show_price": true` |
| Paintings shown on the home page | `home_selected` in `content/site.json` |
| Collection cover / intro | `collections` at the top of `paintings.json` |
| Instagram / Facebook links | `social` in `content/site.json` |
| Where form messages go | `form_email` in `content/site.json` |

Sizes are **height × width** in cm. The Ukrainian version lives under `/uk/` and uses `title_ua`, `description_ua`, and `title_ua` / `intro_ua` of collections.

## Pinterest

- `images/pins/{slug}.jpg` — ready-made Pinterest pins (1000 × 1500). They are published at `/pins/{slug}.jpg`
  and used by the “Save to Pinterest” button on every painting page and by the bulk-upload CSV.
- `pinterest/pins.csv` — Pinterest bulk-upload file (Settings → Bulk create Pins). Regenerate with
  `python3 scripts/pinterest_csv.py --start YYYY-MM-DD`.
- Website claim: put Pinterest's verification code into `pinterest_verify` in `content/site.json`.

## Setup (once)

- GitHub → Settings → Pages → Source: **GitHub Actions**. Custom domain: `innaartpastel.store`, tick **Enforce HTTPS**.
- Namecheap → Domain List → innaartpastel.store → Advanced DNS:
  `A @ 185.199.108.153`, `A @ 185.199.109.153`, `A @ 185.199.110.153`, `A @ 185.199.111.153`, `CNAME www <github-user>.github.io.`
- Contact form: put the receiving email into `form_email` in `content/site.json`. The first message triggers
  an activation email from FormSubmit — click **Activate Form** in it once.
- Optional: Namecheap → Domain → Redirect Email: forward `hello@innaartpastel.store` to a personal mailbox.

## Run locally

```
pip install Pillow
python3 scripts/build.py
cd dist && python3 -m http.server 8000
```
