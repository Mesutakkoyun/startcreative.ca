"""Security checks run while the image is built. If one fails the build stops and the running app stays up."""
import asyncio
import os
import re
import tempfile
import time
import urllib.parse

os.environ.update(DATA_DIR=tempfile.mkdtemp(), MEDIA_DIR=tempfile.mkdtemp(), BASE_PATH="/booking", SESSION_SECRET="selftest",
                  PUBLIC_URL="https://startcreative.ca/booking", ADMIN_USERNAME="selftest-user", ADMIN_PASSWORD="selftest-pw", NTFY_TOPIC="", TELEGRAM_BOT_TOKEN="", SMTP_HOST="",
                  TOTP_DISABLE="", WORK_DAYS="0,1,2,3,4,5", WORK_START="9", WORK_END="19", MAX_DAYS_AHEAD="120", MIN_NOTICE_HOURS="24")
from app import auth, main  # noqa: E402

real_sleep = asyncio.sleep
main.asyncio.sleep = lambda s: real_sleep(0)  # do not wait for the wrong-password delay here


async def call(method, path, form=None, cookie="", host="startcreative.ca", ip="203.0.113.1", json_body=None):
    import json
    path, _, q = path.partition("?")
    headers = [(b"host", host.encode()), (b"x-forwarded-for", f"198.51.100.9, {ip}".encode())]
    body = b""
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers += [(b"content-type", b"application/x-www-form-urlencoded")]
    if json_body is not None:
        body = json.dumps(json_body).encode()
        headers += [(b"content-type", b"application/json")]
    headers += [(b"content-length", str(len(body)).encode())]
    if cookie:
        headers += [(b"cookie", cookie.encode())]
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "https", "path": path,
             "raw_path": path.encode(), "root_path": "", "query_string": q.encode(), "headers": headers,
             "client": ("10.0.0.2", 1), "server": ("app", 8000)}
    out, sent = {"body": b""}, False

    async def receive():
        nonlocal sent
        if sent:
            await real_sleep(3600)
        sent = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
            out["headers"] = [(k.decode().lower(), v.decode("latin-1")) for k, v in m["headers"]]
        else:
            out["body"] += m.get("body", b"")

    await main.asgi(scope, receive, send)
    h = dict(out["headers"])
    cookies = [v for k, v in out["headers"] if k == "set-cookie"]
    return out["status"], h, out["body"].decode(), (cookies[-1].split(";")[0] if cookies else cookie), cookies


async def login(pw="selftest-pw", code="", ip="203.0.113.1", user="selftest-user"):
    _, _, page, ck, _ = await call("GET", "/booking/admin/login", ip=ip)
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', page)[1]
    return await call("POST", "/booking/admin/login", {"username": user, "password": pw, "code": code, "csrf": csrf}, cookie=ck, ip=ip)


async def run():
    main.init_db()
    # headers and a script policy without unsafe-inline
    for path in ("/booking/", "/booking/admin/login"):
        s, h, b, _, _ = await call("GET", path)
        assert s == 200, (path, s)
        for k in ("strict-transport-security", "x-frame-options", "x-content-type-options", "referrer-policy", "permissions-policy"):
            assert k in h, (path, k)
        assert "unsafe-inline" not in h["content-security-policy"], path
        nonce = re.search(r"script-src 'nonce-([^']+)'", h["content-security-policy"])[1]
        assert all(f'nonce="{nonce}"' in t for t in re.findall(r"<(?:script|style)\b[^>]*>", b)), path
        assert not re.search(r"<[^>]+\s(?:style|on[a-z]+)=", b.split("<script")[0]), (path, "inline attribute")
    # www and the temporary address lead to the real one
    s, h, *_ = await call("GET", "/booking/?a=1", host="www.startcreative.ca")
    assert (s, h["location"]) == (308, "https://startcreative.ca/booking/?a=1"), (s, h)
    s, h, *_ = await call("GET", "/admin", host="abc.1.2.3.4.sslip.io")
    assert (s, h["location"]) == (308, "https://startcreative.ca/booking/admin"), (s, h)
    # a booking with markup in it, and no personal data in the public calendar
    from datetime import timedelta
    d = main.now_local().date() + timedelta(days=9)
    while d.weekday() not in main.WORK_DAYS:
        d += timedelta(days=1)
    evil = "<script>alert(1)</script>"
    s, _, b, *_ = await call("POST", "/booking/api/book", json_body={
        "service": "photo", "hours": 1, "start": 10, "day": d.isoformat(), "name": evil, "email": "test@example.com",
        "phone": evil, "notes": evil, "city": evil, "ts": int(time.time()) - 60})
    assert s == 200, (s, b)
    for path in (f"/booking/api/month?month={d:%Y-%m}", f"/booking/api/slots?day={d}"):
        s, _, b, *_ = await call("GET", path)
        assert s == 200 and "test@example.com" not in b and "alert" not in b, path
    # wrong username with right password is rejected
    assert (await login(user="wrong-user", ip="203.0.113.9"))[1]["location"].endswith("err=1")
    # the right username + password still opens the panel, and the markup stays text
    s, h, _, ck, raw = await login()
    assert h["location"] == "/booking/admin", h
    assert all(x in raw[-1].lower() for x in ("httponly", "secure", "samesite=lax", "max-age=43200")), raw
    s, h, page, ck, _ = await call("GET", "/booking/admin", cookie=ck)
    assert s == 200 and evil not in page and "&lt;script&gt;alert(1)" in page, s
    assert "script-src 'nonce-" in h["content-security-policy"] and page.count("<script") == page.count("<script nonce=")
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', page)[1]
    # two-step login: set up, then required, each code once
    _, _, _, ck, _ = await call("POST", "/booking/admin/2fa/start", {"csrf": csrf}, cookie=ck)
    s, _, page, ck, _ = await call("GET", "/booking/admin/2fa", cookie=ck)
    secret = re.search(r"<code>([A-Z2-7]{32})</code>", page)[1]
    now = int(time.time() // 30)
    _, h, _, ck, _ = await call("POST", "/booking/admin/2fa/confirm", {"csrf": csrf, "code": auth._code(secret, now)}, cookie=ck)
    assert h["location"].endswith("m=on"), h
    assert (await login())[1]["location"].endswith("err=1")
    s, h, _, ck2, _ = await login(code=auth._code(secret, now + 1))
    assert h["location"] == "/booking/admin", h
    assert (await login(code=auth._code(secret, now + 1)))[1]["location"].endswith("err=1")
    # logging out ends every session, also a copied cookie
    s, _, page, _, _ = await call("GET", "/booking/admin", cookie=ck2)
    csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', page)[1]
    await call("POST", "/booking/admin/logout", {"csrf": csrf}, cookie=ck2)
    assert (await call("GET", "/booking/admin", cookie=ck2))[0] == 303
    main.set_setting("totp_secret", "")
    # five wrong passwords lock that address only, even for the right password
    for _ in range(5):
        assert (await login("wrong", ip="203.0.113.7"))[1]["location"].endswith("err=1")
    assert (await login(ip="203.0.113.7"))[1]["location"].endswith("err=2")
    assert (await login(ip="203.0.113.8"))[1]["location"] == "/booking/admin"
    # RFC 6238 test vector
    assert auth._code("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59 // 30) == "287082"
    print("selftest ok")


asyncio.run(run())
