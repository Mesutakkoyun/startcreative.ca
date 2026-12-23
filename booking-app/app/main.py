"""Start Creative booking app.

Public page: clients pick a service, length, date and start time and send a
booking request. Requests are saved as "pending" and Arthur is notified.
Admin panel (Turkish): confirm / decline / cancel requests, block days,
calendar feed (.ics) for confirmed bookings.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import smtplib
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import auth, cms

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("booking")


def env(name, default=""):
    return os.environ.get(name, default).strip()


BASE = env("BASE_PATH", "").rstrip("/")
if BASE and not BASE.startswith("/"):
    BASE = "/" + BASE
PUBLIC_URL = env("PUBLIC_URL", "http://localhost:8000").rstrip("/")
TZ = ZoneInfo(env("TIMEZONE", "America/Toronto"))
ADMIN_USERNAME = env("ADMIN_USERNAME")
ADMIN_PASSWORD = env("ADMIN_PASSWORD")
# no guessable fallback: without a configured secret, sessions simply end at restart
SESSION_SECRET = env("SESSION_SECRET") or secrets.token_hex(32)
SESSION_HOURS = 12
TOTP_OFF = env("TOTP_DISABLE") in ("1", "true", "yes")  # way back in if the phone is lost
MAX_BODY = 32 * 1024  # bytes; the largest real public form is a booking with 2000 characters of notes
MAX_ADMIN_JSON = 1024 * 1024  # 1 MB for authenticated admin blog/config edits
MAX_UPLOAD_BODY = 60 * 1024 * 1024  # 60 MB for authenticated multi-photo uploads
DATA_DIR = env("DATA_DIR", "/data")
DB_PATH = os.path.join(DATA_DIR, "booking.db")

# Working days: 0=Mon ... 6=Sun
WORK_DAYS = {int(x) for x in env("WORK_DAYS", "0,1,2,3,4,5").split(",") if x.strip() != ""}
WORK_START = int(env("WORK_START", "9") or 9)    # first start hour
WORK_END = int(env("WORK_END", "19") or 19)      # booking must end by this hour
MIN_NOTICE_HOURS = int(env("MIN_NOTICE_HOURS", "24") or 24)
MAX_DAYS_AHEAD = int(env("MAX_DAYS_AHEAD", "120") or 120)

# Notifications (any that are set are used)
NTFY_SERVER = env("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
NTFY_TOPIC = env("NTFY_TOPIC")
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")
SMTP_HOST = env("SMTP_HOST")
SMTP_PORT = int(env("SMTP_PORT", "587") or 587)
SMTP_USER = env("SMTP_USER")
SMTP_PASS = env("SMTP_PASS")
SMTP_FROM = env("SMTP_FROM")
NOTIFY_EMAIL = env("NOTIFY_EMAIL")

SERVICES = [
    ("photo", "Photography", "Photographie"),
    ("video", "Videography", "Vidéographie"),
    ("production", "Full production", "Production complète"),
    ("other", "Other", "Autre"),
]
LENGTHS = [  # (hours, en, fr)
    (1, "1 hour", "1 heure"),
    (2, "2 hours", "2 heures"),
    (4, "Half day (4 h)", "Demi-journée (4 h)"),
    (8, "Full day (8 h)", "Journée complète (8 h)"),
]
CITIES = ["Ottawa", "Gatineau", "Montréal", "Toronto", "Other / Autre"]
SERVICE_KEYS = {s[0]: s for s in SERVICES}
LENGTH_KEYS = {l[0]: l for l in LENGTHS}
ACTIVE = ("pending", "confirmed")
EMAIL_RE = re.compile(r"[^\s@<>,;\"]+@[^\s@<>,;\"]+\.[^\s@<>,;\"]+")

# ---------------- database ----------------


@contextmanager
def connect():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with connect() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS bookings(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              created_at TEXT NOT NULL,
              service TEXT NOT NULL,
              hours INTEGER NOT NULL,
              day TEXT NOT NULL,
              start INTEGER NOT NULL,
              city TEXT, name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT,
              notes TEXT, lang TEXT,
              status TEXT NOT NULL DEFAULT 'pending',
              admin_note TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_day ON bookings(day);
            CREATE TABLE IF NOT EXISTS blocked(day TEXT PRIMARY KEY, note TEXT);
            CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
            """
        )


# ---------------- availability ----------------


def now_local():
    return datetime.now(TZ)


def parse_day(s):
    try:
        return date.fromisoformat(s)
    except Exception:
        return None


def day_bookings(c, d):
    return c.execute(
        "SELECT start, hours FROM bookings WHERE day=? AND status IN ('pending','confirmed')",
        (d.isoformat(),),
    ).fetchall()


def free_starts(c, d, hours):
    """Start hours on day d where a booking of `hours` fits."""
    today = now_local().date()
    if d < today or d > today + timedelta(days=MAX_DAYS_AHEAD):
        return []
    if d.weekday() not in WORK_DAYS:
        return []
    if c.execute("SELECT 1 FROM blocked WHERE day=?", (d.isoformat(),)).fetchone():
        return []
    taken = [(r["start"], r["start"] + r["hours"]) for r in day_bookings(c, d)]
    earliest = now_local() + timedelta(hours=MIN_NOTICE_HOURS)
    out = []
    for h in range(WORK_START, WORK_END - hours + 1):
        start_dt = datetime(d.year, d.month, d.day, h, tzinfo=TZ)
        if start_dt < earliest:
            continue
        if any(h < e and h + hours > s for s, e in taken):
            continue
        out.append(h)
    return out


# ---------------- notifications ----------------


def get_setting(k, default=""):
    try:
        with connect() as c:
            r = c.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
            return r["v"] if r else default
    except Exception:
        return default


def set_setting(k, v):
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO settings(k,v) VALUES(?,?)", (k, v))


def tg_chat_id():
    return TELEGRAM_CHAT_ID or get_setting("telegram_chat_id")


def _ntfy(title, text, click):
    req = urllib.request.Request(
        f"{NTFY_SERVER}/{urllib.parse.quote(NTFY_TOPIC)}",
        data=text.encode(),
        headers={"Title": title.encode("ascii", "ignore").decode() or "Booking", "Click": click, "Tags": "calendar"},
    )
    urllib.request.urlopen(req, timeout=10).read()


def _telegram(text):
    data = urllib.parse.urlencode({"chat_id": tg_chat_id(), "text": text}).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage", data=data, timeout=10
    ).read()


def _email(subject, text, reply_to):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM or SMTP_USER
    msg["To"] = NOTIFY_EMAIL
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
        s.starttls()
        if SMTP_USER:
            s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)


def notify(b):
    svc = SERVICE_KEYS.get(b["service"], ("", b["service"], ""))[1]
    when = f'{b["day"]} {b["start"]:02d}:00–{b["start"] + b["hours"]:02d}:00'
    title = f"New booking request: {svc}"
    text = (
        f"{svc}, {b['hours']} h\n{when} ({b['city']})\n"
        f"{b['name']} | {b['email']} | {b['phone'] or '-'}\n"
        f"{(b['notes'] or '').strip()[:500]}\n\nPanel: {PUBLIC_URL}/admin"
    )
    send_all(title, text, b.get("email"))


def channels():
    return [n for n, ok in (("ntfy", NTFY_TOPIC), ("Telegram", TELEGRAM_BOT_TOKEN and tg_chat_id()),
                            ("e-posta", SMTP_HOST and NOTIFY_EMAIL)) if ok]


def send_all(title, text, reply_to=None, wait=False):
    results = {}
    jobs = []
    if NTFY_TOPIC:
        jobs.append(("ntfy", lambda: _ntfy(title, text, f"{PUBLIC_URL}/admin")))
    if TELEGRAM_BOT_TOKEN and tg_chat_id():
        jobs.append(("Telegram", lambda: _telegram(f"{title}\n{text}")))
    if SMTP_HOST and NOTIFY_EMAIL:
        jobs.append(("e-posta", lambda: _email(f"[Booking] {title}", text, reply_to)))

    def run():
        for name, fn in jobs:
            try:
                fn()
                results[name] = "gönderildi"
                log.info("notified via %s", name)
            except Exception as e:  # never break the booking because of a notification
                results[name] = "hata"
                log.warning("notify %s failed: %s", name, e)

    if wait:
        run()
        return results
    threading.Thread(target=run, daemon=True).start()
    return results


# ---------------- app ----------------

@asynccontextmanager
async def lifespan(_):
    init_db()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="scbook",
    max_age=SESSION_HOURS * 3600,
    https_only=PUBLIC_URL.startswith("https"),
    same_site="lax",
)


class StripBasePath:
    """Serve under BASE_PATH whether or not the proxy strips the prefix."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if BASE and scope["type"] in ("http", "websocket"):
            p = scope.get("path", "")
            if p == BASE or p.startswith(BASE + "/"):
                scope = dict(scope)
                scope["path"] = p[len(BASE):] or "/"
                scope["raw_path"] = scope["path"].encode()
        await self.inner(scope, receive, send)


SECURITY = [(k.encode(), v.encode()) for k, v in {
    "x-frame-options": "DENY",
    "x-content-type-options": "nosniff",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "cross-origin-opener-policy": "same-origin",
    "strict-transport-security": "max-age=31536000; includeSubDomains",
}.items()]


def csp(nonce, admin=False):
    """Only this answer's own <script> and <style> blocks may run. The admin page also keeps its small style="" bits."""
    return (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}' https://fonts.googleapis.com; "
        + ("style-src-attr 'unsafe-inline'; " if admin else "")
        + "font-src https://fonts.gstatic.com; img-src 'self' data: blob: https://i.ytimg.com; connect-src 'self'; "
        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'").encode()


def other_host(scope):
    """True when the page was asked for under www. or the server's temporary address instead of the real one."""
    host = dict(scope["headers"]).get(b"host", b"").decode("latin-1").lower().split(":")[0]
    return PUBLIC_URL.startswith("https://") and (host.startswith("www.") or host.endswith(".sslip.io"))


class Guard:
    """Refuse oversized bodies before anything parses them, and add security headers to every answer."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        rel = scope.get("path", "").removeprefix(BASE)
        private = rel.startswith(("/admin", "/calendar.ics"))
        nonce = secrets.token_urlsafe(18)
        scope = {**scope, "csp_nonce": nonce}
        headers = [*SECURITY, (b"content-security-policy", csp(nonce, admin=rel.rstrip("/") == "/admin"))]

        async def out(m):
            if m["type"] == "http.response.start":
                m = {**m, "headers": [*m.get("headers", []), *headers, *([(b"cache-control", b"no-store")] if private else [])]}
            await send(m)

        if scope["method"] in ("GET", "HEAD") and other_host(scope):
            q = scope.get("query_string", b"").decode("latin-1")
            to = PUBLIC_URL + urllib.parse.quote(rel or "/") + (f"?{q}" if q else "")
            return await RedirectResponse(to, 308)(scope, receive, out)

        if scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            if rel == "/admin/api/photos/upload":
                cl = dict(scope["headers"]).get(b"content-length", b"0")
                if cl and cl.isdigit() and int(cl) > MAX_UPLOAD_BODY:
                    return await JSONResponse({"error": "Dosyalar çok büyük (en fazla 60 MB)."}, 413)(scope, receive, out)
                seen = 0

                async def limited_receive():
                    nonlocal seen
                    m = await receive()
                    if m["type"] == "http.request":
                        seen += len(m.get("body", b""))
                        if seen > MAX_UPLOAD_BODY:
                            raise ValueError("upload_too_large")
                    return m

                try:
                    return await self.inner(scope, limited_receive, out)
                except ValueError as e:
                    if str(e) == "upload_too_large":
                        return await JSONResponse({"error": "Dosyalar çok büyük (en fazla 60 MB)."}, 413)(scope, receive, out)
                    raise

            limit = MAX_ADMIN_JSON if rel.startswith("/admin/api/") else MAX_BODY
            length = dict(scope["headers"]).get(b"content-length", b"0")
            too_big = not length.isdigit() or int(length) > limit
            body = b""
            while not too_big:
                m = await receive()
                if m["type"] == "http.disconnect":
                    return
                body += m.get("body", b"")
                too_big = len(body) > limit
                if not m.get("more_body"):
                    break
            if too_big:
                return await JSONResponse({"error": "too large"}, 413)(scope, receive, out)
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}

            return await self.inner(scope, replay, out)

        await self.inner(scope, receive, out)


asgi = Guard(StripBasePath(app))
_rate = {}
logins = auth.LoginGuard()


def u(path):
    return f"{BASE}{path}"


def recent(store, ip, seconds):
    """Times this address was seen lately. Forgets everyone else's old entries, so the list cannot grow for ever."""
    now = time.time()
    if len(store) > 1000:
        for k in [k for k, v in store.items() if not v or now - v[-1] > seconds]:
            store.pop(k, None)
    return [t for t in store.get(ip, []) if now - t < seconds]


def client_ip(req):
    # Behind Traefik, the proxy appends the real client IP on the right; taking [-1] prevents XFF spoof bypass
    xff = req.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if parts:
        return parts[-1]
    return req.client.host if req.client else ""


def _allowed_origin(req: Request) -> bool:
    origin = (req.headers.get("origin") or "").strip()
    if not origin:
        return True
    try:
        pub = urllib.parse.urlparse(PUBLIC_URL)
        got = urllib.parse.urlparse(origin)
        # the site also answers on www., so a visitor may book from either address
        bare = lambda host: host.lower().removeprefix("www.")
        return got.scheme == pub.scheme and bare(got.netloc) == bare(pub.netloc)
    except Exception:
        return False


def csrf_token(req: Request) -> str:
    tok = req.session.get("csrf")
    if not tok:
        tok = secrets.token_hex(32)
        req.session["csrf"] = tok
    return tok


def check_csrf(req: Request, token: str) -> bool:
    if not _allowed_origin(req):
        return False
    expected = str(req.session.get("csrf") or "")
    return bool(expected and token and hmac.compare_digest(expected.encode(), token.encode()))


def render(req, name, **ctx):
    ctx.update(request=req, u=u, base=BASE, nonce=req.scope.get("csp_nonce", ""))
    return templates.TemplateResponse(req, name, ctx)


@app.get("/healthz")
def healthz():
    return PlainTextResponse("ok")


@app.get("/", response_class=HTMLResponse)
def book_page(req: Request):
    return render(
        req, "book.html",
        services=SERVICES, lengths=LENGTHS, cities=CITIES,
        max_days=MAX_DAYS_AHEAD, ts=int(time.time()),
    )


@app.get("/api/month")
def api_month(month: str, hours: int = 1):
    """Availability for each day of a month: open / full / closed."""
    try:
        y, m = (int(x) for x in month.split("-"))
        first = date(y, m, 1)
        if not 2000 <= y <= 2100:
            raise ValueError
    except Exception:
        return JSONResponse({"error": "bad month"}, 400)
    hours = hours if hours in LENGTH_KEYS else 1
    out = {}
    with connect() as c:
        d = first
        while d.month == m:
            today = now_local().date()
            if d < today or d > today + timedelta(days=MAX_DAYS_AHEAD) or d.weekday() not in WORK_DAYS \
                    or c.execute("SELECT 1 FROM blocked WHERE day=?", (d.isoformat(),)).fetchone():
                out[d.isoformat()] = "closed"
            else:
                out[d.isoformat()] = "open" if free_starts(c, d, hours) else "full"
            d += timedelta(days=1)
    return {"days": out}


@app.get("/api/slots")
def api_slots(day: str, hours: int = 1):
    d = parse_day(day)
    if not d or hours not in LENGTH_KEYS:
        return JSONResponse({"error": "bad request"}, 400)
    with connect() as c:
        return {"slots": free_starts(c, d, hours)}


@app.post("/api/book")
async def api_book(req: Request):
    if not _allowed_origin(req):
        return JSONResponse({"error": "forbidden"}, 403)
    try:
        f = await req.json()
    except Exception:
        return JSONResponse({"error": "bad"}, 400)
    if not isinstance(f, dict):
        return JSONResponse({"error": "bad"}, 400)
    # spam guards: honeypot field, bounded form-age check, per-IP rate limit
    if str(f.get("website") or "").strip():
        return {"ok": True}
    try:
        age = time.time() - int(f.get("ts", 0))
        if age < 4 or age > 86400:
            return JSONResponse({"error": "slow"}, 400)
    except Exception:
        return JSONResponse({"error": "slow"}, 400)
    ip = client_ip(req)
    hits = recent(_rate, ip, 3600)
    if len(hits) >= 5:
        return JSONResponse({"error": "rate"}, 429)
    _rate[ip] = hits + [time.time()]

    def s(k, n=200):
        v = str(f.get(k) or "")
        # one-line fields must stay on one line: a line break in the email address used to stop the notification
        v = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", v) if k == "notes" else re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", v)
        return v.strip()[:n]

    service, name, email, phone, notes = s("service", 20), s("name", 120), s("email", 200), s("phone", 40), s("notes", 2000)
    city, lang = s("city", 60), ("fr" if s("lang", 2) == "fr" else "en")
    try:
        hours, start = int(f.get("hours")), int(f.get("start"))
    except Exception:
        return JSONResponse({"error": "missing"}, 400)
    d = parse_day(s("day", 10))
    if service not in SERVICE_KEYS or hours not in LENGTH_KEYS or not d or not name or not EMAIL_RE.fullmatch(email):
        return JSONResponse({"error": "missing"}, 400)
    if city not in CITIES:
        city = CITIES[0]
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if start not in free_starts(c, d, hours):
            return JSONResponse({"error": "taken"}, 409)
        cur = c.execute(
            "INSERT INTO bookings(created_at,service,hours,day,start,city,name,email,phone,notes,lang) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (now_local().isoformat(timespec="seconds"), service, hours, d.isoformat(), start,
             city, name, email, phone, notes, lang),
        )
        b = dict(c.execute("SELECT * FROM bookings WHERE id=?", (cur.lastrowid,)).fetchone())
    notify(b)
    return {"ok": True}


# ---------------- admin ----------------


def session_epoch():
    return get_setting("session_epoch", "0")


def is_admin(req):
    # the epoch changes at logout, so a copied cookie stops working too
    return bool(req.session.get("admin")) and req.session.get("epoch") == session_epoch()


def totp_secret():
    return "" if TOTP_OFF else get_setting("totp_secret")


def use_code(secret, code):
    step = auth.check_code(secret, code, int(get_setting("totp_last", "0") or 0))
    if step:
        set_setting("totp_last", str(step))
    return bool(step)


LOGIN_ERRORS = {"1": "Giriş bilgileri yanlış.", "2": "Çok fazla deneme. 15 dakika sonra tekrar dene."}


@app.get("/admin/login", response_class=HTMLResponse)
def login_page(req: Request, err: str = ""):
    return render(
        req, "login.html",
        err=LOGIN_ERRORS.get(err, ""),
        no_password=not (ADMIN_USERNAME and ADMIN_PASSWORD),
        totp=bool(totp_secret()),
        csrf=csrf_token(req),
    )


@app.post("/admin/login")
async def login(req: Request, username: str = Form(""), password: str = Form(""), code: str = Form(""), csrf: str = Form("")):
    ip = client_ip(req)
    if not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login?err=1"), 303)
    if logins.blocked(ip):
        log.warning("admin login refused, too many attempts from %s", ip)
        return RedirectResponse(u("/admin/login?err=2"), 303)
    u_ok = bool(ADMIN_USERNAME) and hmac.compare_digest(username.strip().encode(), ADMIN_USERNAME.encode())
    p_ok = bool(ADMIN_PASSWORD) and hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode())
    ok = u_ok and p_ok
    secret = totp_secret()
    if ok and secret:
        ok = use_code(secret, code)
    if ok:
        logins.succeeded(ip)
        log.info("admin login ok from %s", ip)
        req.session.clear()
        req.session["admin"] = True
        req.session["user"] = ADMIN_USERNAME
        req.session["epoch"] = session_epoch()
        req.session["csrf"] = secrets.token_hex(32)
        return RedirectResponse(u("/admin"), 303)
    log.warning("admin login failed from %s", ip)
    if logins.failed(ip):
        send_all("Admin login blocked", f"{ip} adresinden {auth.MAX_FAILS} yanlış giriş denemesi. 15 dakika kilitlendi.\n"
                                        f"Sen değilsen şifreni değiştir.\nPanel: {PUBLIC_URL}/admin")
    await asyncio.sleep(1)
    return RedirectResponse(u("/admin/login?err=1"), 303)


@app.post("/admin/logout")
def logout(req: Request, csrf: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    set_setting("session_epoch", secrets.token_hex(8))
    req.session.clear()
    return RedirectResponse(u("/admin/login"), 303)


TWOFA_MSG = {"on": "İki adımlı giriş açıldı.", "off": "İki adımlı giriş kapatıldı.", "bad": "Kod tutmadı. Uygulamadaki yeni kodu dene."}


@app.get("/admin/2fa", response_class=HTMLResponse)
def twofa(req: Request, m: str = ""):
    if not is_admin(req):
        return RedirectResponse(u("/admin/login"), 303)
    enabled = bool(totp_secret())
    pending = "" if enabled else req.session.get("totp_new", "")
    return render(req, "twofa.html", enabled=enabled, secret=pending, msg=TWOFA_MSG.get(m, ""), csrf=csrf_token(req),
                  link=auth.otpauth_url(pending, "booking") if pending else "")


@app.post("/admin/2fa/start")
def twofa_start(req: Request, csrf: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    if not totp_secret():
        req.session["totp_new"] = auth.new_secret()
    return RedirectResponse(u("/admin/2fa"), 303)


@app.post("/admin/2fa/confirm")
def twofa_confirm(req: Request, csrf: str = Form(""), code: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    new = req.session.get("totp_new", "")
    if totp_secret() or not new or not use_code(new, code):
        return RedirectResponse(u("/admin/2fa?m=bad"), 303)
    set_setting("totp_secret", new)
    req.session.pop("totp_new", None)
    log.info("two-step login turned on")
    return RedirectResponse(u("/admin/2fa?m=on"), 303)


@app.post("/admin/2fa/disable")
def twofa_disable(req: Request, csrf: str = Form(""), code: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    if not totp_secret() or not use_code(totp_secret(), code):
        return RedirectResponse(u("/admin/2fa?m=bad"), 303)
    set_setting("totp_secret", "")
    log.warning("two-step login turned off")
    return RedirectResponse(u("/admin/2fa?m=off"), 303)


def ics_key():
    return hmac.new(SESSION_SECRET.encode(), b"ics", hashlib.sha256).hexdigest()[:24]


@app.get("/admin", response_class=HTMLResponse)
def admin(req: Request, show: str = "upcoming", msg: str = ""):
    if not is_admin(req):
        return RedirectResponse(u("/admin/login"), 303)
    today = now_local().date().isoformat()
    with connect() as c:
        pending = c.execute(
            "SELECT * FROM bookings WHERE status='pending' ORDER BY day, start").fetchall()
        if show == "all":
            rest = c.execute(
                "SELECT * FROM bookings WHERE status!='pending' ORDER BY day DESC, start DESC LIMIT 300").fetchall()
        else:
            rest = c.execute(
                "SELECT * FROM bookings WHERE status='confirmed' AND day>=? ORDER BY day, start", (today,)).fetchall()
        blocked = c.execute("SELECT * FROM blocked WHERE day>=? ORDER BY day", (today,)).fetchall()
    return render(
        req, "admin.html", pending=pending, rest=rest, blocked=blocked, show=show,
        services=SERVICE_KEYS, ics_url=f"{PUBLIC_URL}/calendar.ics?key={ics_key()}",
        notify_set=channels(), msg=msg, tg_token=bool(TELEGRAM_BOT_TOKEN), tg_linked=bool(tg_chat_id()),
        csrf=csrf_token(req), totp=bool(totp_secret()), media_ready=cms.media_available(),
        ai_ready=bool(env("GEMINI_API_KEY") or env("ANTHROPIC_API_KEY")),
    )


# ---------------- Studio CMS Admin APIs ----------------


def _admin_guard(req: Request, verify_csrf: bool = False, form_csrf: str = ""):
    if not is_admin(req):
        return JSONResponse({"error": "Oturum süresi doldu, tekrar giriş yapın."}, 401)
    if verify_csrf:
        tok = form_csrf or req.headers.get("x-csrf-token", "")
        if not check_csrf(req, tok):
            return JSONResponse({"error": "Güvenlik doğrulaması (CSRF) başarısız. Sayfayı yenileyin."}, 403)
    return None


@app.get("/admin/api/portfolio")
def admin_api_portfolio(req: Request):
    err = _admin_guard(req)
    if err:
        return err
    data = cms.load_portfolio()
    data["media_ready"] = cms.media_available()
    data["ai_ready"] = bool(env("GEMINI_API_KEY") or env("ANTHROPIC_API_KEY"))
    return data


@app.post("/admin/api/photos/upload")
async def admin_api_photos_upload(
    req: Request,
    files: list[UploadFile] = File(...),
    category: str = Form("fashion"),
    collection: str = Form(""),
    caption: str = Form(""),
    hero: str = Form("1"),
    csrf: str = Form(""),
):
    err = _admin_guard(req, verify_csrf=True, form_csrf=csrf)
    if err:
        return err
    if not cms.media_available():
        return JSONResponse({"error": "Medya klasörü bağlı değil (MEDIA_DIR yazılabilir değil)."}, 503)
    if len(files) > 20:
        return JSONResponse({"error": "Tek seferde en fazla 20 fotoğraf yüklenebilir."}, 400)

    is_hero = hero.lower() in ("1", "true", "yes", "on")
    added, failed = [], []
    for f in files:
        try:
            raw = await f.read()
            entry = cms.add_photo_bytes(
                raw, f.filename or "photo.jpg",
                category=category, collection=collection, caption=caption, hero=is_hero,
            )
            added.append(entry)
        except Exception as exc:
            failed.append(f"{f.filename}: {exc}")
    return {"ok": True, "added": added, "failed": failed, "portfolio": cms.load_portfolio()}


@app.post("/admin/api/photos/{photo_id}/update")
async def admin_api_photo_update(req: Request, photo_id: str):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        payload = await req.json()
        photo = cms.update_photo(photo_id, payload if isinstance(payload, dict) else {})
        return {"ok": True, "photo": photo, "portfolio": cms.load_portfolio()}
    except KeyError as exc:
        return JSONResponse({"error": str(exc)}, 404)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 400)


@app.post("/admin/api/photos/{photo_id}/delete")
def admin_api_photo_delete(req: Request, photo_id: str):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    n = cms.delete_photos([photo_id])
    if not n:
        return JSONResponse({"error": "Fotoğraf bulunamadı."}, 404)
    return {"ok": True, "deleted": n, "portfolio": cms.load_portfolio()}


@app.post("/admin/api/photos/bulk-delete")
async def admin_api_photos_bulk_delete(req: Request):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        payload = await req.json()
        ids = payload.get("ids") if isinstance(payload, dict) else []
        n = cms.delete_photos(ids if isinstance(ids, list) else [])
        return {"ok": True, "deleted": n, "portfolio": cms.load_portfolio()}
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 400)


@app.post("/admin/api/films/add")
async def admin_api_film_add(req: Request):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        payload = await req.json()
        film = cms.add_film(payload if isinstance(payload, dict) else {})
        return {"ok": True, "film": film, "portfolio": cms.load_portfolio()}
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 400)


@app.post("/admin/api/films/{film_id}/delete")
def admin_api_film_delete(req: Request, film_id: str):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    if not cms.delete_film(film_id):
        return JSONResponse({"error": "Film bulunamadı."}, 404)
    return {"ok": True, "portfolio": cms.load_portfolio()}


@app.post("/admin/api/projects/{slug}/update")
async def admin_api_project_update(req: Request, slug: str):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        payload = await req.json()
        proj = cms.update_featured_project(slug, payload if isinstance(payload, dict) else {})
        return {"ok": True, "project": proj, "portfolio": cms.load_portfolio()}
    except KeyError as exc:
        return JSONResponse({"error": str(exc)}, 404)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 400)


@app.get("/admin/api/blog")
def admin_api_blog_list(req: Request):
    err = _admin_guard(req)
    if err:
        return err
    return {"posts": cms.load_blog_posts(), "ai_ready": bool(env("GEMINI_API_KEY") or env("ANTHROPIC_API_KEY"))}


@app.get("/admin/api/blog/{slug}")
def admin_api_blog_detail(req: Request, slug: str):
    err = _admin_guard(req)
    if err:
        return err
    try:
        return cms.get_blog_post_detail(slug)
    except KeyError as exc:
        return JSONResponse({"error": str(exc)}, 404)


@app.post("/admin/api/blog/save")
async def admin_api_blog_save(req: Request):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        p = await req.json()
        entry = cms.save_blog_post(
            title=str(p.get("title") or ""),
            slug=str(p.get("slug") or ""),
            category=str(p.get("category") or "Production Journal"),
            excerpt=str(p.get("excerpt") or ""),
            body_html=str(p.get("body_html") or ""),
            cover_url=str(p.get("cover_url") or ""),
            meta_description=str(p.get("meta_description") or ""),
            date_override=str(p.get("date") or ""),
        )
        return {"ok": True, "post": entry, "posts": cms.load_blog_posts()}
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 400)


@app.post("/admin/api/blog/{slug}/delete")
def admin_api_blog_delete(req: Request, slug: str):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    if not cms.delete_blog_post(slug):
        return JSONResponse({"error": "Yazı bulunamadı."}, 404)
    return {"ok": True, "posts": cms.load_blog_posts()}


@app.post("/admin/api/blog/generate-ai")
async def admin_api_blog_generate_ai(req: Request):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        p = await req.json()
        topic = str(p.get("topic") or "") if isinstance(p, dict) else ""
        cat = str(p.get("category") or "") if isinstance(p, dict) else ""
        res = cms.generate_ai_blog_post(custom_topic=topic, custom_category=cat)
        return {"ok": True, **res, "posts": cms.load_blog_posts()}
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 500)


@app.get("/admin/api/site-config")
def admin_api_site_config_get(req: Request):
    err = _admin_guard(req)
    if err:
        return err
    return cms.load_site_config()


@app.post("/admin/api/site-config")
async def admin_api_site_config_save(req: Request):
    err = _admin_guard(req, verify_csrf=True)
    if err:
        return err
    try:
        p = await req.json()
        cfg = cms.save_site_config(p if isinstance(p, dict) else {})
        return {"ok": True, "config": cfg}
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, 400)


@app.post("/admin/test-notify")
def test_notify(req: Request, csrf: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    if not channels():
        return RedirectResponse(u("/admin?msg=" + urllib.parse.quote("Bildirim kanalı ayarlı değil.")), 303)
    r = send_all("Start Creative test", f"Test bildirimi. Yeni talepler böyle gelecek.\nPanel: {PUBLIC_URL}/admin", wait=True)
    m = ", ".join(f"{k}: {v}" for k, v in r.items())
    return RedirectResponse(u("/admin?msg=" + urllib.parse.quote("Test: " + m)), 303)


@app.post("/admin/telegram-link")
def telegram_link(req: Request, csrf: str = Form("")):
    """Find the chat of the person who last wrote /start to the bot and save it."""
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    if not TELEGRAM_BOT_TOKEN:
        return RedirectResponse(u("/admin?msg=" + urllib.parse.quote("TELEGRAM_BOT_TOKEN tanımlı değil.")), 303)
    try:
        raw = urllib.request.urlopen(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates?limit=50", timeout=10).read()
        ups = json.loads(raw).get("result", [])
    except Exception:
        return RedirectResponse(u("/admin?msg=" + urllib.parse.quote("Telegram'a ulaşılamadı. Bot anahtarını kontrol et.")), 303)
    chat = None
    for up in reversed(ups):
        m = up.get("message") or {}
        ch = m.get("chat") or {}
        if ch.get("type") == "private":
            chat = ch
            break
    if not chat:
        return RedirectResponse(u("/admin?msg=" + urllib.parse.quote("Önce Telegram'da botuna /start yaz, sonra tekrar dene.")), 303)
    set_setting("telegram_chat_id", str(chat["id"]))
    who = chat.get("username") or chat.get("first_name") or ""
    try:
        _telegram("Start Creative rezervasyon bildirimleri buraya gelecek.")
    except Exception:
        pass
    return RedirectResponse(u("/admin?msg=" + urllib.parse.quote(f"Telegram bağlandı ({who}).")), 303)


@app.post("/admin/status/{bid}")
def set_status(req: Request, bid: int, status: str = Form(...), admin_note: str = Form(""), csrf: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    if status not in ("pending", "confirmed", "declined", "cancelled"):
        return RedirectResponse(u("/admin"), 303)
    with connect() as c:
        c.execute("UPDATE bookings SET status=?, admin_note=? WHERE id=?", (status, admin_note[:500], bid))
    return RedirectResponse(u("/admin"), 303)


@app.post("/admin/block")
def block(req: Request, day: str = Form(...), note: str = Form(""), csrf: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    if parse_day(day):
        with connect() as c:
            c.execute("INSERT OR REPLACE INTO blocked(day,note) VALUES(?,?)", (day, note[:200]))
    return RedirectResponse(u("/admin"), 303)


@app.post("/admin/unblock")
def unblock(req: Request, day: str = Form(...), csrf: str = Form("")):
    if not is_admin(req) or not check_csrf(req, csrf):
        return RedirectResponse(u("/admin/login"), 303)
    with connect() as c:
        c.execute("DELETE FROM blocked WHERE day=?", (day,))
    return RedirectResponse(u("/admin"), 303)


def _ics_text(s):
    return s.replace("\r", "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@app.get("/calendar.ics")
def calendar_ics(key: str = ""):
    if not hmac.compare_digest(key.encode(), ics_key().encode()):
        return PlainTextResponse("not found", 404)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Start Creative//Booking//EN",
             "X-WR-CALNAME:Start Creative bookings", "CALSCALE:GREGORIAN"]
    with connect() as c:
        rows = c.execute("SELECT * FROM bookings WHERE status IN ('confirmed','pending')").fetchall()
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    for b in rows:
        d = date.fromisoformat(b["day"])
        st = datetime(d.year, d.month, d.day, b["start"], tzinfo=TZ).astimezone(ZoneInfo("UTC"))
        en = st + timedelta(hours=b["hours"])
        svc = SERVICE_KEYS.get(b["service"], ("", b["service"]))[1]
        prefix = "" if b["status"] == "confirmed" else "[Bekliyor] "
        lines += [
            "BEGIN:VEVENT", f"UID:booking-{b['id']}@startcreative.ca", f"DTSTAMP:{stamp}",
            f"DTSTART:{st.strftime('%Y%m%dT%H%M%SZ')}", f"DTEND:{en.strftime('%Y%m%dT%H%M%SZ')}",
            f"SUMMARY:{_ics_text(prefix + svc + ' – ' + b['name'])}",
            f"LOCATION:{_ics_text(b['city'] or '')}",
            f"DESCRIPTION:{_ics_text(b['email'] + ' ' + (b['phone'] or '') + chr(10) + (b['notes'] or ''))}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines) + "\r\n", media_type="text/calendar; charset=utf-8")
