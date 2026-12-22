#!/usr/bin/env python3
"""
Start Creative — Portfolio Media Staging & Grouping Pipeline
Reads SECKI_LISTESI.csv + all curated photos (.jpg, .jpeg, .tif, .cr2 RAW),
groups them into clean agency categories and named collections, converts them
via macOS native sips (Apple RAW + ColorSync sRGB) to normalized 2000px JPEGs
ready for fast rsync + Pillow WebP encoding on oracle-main.
"""

from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SRC_DIR = Path("/Users/ma/Downloads/Firma_Imaj_Portfolyo_Secki")
CSV_PATH = SRC_DIR / "SECKI_LISTESI.csv"
STAGE_DIR = Path("/Users/ma/startcreative.ca/.media_stage")
JPG_DIR = STAGE_DIR / "jpg"
MANIFEST_PATH = STAGE_DIR / "manifest.json"

CATEGORY_MAP = {
    "01_Moda_Editorial_Backstage": {
        "id": "fashion",
        "en": "Fashion & Editorial",
        "fr": "Mode & Éditorial",
    },
    "02_Otel_Mimari_Mekan": {
        "id": "architecture",
        "en": "Hospitality & Architecture",
        "fr": "Hôtellerie & Architecture",
    },
    "03_Portre_Sanatci_Sahne": {
        "id": "portraits",
        "en": "Portraits & Live Stage",
        "fr": "Portraits & Scène",
    },
    "04_Urun_StillLife_Reklam": {
        "id": "product",
        "en": "Commercial & Product",
        "fr": "Commercial & Produit",
    },
    "05_Doga_Sehir_Belgesel_FineArt": {
        "id": "documentary",
        "en": "Documentary & Fine Art",
        "fr": "Documentaire & Fine Art",
    },
}


def detect_collection(cat_id: str, src_folder: str, orig_path: str, note: str, fname: str) -> tuple[str, str, str]:
    """Return (collection_slug, collection_en, collection_fr)."""
    hay = f"{src_folder} {orig_path} {note} {fname}".lower()

    if cat_id == "fashion":
        if "afffair" in hay:
            return ("afffair-menswear", "AFFFAIR Menswear", "AFFFAIR Mode Masculine")
        if "temper" in hay:
            return ("temper-denim", "TEMPER Denim Campaign", "Campagne Denim TEMPER")
        if "relactive" in hay or "bridal" in hay or "gelinlik" in hay or "umut select" in hay:
            return ("bridal-couture", "Palace Bridal Couture", "Haute Couture Mariage")
        if "chengis" in hay:
            return ("chengis-khan-avant-garde", "Avant-Garde Studio", "Studio Avant-Garde")
        if "murat aytulum" in hay or "runway" in hay:
            return ("fashion-week-runway", "Fashion Week Runway", "Défilé Fashion Week")
        if "jakamen" in hay or "torres" in hay or "menswear" in hay or "tuxedo" in hay or "suit" in hay:
            return ("menswear-campaigns", "Luxury Menswear", "Mode Masculine Luxe")
        return ("editorial-campaigns", "Fashion Editorials", "Éditoriaux Mode")

    if cat_id == "architecture":
        if "litore" in hay or ("high resulotion" in hay and "8s7a4" in hay):
            return ("litore-luxury-resort", "Litore Luxury Resort", "Complexe Litore Luxe")
        if "telatiye" in hay:
            return ("telatiye-resort", "Telatiye Mediterranean Resort", "Complexe Telatiye")
        if "bliss life" in hay:
            return ("bliss-life-spa", "Bliss Life Spa & Wellness", "Spa & Bien-être Bliss Life")
        if "kahya" in hay:
            return ("kahya-resort", "Kahya Resort Hospitality", "Hôtellerie Kahya Resort")
        if "whitehurn" in hay:
            return ("residential-real-estate", "Luxury Real Estate", "Immobilier de Prestige")
        if "budape" in hay or "fas" in hay or "mosque" in hay or "church" in hay or "cathedral" in hay or "haydarpasa" in hay or "mardin" in hay:
            return ("heritage-architecture", "Heritage & Landmarks", "Patrimoine & Architecture")
        return ("architectural-spaces", "Architectural Spaces", "Espaces Architecturaux")

    if cat_id == "portraits":
        if "sezen" in hay:
            return ("sezen-aksu-live", "Sezen Aksu Live in Concert", "Sezen Aksu en Concert")
        if "ayna" in hay or "zorlu" in hay or "stage" in hay or "concert" in hay:
            return ("live-stage-music", "Live Stage & Music", "Scène & Concerts")
        if "boxer" in hay or "sparring" in hay:
            return ("athletic-studio", "Athletic Studio Portraits", "Portraits Sportifs Studio")
        return ("editorial-portraits", "Editorial & Artist Portraits", "Portraits Éditoriaux & Artistes")

    if cat_id == "product":
        if "fresh" in hay or "kagıt" in hay or "kagit" in hay or "monodry" in hay:
            return ("packaging-packshots", "Commercial Packshots", "Packshots Commerciaux")
        if "makarna" in hay or "kahve" in hay or "wine" in hay or "visky" in hay or "cocktail" in hay or "greenstuff" in hay or "dining" in hay:
            return ("culinary-beverage", "Culinary & Beverage Still Life", "Nature Morte Culinaire")
        return ("luxury-still-life", "Luxury Product & Details", "Produits de Luxe & Détails")

    # documentary
    if "2018_08_05" in hay or "2018_08_19" in hay or "nomad" in hay or "anatolia" in hay or "nemrut" in hay or "mardin" in hay or "diyarbak" in hay:
        return ("nomad-anatolia", "Nomad — Anatolia Documentary", "Nomade — Documentaire Anatolie")
    if "istanbul" in hay or "bosphorus" in hay or "galata" in hay or "maiden" in hay or "ham rawlar" in hay:
        return ("istanbul-bosphorus", "Istanbul & Bosphorus", "Istanbul & Bosphore")
    if "fas" in hay:
        return ("morocco-visual-essay", "Morocco Visual Essay", "Essai Visuel Maroc")
    return ("fine-art-landscapes", "Fine Art & Landscapes", "Fine Art & Paysages")


def slugify(text: str) -> str:
    s = text.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:64] or "photo"


def convert_one(row: dict, idx: int) -> dict | None:
    rel = row["Dosya"].strip()
    src = SRC_DIR / rel
    if not src.exists():
        print(f"MISSING: {src}", file=sys.stderr)
        return None

    cat_info = CATEGORY_MAP[row["Kategori"].strip()]
    cat_id = cat_info["id"]
    score = int(row["Puan"].strip())
    is_hero = score >= 10
    is_raw = row["Tip"].strip().upper() == "RAW"
    note = row["Kreatif_Not"].strip()
    src_folder = row["Kaynak_Klasor"].strip()
    orig_path = row["Orijinal_Yol"].strip()

    col_slug, col_en, col_fr = detect_collection(cat_id, src_folder, orig_path, note, src.name)

    stem = f"{idx:03d}-{cat_id}-{slugify(src.stem)}"
    out_jpg = JPG_DIR / f"{stem}.jpg"
    out_jpg.parent.mkdir(parents=True, exist_ok=True)

    # Convert with macOS sips: decodes CR2 RAW + TIF + JPG, applies ColorSync sRGB, caps max edge at 2000px
    cmd = [
        "sips",
        "-s", "format", "jpeg",
        "-s", "formatOptions", "90",
        "--matchTo", "/System/Library/ColorSync/Profiles/sRGB Profile.icc",
        "-Z", "2000",
        str(src),
        "--out", str(out_jpg),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not out_jpg.exists():
        # Retry without --matchTo in case grayscale/CMYK profile complains
        cmd2 = [
            "sips",
            "-s", "format", "jpeg",
            "-s", "formatOptions", "90",
            "-Z", "2000",
            str(src),
            "--out", str(out_jpg),
        ]
        res2 = subprocess.run(cmd2, capture_output=True, text=True)
        if res2.returncode != 0 or not out_jpg.exists():
            print(f"FAILED: {src} -> {res.stderr.strip()} | {res2.stderr.strip()}", file=sys.stderr)
            return None

    return {
        "id": stem,
        "cat": cat_id,
        "cat_en": cat_info["en"],
        "cat_fr": cat_info["fr"],
        "collection": col_slug,
        "collection_en": col_en,
        "collection_fr": col_fr,
        "score": score,
        "hero": is_hero,
        "source_type": "RAW" if is_raw else "FINAL",
        "alt": note,
        "jpg": f"{stem}.jpg",
        "full": f"/media/portfolio/full/{stem}.webp",
        "thumb": f"/media/portfolio/thumb/{stem}.webp",
    }


def main() -> None:
    STAGE_DIR.mkdir(parents=True, exist_ok=True)
    JPG_DIR.mkdir(parents=True, exist_ok=True)

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    print(f"Loaded {len(rows)} rows from {CSV_PATH}")

    # Sort HERO (10) first, then PRO (9), preserving clean order
    rows.sort(key=lambda r: (-int(r["Puan"].strip()), r["Kategori"].strip(), r["Dosya"].strip()))

    items = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(convert_one, row, i + 1): i + 1 for i, row in enumerate(rows)}
        done = 0
        for fut in as_completed(futs):
            res = fut.result()
            done += 1
            if res:
                items.append(res)
            if done % 40 == 0 or done == len(rows):
                print(f"Converted {done}/{len(rows)}...")

    items.sort(key=lambda x: x["id"])

    # Summary stats
    by_cat = {}
    by_col = {}
    for it in items:
        by_cat[it["cat"]] = by_cat.get(it["cat"], 0) + 1
        by_col[it["collection"]] = by_col.get(it["collection"], 0) + 1

    manifest = {
        "total": len(items),
        "hero_count": sum(1 for x in items if x["hero"]),
        "categories": list(CATEGORY_MAP.values()),
        "counts_by_category": by_cat,
        "counts_by_collection": dict(sorted(by_col.items(), key=lambda kv: -kv[1])),
        "items": items,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"DONE: {len(items)}/{len(rows)} converted -> {MANIFEST_PATH}")
    print("Categories:", json.dumps(by_cat, indent=2))
    print("Collections:", json.dumps(manifest["counts_by_collection"], indent=2))


if __name__ == "__main__":
    main()
