"""mitmproxy добавка за iPhone симулатора (обратно прокси).

Симулаторът на iOS не минава през системното прокси на Mac, затова той отваря
http://127.0.0.1:<порт>, а това прокси препраща към тестовия сайт:
- добавя заглавките на Cloudflare Access САМО към заявките за тестовия адрес;
- сменя само заглавката Location при пренасочване (тялото на отговора НИКОГА не се пипа –
  виж бележката в response());
- маха HSTS и upgrade-insecure-requests (иначе Safari вдига местния адрес към https).

Стойностите идват от променливи на средата (GitHub secrets) и никога не се печатат.
"""
import os
import re

from mitmproxy import http

HOST = os.environ.get("ACCESS_HOST", "").strip().lower()
CF_ID = os.environ.get("CF_ACCESS_CLIENT_ID", "")
CF_SECRET = os.environ.get("CF_ACCESS_CLIENT_SECRET", "")
LOCAL = os.environ.get("LOCAL_BASE", "http://127.0.0.1:8899").rstrip("/")

MESTEN = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?(?=[/?#]|$)", re.I)


def request(flow: http.HTTPFlow) -> None:
    if not HOST:
        return
    if CF_ID and CF_SECRET and flow.request.host.lower() == HOST:
        flow.request.headers["CF-Access-Client-Id"] = CF_ID
        flow.request.headers["CF-Access-Client-Secret"] = CF_SECRET
    # Origin/Referer към истинския адрес за ВСЯКА заявка през проксито: Next.js сравнява Origin при server actions,
    # а nginx (valid_referers) връща 403 за HLS сегментите, ако Referer е местният адрес (bild2, 13.12) – всеки порт.
    for h in ("Origin", "Referer"):
        if h in flow.request.headers:
            flow.request.headers[h] = MESTEN.sub("https://" + HOST, flow.request.headers[h])


def _swap(s: str) -> str:
    """Един проход: https://HOST, https:\\/\\/HOST и //HOST → местния адрес (без двойна подмяна)."""
    loc_host = LOCAL.split("://", 1)[1]
    pat = re.compile(r"(?:https?:)?(\\?/\\?/)" + re.escape(HOST) + r"(?![\w.-])", re.I)

    def rep(m):
        sl = m.group(1)
        return ("http:" + sl if m.group(0).lower().startswith("http") else sl) + loc_host

    return pat.sub(rep, s)


def response(flow: http.HTTPFlow) -> None:
    if not HOST or flow.response is None:
        return
    h = flow.response.headers
    if "Location" in h:
        h["Location"] = _swap(h["Location"])
    h.pop("Strict-Transport-Security", None)
    for k in ("Content-Security-Policy", "Content-Security-Policy-Report-Only"):
        if k in h:
            h[k] = re.sub(r"\s*upgrade-insecure-requests\s*;?", "", h[k])
    if "set-cookie" in h:
        h.set_all("set-cookie", [re.sub(r";\s*Domain=[^;]+", "", c) for c in h.get_all("set-cookie")])
    # ТЯЛОТО НЕ СЕ ПИПА: пренаписването на адреси в HTML чупи React Server Components
    # (редовете в потока имат обявена дължина в байтове → RangeError в браузъра). Урок от 08.12.2026.
