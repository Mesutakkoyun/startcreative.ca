#!/usr/bin/env python3
"""
Safely wires portfolio_ops.py into /opt/youtube-agent/nl_actions.py and business_bible.md,
creates /srv/startcreative-media/inbox/<category> drop folders, verifies Python syntax,
and ensures Coolify's local_persistent_volumes mounts /srv/startcreative-media to /usr/share/nginx/html/media.
"""

import py_compile
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

AGENT_DIR = Path("/opt/youtube-agent")
NL_ACTIONS = AGENT_DIR / "nl_actions.py"
BIZ_BIBLE = AGENT_DIR / "business_bible.md"

TOOLS_BLOCK = '''
    def get_portfolio_overview_tool() -> str:
        """startcreative.ca portfolyo galerisi (284+ fotograf, 7 film, 8 kampanya), /srv/startcreative-media/inbox bekleyen dosyalari ve SEO blog durumunu raporlar."""
        import portfolio_ops
        return portfolio_ops.get_portfolio_overview()

    def add_last_photo_to_portfolio_tool(
        category: str = "fashion",
        collection: str = "",
        caption: str = "",
        hero: bool = True,
    ) -> str:
        """Kullanicinin Telegram'dan gonderdigi son orijinal fotografi WebP (full+thumb) olarak optimize edip dogrudan startcreative.ca/projects/ canli galerisine ekler.
        - category: fashion, architecture, portraits, product veya documentary
        - collection: Kampanya veya seri adi (ornek: 'Ottawa Boutique Hotel' veya 'AFFFAIR Menswear')
        - caption: SEO uyumlu Ingilizce gorsel aciklamasi (alt text)
        - hero: True ise 10/10 HERO seckisine de eklenir.
        """
        import portfolio_ops
        media_info = media_publisher._resolve_raw_media()
        if not media_info or media_info.get("kind") != "image":
            return "Once bana bir fotograf gonder veya /srv/startcreative-media/inbox/ klasorune yukle."
        entry = portfolio_ops.ingest_image_file(
            Path(media_info["path"]),
            category=category,
            collection=collection,
            caption=caption,
            hero=hero,
        )
        return (
            f"Fotograf WebP olarak optimize edilip canli portfolyoya eklendi!\\n"
            f"- Kategori: {entry['cat_en']} | Seri: {entry['collection_en']}\\n"
            f"- URL: https://startcreative.ca{entry['full']}\\n"
            f"- Galeri: https://startcreative.ca/projects/?cat={entry['cat']}"
        )

    def scan_portfolio_inbox_tool() -> str:
        """/srv/startcreative-media/inbox/ altindaki (fashion, architecture, portraits, product, documentary) tum yeni fotograflari otomatik WebP'ye cevirip canli siteye (startcreative.ca/projects/) yayinlar."""
        import portfolio_ops
        return portfolio_ops.scan_portfolio_inbox()

    def publish_seo_blog_post_tool(
        title: str,
        slug: str = "",
        category: str = "Production Journal",
        excerpt: str = "",
        body_html: str = "",
        cover_url: str = "",
        meta_description: str = "",
    ) -> str:
        """startcreative.ca/blog/ icin yeni bir SEO uyumlu HTML blog yazisi yayinlar (Article JSON-LD + OpenGraph dahil, aninda canli olur).
        - title: SEO odakli makale basligi
        - slug: URL slug (bos birakilirsa basliktan uretilir)
        - category: Ornek 'Pricing & Strategy', 'Hospitality & Architecture', 'Fashion & Film', 'Commercial & B2B'
        - excerpt: Blog kartinda gorunecek kisa ozet
        - body_html: Makale govdesi (<h2>, <p>, <ul>, <figure> HTML etiketleriyle)
        - cover_url: Ornek '/media/portfolio/full/...' (portfolyodan gercek WebP gorsel)
        """
        import portfolio_ops
        return portfolio_ops.publish_seo_blog_post(
            title=title,
            slug=slug,
            category=category,
            excerpt=excerpt,
            body_html=body_html,
            cover_url=cover_url,
            meta_description=meta_description,
        )
'''

BIBLE_ADDITION = """
## 3. STARTCREATIVE.CA CANLI PORTFOLYO, FOTOGRAF KLASORU & SEO BLOG OTOMASYONU
- **Kalici Medya Klasoru:** `/srv/startcreative-media/` (Coolify Nginx konteynerine `/media/` olarak baglidir; degisiklikler redeploy gerekmeden 1 saniyede canliya gecer).
  - `/srv/startcreative-media/portfolio/` — 284+ WebP fotograf (`full/` + `thumb/`), 7 film ve `portfolio.json` katalogu.
  - `/srv/startcreative-media/inbox/<kategori>/` — Kullanici yeni fotograflari buraya attiginda `scan_portfolio_inbox_tool` ile hepsini otomatik WebP yapip siteye ekle (`fashion`, `architecture`, `portraits`, `product`, `documentary`).
  - `/srv/startcreative-media/blog/` — `publish_seo_blog_post_tool` ile yeni SEO blog yazilari (Ottawa/Gatineau/Montreal/Toronto odakli) yayinlayabilirsin; otomatik olarak `startcreative.ca/blog/` listesinde gorunur.
- Kullanici Telegram'dan bir fotograf atip "portfolyoya ekle / siteye koy" dediginde hemen `add_last_photo_to_portfolio_tool` calistir; "blog yaz / SEO yazisi yayinla" dediginde portfolyodaki gercek bir gorseli kapak secip `publish_seo_blog_post_tool` ile yayinla!
"""


def patch_nl_actions() -> None:
    text = NL_ACTIONS.read_text(encoding="utf-8")
    if "get_portfolio_overview_tool" in text:
        print("nl_actions.py already patched.")
        return

    backup = AGENT_DIR / "backup" / "nl_actions.py.pre_portfolio.bak"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(NL_ACTIONS, backup)

    anchor = "    tools = [\n"
    if anchor not in text:
        raise RuntimeError("Could not find 'tools = [' anchor in nl_actions.py")
    text = text.replace(anchor, TOOLS_BLOCK + "\n" + anchor, 1)

    list_anchor = "        update_lead_status_tool,\n    ]"
    if list_anchor not in text:
        raise RuntimeError("Could not find 'update_lead_status_tool,' anchor in nl_actions.py")
    text = text.replace(
        list_anchor,
        "        update_lead_status_tool,\n"
        "        get_portfolio_overview_tool,\n"
        "        add_last_photo_to_portfolio_tool,\n"
        "        scan_portfolio_inbox_tool,\n"
        "        publish_seo_blog_post_tool,\n"
        "    ]",
        1,
    )
    NL_ACTIONS.write_text(text, encoding="utf-8")
    py_compile.compile(str(NL_ACTIONS), doraise=True)
    py_compile.compile(str(AGENT_DIR / "portfolio_ops.py"), doraise=True)
    print("Patched and compiled nl_actions.py + portfolio_ops.py successfully.")


def patch_business_bible() -> None:
    text = BIZ_BIBLE.read_text(encoding="utf-8")
    if "STARTCREATIVE.CA CANLI PORTFOLYO" in text:
        print("business_bible.md already updated.")
        return
    BIZ_BIBLE.write_text(text.rstrip() + "\n" + BIBLE_ADDITION, encoding="utf-8")
    print("Updated business_bible.md.")


def ensure_coolify_mount() -> None:
    check_sql = (
        "SELECT id FROM local_persistent_volumes "
        "WHERE resource_type='App\\\\Models\\\\Application' AND resource_id=1 "
        "AND mount_path='/usr/share/nginx/html/media';"
    )
    res = subprocess.run(
        ["docker", "exec", "coolify-db", "psql", "-U", "coolify", "-d", "coolify", "-tAc", check_sql],
        capture_output=True, text=True, check=True,
    )
    if res.stdout.strip():
        print(f"Coolify persistent mount already exists (id={res.stdout.strip()}).")
        return

    uuid = secrets.token_hex(12)
    insert_sql = (
        "INSERT INTO local_persistent_volumes "
        "(name, mount_path, host_path, resource_type, resource_id, created_at, updated_at, is_preview_suffix_enabled, uuid, ignores_compose_driver_options) "
        f"VALUES ('kyirt0gpxgflbqfkouat4anm-media', '/usr/share/nginx/html/media', '/srv/startcreative-media', "
        f"'App\\\\Models\\\\Application', 1, NOW(), NOW(), false, '{uuid}', false);"
    )
    subprocess.run(
        ["docker", "exec", "coolify-db", "psql", "-U", "coolify", "-d", "coolify", "-c", insert_sql],
        check=True,
    )
    print("Registered Coolify persistent bind mount: /srv/startcreative-media -> /usr/share/nginx/html/media")


def main() -> None:
    patch_nl_actions()
    patch_business_bible()
    ensure_coolify_mount()

    # Initialize directories and print overview via agent venv
    out = subprocess.check_output(
        ["/opt/youtube-agent/venv/bin/python", "-c", "import sys; sys.path.insert(0,'/opt/youtube-agent'); import portfolio_ops; print(portfolio_ops.get_portfolio_overview())"],
        text=True,
    )
    print(out)


if __name__ == "__main__":
    main()
