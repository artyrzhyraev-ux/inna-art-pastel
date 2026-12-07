#!/usr/bin/env python3
"""Build the Inna Art Pastel static site.

Reads content/paintings.json + content/site.json + images/originals/,
writes a ready-to-upload site into dist/.

Usage:  python3 scripts/build.py            (production, URLs from site.json)
        SITE_BASE=/inna-art-pastel python3 scripts/build.py   (sub-folder preview)
        NOINDEX=1 python3 scripts/build.py  (keep search engines away)
"""
import json, os, re, shutil, sys, html, datetime
from PIL import Image, ImageEnhance, ImageFilter, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
ORIG = os.path.join(ROOT, "images", "originals")
CACHE = os.path.join(ROOT, ".cache", "img")

SITE = json.load(open(os.path.join(ROOT, "content", "site.json"), encoding="utf-8"))
DATA = json.load(open(os.path.join(ROOT, "content", "paintings.json"), encoding="utf-8"))
BASE = os.environ.get("SITE_BASE", "").rstrip("/")
SITE_URL = os.environ.get("SITE_URL", SITE["url"]).rstrip("/")
NOINDEX = os.environ.get("NOINDEX") == "1"
VERSION = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M")

E = lambda s: html.escape(str(s), quote=True)
LANGS = ["en", "uk"]
PREFIX = {"en": "", "uk": "/uk"}
L = "en"  # current language while rendering
def tr(en, uk): return uk if L == "uk" else en
def a(path):  # asset URL (shared by both languages)
    return BASE + path
def u(path, lang=None):  # page URL in the current (or given) language
    return BASE + PREFIX[lang or L] + path
def abs_url(path):
    return SITE_URL + path

# ------------------------------------------------------------------ validate
def fail(msg):
    print("BUILD ERROR:", msg); sys.exit(1)

COLL = {c["slug"]: c for c in DATA["collections"]}
P = DATA["paintings"]
seen = set()
for p in P:
    s = p["slug"]
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", s): fail(f"bad slug '{s}'")
    if s in seen: fail(f"duplicate slug '{s}'")
    seen.add(s)
    if p["collection"] not in COLL: fail(f"{s}: unknown collection '{p['collection']}'")
    if p.get("status", "available") not in ("available", "reserved", "sold"): fail(f"{s}: bad status")
    for suffix in ("", "_detail"):
        if not os.path.exists(os.path.join(ORIG, f"{s}{suffix}.jpg")): fail(f"missing images/originals/{s}{suffix}.jpg")
feat = [p for p in P if p.get("featured")]
if len(feat) != 1: fail(f"exactly one painting must have \"featured\": true (found {len(feat)})")
FEAT = feat[0]
BY = {p["slug"]: p for p in P}
for s in SITE.get("home_selected", []):
    if s not in BY: fail(f"site.json home_selected: unknown slug '{s}'")
for c in DATA["collections"]:
    if c["cover"] not in BY: fail(f"collection {c['slug']}: unknown cover '{c['cover']}'")

# newest first: explicit "added" date wins, else original file order reversed is NOT assumed — keep list order
def size_txt(p): return f"{p['height_cm']} × {p['width_cm']} " + tr("cm", "см")
def pt(p): return p.get("title_ua") or p["title"] if L == "uk" else p["title"]
def pd(p): return p.get("description_ua") or p["description"] if L == "uk" else p["description"]
def ct(c): return c.get("title_ua") or c["title"] if L == "uk" else c["title"]
def ci(c): return c.get("intro_ua") or c["intro"] if L == "uk" else c["intro"]
def orient(p): return "portrait" if p["height_cm"] > p["width_cm"] else "landscape"
def alt(p): return tr(f"{p['title']}, original soft pastel painting {size_txt(p)} by {SITE['artist']}",
                       f"{pt(p)}, оригінальна картина сухою пастеллю {size_txt(p)}, авторка Інна")
STATUS = {"available": "Available", "reserved": "Reserved", "sold": "Sold"}

# ------------------------------------------------------------------ images
os.makedirs(CACHE, exist_ok=True)
def _save(im, path, fmt, q):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if fmt == "webp": im.save(path, "WEBP", quality=q, method=6)
    else: im.convert("RGB").save(path, "JPEG", quality=q, optimize=True, progressive=True)

MARK_FONT = os.path.join(ROOT, "scripts", "assets", "lora-latin-500-normal.woff")
MARK_TEXT = "© Inna Art Pastel"
def watermark(im):
    """Subtle copyright mark in the bottom-left corner."""
    from PIL import ImageFont
    im = im.convert("RGBA")
    size = max(13, int(im.width * 0.024))
    font = ImageFont.truetype(MARK_FONT, size)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, y0, x1, y1 = d.textbbox((0, 0), MARK_TEXT, font=font)
    m = int(im.width * 0.025)
    x, y = m, im.height - (y1 - y0) - m - y0  # bottom-left: the artist signs bottom-right
    d.text((x + 1, y + 1), MARK_TEXT, font=font, fill=(40, 30, 25, 70))
    d.text((x, y), MARK_TEXT, font=font, fill=(255, 255, 255, 150))
    return Image.alpha_composite(im, layer).convert("RGB")

def variants(src_img, key, widths, jpg_w, src_mtime, mark_min=10**9):
    """Write resized webp for each width + one jpg; cached by key+mtime.
    Sizes >= mark_min get the copyright mark."""
    src_mtime = max(src_mtime, os.path.getmtime(__file__))
    out = {}
    for w in widths + [("jpg", jpg_w)]:
        fmt = "jpg" if isinstance(w, tuple) else "webp"
        ww = w[1] if isinstance(w, tuple) else w
        name = f"{key}-{ww}.{fmt}"
        cached = os.path.join(CACHE, name)
        if not (os.path.exists(cached) and os.path.getmtime(cached) >= src_mtime):
            im = src_img() if callable(src_img) else src_img
            im = im.copy()
            if im.width > ww: im = im.resize((ww, round(im.height * ww / im.width)), Image.LANCZOS)
            if ww >= mark_min: im = watermark(im)
            _save(im, cached, fmt, 80 if fmt == "webp" else 84)
        dst = os.path.join(DIST, "img", name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(cached, dst)
        out[(fmt, ww)] = a(f"/img/{name}")
    return out

def room_scene(painting_img, p):
    """Framed visualisation of the painting on a neutral wall, approx. to scale."""
    W, H, ppc = 2000, 1500, 6.0  # px per cm
    wall = Image.new("RGB", (W, H), (233, 226, 215))
    g = Image.linear_gradient("L").resize((W, H)).point(lambda v: int(v * 0.10))
    wall = Image.composite(Image.new("RGB", (W, H), (214, 205, 192)), wall, g)
    d = ImageDraw.Draw(wall)
    floor_y = 1300
    d.rectangle([0, floor_y, W, H], fill=(196, 178, 156))
    d.rectangle([0, floor_y, W, floor_y + 10], fill=(244, 240, 233))  # skirting
    # sideboard 140cm x 75cm
    sw, sh = int(140 * ppc), int(75 * ppc)
    sx, sy = (W - sw) // 2, floor_y - sh
    shadow = Image.new("L", (W, H), 0); ImageDraw.Draw(shadow).rectangle([sx + 10, floor_y - 6, sx + sw + 30, floor_y + 22], fill=90)
    wall.paste((150, 130, 110), (0, 0), shadow.filter(ImageFilter.GaussianBlur(14)))
    d.rectangle([sx, sy, sx + sw, floor_y - 12], fill=(186, 158, 128))
    d.rectangle([sx, sy, sx + sw, sy + 10], fill=(170, 142, 112))
    for i in (1, 2): d.line([sx + sw * i // 3, sy + 30, sx + sw * i // 3, floor_y - 30], fill=(170, 142, 112), width=3)
    # vase
    vx, vy = sx + 120, sy
    d.ellipse([vx - 42, vy - 150, vx + 42, vy - 10], fill=(242, 238, 231))
    d.rectangle([vx - 42, vy - 80, vx + 42, vy], fill=(242, 238, 231))
    for k in range(-2, 3): d.line([vx + k * 8, vy - 140, vx + k * 30, vy - 300 + abs(k) * 25], fill=(120, 110, 90), width=3)
    # frame: mat 7cm, frame 2.5cm
    pw, ph = p["width_cm"] * ppc, p["height_cm"] * ppc
    mat, fr = 7 * ppc, 2.5 * ppc
    fw, fh = int(pw + 2 * (mat + fr)), int(ph + 2 * (mat + fr))
    fx, fy = (W - fw) // 2, int(sy - 22 * ppc - fh)
    sh_l = Image.new("L", (W, H), 0); ImageDraw.Draw(sh_l).rectangle([fx + 14, fy + 22, fx + fw + 14, fy + fh + 22], fill=120)
    wall.paste((120, 105, 92), (0, 0), sh_l.filter(ImageFilter.GaussianBlur(18)))
    d.rectangle([fx, fy, fx + fw, fy + fh], fill=(92, 70, 54))
    d.rectangle([fx + fr, fy + fr, fx + fw - fr, fy + fh - fr], fill=(251, 250, 247))
    art = painting_img.copy(); art.thumbnail((int(pw), int(ph)), Image.LANCZOS)
    ax, ay = fx + (fw - art.width) // 2, fy + (fh - art.height) // 2
    d.rectangle([ax - 3, ay - 3, ax + art.width + 2, ay + art.height + 2], outline=(226, 220, 210), width=3)
    wall.paste(art, (ax, ay))
    # crop 4:3 around the frame
    cw, ch = 1160, 870
    cx = (W - cw) // 2
    cy = max(0, min(H - ch, fy - 150))
    return wall.crop((cx, cy, cx + cw, cy + ch))

IMG = {}
def process_images():
    for p in P:
        s = p["slug"]
        mp = os.path.join(ORIG, f"{s}.jpg"); dp = os.path.join(ORIG, f"{s}_detail.jpg")
        rp = os.path.join(ORIG, f"{s}_room.jpg")
        m_main, m_det = os.path.getmtime(mp), os.path.getmtime(dp)
        main_img = lambda mp=mp: Image.open(mp).convert("RGB")
        r = {"main": variants(main_img, f"p/{s}", [400, 600, 800, 1200], 1200, m_main, mark_min=800),
             "detail": variants(lambda: Image.open(dp).convert("RGB"), f"d/{s}", [800, 1200], 1200, m_det, mark_min=800)}
        if os.path.exists(rp):
            r["room"] = variants(lambda: Image.open(rp).convert("RGB"), f"r/{s}", [800, 1200], 1200, os.path.getmtime(rp), mark_min=800); r["room_real"] = True
        else:
            r["room"] = variants(lambda: room_scene(main_img(), p), f"r/{s}-viz", [800, 1200], 1200, m_main, mark_min=800); r["room_real"] = False
        og = os.path.join(DIST, "img", "og", f"{s}.jpg")
        im = main_img(); im.thumbnail((1200, 1200)); _save(watermark(im), og, "jpg", 82)
        r["og"] = f"/img/og/{s}.jpg"
        with Image.open(mp) as im0: r["wh"] = im0.size
        IMG[s] = r
    # hero: a gently lifted version of the featured painting
    s = FEAT["slug"]; mp = os.path.join(ORIG, f"{s}.jpg")
    def hero():
        im = Image.open(mp).convert("RGB")
        im = ImageEnhance.Contrast(im).enhance(1.05)
        im = ImageEnhance.Color(im).enhance(1.06)
        return im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=40, threshold=2))
    IMG["__hero"] = variants(hero, f"hero/{s}", [600, 900, 1200], 1100, os.path.getmtime(mp), mark_min=900)

def srcset(v, maxw=10**9):
    return ", ".join(f"{url} {w}w" for (fmt, w), url in v.items() if fmt == "webp" and w <= maxw)
def jpg(v): return [url for (fmt, w), url in v.items() if fmt == "jpg"][0]
def largest(v): return [url for (fmt, w), url in sorted(v.items(), key=lambda x: x[0][1]) if fmt == "webp"][-1]

def picture(v, alt_txt, sizes, cls="", lazy=True, wh=None, fetch_high=False, maxw=10**9):
    w, h = wh or (1200, 1200)
    attrs = f'width="{w}" height="{h}"'
    load = ' loading="lazy" decoding="async"' if lazy else (' fetchpriority="high"' if fetch_high else "")
    return (f'<picture><source type="image/webp" srcset="{srcset(v, maxw)}" sizes="{sizes}">'
            f'<img src="{jpg(v)}" alt="{E(alt_txt)}" {attrs}{load}{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}></picture>')

# ------------------------------------------------------------------ i18n bits
ARTIST = {"en": SITE["artist"], "uk": "Інна"}
def artist(): return ARTIST[L]
def status(st): return tr({"available": "Available", "reserved": "Reserved", "sold": "Sold"}[st],
                         {"available": "Доступна", "reserved": "Заброньована", "sold": "Продана"}[st])
def yr(p): return f" · {p['year']}" if p.get("year") else ""
def nav(): return [(tr("Paintings", "Картини"), "/paintings/"), (tr("Collections", "Колекції"), "/collections/"),
                   (tr("About", "Про авторку"), "/about/"), (tr("Contact", "Контакти"), "/contact/")]
def days():
    return tr(f"{RD} days", f"{RD} дні" if RD in (2, 3, 4) else f"{RD} днів")

# ------------------------------------------------------------------ layout
def layout(path, title, desc, body, og_image=None, og_type="website", jsonld=None, extra_head="", active=None, body_cls="", alt_langs=True):
    canon = abs_url(PREFIX[L] + path)
    og = abs_url(og_image or IMG[FEAT["slug"]]["og"])
    navh = "".join(f'<li><a href="{u(h)}"{" aria-current=page" if active == h else ""}>{t}</a></li>' for t, h in nav())
    other = "uk" if L == "en" else "en"
    switch = (f'<li class="lang"><a href="{u(path, other)}" hreflang="{other}" lang="{other}" '
              f'title="{"Українською" if other == "uk" else "In English"}">{"UA" if other == "uk" else "EN"}</a></li>')
    alts = ""
    if alt_langs:
        alts = "".join(f'<link rel="alternate" hreflang="{lg}" href="{abs_url(PREFIX[lg] + path)}">' for lg in LANGS)
        alts += f'<link rel="alternate" hreflang="x-default" href="{abs_url(path)}">'
    soc = SITE.get("social", {})
    follow = "".join(f'<li><a href="{E(soc[k])}" rel="noopener" target="_blank">{k.title()}</a></li>' for k in ("instagram", "facebook", "pinterest") if soc.get(k))
    follow += f'<li><a href="mailto:{SITE["email"]}">{SITE["email"]}</a></li>'
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    robots = '<meta name="robots" content="noindex,nofollow">' if NOINDEX else ""
    year = datetime.date.today().year
    return f"""<!doctype html>
<html lang="{L}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{canon}">
{alts}
{robots}
{f'<meta name="p:domain_verify" content="{E(SITE["pinterest_verify"])}">' if SITE.get("pinterest_verify") else ""}
<meta property="og:site_name" content="{SITE['name']}">
<meta property="og:locale" content="{tr('en_US', 'uk_UA')}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:image" content="{og}">
<meta property="og:url" content="{canon}">
<meta property="og:type" content="{og_type}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FAF7F2">
<link rel="icon" href="{a('/favicon.svg')}" type="image/svg+xml">
<link rel="preload" href="{a('/fonts/lora-latin-500-normal.woff2')}" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{a('/fonts/inter-latin-400-normal.woff2')}" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{a('/css/site.css')}?v={VERSION}">
{extra_head}{ld}
</head>
<body class="{body_cls}">
<a class="skip" href="#main">{tr('Skip to content', 'Перейти до змісту')}</a>
<header class="site-header"><div class="wrap">
<a class="logo" href="{u('/')}">{SITE['name']}</a>
<button class="menu-btn" aria-controls="nav" aria-expanded="false"><span></span><span></span><span></span><span class="sr-only">{tr('Menu', 'Меню')}</span></button>
<nav class="nav" id="nav" aria-label="{tr('Main', 'Головне меню')}"><ul>{navh}{switch}</ul></nav>
</div></header>
<main id="main">
{body}
</main>
<footer class="site-footer"><div class="wrap">
<div class="foot">
<div><a class="logo" href="{u('/')}">{SITE['name']}</a><p class="muted" style="margin-top:12px">{tr(f"Original soft pastel paintings,<br>hand-painted by {artist()}.", "Оригінальні картини сухою пастеллю,<br>намальовані Інною вручну.")}</p></div>
<div><h2>{tr('Explore', 'Галерея')}</h2><ul><li><a href="{u('/paintings/')}">{tr('All paintings', 'Усі картини')}</a></li><li><a href="{u('/collections/')}">{tr('Collections', 'Колекції')}</a></li><li><a href="{u('/paintings/' + FEAT['slug'] + '/')}">{tr('Featured painting', 'Картина на афіші')}</a></li></ul></div>
<div><h2>{tr('Info', 'Інформація')}</h2><ul><li><a href="{u('/about/')}">{tr(f"About {artist()}", "Про Інну")}</a></li><li><a href="{u('/shipping/')}">{tr('Shipping &amp; packaging', 'Доставка і пакування')}</a></li><li><a href="{u('/privacy/')}">{tr('Privacy policy', 'Політика конфіденційності')}</a></li></ul></div>
<div><h2>{tr('Follow &amp; contact', 'Контакти')}</h2><ul>{follow}<li><a href="{u('/contact/')}">{tr('Contact form', 'Форма зв’язку')}</a></li><li><a href="{u(path, other)}" lang="{other}">{'Українська версія' if other == 'uk' else 'English version'}</a></li></ul></div>
</div>
<div class="copy"><span>© {year} {SITE['name']}. {tr(f"All paintings and images © {artist()}.", "Усі картини та зображення © Інна.")} {tr("Copying or using the images without permission is prohibited.", "Копіювання та використання зображень без дозволу заборонено.")}</span><span>{tr('Original soft pastel paintings', 'Оригінальні картини сухою пастеллю')}</span></div>
</div></footer>
<script src="{a('/js/site.js')}?v={VERSION}" defer></script>
</body>
</html>"""

def card(p, sizes="(max-width:720px) 50vw, (max-width:1024px) 33vw, 290px", extra_attr=""):
    v = IMG[p["slug"]]["main"]
    st = p.get("status", "available")
    stt = f' · <span class="tag">{status(st)}</span>' if st != "available" else ""
    return (f'<a class="card" href="{u("/paintings/" + p["slug"] + "/")}"{extra_attr}>'
            f'<div class="card-img">{picture(v, alt(p), sizes, wh=IMG[p["slug"]]["wh"], maxw=600)}</div>'
            f'<h3>{E(pt(p))}</h3><p>{size_txt(p)}{yr(p)}{stt}</p></a>')

def write(path, content):
    full = PREFIX[L] + path
    out = os.path.join(DIST, full.strip("/"), "index.html") if full.endswith("/") else os.path.join(DIST, full.strip("/"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(content)

def coll_count(c): return sum(1 for p in P if p["collection"] == c)
def n_paintings(n):
    if L == "en": return f"{n} paintings"
    if n % 10 == 1 and n % 100 != 11: w = "картина"
    elif n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14): w = "картини"
    else: w = "картин"
    return f"{n} {w}"

def coll_tile(c):
    cp = BY[c["cover"]]
    return (f'<a class="coll" href="{u("/collections/" + c["slug"] + "/")}"><div class="card-img">'
            f'{picture(IMG[cp["slug"]]["main"], ct(c) + ": " + pt(cp), "(max-width:720px) 50vw, (max-width:1024px) 33vw, 190px", wh=IMG[cp["slug"]]["wh"], maxw=600)}</div>'
            f'<h3>{E(ct(c))}</h3><p>{n_paintings(coll_count(c["slug"]))}</p></a>')

RD = SITE["reply_days"]
def org_ld(): return {"@context": "https://schema.org", "@type": "WebSite", "name": SITE["name"], "url": SITE_URL + PREFIX[L] + "/", "inLanguage": L}

# ------------------------------------------------------------------ pages
def page_home():
    f = FEAT; hv = IMG["__hero"]
    st = f.get("status", "available")
    hero = f"""
<section class="hero"><div class="wrap">
<a class="hero-art" href="{u('/paintings/' + f['slug'] + '/')}" aria-label="{E(pt(f))}">{picture(hv, alt(f), "(max-width:820px) 92vw, 640px", lazy=False, fetch_high=True, wh=IMG[f['slug']]['wh'])}</a>
<div class="hero-copy">
<h1>{tr(f"Original soft pastel paintings by {artist()}", "Оригінальні картини сухою пастеллю від Інни")}</h1>
<h2 class="hero-title">{E(pt(f))}</h2>
<p class="hero-meta">{tr('Featured painting', 'Картина на афіші')} · {tr('Original soft pastel', 'Оригінал, суха пастель')} · {size_txt(f)}{yr(f)}</p>
<p class="hero-lead">{E(pd(f))} {tr('One painting, made by hand — there is only one.', 'Намальована вручну, існує в єдиному екземплярі.')}</p>
<div class="btn-row"><a class="btn" href="{u('/paintings/' + f['slug'] + '/')}">{tr('View painting →', 'Переглянути картину →')}</a><a class="btn secondary" href="{u('/paintings/')}">{tr('All paintings', 'Усі картини')}</a></div>
<p class="status {st}">{status(st)} · {tr('original, one of a kind', 'оригінал в єдиному екземплярі')}</p>
</div></div></section>
<section class="trust" aria-label="{tr('Why buy here', 'Чому варто купити тут')}"><ul>
<li><strong>{tr('One of a kind', 'Єдиний екземпляр')}</strong>{tr('Every painting is an original — never a print.', 'Кожна картина — оригінал, а не друк.')}</li>
<li><strong>{tr('Signed by the artist', 'Підпис авторки')}</strong>{tr(f"Painted and signed by {artist()} by hand.", "Намальована й підписана Інною власноруч.")}</li>
<li><strong>{tr('Ships worldwide', 'Доставка по світу')}</strong>{tr('Packed flat and protected for the journey.', 'Пакується пласко й надійно захищається в дорозі.')}</li>
<li><strong>{tr('Personal reply', 'Особиста відповідь')}</strong>{tr(f"{artist()} answers every enquiry within {days()}.", f"Інна відповідає на кожен запит протягом {days()}.")}</li>
</ul></section>"""
    colls = "".join(coll_tile(c) for c in DATA["collections"])
    sel = "".join(card(BY[s]) for s in SITE["home_selected"])
    winter = [p for p in P if p["collection"] == "winter" and p["slug"] != f["slug"]][:1]
    gift_p = winter[0] if winter else BY[SITE["home_selected"][0]]
    body = hero + f"""
<section class="section"><div class="wrap">
<div class="section-head"><h2>{tr('Collections', 'Колекції')}</h2><a class="link" href="{u('/collections/')}">{tr('All collections →', 'Усі колекції →')}</a></div>
<div class="collections">{colls}</div>
</div></section>
<section class="section"><div class="wrap">
<div class="section-head"><h2>{tr('Selected paintings', 'Вибрані картини')}</h2><a class="link" href="{u('/paintings/')}">{tr(f"View all {len(P)} →", f"Усі {len(P)} →")}</a></div>
<div class="grid">{sel}</div>
</div></section>
<section class="section"><div class="wrap split">
<div class="card-img" style="aspect-ratio:auto;padding:24px">{picture(IMG[gift_p['slug']]['main'], alt(gift_p), '(max-width:820px) 92vw, 560px', wh=IMG[gift_p['slug']]['wh'])}</div>
<div>
<p class="eyebrow">{tr("A gift that can't be copied", 'Подарунок, який неможливо повторити')}</p>
<h2>{tr('Give something that exists only once', 'Подаруйте те, що існує лише в одному екземплярі')}</h2>
<p>{tr(f"A print can be bought by anyone. An original pastel painting is a single piece of paper that {artist()} worked on by hand, layer by layer — the person who receives it owns the only one.",
       "Друк може купити будь-хто. Оригінальна пастель — це єдиний аркуш, над яким Інна працювала вручну, шар за шаром. Людина, яка отримає її в подарунок, матиме єдиний такий екземпляр.")}</p>
<p>{tr(f"Need it by a certain date? Mention it in your message, and {artist()} will tell you honestly whether delivery to your country is possible in time.",
       "Потрібно до певної дати? Напишіть про це в повідомленні, і Інна чесно скаже, чи встигне доставка.")}</p>
<div class="btn-row" style="margin-top:28px"><a class="btn" href="{u('/paintings/')}">{tr('Find a painting', 'Обрати картину')}</a></div>
</div></div></section>
<section class="section"><div class="wrap">
<div class="section-head"><h2>{tr('How buying works', 'Як купити')}</h2></div>
<ol class="steps">
<li><h3>{tr('Choose a painting', 'Оберіть картину')}</h3><p>{tr('Open any painting and press “Ask about this painting”. The form is filled in for you.', 'Відкрийте будь-яку картину і натисніть «Запитати про картину». Форма заповниться сама.')}</p></li>
<li><h3>{tr('Get a personal reply', 'Отримайте відповідь')}</h3><p>{tr(f"{artist()} replies within {days()} with the price, the shipping cost to your country and extra photos if you'd like them. No obligation.", f"Інна відповість протягом {days()}: ціна, вартість доставки і, за бажанням, додаткові фото. Ні до чого не зобов’язує.")}</p></li>
<li><h3>{tr('Receive your original', 'Отримайте оригінал')}</h3><p>{tr('Once you agree on payment, the painting is packed flat between rigid boards and sent to your door.', 'Після домовленості про оплату картину пакують пласко між жорсткими листами й надсилають вам.')}</p></li>
</ol>
</div></section>
<section class="section"><div class="wrap split">
<div><p class="eyebrow">{tr('About the artist', 'Про авторку')}</p>
<p class="quote">{tr('Quiet places, painted by hand: rivers, meadows, winter forests and evening skies.', 'Тихі місця, намальовані вручну: річки, луки, зимові ліси й вечірнє небо.')}</p>
<p class="muted">{tr(f"{artist()} works in dry soft pastel on paper, building each landscape by hand in soft, glowing layers.", "Інна працює сухою пастеллю на папері, вибудовуючи кожен пейзаж вручну м’якими, сяйливими шарами.")}</p>
<a class="btn secondary" href="{u('/about/')}">{tr('Read more', 'Детальніше')}</a></div>
<div class="grid" style="grid-template-columns:1fr 1fr">{card(BY['silence'])}{card(BY['lavender-field'])}</div>
</div></section>"""
    write("/", layout("/", tr(f"{SITE['name']} — Original Soft Pastel Paintings by {artist()}", f"{SITE['name']} — оригінальні картини сухою пастеллю"),
        tr(f"Original soft pastel landscapes hand-painted by {artist()}: autumn, winter, lakes, meadows and dreamy skies. One of a kind, signed, shipped worldwide.",
           "Оригінальні пейзажі сухою пастеллю від Інни: осінь, зима, озера, луки й казкове небо. Єдині екземпляри з підписом авторки, доставка по світу."),
        body, jsonld=org_ld()))

def gallery_html(items, filters=True):
    pills = ""
    if filters:
        pills = (f'<ul class="filters" aria-label="{tr("Filter by collection", "Фільтр за колекцією")}"><li><a class="pill" href="{u("/paintings/")}" data-filter="all" aria-pressed="true">{tr("All", "Усі")}</a></li>' + "".join(
            f'<li><a class="pill" href="{u("/collections/" + c["slug"] + "/")}" data-filter="{c["slug"]}" aria-pressed="false">{E(ct(c))}</a></li>' for c in DATA["collections"]) + "</ul>")
    cards = "".join(card(p, extra_attr=f' data-collection="{p["collection"]}"') for p in items)
    return f'{pills}<div class="grid" data-gallery>{cards}</div><div class="more-wrap"><button class="btn secondary" data-more hidden>{tr("Load more paintings", "Показати ще")}</button></div>'

def order(items):  # newest year first, sold last; stable within a year
    return sorted(items, key=lambda p: (p.get("status") == "sold", -(p.get("year") or 0)))

def page_paintings():
    body = f"""<div class="wrap"><header class="page-head"><h1>{tr('Paintings', 'Картини')}</h1><p>{tr(f'<span data-count>{len(P)}</span> original soft pastel paintings. Every one is a single, signed original.', f'<span data-count>{len(P)}</span> оригінальних картин сухою пастеллю. Кожна — єдиний екземпляр із підписом авторки.')}</p></header>
{gallery_html(order(P))}
</div><div style="height:96px"></div>"""
    write("/paintings/", layout("/paintings/", tr(f"All Paintings — Original Soft Pastel Art | {SITE['name']}", f"Усі картини — оригінальна пастель | {SITE['name']}"),
        tr(f"Browse {len(P)} original soft pastel paintings by {artist()}: landscapes, lakes, meadows, winter scenes and sunsets.",
           f"{len(P)} оригінальних картин сухою пастеллю від Інни: пейзажі, озера, луки, зима й заходи сонця."), body, active="/paintings/"))

def page_collections():
    tiles = "".join(coll_tile(c) for c in DATA["collections"])
    body = f"""<div class="wrap"><header class="page-head"><h1>{tr('Collections', 'Колекції')}</h1><p>{tr(f"{len(P)} paintings in six collections — choose a mood.", f"{len(P)} картин у шести колекціях — оберіть настрій.")}</p></header>
<div class="collections" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:32px 24px">{tiles}</div></div><div style="height:96px"></div>"""
    write("/collections/", layout("/collections/", tr(f"Collections | {SITE['name']}", f"Колекції | {SITE['name']}"),
        tr("Six collections of original soft pastel paintings by Inna.", "Шість колекцій оригінальних картин сухою пастеллю від Інни."), body, active="/collections/"))
    for c in DATA["collections"]:
        items = order([p for p in P if p["collection"] == c["slug"]])
        body = f"""<div class="wrap"><header class="page-head"><div class="crumbs"><a href="{u('/collections/')}">{tr('Collections', 'Колекції')}</a> / {E(ct(c))}</div>
<h1>{E(ct(c))}</h1><p>{E(ci(c))} {tr(f"{len(items)} original soft pastel paintings.", f"Оригінальних картин: {len(items)}.")}</p></header>
<div class="grid">{"".join(card(p) for p in items)}</div>
<div class="more-wrap"><a class="btn secondary" href="{u('/paintings/')}">{tr(f"See all {len(P)} paintings", f"Усі {len(P)} картин")}</a></div></div><div style="height:96px"></div>"""
        write(f"/collections/{c['slug']}/", layout(f"/collections/{c['slug']}/", tr(f"{c['title']} — Original Soft Pastel Paintings | {SITE['name']}", f"{ct(c)} — картини сухою пастеллю | {SITE['name']}"),
            f"{ci(c)} " + tr(f"{len(items)} original soft pastel paintings by {artist()}.", f"Оригінальних картин від Інни: {len(items)}."), body, og_image=IMG[c['cover']]['og'], active="/collections/"))

def pin_btn(p):
    from urllib.parse import quote
    s = p["slug"]
    media = abs_url(f"/pins/{s}.jpg") if os.path.exists(os.path.join(ROOT, "images", "pins", f"{s}.jpg")) else abs_url(IMG[s]["og"])
    desc = f"{p['title']} — original soft pastel painting by Inna Art Pastel"
    href = ("https://www.pinterest.com/pin/create/button/?url=" + quote(abs_url(f"/paintings/{s}/"), safe="")
            + "&media=" + quote(media, safe="") + "&description=" + quote(desc, safe=""))
    return (f'<p class="pin-save"><a class="pin-btn" href="{E(href)}" target="_blank" rel="noopener" '
            f'aria-label="{tr("Save to Pinterest", "Зберегти в Pinterest")}">'
            '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M12 2C6.5 2 2 6.5 2 12c0 4.2 2.6 7.8 6.3 9.3-.1-.8-.2-2 0-2.9l1.2-5s-.3-.6-.3-1.5c0-1.4.8-2.5 1.8-2.5.9 0 1.3.7 1.3 1.5 0 .9-.6 2.2-.9 3.4-.2 1 .5 1.9 1.6 1.9 1.9 0 3.3-2 3.3-4.9 0-2.6-1.8-4.4-4.5-4.4-3 0-4.8 2.3-4.8 4.6 0 .9.4 1.9.8 2.4.1.1.1.2.1.3l-.3 1.2c0 .2-.2.3-.4.2-1.4-.6-2.2-2.6-2.2-4.2 0-3.4 2.5-6.6 7.2-6.6 3.8 0 6.7 2.7 6.7 6.3 0 3.8-2.4 6.8-5.7 6.8-1.1 0-2.2-.6-2.5-1.3l-.7 2.6c-.2 1-.9 2.2-1.4 2.9 1 .3 2.1.5 3.3.5 5.5 0 10-4.5 10-10S17.5 2 12 2z"/></svg>'
            f'<span>{tr("Save to Pinterest", "Зберегти в Pinterest")}</span></a></p>')

def page_painting(p):
    s = p["slug"]; im = IMG[s]; c = COLL[p["collection"]]; st = p.get("status", "available")
    views = [(tr("Full view", "Повністю"), "main", im["main"], alt(p)),
             (tr("Detail", "Деталь"), "detail", im["detail"], tr(f"Detail of {p['title']}, soft pastel texture", f"Фрагмент картини «{pt(p)}», фактура пастелі")),
             ((tr("In a room", "В інтер’єрі") if im["room_real"] else tr("On a wall", "На стіні")), "room", im["room"], tr(f"{p['title']} framed on a wall, approximate scale", f"«{pt(p)}» у рамі на стіні, приблизний масштаб"))]
    thumbs = "".join(
        f'<li><button type="button" data-view data-kind="{k}" data-webp="{E(srcset(v))}" data-jpg="{jpg(v)}" data-full="{largest(v)}" data-alt="{E(al)}" aria-current="{"true" if k == "main" else "false"}">'
        f'<img src="{[x for (fm, w), x in v.items() if fm == "webp"][0]}" alt="" width="80" height="80" loading="lazy"><span>{t}</span></button></li>'
        for t, k, v, al in views)
    price_show = p.get("show_price") and p.get("price")
    price = f'{p["currency"]} {p["price"]:,}'.replace(",", " ") if price_show else tr("Price on request", "Ціна за запитом")
    ask = u("/contact/?painting=" + s)
    if st == "sold":
        price_box = (f'<div class="price-box"><p class="price">{status("sold")}</p><p class="note">{tr(f"This painting has found its home. {artist()} may paint a similar scene on commission — just ask.", "Ця картина вже знайшла свій дім. Інна може намалювати схожий сюжет на замовлення — просто запитайте.")}</p>'
                     f'<a class="btn block" data-cta-anchor href="{ask}">{tr("Ask about a similar painting", "Запитати про схожу картину")}</a></div>')
    else:
        note = (tr(f"Shipping to your country is quoted separately. {artist()} replies within {days()}.", f"Вартість доставки розраховується окремо. Інна відповідає протягом {days()}.") if price_show
                else tr(f"Ask {artist()} for the price and the shipping cost to your country — she replies within {days()}. No obligation.",
                        f"Запитайте в Інни ціну й вартість доставки — вона відповість протягом {days()}. Ні до чого не зобов’язує."))
        price_box = (f'<div class="price-box"><p class="price">{price}</p><p class="note">{note}</p>'
                     f'<a class="btn block" data-cta-anchor href="{ask}">{tr("Inquire about this painting", "Запитати про картину")}</a>'
                     f'<p class="alt">{tr("or email", "або напишіть на")} <a class="link" href="mailto:{SITE["email"]}?subject={E(p["title"])}">{SITE["email"]}</a></p></div>')
    rows = [(tr("Size", "Розмір"), f"{size_txt(p)} ({tr('H × W', 'В × Ш')})"), (tr("Medium", "Техніка"), tr(p["material"], p.get("material_ua") or p["material"]))]
    if p.get("year"): rows.append((tr("Year", "Рік"), p["year"]))
    rows += [(tr("Collection", "Колекція"), f'<a class="link" href="{u("/collections/" + c["slug"] + "/")}">{E(ct(c))}</a>'),
             (tr("Status", "Статус"), f'{status(st)}{tr(" · original, one of a kind", " · оригінал в єдиному екземплярі") if st == "available" else ""}')]
    specs = "".join(f"<tr><th scope=row>{k}</th><td>{v}</td></tr>" for k, v in rows)
    more = [x for x in P if x["collection"] == p["collection"] and x["slug"] != s][:4]
    if len(more) < 4: more += [x for x in P if x["slug"] != s and x not in more][: 4 - len(more)]
    is_a3 = sorted((p["height_cm"], p["width_cm"])) == [30, 42]
    a3 = tr(" — close to standard A3 (29.7 × 42 cm), so ready-made frames and mats are easy to find",
            " — майже стандартний A3 (29,7 × 42 см), тож готову раму й паспарту легко підібрати") if is_a3 else ""
    body = f"""<div class="wrap">
<div class="crumbs" style="padding-top:28px"><a href="{u('/paintings/')}">{tr('Paintings', 'Картини')}</a> / <a href="{u('/collections/' + c['slug'] + '/')}">{E(ct(c))}</a> / {E(pt(p))}</div>
<article class="painting">
<div>
<div class="viewer-main" data-viewer data-full="{largest(im['main'])}" tabindex="0" role="button" aria-label="{tr('Enlarge image', 'Збільшити зображення')}">{picture(im['main'], alt(p), "(max-width:820px) 92vw, 640px", lazy=False, fetch_high=True, wh=im['wh'])}</div>
<ul class="thumbs">{thumbs}</ul>
<p class="viewer-note" data-view-note hidden>{(tr("Photo of the painting in a room.", "Фото картини в інтер’єрі.") if im["room_real"] else tr("Framed visualisation on a wall, to approximate scale. The painting itself is shown unframed.", "Візуалізація в рамі на стіні, приблизно в масштабі. Сама картина продається без рами, якщо не домовлено інакше."))}</p>
</div>
<div class="info">
<p class="eyebrow">{E(ct(c))}</p>
<h1>{E(pt(p))}</h1>
<p class="desc">{E(pd(p))}</p>
<table class="specs">{specs}</table>
{price_box}
{pin_btn(p)}
<ul class="why">
<li>{tr('Original painting, hand-made and signed — not a print', 'Оригінальна картина, створена вручну й підписана — не друк')}</li>
<li>{tr('Packed flat between rigid boards for safe delivery', 'Пакується пласко між жорсткими листами для безпечної доставки')}</li>
<li>{tr(f"Personal reply from {artist()} within {days()}", f"Особиста відповідь від Інни протягом {days()}")}</li>
</ul>
<details><summary>{tr('Shipping &amp; packaging', 'Доставка і пакування')}</summary><p>{tr(f"{artist()} ships worldwide. Pastel is delicate, so each painting is covered with a protective sheet and packed flat between rigid boards. The shipping cost depends on your country and is quoted together with the price.", "Інна надсилає картини по всьому світу. Пастель делікатна, тому кожну картину накривають захисним аркушем і пакують пласко між жорсткими листами. Вартість доставки залежить від країни й повідомляється разом із ціною.")} <a class="link" href="{u('/shipping/')}">{tr('Shipping details', 'Детальніше про доставку')}</a></p></details>
<details><summary>{tr('Authenticity &amp; signature', 'Автентичність і підпис')}</summary><p>{tr(f"This is the original artwork on paper, painted by hand in dry soft pastel and signed by {artist()}. There are no copies or prints of it for sale.", "Це оригінальна робота на папері, намальована вручну сухою пастеллю й підписана Інною. Копії чи друки цієї картини не продаються.")}</p></details>
<details><summary>{tr('Framing', 'Оформлення в раму')}</summary><p>{tr(f"Pastel is best framed behind glass with a mat, so the glass never touches the surface. Size {size_txt(p)}{a3}. Ask {artist()} whether this painting can be sent framed.", f"Пастель найкраще оформлювати під склом із паспарту, щоб скло не торкалося поверхні. Розмір {size_txt(p)}{a3}. Запитайте Інну, чи можна надіслати картину в рамі.")}</p></details>
</div>
</article>
</div>
<section class="section" style="padding-top:72px"><div class="wrap">
<div class="section-head"><h2>{tr(f"More from {c['title']}", f"Ще з колекції «{ct(c)}»")}</h2><a class="link" href="{u('/collections/' + c['slug'] + '/')}">{tr('View collection →', 'Уся колекція →')}</a></div>
<div class="grid">{"".join(card(x) for x in more)}</div>
</div></section>
<div class="sticky-cta"><span class="t">{E(pt(p))}</span><a class="btn" href="{ask}">{tr("Ask about it", "Запитати") if st != "sold" else tr("Ask", "Запитати")}</a></div>
<dialog class="lightbox" aria-label="{tr('Enlarged image', 'Збільшене зображення')}"><button type="button" aria-label="{tr('Close', 'Закрити')}">×</button><img alt=""></dialog>"""
    avail = {"available": "https://schema.org/InStock", "reserved": "https://schema.org/LimitedAvailability", "sold": "https://schema.org/SoldOut"}[st]
    ld = {"@context": "https://schema.org", "@type": "VisualArtwork", "name": pt(p), "description": pd(p), "inLanguage": L,
          "image": abs_url(im["og"]), "url": abs_url(PREFIX[L] + f"/paintings/{s}/"), "artform": "Painting", "artMedium": "Soft pastel",
          "artworkSurface": "Paper", "height": {"@type": "Distance", "name": f"{p['height_cm']} cm"},
          "width": {"@type": "Distance", "name": f"{p['width_cm']} cm"},
          "creator": {"@type": "Person", "name": SITE["artist"]}}
    if p.get("year"): ld["dateCreated"] = str(p["year"])
    if price_show: ld["offers"] = {"@type": "Offer", "price": p["price"], "priceCurrency": p["currency"], "availability": avail, "url": ld["url"]}
    write(f"/paintings/{s}/", layout(f"/paintings/{s}/",
        tr(f"{p['title']} — Original Soft Pastel Painting | {SITE['name']}", f"{pt(p)} — оригінальна картина сухою пастеллю | {SITE['name']}"),
        f"{pd(p)} " + tr(f"Original soft pastel painting, {size_txt(p)}{', ' + str(p['year']) if p.get('year') else ''}, signed by {artist()}.",
                         f"Оригінальна картина сухою пастеллю, {size_txt(p)}{', ' + str(p['year']) if p.get('year') else ''}, з підписом авторки."),
        body, og_image=im["og"], og_type="article", jsonld=ld, active="/paintings/"))

def page_about():
    ph = BY["winter-calm"]
    body = f"""<div class="wrap"><header class="page-head"><h1>{tr(f"About {artist()}", "Про Інну")}</h1><p>{tr('The artist behind Inna Art Pastel.', 'Авторка Inna Art Pastel.')}</p></header>
<div class="about">
<div class="frame">{picture(IMG[ph['slug']]['main'], alt(ph), '(max-width:820px) 92vw, 520px', wh=IMG[ph['slug']]['wh'])}</div>
<div class="prose" style="padding:0">
<p class="quote">{tr('Quiet places, painted by hand.', 'Тихі місця, намальовані вручну.')}</p>
<p>{tr(f"{artist()} paints landscapes in dry soft pastel: rivers and birches, misty lakes, summer meadows, winter forests and glowing evening skies. Every painting is made by hand on paper, colour laid over colour until the light starts to glow.",
       "Інна малює пейзажі сухою пастеллю: річки й берези, туманні озера, літні луки, зимові ліси та сяйливе вечірнє небо. Кожна картина створена вручну на папері — колір накладається на колір, доки світло не почне сяяти.")}</p>
<p>{tr("She works in series — autumn, winter, waterfalls, lakes and sea, fields and meadows, skies and dreams — and each painting exists only once. There are no prints: when a painting is sold, it belongs to one home.",
       "Вона працює серіями — осінь, зима, водоспади, озера й море, поля й луки, небо й мрії — і кожна картина існує в одному екземплярі. Друків немає: продана картина належить лише одному дому.")}</p>
<h2>{tr('Materials', 'Матеріали')}</h2>
<p>{tr("Soft and extra-soft dry pastels are almost pure pigment, which is why the colours look so luminous and velvety. The pastel sits on the surface of the paper, so the paintings are packed with care and are best framed behind glass with a mat.",
       "М’яка та екстрам’яка суха пастель — це майже чистий пігмент, тому кольори такі яскраві й оксамитові. Пастель лежить на поверхні паперу, тож картини дбайливо пакують, а оформлювати їх найкраще під склом із паспарту.")}</p>
<div class="btn-row" style="margin-top:28px"><a class="btn" href="{u('/paintings/')}">{tr('See paintings', 'Дивитися картини')}</a><a class="btn secondary" href="{u('/contact/')}">{tr(f"Write to {artist()}", "Написати Інні")}</a></div>
</div></div></div>"""
    write("/about/", layout("/about/", tr(f"About {artist()} — Soft Pastel Artist | {SITE['name']}", f"Про Інну — художниця, суха пастель | {SITE['name']}"),
        tr(f"{artist()} paints original landscapes in dry soft pastel. Learn about the artist and her materials.", "Інна малює оригінальні пейзажі сухою пастеллю. Про авторку та її матеріали."), body, active="/about/"))

def form_open(msg_tpl):
    """Contact form start tag + hidden fields. Web3Forms when an access key is set, else FormSubmit."""
    nxt = f"{SITE_URL}{PREFIX[L]}/thank-you/"
    nm = SITE["name"]
    subj = f"{tr('New enquiry from', 'Новий запит з сайту')} {SITE['name']}{' (UA)' if L == 'uk' else ''}"
    if SITE.get("web3forms_key"):
        return (f'<form class="form" method="post" action="https://api.web3forms.com/submit" data-contact data-msg="{E(msg_tpl)}">'
                f'<input type="hidden" name="access_key" value="{E(SITE["web3forms_key"])}">'
                f'<input type="hidden" name="subject" value="{E(subj)}">'
                f'<input type="hidden" name="from_name" value="{SITE["name"]} website">'
                f'<input type="hidden" name="redirect" value="{nxt}">')
    return (f'<form class="form" method="post" action="https://formsubmit.co/{SITE.get("form_email") or SITE["email"]}" data-contact data-msg="{E(msg_tpl)}">'
            f'<input type="hidden" name="_subject" value="{E(subj)}">'
            f'<input type="hidden" name="_next" value="{nxt}">'
            '<input type="hidden" name="_template" value="table"><input type="hidden" name="_captcha" value="false">'
            f'<input type="hidden" name="_autoresponse" value="{E(tr(f"Thank you for your message! {artist()} will reply within {days()}. — {SITE['name']}", f"Дякуємо за повідомлення! Інна відповість протягом {days()}. — {SITE['name']}"))}">')

def page_contact():
    pj = {p["slug"]: {"title": pt(p), "size": size_txt(p) + yr(p), "thumb": [x for (fm, w), x in IMG[p["slug"]]["main"].items() if fm == "webp"][0]} for p in P}
    soc = SITE.get("social", {})
    socl = "".join(f'<li><a class="link" href="{E(soc[k])}" target="_blank" rel="noopener">{k.title()}</a></li>' for k in ("instagram", "facebook") if soc.get(k))
    msg_tpl = tr('Hello Inna, I am interested in "{title}". Could you tell me the price and the shipping cost to my country?',
                 'Добрий день, Інно! Мене цікавить картина «{title}». Підкажіть, будь ласка, ціну й вартість доставки.')
    body = f"""<div class="wrap"><header class="page-head"><h1>{tr('Contact', 'Контакти')}</h1><p>{tr('Ask about a painting, its price or shipping to your country.', 'Запитайте про картину, ціну чи доставку.')}</p></header>
<div class="contact">
<div>
<p>{tr(f"{artist()} reads every message herself and replies within {days()}. Asking is free and there's no obligation to buy.", f"Інна читає кожне повідомлення сама й відповідає протягом {days()}. Запит безкоштовний і ні до чого не зобов’язує.")}</p>
<p>{tr('Prefer email? Write to', 'Зручніше поштою? Пишіть на')} <a class="link" href="mailto:{SITE['email']}">{SITE['email']}</a>.</p>
{f'<ul style="list-style:none;padding:0">{socl}</ul>' if socl else ''}
<ul class="why" style="margin-top:28px"><li>{tr('Price and shipping quote for your country', 'Ціна й вартість доставки у вашу країну')}</li><li>{tr("Extra photos or a short video on request", "Додаткові фото чи коротке відео на прохання")}</li><li>{tr("Help choosing a painting as a gift", "Допомога з вибором картини в подарунок")}</li></ul>
</div>
{form_open(msg_tpl)}
<div class="alert" hidden>{tr(f"Sorry, the message could not be sent. Please check the fields and try again, or email {SITE['email']}.", f"На жаль, повідомлення не надіслано. Перевірте поля й спробуйте ще раз або напишіть на {SITE['email']}.")}</div>
<div class="chosen"><img alt="" width="64" height="64"><div><strong></strong><br><span class="muted"></span></div></div>
<div class="row2"><div class="field"><label for="f-name">{tr('Name', 'Ім’я')}</label><input id="f-name" name="name" autocomplete="name" required maxlength="100"></div>
<div class="field"><label for="f-email">Email</label><input id="f-email" name="email" type="email" autocomplete="email" required maxlength="150"></div></div>
<div class="row2"><div class="field"><label for="f-painting">{tr('Painting', 'Картина')}</label><input id="f-painting" name="painting" maxlength="150" placeholder="{tr('Optional', 'Необов’язково')}"></div>
<div class="field"><label for="f-country">{tr('Country (for shipping)', 'Країна / місто (для доставки)')}</label><input id="f-country" name="country" autocomplete="country-name" maxlength="80"></div></div>
<div class="field"><label for="f-message">{tr('Message', 'Повідомлення')}</label><textarea id="f-message" name="message" required maxlength="5000"></textarea></div>
<div class="hp" aria-hidden="true"><label for="f-website">Leave empty</label><input id="f-website" name="{'botcheck' if SITE.get('web3forms_key') else '_honey'}" tabindex="-1" autocomplete="off"></div>
<button class="btn block" type="submit">{tr('Send message', 'Надіслати')}</button>
<p class="consent">{tr(f"By sending this form you agree that {artist()} will use your name, email and message to reply to you. See the", "Надсилаючи форму, ви погоджуєтеся, що Інна використає ваше ім’я, email і повідомлення, щоб відповісти вам. Див.")} <a class="link" href="{u('/privacy/')}">{tr('privacy policy', 'політику конфіденційності')}</a>.</p>
</form>
</div></div>
<script>window.PAINTINGS={json.dumps(pj, ensure_ascii=False)};</script>"""
    write("/contact/", layout("/contact/", tr(f"Contact — Ask About a Painting | {SITE['name']}", f"Контакти — запитати про картину | {SITE['name']}"),
        tr(f"Ask {artist()} about an original soft pastel painting, its price and shipping to your country.", "Запитайте Інну про оригінальну картину сухою пастеллю, її ціну й доставку."), body, active="/contact/"))
    body = f"""<div class="wrap"><div class="prose" style="padding-top:80px"><p class="eyebrow">{tr('Message sent', 'Повідомлення надіслано')}</p><h1 style="font-size:44px">{tr('Thank you!', 'Дякуємо!')}</h1>
<p>{tr(f"Your message is on its way. {artist()} will reply within {days()} — please check your spam folder if you don't see it.", f"Ваше повідомлення надіслано. Інна відповість протягом {days()} — якщо не бачите відповіді, перевірте папку «Спам».")}</p>
<div class="btn-row" style="margin-top:28px"><a class="btn secondary" href="{u('/paintings/')}">{tr('Back to paintings', 'До картин')}</a></div></div></div>"""
    write("/thank-you/", layout("/thank-you/", tr(f"Thank you | {SITE['name']}", f"Дякуємо | {SITE['name']}"), tr("Your message has been sent.", "Ваше повідомлення надіслано."), body,
        extra_head='<meta name="robots" content="noindex">'))

def page_text(path, title, h1, html_body, desc):
    body = f'<div class="wrap"><header class="page-head"><h1>{h1}</h1></header><div class="prose">{html_body}</div></div>'
    write(path, layout(path, f"{title} | {SITE['name']}", desc, body))

def pages_info():
    if L == "en":
        page_text("/shipping/", "Shipping & Packaging", "Shipping &amp; packaging", f"""
<p>{SITE['artist']} ships original paintings worldwide.</p>
<h2>Packaging</h2>
<p>Pastel is delicate, so every painting is covered with a protective sheet, packed flat between rigid boards and sealed against moisture. It is never rolled or folded.</p>
<h2>Cost and delivery time</h2>
<p>Shipping cost and delivery time depend on your country and the carrier. When you ask about a painting, {SITE['artist']} will send you the price together with the exact shipping cost and the expected delivery time, so you know the full amount before you decide.</p>
<h2>Customs</h2>
<p>For deliveries outside Ukraine, import duties or taxes may be charged by your country's customs. These are paid by the buyer.</p>
<h2>Questions</h2>
<p>Need the painting by a specific date, or want it sent as a gift to another address? <a class="link" href="{u('/contact/')}">Just ask</a>.</p>""",
            "How original soft pastel paintings by Inna are packed and shipped worldwide.")
        page_text("/privacy/", "Privacy Policy", "Privacy policy", f"""
<p>This website belongs to {SITE['name']}. It is a simple gallery: there are no user accounts, no advertising and no tracking or analytics cookies.</p>
<h2>What we collect</h2>
<p>Only what you send through the contact form or by email: your name, email address, country and message. This is used solely to reply to you and, if you buy a painting, to arrange payment and delivery.</p>
<h2>How long we keep it</h2>
<p>Messages are kept in the {SITE['name']} mailbox for as long as needed to answer you and to keep a record of a sale. You can ask for your data to be deleted at any time.</p>
<h2>Sharing</h2>
<p>Your data is never sold. If you buy a painting, your name and address are shared with the delivery company only to ship it.</p>
<h2>Your rights</h2>
<p>You can ask what data we hold about you, have it corrected or deleted by writing to <a class="link" href="mailto:{SITE['email']}">{SITE['email']}</a>.</p>
<h2>Hosting</h2>
<p>The site is hosted on GitHub Pages; the domain is registered with Namecheap. GitHub keeps standard technical logs (such as IP address) for security. Messages from the contact form are delivered by email through the FormSubmit service.</p>
<p class="muted">Last updated: {datetime.date.today():%d %B %Y}.</p>""",
            "Privacy policy of the Inna Art Pastel website.")
    else:
        page_text("/shipping/", "Доставка і пакування", "Доставка і пакування", f"""
<p>Інна надсилає оригінальні картини по Україні та по всьому світу.</p>
<h2>Пакування</h2>
<p>Пастель делікатна, тому кожну картину накривають захисним аркушем, пакують пласко між жорсткими листами й захищають від вологи. Картини ніколи не згортають і не згинають.</p>
<h2>Вартість і терміни</h2>
<p>Вартість і терміни доставки залежать від країни та перевізника. Коли ви запитаєте про картину, Інна надішле ціну разом із точною вартістю доставки й орієнтовним терміном, щоб ви знали повну суму до ухвалення рішення.</p>
<h2>Митниця</h2>
<p>У разі доставки за межі України митниця вашої країни може нарахувати ввізне мито чи податки. Їх сплачує покупець.</p>
<h2>Питання</h2>
<p>Потрібна картина до певної дати або хочете надіслати її в подарунок на іншу адресу? <a class="link" href="{u('/contact/')}">Просто напишіть</a>.</p>""",
            "Як пакують і доставляють оригінальні картини сухою пастеллю від Інни.")
        page_text("/privacy/", "Політика конфіденційності", "Політика конфіденційності", f"""
<p>Цей сайт належить {SITE['name']}. Це проста галерея: тут немає облікових записів, реклами, трекерів чи аналітичних cookies.</p>
<h2>Які дані ми отримуємо</h2>
<p>Лише те, що ви надсилаєте через форму або поштою: ім’я, email, країну чи місто та повідомлення. Ці дані використовуються тільки для відповіді вам, а в разі покупки — для оплати й доставки.</p>
<h2>Скільки ми їх зберігаємо</h2>
<p>Повідомлення зберігаються в поштовій скриньці {SITE['name']} стільки, скільки потрібно для відповіді та обліку продажу. Ви можете будь-коли попросити видалити ваші дані.</p>
<h2>Передача третім особам</h2>
<p>Ваші дані ніколи не продаються. Якщо ви купуєте картину, ім’я та адреса передаються службі доставки лише для відправлення.</p>
<h2>Ваші права</h2>
<p>Ви можете дізнатися, які дані про вас зберігаються, виправити чи видалити їх, написавши на <a class="link" href="mailto:{SITE['email']}">{SITE['email']}</a>.</p>
<h2>Хостинг</h2>
<p>Сайт розміщено на GitHub Pages, домен зареєстровано в Namecheap. GitHub зберігає стандартні технічні журнали (наприклад, IP-адресу) з міркувань безпеки. Повідомлення з форми доставляються на пошту через сервіс FormSubmit.</p>
<p class="muted">Оновлено: {datetime.date.today():%d.%m.%Y}.</p>""",
            "Політика конфіденційності сайту Inna Art Pastel.")
    if L == "en":
        body = f"""<div class="wrap"><div class="prose" style="padding-top:80px"><p class="eyebrow">404</p><h1 style="font-size:44px">This page doesn't exist</h1>
<p>The painting you were looking for may have moved. Try the full gallery: <a class="link" href="{u('/paintings/')}">all paintings</a> · <a class="link" href="{u('/paintings/', 'uk')}" lang="uk">усі картини</a></p></div></div>"""
        write("/404.html", layout("/404.html", f"Page not found | {SITE['name']}", "Page not found.", body, extra_head='<meta name="robots" content="noindex">', alt_langs=False))

def static_files():
    for d in ("css", "js", "fonts"):
        shutil.copytree(os.path.join(ROOT, "src", d), os.path.join(DIST, d), dirs_exist_ok=True)
    pins = os.path.join(ROOT, "images", "pins")  # ready-made Pinterest pins, 1000x1500
    if os.path.isdir(pins):
        shutil.copytree(pins, os.path.join(DIST, "pins"), dirs_exist_ok=True)
    if os.environ.get("HOSTING") == "cpanel":  # Namecheap/cPanel: ship PHP handler + .htaccess
        for f in os.listdir(os.path.join(ROOT, "php")):
            shutil.copy2(os.path.join(ROOT, "php", f), os.path.join(DIST, f))
    host = SITE_URL.split("//", 1)[1].split("/")[0]
    if not BASE and not host.endswith("github.io"):
        open(os.path.join(DIST, "CNAME"), "w").write(host + "\n")
    open(os.path.join(DIST, ".nojekyll"), "w").write("")
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(DIST, "LICENSE"))
    open(os.path.join(DIST, "favicon.svg"), "w").write(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="#FAF7F2"/>'
        '<text x="32" y="45" text-anchor="middle" font-family="Georgia,serif" font-size="40" fill="#C8785A">I</text></svg>')
    if NOINDEX:
        robots = "User-agent: *\nDisallow: /\n"
    else:
        robots = f"User-agent: *\nAllow: /\nDisallow: /thank-you/\nDisallow: /uk/thank-you/\n\nSitemap: {SITE_URL}/sitemap.xml\n"
    open(os.path.join(DIST, "robots.txt"), "w").write(robots)
    paths = ["/", "/paintings/", "/collections/", "/about/", "/contact/", "/shipping/", "/privacy/"]
    paths += [f"/collections/{c['slug']}/" for c in DATA["collections"]] + [f"/paintings/{p['slug']}/" for p in P]
    today = datetime.date.today().isoformat()
    sm = ""
    for x in paths:
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{lg}" href="{abs_url(PREFIX[lg] + x)}"/>' for lg in LANGS)
        for lg in LANGS:
            sm += f"<url><loc>{abs_url(PREFIX[lg] + x)}</loc><lastmod>{today}</lastmod>{alts}</url>"
    open(os.path.join(DIST, "sitemap.xml"), "w").write(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">' + sm + "</urlset>")

if __name__ == "__main__":
    if os.path.exists(DIST): shutil.rmtree(DIST)
    os.makedirs(DIST)
    process_images()
    for lang in LANGS:
        L = lang
        page_home(); page_paintings(); page_collections()
        for p in P: page_painting(p)
        page_about(); page_contact(); pages_info()
    L = "en"
    static_files()
    n = sum(len(fs) for _, _, fs in os.walk(DIST))
    print(f"Built {len(P)} paintings × {len(LANGS)} languages, {len(DATA['collections'])} collections, {n} files -> dist/  (base='{BASE}', noindex={NOINDEX})")
