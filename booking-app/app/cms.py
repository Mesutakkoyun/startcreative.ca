"""Start Creative — Live Studio CMS engine (Portfolio, Films, Blog/AI, Site Config).

Operates directly on MEDIA_DIR (/srv/startcreative-media), shared with Nginx (/media/)
and the 24/7 Oracle AI Agent so changes appear on https://startcreative.ca immediately
without a GitHub push or Docker rebuild.
"""
from __future__ import annotations

import html
import io
import json
import os
import re
import shutil
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

MEDIA_ROOT = Path(os.environ.get("MEDIA_DIR", "/srv/startcreative-media"))
PORTFOLIO_DIR = MEDIA_ROOT / "portfolio"
FULL_DIR = PORTFOLIO_DIR / "full"
THUMB_DIR = PORTFOLIO_DIR / "thumb"
PORTFOLIO_JSON = PORTFOLIO_DIR / "portfolio.json"
BLOG_ROOT = MEDIA_ROOT / "blog"
BLOG_JSON = BLOG_ROOT / "posts.json"
BLOG_SITEMAP = BLOG_ROOT / "sitemap.xml"
TOPIC_HISTORY_JSON = BLOG_ROOT / "topic_history.json"
SITE_CONFIG_JSON = MEDIA_ROOT / "site-config.json"

SITE_ORIGIN = "https://startcreative.ca"
MAX_IMAGE_BYTES = 25 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 85_000_000
IMAGE_FORMATS = ("JPEG", "MPO", "PNG", "WEBP", "TIFF")  # nothing else is even parsed

_LOCK = threading.RLock()

CAT_LABELS = {
    "fashion": ("Fashion & Editorial", "Mode & Éditorial"),
    "architecture": ("Hospitality & Architecture", "Hôtellerie & Architecture"),
    "portraits": ("Portraits & Live Stage", "Portraits & Scène"),
    "product": ("Commercial & Product", "Commercial & Produit"),
    "documentary": ("Documentary & Fine Art", "Documentaire & Fine Art"),
}

DEFAULT_SITE_CONFIG: dict[str, Any] = {
    "hero_title_en": "Make them|look twice",
    "hero_title_fr": "Attirez tous|les regards",
    "hero_lead_en": "Start Creative films and photographs companies, hotels, artists and events in Ottawa, Gatineau, Montréal and Toronto.",
    "hero_lead_fr": "Start Creative filme et photographie entreprises, hôtels, artistes et événements à Ottawa, Gatineau, Montréal et Toronto.",
    "email": "info@startcreative.ca",
    "phone": "(437) 231-1277",
    "phone_href": "+14372311277",
    "packs": [
        {
            "name_en": "Half-day shoot",
            "name_fr": "Demi-journée",
            "price_en": "$1,200 to $1,800",
            "price_fr": "1 200 $ à 1 800 $",
            "note_en": "",
            "note_fr": "",
            "desc_en": "20 to 30 edited photographs and 2 vertical videos",
            "desc_fr": "De 20 à 30 photos retouchées et 2 vidéos verticales",
            "service": 0,
        },
        {
            "name_en": "Film and photo day",
            "name_fr": "Journée film et photo",
            "price_en": "$2,800 to $4,500",
            "price_fr": "2 800 $ à 4 500 $",
            "note_en": "",
            "note_fr": "",
            "desc_en": "A brand film of 60 to 90 seconds, 5 social cuts and 40 photographs",
            "desc_fr": "Un film de marque de 60 à 90 secondes, 5 versions pour les réseaux et 40 photos",
            "service": 2,
        },
        {
            "name_en": "Monthly content",
            "name_fr": "Contenu mensuel",
            "price_en": "$2,200 to $3,800",
            "price_fr": "2 200 $ à 3 800 $",
            "note_en": "a month",
            "note_fr": "par mois",
            "desc_en": "One shoot a month: 8 to 12 reels, 20 photographs and a visual plan",
            "desc_fr": "Un tournage par mois : 8 à 12 reels, 20 photos et un plan visuel",
            "service": 2,
        },
        {
            "name_en": "Full event coverage",
            "name_fr": "Événement complet",
            "price_en": "$3,000 to $5,500",
            "price_fr": "3 000 $ à 5 500 $",
            "note_en": "",
            "note_fr": "",
            "desc_en": "A highlight film and the full set of edited photographs",
            "desc_fr": "Un film des temps forts et toutes les photos retouchées",
            "service": 2,
        },
    ],
    "faq": [
        {
            "q_en": "How fast do we get the files?",
            "q_fr": "Quand reçoit-on les fichiers ?",
            "a_en": "Usually 7 to 10 business days after the shoot. For launches and live events, previews can be ready in 48 hours.",
            "a_fr": "En général de 7 à 10 jours ouvrables après le tournage. Pour un lancement ou un événement, un aperçu peut être prêt en 48 heures.",
        },
        {
            "q_en": "How does payment work?",
            "q_fr": "Comment se fait le paiement ?",
            "a_en": "Half when you book, which holds the date, and half when we deliver.",
            "a_fr": "La moitié à la réservation, pour garder la date, et l’autre moitié à la livraison.",
        },
        {
            "q_en": "Can you deliver in English and French?",
            "q_fr": "Livrez-vous en français et en anglais ?",
            "a_en": "Yes. On-screen text, subtitles and voiceover can be produced in both, so one shoot covers both audiences.",
            "a_fr": "Oui. Textes à l’écran, sous-titres et voix hors champ peuvent être produits dans les deux langues : un seul tournage suffit.",
        },
        {
            "q_en": "Do you travel?",
            "q_fr": "Vous déplacez-vous ?",
            "a_en": "Yes. We shoot regularly in Gatineau, Montréal and Toronto, and travel across Canada and abroad.",
            "a_fr": "Oui. Nous tournons régulièrement à Gatineau, Montréal et Toronto, et partout au Canada ou à l’étranger.",
        },
        {
            "q_en": "What do you need for a quote?",
            "q_fr": "Que faut-il pour une soumission ?",
            "a_en": "Your launch date, where the images will be used, the languages you need, and two or three examples you like.",
            "a_fr": "Votre date de lancement, où seront utilisées les images, les langues voulues et deux ou trois exemples que vous aimez.",
        },
    ],
}

AI_TOPICS = [
    ("bridal-couture-editorial-guide", "Fashion & Bridal", "fashion", "Directing Luxury Bridal and Couture Lookbooks: Lighting, Location and Motion"),
    ("boutique-hotel-blue-hour-photography", "Hospitality & Architecture", "architecture", "The 20-Minute Blue-Hour Rule for Boutique Hotel and Resort Photography"),
    ("restaurant-culinary-still-life-lighting", "Commercial & Culinary", "product", "Fine-Dining Menu and Cocktail Photography: Chiaroscuro Lighting That Drives Reservations"),
    ("fashion-lookbook-stills-and-reels", "Fashion & Editorial", "fashion", "Shooting a Fashion Lookbook and Campaign Film Together in One Production Day"),
    ("executive-headshots-ottawa-teams", "Corporate & Portraits", "portraits", "Editorial Executive Portraits for Law Firms, Tech Startups and Clinics in Ottawa"),
    ("monthly-content-retainer-vs-one-off", "Pricing & Strategy", "fashion", "Monthly Content Retainer vs. One-Off Shoot: Which Fits Your Brand Budget in 2026?"),
    ("medspa-clinic-trust-video", "Commercial & B2B", "portraits", "How Aesthetic Clinics and Medspas Build Instant Patient Trust With Cinema Video"),
    ("packaging-packshots-vs-lifestyle", "Commercial & Product", "product", "White-Studio Packshots vs. Mood Still Life: What Every CPG Brand Needs Before Retail Pitch"),
    ("live-concert-event-multicam", "Events & Live Stage", "portraits", "Multi-Camera Concert, Gala and Conference Coverage: Delivering Press Stills in 48 Hours"),
    ("nonprofit-documentary-storytelling", "Documentary & Impact", "documentary", "Documentary-Style Brand Films: Why Real Human Stories Outperform Scripted Commercials"),
    ("luxury-real-estate-architectural-film", "Hospitality & Architecture", "architecture", "Architectural Film and Photography for Custom Home Builders and Interior Designers"),
    ("one-shoot-four-aspect-ratios", "Production Workflow", "fashion", "One Shoot, Four Aspect Ratios: Framing for 16:9 Web, 9:16 Reels, 4:5 Ads and 2.39:1 Cinema"),
]


def _slugify(text: str, max_len: int = 72) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:max_len] or "item"


def _chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def media_available() -> bool:
    return MEDIA_ROOT.exists() and os.access(MEDIA_ROOT, os.W_OK)


def _ensure_dirs() -> None:
    for d in (FULL_DIR, THUMB_DIR, BLOG_ROOT):
        d.mkdir(parents=True, exist_ok=True)
        _chmod(d, 0o755)


def _safe_under(base: Path, target: Path) -> bool:
    try:
        return target.resolve().is_relative_to(base.resolve())
    except Exception:
        return False


def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    _chmod(tmp, 0o644)
    tmp.replace(path)


# ---------------- Portfolio (Photos, Films, Featured Projects) ----------------


def load_portfolio() -> dict[str, Any]:
    with _LOCK:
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


def save_portfolio(data: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        _ensure_dirs()
        photos = data.get("photos", [])
        films = data.get("films", [])
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        data["total_photos"] = len(photos)
        data["hero_count"] = sum(1 for p in photos if p.get("hero"))
        data["total_films"] = len(films)

        col_map: dict[str, dict[str, Any]] = {}
        for p in photos:
            slug = p.get("collection") or "general"
            if slug not in col_map:
                col_map[slug] = {
                    "slug": slug,
                    "cat": p.get("cat") or "fashion",
                    "en": p.get("collection_en") or slug.replace("-", " ").title(),
                    "fr": p.get("collection_fr") or slug.replace("-", " ").title(),
                    "count": 0,
                }
            col_map[slug]["count"] += 1
        data["collections"] = sorted(col_map.values(), key=lambda x: -x["count"])

        film_ids = {f.get("id") for f in films}
        for proj in data.get("featured_projects", []):
            cset = set(proj.get("collections", []))
            proj["photo_count"] = sum(1 for p in photos if p.get("collection") in cset)
            proj["film_ids"] = [fid for fid in proj.get("film_ids", []) if fid in film_ids]
            proj["film_count"] = len(proj["film_ids"])

        _atomic_write_text(PORTFOLIO_JSON, json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        return data


def add_photo_bytes(
    raw_bytes: bytes,
    filename: str,
    category: str = "fashion",
    collection: str = "",
    caption: str = "",
    hero: bool = True,
) -> dict[str, Any]:
    if not raw_bytes or len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Dosya boyutu 25 MB sınırını aşıyor veya boş.")

    cat = category.strip().lower()
    if cat not in CAT_LABELS:
        cat = "fashion"
    cat_en, cat_fr = CAT_LABELS[cat]

    col_clean = collection.strip()
    col_slug = _slugify(col_clean, 48) if col_clean else f"{cat}-studio"
    col_en = col_clean or f"{cat_en} — Recent"
    col_fr = col_clean or f"{cat_fr} — Récent"

    stem_src = _slugify(Path(filename or "photo").stem, 42)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")[:18]
    stem = f"{ts}-{cat}-{stem_src}"

    with Image.open(io.BytesIO(raw_bytes), formats=IMAGE_FORMATS) as im:
        im.verify()
    with Image.open(io.BytesIO(raw_bytes), formats=IMAGE_FORMATS) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGB")
        im_full = im.copy()
        im_full.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
        w, h = im_full.size

        im_thumb = im_full.copy()
        im_thumb.thumbnail((800, 800), Image.Resampling.LANCZOS)
        tw, th = im_thumb.size

        with _LOCK:
            _ensure_dirs()
            out_full = FULL_DIR / f"{stem}.webp"
            out_thumb = THUMB_DIR / f"{stem}.webp"
            im_full.save(out_full, format="WEBP", quality=84, method=4)
            im_thumb.save(out_thumb, format="WEBP", quality=80, method=4)
            _chmod(out_full, 0o644)
            _chmod(out_thumb, 0o644)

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
                "alt": caption.strip() or f"Start Creative — {col_en}",
                "full": f"/media/portfolio/full/{stem}.webp",
                "thumb": f"/media/portfolio/thumb/{stem}.webp",
                "w": w,
                "h": h,
                "tw": tw,
                "th": th,
            }
            data = load_portfolio()
            data.setdefault("photos", []).insert(0, entry)
            save_portfolio(data)
            return entry


def update_photo(photo_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        data = load_portfolio()
        photos = data.get("photos", [])
        idx = next((i for i, p in enumerate(photos) if p.get("id") == photo_id), -1)
        if idx < 0:
            raise KeyError("Fotoğraf bulunamadı.")
        p = photos[idx]

        if "cat" in payload:
            cat = str(payload["cat"]).strip().lower()
            if cat in CAT_LABELS:
                p["cat"] = cat
                p["cat_en"], p["cat_fr"] = CAT_LABELS[cat]
        if "collection" in payload:
            col = str(payload["collection"]).strip()
            if col:
                p["collection"] = _slugify(col, 48)
                p["collection_en"] = col
                p["collection_fr"] = col
        if "alt" in payload:
            p["alt"] = str(payload["alt"]).strip()[:240]
        if "hero" in payload:
            p["hero"] = bool(payload["hero"])
            p["score"] = 10 if p["hero"] else 9

        move = str(payload.get("move") or "").strip().lower()
        if move == "top" and idx > 0:
            photos.insert(0, photos.pop(idx))
        elif move == "up" and idx > 0:
            photos[idx - 1], photos[idx] = photos[idx], photos[idx - 1]
        elif move == "down" and idx < len(photos) - 1:
            photos[idx + 1], photos[idx] = photos[idx], photos[idx + 1]

        save_portfolio(data)
        return p


def delete_photos(photo_ids: list[str]) -> int:
    targets = {str(x).strip() for x in photo_ids if str(x).strip()}
    if not targets:
        return 0
    with _LOCK:
        data = load_portfolio()
        kept = []
        removed = []
        for p in data.get("photos", []):
            if p.get("id") in targets:
                removed.append(p)
            else:
                kept.append(p)
        if not removed:
            return 0
        data["photos"] = kept
        save_portfolio(data)

        for p in removed:
            for key, base_dir in (("full", FULL_DIR), ("thumb", THUMB_DIR)):
                rel = str(p.get(key) or "")
                fname = Path(rel).name
                if fname.endswith(".webp"):
                    fp = base_dir / fname
                    if _safe_under(base_dir, fp) and fp.exists():
                        try:
                            fp.unlink()
                        except OSError:
                            pass
        return len(removed)


def _extract_youtube_id(raw: str) -> str:
    s = (raw or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    for pat in (
        r"(?:v=|/embed/|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})",
    ):
        m = re.search(pat, s)
        if m:
            return m.group(1)
    return ""


def add_film(payload: dict[str, Any]) -> dict[str, Any]:
    yt_id = _extract_youtube_id(str(payload.get("youtube_id") or ""))
    if not yt_id:
        raise ValueError("Geçerli bir YouTube linki veya 11 karakterlik video ID girin.")
    title_en = str(payload.get("title_en") or "").strip()[:140]
    if not title_en:
        raise ValueError("Film başlığı (EN) zorunludur.")
    title_fr = str(payload.get("title_fr") or title_en).strip()[:140]
    desc_en = str(payload.get("desc_en") or "").strip()[:300]
    desc_fr = str(payload.get("desc_fr") or desc_en).strip()[:300]
    year = str(payload.get("year") or datetime.now(timezone.utc).year).strip()[:10]
    cat = str(payload.get("cat") or "fashion").strip().lower()
    if cat not in CAT_LABELS:
        cat = "fashion"

    fid = _slugify(title_en, 40) + "-" + yt_id[:5].lower()
    entry = {
        "id": fid,
        "youtube_id": yt_id,
        "title_en": title_en,
        "title_fr": title_fr,
        "desc_en": desc_en,
        "desc_fr": desc_fr,
        "year": year,
        "cat": cat,
    }
    with _LOCK:
        data = load_portfolio()
        data.setdefault("films", []).insert(0, entry)
        save_portfolio(data)
        return entry


def delete_film(film_id: str) -> bool:
    with _LOCK:
        data = load_portfolio()
        before = len(data.get("films", []))
        data["films"] = [f for f in data.get("films", []) if f.get("id") != film_id]
        if len(data["films"]) == before:
            return False
        save_portfolio(data)
        return True


def update_featured_project(slug: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        data = load_portfolio()
        proj = next((x for x in data.get("featured_projects", []) if x.get("slug") == slug), None)
        if not proj:
            raise KeyError("Proje bulunamadı.")
        for k in ("title_en", "title_fr", "summary_en", "summary_fr"):
            if k in payload and str(payload[k]).strip():
                proj[k] = str(payload[k]).strip()[:400]
        cover_id = str(payload.get("cover_photo_id") or "").strip()
        if cover_id:
            photo = next((p for p in data.get("photos", []) if p.get("id") == cover_id), None)
            if photo:
                proj["cover_full"] = photo["full"]
                proj["cover_thumb"] = photo["thumb"]
                proj["cover_alt"] = photo.get("alt") or proj.get("title_en", "")
        save_portfolio(data)
        return proj


# ---------------- Blog & AI Publisher ----------------


def _sanitize_body_html(raw: str) -> str:
    clean = raw or ""
    clean = re.sub(r"(?is)<(script|style|iframe|object|embed|form|link|meta)[^>]*>.*?</\1>", "", clean)
    clean = re.sub(r"(?is)<(script|style|iframe|object|embed|form|link|meta)[^>]*/?>", "", clean)
    clean = re.sub(r'(?i)\s+on[a-z0-9_-]+\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+)', "", clean)
    clean = re.sub(r'(?i)(href|src)\s*=\s*"\s*javascript:[^"]*"', r'\1="#"', clean)
    clean = re.sub(r"(?i)(href|src)\s*=\s*'\s*javascript:[^']*'", r"\1='#'", clean)
    clean = re.sub(r'(?i)\s+style\s*=\s*(?:"[^"]*"|\'[^\']*\')', "", clean)
    return clean.strip()


def _estimate_read_time(body_html: str) -> str:
    plain = re.sub(r"<[^>]+>", " ", body_html or "")
    words = len(re.findall(r"\b\w+\b", plain))
    mins = max(3, min(15, round(words / 210)))
    return f"{mins} min read"


def load_blog_posts() -> list[dict[str, Any]]:
    with _LOCK:
        if not BLOG_JSON.exists():
            return []
        try:
            posts = json.loads(BLOG_JSON.read_text(encoding="utf-8")).get("posts", [])
            return posts if isinstance(posts, list) else []
        except Exception:
            return []


def _write_blog_sitemap(posts: list[dict[str, Any]]) -> None:
    entries = []
    for p in posts:
        url = str(p.get("url") or "").strip()
        if not url.startswith("/media/blog/"):
            continue
        loc = html.escape(f"{SITE_ORIGIN}{url}")
        lastmod = html.escape(str(p.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10])
        entries.append(
            f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{lastmod}</lastmod>\n"
            f"    <changefreq>monthly</changefreq>\n    <priority>0.75</priority>\n  </url>"
        )
    xml_text = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + ("\n".join(entries) + "\n" if entries else "")
        + "</urlset>\n"
    )
    _atomic_write_text(BLOG_SITEMAP, xml_text)


def _save_blog_posts(posts: list[dict[str, Any]]) -> None:
    _ensure_dirs()
    _atomic_write_text(BLOG_JSON, json.dumps({"posts": posts}, ensure_ascii=False, indent=2))
    _write_blog_sitemap(posts)


def get_blog_post_detail(slug: str) -> dict[str, Any]:
    posts = load_blog_posts()
    p = next((x for x in posts if x.get("slug") == slug), None)
    if not p:
        raise KeyError("Blog yazısı bulunamadı.")
    out = dict(p)
    html_file = BLOG_ROOT / slug / "index.html"
    body_html = ""
    if _safe_under(BLOG_ROOT, html_file) and html_file.exists():
        raw = html_file.read_text(encoding="utf-8")
        m = re.search(r'<div class="prose">\s*(.*?)\s*<div class="cta-box">', raw, re.S)
        if m:
            body_html = m.group(1).strip()
    out["body_html"] = body_html
    return out


def save_blog_post(
    title: str,
    slug: str = "",
    category: str = "Production Journal",
    excerpt: str = "",
    body_html: str = "",
    cover_url: str = "",
    meta_description: str = "",
    cover_alt: str = "",
    date_override: str = "",
) -> dict[str, Any]:
    if not title.strip():
        raise ValueError("Makale başlığı boş olamaz.")
    clean_slug = _slugify(slug or title)
    post_dir = BLOG_ROOT / clean_slug
    if not _safe_under(BLOG_ROOT, post_dir):
        raise ValueError("Geçersiz slug.")

    today = date_override.strip()[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    url_path = f"/media/blog/{clean_slug}/"
    canonical = f"{SITE_ORIGIN}{url_path}"
    cover = (cover_url or "").strip()
    if not cover.startswith("/"):
        cover = "/img/v4/share.jpg"

    card_cover = cover
    if cover.startswith("/media/portfolio/full/"):
        fname = cover.rsplit("/", 1)[-1]
        if (THUMB_DIR / fname).exists():
            card_cover = f"/media/portfolio/thumb/{fname}"
    elif cover.startswith("/media/portfolio/thumb/"):
        fname = cover.rsplit("/", 1)[-1]
        if (FULL_DIR / fname).exists():
            cover = f"/media/portfolio/full/{fname}"

    og_img = f"{SITE_ORIGIN}{cover}"
    clean_body = _sanitize_body_html(body_html)
    read_time = _estimate_read_time(clean_body)
    desc = (meta_description or excerpt or title).strip()[:160]
    lead_text = (excerpt or desc).strip()
    safe_title = html.escape(title.strip())
    safe_desc = html.escape(desc)
    safe_lead = html.escape(lead_text)
    safe_cat = html.escape(category.strip() or "Production Journal")
    safe_alt = html.escape((cover_alt or title).strip())

    article_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": title.strip(),
            "description": desc,
            "datePublished": today,
            "dateModified": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "articleSection": category.strip() or "Production Journal",
            "author": {"@type": "Organization", "name": "Start Creative", "url": f"{SITE_ORIGIN}/"},
            "publisher": {
                "@type": "Organization",
                "name": "Start Creative",
                "logo": {"@type": "ImageObject", "url": f"{SITE_ORIGIN}/img/logo-mark.png"},
            },
            "image": og_img,
            "mainEntityOfPage": canonical,
        },
        ensure_ascii=False,
    )
    breadcrumb_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE_ORIGIN}/"},
                {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{SITE_ORIGIN}/blog/"},
                {"@type": "ListItem", "position": 3, "name": title.strip(), "item": canonical},
            ],
        },
        ensure_ascii=False,
    )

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
<link href="https://fonts.googleapis.com/css2?family=Special+Gothic+Expanded+One&family=Special+Gothic:wght@400..700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css?v=7">
<meta name="theme-color" content="#0c0d10">
<script type="application/ld+json">{article_ld}</script>
<script type="application/ld+json">{breadcrumb_ld}</script>
</head>
<body>

<header class="top">
  <a href="/" class="logo">Start Creative</a>
  <nav><a href="/#photography">Photography</a><a href="/#film">Film</a><a href="/#production">Production</a><a href="/#work">Work</a><a href="/blog/" aria-current="page">Blog</a></nav>
  <a class="btn" href="/#book">Book a shoot</a>
</header>

<main>
<article class="page-hero">
  <div class="article-wrap">
    <a class="line back" href="/blog/">All articles</a>
    <div class="breadcrumb"><a href="/">Home</a><span>/</span><a href="/blog/">Blog</a><span>/</span><span>{safe_cat}</span></div>
    <div class="eyebrow">{safe_cat} · {today} · {html.escape(read_time)}</div>
    <h1>{safe_title}</h1>
    <p class="lead">{safe_lead}</p>
    <img class="article-hero-img" src="{html.escape(cover)}" alt="{safe_alt}">

    <div class="prose">
      {clean_body}
      <div class="cta-box">
        <div>
          <h3>Ready to plan your next shoot?</h3>
          <p>Commercial photography, brand films and full production across Ottawa, Gatineau, Montréal and Toronto — delivered in English and French.</p>
        </div>
        <div class="row">
          <a href="/booking/" class="btn">Pick a time online</a>
          <a href="/projects/" class="btn ghost">Explore full portfolio</a>
        </div>
      </div>
    </div>
  </div>
</article>
</main>

<footer class="end"><a href="/">Home</a><a href="/projects/">Full portfolio</a><a href="/blog/">Blog &amp; guides</a><a href="/booking/">Pick a time online</a><a href="mailto:info@startcreative.ca">info@startcreative.ca</a><span>© Start Creative</span></footer>

<script src="/assets/site.js?v=5"></script>
</body>
</html>
"""
    with _LOCK:
        _ensure_dirs()
        post_dir.mkdir(parents=True, exist_ok=True)
        _chmod(post_dir, 0o755)
        _atomic_write_text(post_dir / "index.html", page_html)

        posts = load_blog_posts()
        old = next((x for x in posts if x.get("slug") == clean_slug), None)
        entry = {
            "slug": clean_slug,
            "title": title.strip(),
            "category": category.strip() or "Production Journal",
            "date": old.get("date", today) if old and not date_override else today,
            "read_time": read_time,
            "excerpt": lead_text[:220],
            "cover": card_cover,
            "hero": cover,
            "url": url_path,
        }
        posts = [x for x in posts if x.get("slug") != clean_slug]
        posts.insert(0, entry)
        _save_blog_posts(posts)
        return entry


def delete_blog_post(slug: str) -> bool:
    clean = _slugify(slug)
    with _LOCK:
        posts = load_blog_posts()
        remaining = [x for x in posts if x.get("slug") != clean]
        if len(remaining) == len(posts):
            return False
        _save_blog_posts(remaining)
        post_dir = BLOG_ROOT / clean
        if _safe_under(BLOG_ROOT, post_dir) and post_dir.exists():
            shutil.rmtree(post_dir, ignore_errors=True)
        return True


def _extract_json_obj(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise ValueError("AI çıktısı geçerli JSON içermiyor.")
        return json.loads(m.group(0))


def generate_ai_blog_post(custom_topic: str = "", custom_category: str = "") -> dict[str, Any]:
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not gemini_key and not anthropic_key:
        raise RuntimeError("AI anahtarı (GEMINI_API_KEY / ANTHROPIC_API_KEY) tanımlı değil.")

    hist = {"used_topic_ids": [], "used_photo_ids": [], "last_run_date": ""}
    if TOPIC_HISTORY_JSON.exists():
        try:
            hist = json.loads(TOPIC_HISTORY_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass

    if custom_topic.strip():
        tid = _slugify(custom_topic, 48)
        cat_label = custom_category.strip() or "Production Journal"
        low = (custom_topic + " " + cat_label).lower()
        pcat = "fashion"
        if any(k in low for k in ("hotel", "resort", "spa", "real estate", "architect", "interior", "otel", "mimari")):
            pcat = "architecture"
        elif any(k in low for k in ("food", "restaurant", "coffee", "product", "menu", "cocktail", "yemek", "ürün")):
            pcat = "product"
        elif any(k in low for k in ("corporate", "executive", "portrait", "concert", "event", "clinic", "medspa", "kurumsal")):
            pcat = "portraits"
        elif any(k in low for k in ("documentary", "workflow", "nonprofit", "belgesel")):
            pcat = "documentary"
        topic_text = custom_topic.strip()
    else:
        used = set(hist.get("used_topic_ids", []))
        chosen = next((t for t in AI_TOPICS if t[0] not in used), AI_TOPICS[len(used) % len(AI_TOPICS)])
        tid, cat_label, pcat, topic_text = chosen

    port = load_portfolio()
    photos = [p for p in port.get("photos", []) if p.get("cat") == pcat] or port.get("photos", [])
    heroes = [p for p in photos if p.get("hero")] or photos
    recent_p = set(hist.get("used_photo_ids", [])[-16:])
    fresh_land = [p for p in heroes if p.get("id") not in recent_p and p.get("w", 1) >= p.get("h", 1)]
    cover = (fresh_land or [p for p in heroes if p.get("id") not in recent_p] or heroes)[0]
    rem = [p for p in heroes if p.get("id") != cover.get("id")]
    inline = ([p for p in rem if p.get("id") not in recent_p] or rem or [cover])[0]

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prompt = f"""Write one authoritative English SEO blog article for Start Creative (https://startcreative.ca), a luxury commercial photography, film and production studio serving Ottawa, Gatineau, Montréal and Toronto in English and French.

TOPIC: {topic_text}
CATEGORY: {cat_label}
DATE: {today}
REAL STUDIO PACKAGES (CAD): Half-day ($1,200–$1,800), Full-day Film+Photo ($2,800–$4,500), Monthly Retainer ($2,200–$3,800/mo), Full Event ($3,000–$5,500). 7–10 business days turnaround, 48h previews, 50% booking deposit.
INLINE FIGURE TO EMBED ONCE IN body_html: <figure><img src="{inline['full']}" alt="{inline.get('alt', topic_text)}" loading="lazy"><figcaption>...link to /projects/?cat={pcat}...</figcaption></figure>

Requirements: 850–1,100 words of crisp editorial prose (NO generic fluff), 3–4 <h2> sections, 1 bullet checklist, 1 <div class="callout"><strong>...</strong>...</div>, natural links to /projects/ and /booking/, and <h2>Frequently Asked Questions</h2> with 3 items in <div class="faq-list"><div class="faq-item"><h4>...</h4><p>...</p></div></div>. No <h1>, no <script>, no inline style="".

Return ONLY valid JSON:
{{"title":"52-68 chars","slug":"lowercase-hyphen-slug","category":"{cat_label}","meta_description":"135-155 chars","excerpt":"2 crisp sentences (150-200 chars)","body_html":"clean semantic HTML"}}"""

    sys_inst = "You are the Editorial Director for Start Creative (startcreative.ca). Return valid JSON only."
    parsed = None
    provider = ""
    errs: list[str] = []

    if gemini_key:
        for model in ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-2.5-flash", "gemini-3.8-flash"):
            try:
                body = json.dumps({
                    "systemInstruction": {"parts": [{"text": sys_inst}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.65, "responseMimeType": "application/json"},
                }).encode()
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=90) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                txt = res["candidates"][0]["content"]["parts"][0]["text"]
                parsed = _extract_json_obj(txt)
                provider = f"Gemini ({model})"
                break
            except Exception as exc:
                errs.append(f"{model}: {exc}")

    if parsed is None and anthropic_key:
        try:
            body = json.dumps({
                "model": "claude-sonnet-4-5",
                "max_tokens": 3600,
                "temperature": 0.65,
                "system": sys_inst,
                "messages": [{"role": "user", "content": prompt}],
            }).encode()
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": anthropic_key,
                    "anthropic-version": "2023-06-01",
                },
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = "".join(b.get("text", "") for b in res.get("content", []) if b.get("type") == "text")
            parsed = _extract_json_obj(txt)
            provider = "Claude"
        except Exception as exc:
            errs.append(f"claude: {exc}")

    if parsed is None:
        raise RuntimeError("AI makale üretilemedi: " + "; ".join(errs[-3:]))

    body_html = str(parsed.get("body_html") or "").strip()
    if len(body_html) < 500:
        raise ValueError("Üretilen içerik çok kısa.")
    if inline["full"] not in body_html:
        body_html += (
            f'\n<figure><img src="{inline["full"]}" alt="{html.escape(inline.get("alt", topic_text))}" loading="lazy">'
            f'<figcaption>From our <a href="/projects/?cat={pcat}">{html.escape(cat_label)} portfolio</a>.</figcaption></figure>'
        )

    entry = save_blog_post(
        title=str(parsed.get("title") or topic_text),
        slug=str(parsed.get("slug") or ""),
        category=str(parsed.get("category") or cat_label),
        excerpt=str(parsed.get("excerpt") or ""),
        body_html=body_html,
        cover_url=cover["full"],
        meta_description=str(parsed.get("meta_description") or ""),
        cover_alt=cover.get("alt", topic_text),
    )

    used_t = hist.get("used_topic_ids", [])
    if tid not in used_t:
        used_t.append(tid)
    used_p = hist.get("used_photo_ids", []) + [cover.get("id"), inline.get("id")]
    hist["used_topic_ids"] = used_t[-120:]
    hist["used_photo_ids"] = [x for x in used_p if x][-60:]
    hist["last_run_date"] = today
    with _LOCK:
        _ensure_dirs()
        _atomic_write_text(TOPIC_HISTORY_JSON, json.dumps(hist, ensure_ascii=False, indent=2))

    return {"post": entry, "provider": provider}


# ---------------- Homepage Site Config (Pricing, FAQ, Hero, Contact) ----------------


def load_site_config() -> dict[str, Any]:
    base = json.loads(json.dumps(DEFAULT_SITE_CONFIG))
    with _LOCK:
        if SITE_CONFIG_JSON.exists():
            try:
                saved = json.loads(SITE_CONFIG_JSON.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    base.update(saved)
            except Exception:
                pass
    return base


def save_site_config(payload: dict[str, Any]) -> dict[str, Any]:
    cfg = load_site_config()
    for k in ("hero_title_en", "hero_title_fr", "hero_lead_en", "hero_lead_fr", "email", "phone", "phone_href"):
        if k in payload:
            cfg[k] = str(payload[k]).strip()[:260]

    if isinstance(payload.get("packs"), list) and payload["packs"]:
        clean_packs = []
        for item in payload["packs"][:8]:
            if not isinstance(item, dict):
                continue
            clean_packs.append({
                "name_en": str(item.get("name_en") or "").strip()[:100],
                "name_fr": str(item.get("name_fr") or item.get("name_en") or "").strip()[:100],
                "price_en": str(item.get("price_en") or "").strip()[:80],
                "price_fr": str(item.get("price_fr") or item.get("price_en") or "").strip()[:80],
                "note_en": str(item.get("note_en") or "").strip()[:40],
                "note_fr": str(item.get("note_fr") or "").strip()[:40],
                "desc_en": str(item.get("desc_en") or "").strip()[:260],
                "desc_fr": str(item.get("desc_fr") or item.get("desc_en") or "").strip()[:260],
                "service": int(item.get("service", 0)) if str(item.get("service", 0)).isdigit() else 0,
            })
        if clean_packs:
            cfg["packs"] = clean_packs

    if isinstance(payload.get("faq"), list) and payload["faq"]:
        clean_faq = []
        for item in payload["faq"][:12]:
            if not isinstance(item, dict):
                continue
            q_en = str(item.get("q_en") or "").strip()[:200]
            a_en = str(item.get("a_en") or "").strip()[:600]
            if not q_en or not a_en:
                continue
            clean_faq.append({
                "q_en": q_en,
                "q_fr": str(item.get("q_fr") or q_en).strip()[:200],
                "a_en": a_en,
                "a_fr": str(item.get("a_fr") or a_en).strip()[:600],
            })
        if clean_faq:
            cfg["faq"] = clean_faq

    cfg["updated_at"] = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        _ensure_dirs()
        _atomic_write_text(SITE_CONFIG_JSON, json.dumps(cfg, ensure_ascii=False, indent=2))
    return cfg
