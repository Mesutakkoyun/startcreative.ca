#!/usr/bin/env python3
"""
Start Creative — Live Portfolio & SEO Blog Manager for the 24/7 Oracle Agent.
Operates directly on the persistent host volume /srv/startcreative-media/
which is mounted into startcreative.ca Nginx at /usr/share/nginx/html/media.
Changes appear live on https://startcreative.ca/projects/ and /blog/ immediately
without needing a GitHub push or Docker rebuild.
"""

from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

MEDIA_ROOT = Path("/srv/startcreative-media")
PORTFOLIO_DIR = MEDIA_ROOT / "portfolio"
FULL_DIR = PORTFOLIO_DIR / "full"
THUMB_DIR = PORTFOLIO_DIR / "thumb"
PORTFOLIO_JSON = PORTFOLIO_DIR / "portfolio.json"
INBOX_ROOT = MEDIA_ROOT / "inbox"
PROCESSED_DIR = INBOX_ROOT / "_processed"
BLOG_ROOT = MEDIA_ROOT / "blog"
BLOG_JSON = BLOG_ROOT / "posts.json"

CAT_LABELS = {
    "fashion": ("Fashion & Editorial", "Mode & Éditorial"),
    "architecture": ("Hospitality & Architecture", "Hôtellerie & Architecture"),
    "portraits": ("Portraits & Live Stage", "Portraits & Scène"),
    "product": ("Commercial & Product", "Commercial & Produit"),
    "documentary": ("Documentary & Fine Art", "Documentaire & Fine Art"),
}

VALID_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:64] or "item"


def _ensure_dirs() -> None:
    FULL_DIR.mkdir(parents=True, exist_ok=True)
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    BLOG_ROOT.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for cat in CAT_LABELS:
        (INBOX_ROOT / cat).mkdir(parents=True, exist_ok=True)


def _load_portfolio() -> dict[str, Any]:
    if not PORTFOLIO_JSON.exists():
        return {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "total_photos": 0,
            "hero_count": 0,
            "total_films": 0,
            "categories": [{"id": k, "en": v[0], "fr": v[1]} for k, v in CAT_LABELS.items()],
            "collections": [],
            "films": [],
            "featured_projects": [],
            "photos": [],
        }
    return json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))


def _save_portfolio(data: dict[str, Any]) -> None:
    photos = data.get("photos", [])
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    data["total_photos"] = len(photos)
    data["hero_count"] = sum(1 for p in photos if p.get("hero"))

    # Refresh collection counts
    col_map: dict[str, dict[str, Any]] = {}
    for p in photos:
        slug = p["collection"]
        if slug not in col_map:
            col_map[slug] = {
                "slug": slug,
                "cat": p["cat"],
                "en": p.get("collection_en") or slug.replace("-", " ").title(),
                "fr": p.get("collection_fr") or slug.replace("-", " ").title(),
                "count": 0,
            }
        col_map[slug]["count"] += 1
    data["collections"] = sorted(col_map.values(), key=lambda x: -x["count"])

    # Refresh featured project counts
    for proj in data.get("featured_projects", []):
        cset = set(proj.get("collections", []))
        proj["photo_count"] = sum(1 for p in photos if p["collection"] in cset)

    tmp = PORTFOLIO_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(PORTFOLIO_JSON)


def get_portfolio_overview() -> str:
    _ensure_dirs()
    data = _load_portfolio()
    by_cat: dict[str, int] = {}
    for p in data.get("photos", []):
        by_cat[p["cat"]] = by_cat.get(p["cat"], 0) + 1

    pending_inbox = [
        f for f in INBOX_ROOT.rglob("*")
        if f.is_file() and PROCESSED_DIR not in f.parents and f.suffix.lower() in VALID_EXTS
    ]
    blog_posts = []
    if BLOG_JSON.exists():
        try:
            blog_posts = json.loads(BLOG_JSON.read_text(encoding="utf-8")).get("posts", [])
        except Exception:
            blog_posts = []

    lines = [
        "STARTCREATIVE.CA PORTFOLYO & MEDYA OZETI (https://startcreative.ca/projects/)",
        f"- Toplam fotograf: {data.get('total_photos', 0)} (HERO 10/10: {data.get('hero_count', 0)})",
        f"- Toplam film: {data.get('total_films', 0)} | One cikan kampanya: {len(data.get('featured_projects', []))}",
        "- Kategoriler: " + ", ".join(f"{k}={v}" for k, v in sorted(by_cat.items())),
        f"- Medya klasoru: {MEDIA_ROOT} | Bekleyen inbox dosyasi: {len(pending_inbox)}",
        f"- Ajan tarafindan yayinlanan dinamik blog yazisi: {len(blog_posts)} (+ 5 temel SEO rehberi)",
    ]
    return "\n".join(lines)


def ingest_image_file(
    src_path: Path,
    category: str = "fashion",
    collection: str = "",
    caption: str = "",
    hero: bool = True,
) -> dict[str, Any]:
    _ensure_dirs()
    cat = category.strip().lower()
    if cat not in CAT_LABELS:
        cat = "fashion"
    cat_en, cat_fr = CAT_LABELS[cat]

    col_slug = _slugify(collection) if collection.strip() else f"{cat}-new-work"
    col_en = collection.strip() or f"{cat_en} — Recent"
    col_fr = collection.strip() or f"{cat_fr} — Récent"

    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    stem = f"{ts}-{cat}-{_slugify(src_path.stem)}"
    out_full = FULL_DIR / f"{stem}.webp"
    out_thumb = THUMB_DIR / f"{stem}.webp"

    with Image.open(src_path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGB")
        im_full = im.copy()
        im_full.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
        w, h = im_full.size
        im_full.save(out_full, format="WEBP", quality=84, method=4)

        im_thumb = im_full.copy()
        im_thumb.thumbnail((800, 800), Image.Resampling.LANCZOS)
        tw, th = im_thumb.size
        im_thumb.save(out_thumb, format="WEBP", quality=80, method=4)

    alt = caption.strip() or f"Start Creative — {col_en}"
    entry = {
        "id": stem,
        "cat": cat,
        "cat_en": cat_en,
        "cat_fr": cat_fr,
        "collection": col_slug,
        "collection_en": col_en,
        "collection_fr": col_fr,
        "score": 10 if hero else 9,
        "hero": bool(hero),
        "source_type": "FINAL",
        "alt": alt,
        "full": f"/media/portfolio/full/{stem}.webp",
        "thumb": f"/media/portfolio/thumb/{stem}.webp",
        "w": w,
        "h": h,
        "tw": tw,
        "th": th,
    }

    data = _load_portfolio()
    data.setdefault("photos", []).insert(0, entry)
    _save_portfolio(data)
    return entry


def scan_portfolio_inbox() -> str:
    """Process all pending images in /srv/startcreative-media/inbox/<category>/ into live WebP portfolio."""
    _ensure_dirs()
    candidates = [
        f for f in sorted(INBOX_ROOT.rglob("*"))
        if f.is_file() and PROCESSED_DIR not in f.parents and f.suffix.lower() in VALID_EXTS
    ]
    if not candidates:
        return f"Inbox temiz — islenecek yeni fotograf bulunamadi ({INBOX_ROOT})."

    added = []
    errors = []
    for f in candidates:
        try:
            rel_parts = f.relative_to(INBOX_ROOT).parts
            cat = rel_parts[0].lower() if len(rel_parts) >= 2 and rel_parts[0].lower() in CAT_LABELS else "fashion"
            collection = rel_parts[1] if len(rel_parts) >= 3 else ""
            entry = ingest_image_file(f, category=cat, collection=collection, caption="", hero=True)
            dest = PROCESSED_DIR / f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{f.name}"
            shutil.move(str(f), str(dest))
            added.append(f"{entry['id']} ({cat})")
        except Exception as exc:
            errors.append(f"{f.name}: {exc}")

    msg = f"{len(added)} yeni fotograf WebP'ye donusturulup https://startcreative.ca/projects/ galerisine yayinlandi."
    if added:
        msg += "\nEklenenler: " + ", ".join(added[:10])
    if errors:
        msg += "\nHatalar: " + "; ".join(errors[:5])
    return msg


def publish_seo_blog_post(
    title: str,
    slug: str = "",
    category: str = "Production Journal",
    excerpt: str = "",
    body_html: str = "",
    cover_url: str = "",
    meta_description: str = "",
) -> str:
    """Publish a full SEO-structured HTML blog article under /srv/startcreative-media/blog/<slug>/."""
    _ensure_dirs()
    clean_slug = _slugify(slug or title)
    post_dir = BLOG_ROOT / clean_slug
    post_dir.mkdir(parents=True, exist_ok=True)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    url_path = f"/media/blog/{clean_slug}/"
    canonical = f"https://startcreative.ca{url_path}"
    cover = cover_url.strip() or "/img/hero.jpg"
    og_img = cover if cover.startswith("http") else f"https://startcreative.ca{cover}"
    desc = (meta_description or excerpt or title).strip()[:160]
    safe_title = html.escape(title.strip())
    safe_desc = html.escape(desc)
    safe_cat = html.escape(category.strip() or "Production Journal")

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title} | Start Creative</title>
<meta name="description" content="{safe_desc}">
<link rel="canonical" href="{canonical}">
<meta property="og:title" content="{safe_title}">
<meta property="og:description" content="{safe_desc}">
<meta property="og:url" content="{canonical}">
<meta property="og:type" content="article">
<meta property="og:image" content="{html.escape(og_img)}">
<link rel="icon" type="image/png" href="/img/favicon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
<script type="application/ld+json">
{json.dumps({
    "@context": "https://schema.org",
    "@type": "Article",
    "headline": title.strip(),
    "datePublished": today,
    "dateModified": today,
    "author": {"@type": "Organization", "name": "Start Creative", "url": "https://startcreative.ca/"},
    "publisher": {"@type": "Organization", "name": "Start Creative", "logo": {"@type": "ImageObject", "url": "https://startcreative.ca/img/logo-mark.png"}},
    "image": og_img,
    "mainEntityOfPage": canonical,
}, ensure_ascii=False)}
</script>
</head>
<body>
<header>
  <nav class="wrap">
    <a href="/" class="logo"><img src="/img/logo-mark.png" alt="Start Creative" width="34" height="34">Start<span>.</span>Creative</a>
    <div class="links" id="links">
      <a href="/#services">Services</a>
      <a href="/projects/">Projects</a>
      <a href="/blog/" class="active">Blog</a>
      <a href="/#areas">Areas</a>
      <a href="/booking/">Book a shoot</a>
      <a href="/#contact" class="btn sm">Get a quote</a>
    </div>
    <button class="menu-btn" id="menu" aria-label="Menu">☰</button>
  </nav>
</header>
<main>
<article class="page-hero">
  <div class="article-wrap">
    <div class="breadcrumb"><a href="/">Home</a><span>/</span><a href="/blog/">Blog</a><span>/</span><span>{safe_cat}</span></div>
    <div class="eyebrow"><span class="rec"></span><span>{safe_cat} · {today}</span></div>
    <h1 style="font-size:clamp(34px,5vw,58px)">{safe_title}</h1>
    <p class="lead">{safe_desc}</p>
    <img class="article-hero-img" src="{html.escape(cover)}" alt="{safe_title}">
    <div class="prose">
      {body_html}
      <div class="cta-box">
        <div>
          <h3>Ready to plan your next shoot?</h3>
          <p>Commercial photography and video production across Ottawa, Gatineau, Montréal and Toronto.</p>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a href="/booking/" class="btn">Book a Shoot</a>
          <a href="/projects/" class="btn ghost">View Projects</a>
        </div>
      </div>
    </div>
  </div>
</article>
</main>
<footer>
  <div class="wrap foot-grid">
    <span>© <span id="yr"></span> Start Creative — Ottawa · Gatineau · Montréal · Toronto</span>
    <div class="foot-links"><a href="/">Home</a><a href="/projects/">Projects</a><a href="/blog/">Blog</a><a href="/booking/">Booking</a></div>
  </div>
</footer>
<script src="/assets/site.js"></script>
</body>
</html>
"""
    (post_dir / "index.html").write_text(page_html, encoding="utf-8")

    # Update posts.json registry
    posts: list[dict[str, Any]] = []
    if BLOG_JSON.exists():
        try:
            posts = json.loads(BLOG_JSON.read_text(encoding="utf-8")).get("posts", [])
        except Exception:
            posts = []
    posts = [p for p in posts if p.get("slug") != clean_slug]
    posts.insert(0, {
        "slug": clean_slug,
        "title": title.strip(),
        "category": category.strip() or "Production Journal",
        "date": today,
        "excerpt": (excerpt or desc).strip(),
        "cover": cover,
        "url": url_path,
    })
    BLOG_JSON.write_text(json.dumps({"posts": posts}, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"SEO blog yazisi yayinlandi: {canonical}\nBlog ana sayfasinda (/blog/) aninda gorunuyor."
