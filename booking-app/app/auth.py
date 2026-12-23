"""Login protection for the admin panel: attempt limits, lockout and optional authenticator codes (TOTP, RFC 6238)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

MAX_FAILS = 5          # wrong attempts from one address ...
LOCK_SECONDS = 900     # ... then 15 minutes without any attempt being checked
MAX_PER_MINUTE = 8     # all attempts from one address, right or wrong


class LoginGuard:
    """Counts login attempts per address, in memory."""

    def __init__(self):
        self.fails, self.hits = {}, {}

    @staticmethod
    def _recent(store, ip, seconds):
        now = time.time()
        if len(store) > 1000:  # forget old entries so the list cannot grow for ever
            for k in [k for k, v in store.items() if not v or now - v[-1] > seconds]:
                store.pop(k, None)
        return [t for t in store.get(ip, []) if now - t < seconds]

    def blocked(self, ip):
        """Call once per attempt, before looking at the password."""
        if len(self._recent(self.fails, ip, LOCK_SECONDS)) >= MAX_FAILS:
            return True
        hits = self._recent(self.hits, ip, 60)
        self.hits[ip] = hits + [time.time()]
        return len(hits) >= MAX_PER_MINUTE

    def failed(self, ip):
        """Returns True when this failure is the one that starts the lock."""
        f = self._recent(self.fails, ip, LOCK_SECONDS) + [time.time()]
        self.fails[ip] = f
        return len(f) == MAX_FAILS

    def succeeded(self, ip):
        self.fails.pop(ip, None)


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _code(secret, counter):
    d = hmac.new(base64.b32decode(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    o = d[-1] & 15
    return f"{(struct.unpack('>I', d[o:o + 4])[0] & 0x7FFFFFFF) % 1000000:06d}"


def check_code(secret, code, last_used=0, now=None):
    """The 30-second step the code belongs to, or 0. A step at or before last_used is refused, so a code works once."""
    code = "".join(ch for ch in str(code or "") if ch in "0123456789")
    step = int((now or time.time()) // 30)
    found = 0
    for c in (step - 1, step, step + 1):
        if hmac.compare_digest(_code(secret, c), code) and c > last_used:
            found = c
    return found


def otpauth_url(secret, account, issuer="Start Creative"):
    return (f"otpauth://totp/{urllib.parse.quote(issuer)}:{urllib.parse.quote(account)}"
            f"?secret={secret}&issuer={urllib.parse.quote(issuer)}")
