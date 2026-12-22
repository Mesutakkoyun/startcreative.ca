#!/usr/bin/env python3
"""
Runs on oracle-main using /opt/youtube-agent/venv/bin/python (Pillow 13.0.0 WebP).
Encodes staged normalized JPEGs into responsive WebP (full 2000px + thumb 800px),
stamps exact pixel dimensions (w, h), enriches with grouped Films & Signature Projects,
and publishes /srv/startcreative-media/portfolio/portfolio.json.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageOps

STAGE_DIR = Path("/tmp/sc_stage")
JPG_DIR = STAGE_DIR / "jpg"
MANIFEST_IN = STAGE_DIR / "manifest.json"

MEDIA_ROOT = Path("/srv/startcreative-media")
PORTFOLIO_DIR = MEDIA_ROOT / "portfolio"
FULL_DIR = PORTFOLIO_DIR / "full"
THUMB_DIR = PORTFOLIO_DIR / "thumb"
PORTFOLIO_JSON = PORTFOLIO_DIR / "portfolio.json"

FILMS = [
    {
        "id": "temper-2018",
        "group": "commercial",
        "group_en": "Commercial & Fashion Films",
        "group_fr": "Films Commerciaux & Mode",
        "title_en": "TEMPER — Denim Commercial Film",
        "title_fr": "TEMPER — Film Publicitaire Denim",
        "client": "TEMPER",
        "year": "2018",
        "youtube_id": "JEBmd_7JjTE",
        "vimeo_url": "https://vimeo.com/387867836",
        "collection": "temper-denim",
        "desc_en": "Atmospheric industrial-loft commercial film blending smoky backlighting, raw denim textures and kinetic editorial pacing.",
        "desc_fr": "Film publicitaire en loft industriel mêlant contre-jour atmosphérique, textures denim et rythme éditorial.",
    },
    {
        "id": "afffair-mbfw",
        "group": "commercial",
        "group_en": "Commercial & Fashion Films",
        "group_fr": "Films Commerciaux & Mode",
        "title_en": "AFFFAIR — Mercedes-Benz Fashion Week Fall/Winter",
        "title_fr": "AFFFAIR — Fashion Week Automne/Hiver",
        "client": "AFFFAIR",
        "year": "2016",
        "youtube_id": "TfzBynbUlRk",
        "vimeo_url": "https://vimeo.com/387866549",
        "collection": "afffair-menswear",
        "desc_en": "High-fashion runway and campaign film capturing sculptural menswear silhouettes and backstage choreography.",
        "desc_fr": "Film de défilé et campagne haute couture capturant les silhouettes masculines sculpturales et les coulisses.",
    },
    {
        "id": "jakamen-2017",
        "group": "commercial",
        "group_en": "Commercial & Fashion Films",
        "group_fr": "Films Commerciaux & Mode",
        "title_en": "Jakamen — Heritage Menswear Campaign Film",
        "title_fr": "Jakamen — Film de Campagne Mode Masculine",
        "client": "Jakamen",
        "year": "2017",
        "youtube_id": "httI3PjYVsA",
        "vimeo_url": "https://vimeo.com/387867186",
        "collection": "menswear-campaigns",
        "desc_en": "Cinematic tailored menswear commercial built around golden-hour architectural framing and refined motion.",
        "desc_fr": "Publicité cinématographique de mode masculine construite autour de l'architecture et de l'heure dorée.",
    },
    {
        "id": "giovane-gentile-2017",
        "group": "commercial",
        "group_en": "Commercial & Fashion Films",
        "group_fr": "Films Commerciaux & Mode",
        "title_en": "Giovane Gentile — Brand Commercial Film",
        "title_fr": "Giovane Gentile — Film Commercial de Marque",
        "client": "Giovane Gentile",
        "year": "2017",
        "youtube_id": "Mb1-VFOSdgo",
        "vimeo_url": "https://vimeo.com/387866872",
        "collection": "menswear-campaigns",
        "desc_en": "Luxury menswear brand film directing narrative movement, bespoke tailoring details and rich colour grading.",
        "desc_fr": "Film de marque haut de gamme mettant en valeur la confection sur mesure et un étalonnage cinématographique.",
    },
    {
        "id": "giovane-gentile-fw",
        "group": "commercial",
        "group_en": "Commercial & Fashion Films",
        "group_fr": "Films Commerciaux & Mode",
        "title_en": "Giovane Gentile — Fall/Winter Campaign",
        "title_fr": "Giovane Gentile — Campagne Automne/Hiver",
        "client": "Giovane Gentile",
        "year": "2016",
        "youtube_id": "drOTQL_iZc0",
        "vimeo_url": "https://vimeo.com/387866872",
        "collection": "menswear-campaigns",
        "desc_en": "Seasonal fashion campaign film combining crisp studio portraiture with cinematic outdoor location sequences.",
        "desc_fr": "Film de campagne saisonnier alliant portraits en studio et séquences cinématographiques en extérieur.",
    },
    {
        "id": "nomad-kocer",
        "group": "documentary",
        "group_en": "Documentary & Brand Storytelling",
        "group_fr": "Documentaire & Récits de Marque",
        "title_en": "Nomad (Koçer) — Southeast Anatolia Documentary",
        "title_fr": "Nomad (Koçer) — Documentaire Anatolie",
        "client": "Independent Documentary",
        "year": "2020",
        "youtube_id": "hOuS9b33CfQ",
        "vimeo_url": "https://vimeo.com/mesutakkoyun",
        "collection": "nomad-anatolia",
        "desc_en": "Visual documentary following nomadic highland families across Southeastern Anatolia — paired with an editorial fine-art photo series.",
        "desc_fr": "Documentaire visuel suivant des familles nomades sur les hauts plateaux d'Anatolie — accompagné d'une série photo fine art.",
    },
    {
        "id": "unimpeded-parilti",
        "group": "documentary",
        "group_en": "Documentary & Brand Storytelling",
        "group_fr": "Documentaire & Récits de Marque",
        "title_en": "Unimpeded (Engelsizsiniz) — Parıltı Association",
        "title_fr": "Sans Limites — Association Parıltı",
        "client": "Parıltı Blind Association",
        "year": "2016",
        "youtube_id": "L9URyTbpl5A",
        "vimeo_url": "https://vimeo.com/172398383",
        "collection": "editorial-portraits",
        "desc_en": "Human-centered non-profit awareness film crafted with intimate cinematography and emotive storytelling.",
        "desc_fr": "Film de sensibilisation centré sur l'humain, porté par une cinématographie intime et émouvante.",
    },
]

FEATURED_PROJECTS_DEF = [
    {
        "slug": "afffair-menswear",
        "title_en": "AFFFAIR — Luxury Menswear & MBFW",
        "title_fr": "AFFFAIR — Mode Masculine & MBFW",
        "cat": "fashion",
        "collections": ["afffair-menswear"],
        "film_ids": ["afffair-mbfw"],
        "scope_en": "Campaign Photography · Studio Lookbook · Runway Film",
        "scope_fr": "Photographie de Campagne · Lookbook Studio · Film Défilé",
        "summary_en": "Full-season luxury menswear lookbook, dark-studio tailoring series and Mercedes-Benz Fashion Week film for avant-garde label AFFFAIR.",
        "summary_fr": "Lookbook complet de mode masculine de luxe, série studio et film Mercedes-Benz Fashion Week pour la maison AFFFAIR.",
        "cover_hint": "afffair_1",
    },
    {
        "slug": "temper-denim",
        "title_en": "TEMPER — Denim Film & Loft Editorial",
        "title_fr": "TEMPER — Film Denim & Éditorial Loft",
        "cat": "fashion",
        "collections": ["temper-denim"],
        "film_ids": ["temper-2018"],
        "scope_en": "Commercial Film · Campaign Stills · Backstage Series",
        "scope_fr": "Film Publicitaire · Photos Campagne · Coulisses",
        "summary_en": "Smoky industrial-loft production combining a flagship commercial film with sculptural window-lit editorial photography.",
        "summary_fr": "Production en loft industriel combinant un film publicitaire phare et une série éditoriale sculptée par la lumière naturelle.",
        "cover_hint": "temper_1",
    },
    {
        "slug": "menswear-campaigns",
        "title_en": "Jakamen & Giovane Gentile — Heritage Menswear",
        "title_fr": "Jakamen & Giovane Gentile — Mode Masculine",
        "cat": "fashion",
        "collections": ["menswear-campaigns"],
        "film_ids": ["jakamen-2017", "giovane-gentile-2017", "giovane-gentile-fw"],
        "scope_en": "3 Commercial Films · Architectural Location Photography",
        "scope_fr": "3 Films Publicitaires · Photographie en Extérieur",
        "summary_en": "Multi-season commercial campaigns across three films and architectural location lookbooks celebrating tailored menswear.",
        "summary_fr": "Campagnes commerciales multi-saisons réunissant trois films et des lookbooks architecturaux en extérieur.",
        "cover_hint": "eq0c9750",
    },
    {
        "slug": "bridal-couture",
        "title_en": "Palace Bridal Couture & Avant-Garde",
        "title_fr": "Haute Couture Mariage & Avant-Garde",
        "cat": "fashion",
        "collections": ["bridal-couture", "chengis-khan-avant-garde", "fashion-week-runway"],
        "film_ids": [],
        "scope_en": "Bridal Couture · Runway Coverage · Creative Direction",
        "scope_fr": "Haute Couture Mariage · Défilés · Direction Artistique",
        "summary_en": "Grand palace bridal editorials, gilded architectural staging, high-contrast avant-garde studio work and Fashion Week runway coverage.",
        "summary_fr": "Éditoriaux de mariage en palais, studio avant-garde à fort contraste et couverture de défilés Fashion Week.",
        "cover_hint": "relactive_gelinlik_2",
    },
    {
        "slug": "luxury-hospitality",
        "title_en": "Litore, Telatiye & Bliss Life — Hospitality",
        "title_fr": "Litore, Telatiye & Bliss Life — Hôtellerie",
        "cat": "architecture",
        "collections": ["litore-luxury-resort", "telatiye-resort", "bliss-life-spa", "kahya-resort", "residential-real-estate"],
        "film_ids": [],
        "scope_en": "Resort & Hotel Photography · Spa & Wellness · Architecture",
        "scope_fr": "Photographie Hôtelière · Spa & Bien-être · Architecture",
        "summary_en": "Blue-hour infinity pools, candlelit luxury spas, suites and architectural storytelling crafted to elevate hospitality bookings.",
        "summary_fr": "Piscines à débordement à l'heure bleue, spas luxueux, suites et récits architecturaux conçus pour maximiser les réservations.",
        "cover_hint": "8s7a4704",
    },
    {
        "slug": "sezen-aksu-live",
        "title_en": "Sezen Aksu & Live Concert Stage",
        "title_fr": "Sezen Aksu & Scène de Concert",
        "cat": "portraits",
        "collections": ["sezen-aksu-live", "live-stage-music", "editorial-portraits", "athletic-studio"],
        "film_ids": ["unimpeded-parilti"],
        "scope_en": "Amphitheater Concerts · Artist Portraiture · Stage Lighting",
        "scope_fr": "Concerts en Amphithéâtre · Portraits d'Artistes · Scène",
        "summary_en": "Iconic chiaroscuro concert imagery and live amphitheater storytelling capturing Sezen Aksu, Ayna and studio artist portraits.",
        "summary_fr": "Photographies de concert en clair-obscur et récits de scène capturant Sezen Aksu, Ayna et des portraits d'artistes en studio.",
        "cover_hint": "eq0c6951",
    },
    {
        "slug": "commercial-product-culinary",
        "title_en": "Commercial Product & Culinary Still Life",
        "title_fr": "Produits Commerciaux & Nature Morte Culinaire",
        "cat": "product",
        "collections": ["packaging-packshots", "culinary-beverage", "luxury-still-life"],
        "film_ids": [],
        "scope_en": "Studio Packshots · Food & Beverage · Advertising Still Life",
        "scope_fr": "Packshots Studio · Gastronomie & Boissons · Publicité",
        "summary_en": "Clean white-studio packaging campaigns for Fresh Effect and Monodry paired with painterly dark-lit culinary and cocktail photography.",
        "summary_fr": "Campagnes packaging sur fond pur pour Fresh Effect et Monodry associées à des natures mortes culinaires et cocktails.",
        "cover_hint": "ankara_makarna_2",
    },
    {
        "slug": "nomad-documentary",
        "title_en": "Nomad (Koçer) & Visual Documentary",
        "title_fr": "Nomad (Koçer) & Documentaire Visuel",
        "cat": "documentary",
        "collections": ["nomad-anatolia", "istanbul-bosphorus", "morocco-visual-essay", "fine-art-landscapes"],
        "film_ids": ["nomad-kocer"],
        "scope_en": "Documentary Film · Editorial Photojournalism · Fine Art",
        "scope_fr": "Film Documentaire · Photojournalisme · Fine Art",
        "summary_en": "National Geographic–caliber visual storytelling across Anatolia's nomadic highlands, Mount Nemrut, historic Mardin and the Bosphorus.",
        "summary_fr": "Récits visuels d'envergure documentaire à travers les hauts plateaux nomades d'Anatolie, le mont Nemrut, Mardin et le Bosphore.",
        "cover_hint": "8s7a4195",
    },
]


def encode_one(item: dict) -> dict | None:
    src = JPG_DIR / item["jpg"]
    if not src.exists():
        return None
    stem = item["id"]
    out_full = FULL_DIR / f"{stem}.webp"
    out_thumb = THUMB_DIR / f"{stem}.webp"

    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGB")
        # Full size (already capped <= 2000px)
        im_full = im.copy()
        im_full.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
        w, h = im_full.size
        im_full.save(out_full, format="WEBP", quality=84, method=4)

        # Thumbnail (800px max edge for crisp retina masonry)
        im_thumb = im_full.copy()
        im_thumb.thumbnail((800, 800), Image.Resampling.LANCZOS)
        tw, th = im_thumb.size
        im_thumb.save(out_thumb, format="WEBP", quality=80, method=4)

    res = dict(item)
    res.pop("jpg", None)
    res["w"] = w
    res["h"] = h
    res["tw"] = tw
    res["th"] = th
    return res


def main() -> None:
    FULL_DIR.mkdir(parents=True, exist_ok=True)
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    (MEDIA_ROOT / "inbox").mkdir(parents=True, exist_ok=True)
    (MEDIA_ROOT / "blog").mkdir(parents=True, exist_ok=True)

    manifest = json.loads(MANIFEST_IN.read_text(encoding="utf-8"))
    raw_items = manifest["items"]

    encoded = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(encode_one, it) for it in raw_items]
        done = 0
        for fut in as_completed(futs):
            r = fut.result()
            done += 1
            if r:
                encoded.append(r)
            if done % 50 == 0 or done == len(raw_items):
                print(f"WebP encoded {done}/{len(raw_items)}...")

    # Sort: HERO first, then by category and id
    encoded.sort(key=lambda x: (0 if x["hero"] else 1, x["id"]))

    # Pick cover photos and counts for each featured project
    featured_projects = []
    for proj in FEATURED_PROJECTS_DEF:
        col_set = set(proj["collections"])
        matches = [it for it in encoded if it["collection"] in col_set]
        cover = None
        hint = proj.get("cover_hint", "")
        if hint:
            for m in matches:
                if hint in m["id"]:
                    cover = m
                    break
        if not cover and matches:
            cover = matches[0]
        featured_projects.append({
            "slug": proj["slug"],
            "title_en": proj["title_en"],
            "title_fr": proj["title_fr"],
            "cat": proj["cat"],
            "collections": proj["collections"],
            "film_ids": proj["film_ids"],
            "scope_en": proj["scope_en"],
            "scope_fr": proj["scope_fr"],
            "summary_en": proj["summary_en"],
            "summary_fr": proj["summary_fr"],
            "photo_count": len(matches),
            "film_count": len(proj["film_ids"]),
            "cover_thumb": cover["thumb"] if cover else "",
            "cover_full": cover["full"] if cover else "",
            "cover_alt": cover["alt"] if cover else proj["title_en"],
            "preview_ids": [m["id"] for m in matches[:18]],
        })

    # Build collections lookup grouped by category
    collections_meta = {}
    for it in encoded:
        c = it["collection"]
        if c not in collections_meta:
            collections_meta[c] = {
                "slug": c,
                "cat": it["cat"],
                "en": it["collection_en"],
                "fr": it["collection_fr"],
                "count": 0,
            }
        collections_meta[c]["count"] += 1

    portfolio = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_photos": len(encoded),
        "hero_count": sum(1 for x in encoded if x["hero"]),
        "total_films": len(FILMS),
        "categories": manifest["categories"],
        "collections": sorted(collections_meta.values(), key=lambda x: -x["count"]),
        "films": FILMS,
        "featured_projects": featured_projects,
        "photos": encoded,
    }
    PORTFOLIO_JSON.write_text(json.dumps(portfolio, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # Size report
    full_bytes = sum(f.stat().st_size for f in FULL_DIR.glob("*.webp"))
    thumb_bytes = sum(f.stat().st_size for f in THUMB_DIR.glob("*.webp"))
    print(f"PUBLISHED {len(encoded)} photos + {len(FILMS)} films + {len(featured_projects)} projects")
    print(f"Full WebP: {full_bytes/1024/1024:.1f} MB | Thumb WebP: {thumb_bytes/1024/1024:.1f} MB | Total: {(full_bytes+thumb_bytes)/1024/1024:.1f} MB")


if __name__ == "__main__":
    main()
