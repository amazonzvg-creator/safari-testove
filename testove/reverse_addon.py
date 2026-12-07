"""mitmproxy добавка за iPhone симулатора (обратно прокси).

Симулаторът на iOS не минава през системното прокси на Mac, затова той отваря
http://127.0.0.1:<порт>, а това прокси препраща към тестовия сайт:
- добавя заглавките на Cloudflare Access САМО към заявките за тестовия адрес;
- в отговорите сменя пълния адрес на сайта с местния, за да не „избяга“ браузърът;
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

TEXT = ("text/", "application/javascript", "application/json", "application/x-mpegurl",
        "application/vnd.apple.mpegurl", "image/svg+xml", "application/manifest+json")


def request(flow: http.HTTPFlow) -> None:
    if HOST and CF_ID and CF_SECRET and flow.request.host.lower() == HOST:
        flow.request.headers["CF-Access-Client-Id"] = CF_ID
        flow.request.headers["CF-Access-Client-Secret"] = CF_SECRET
        # Origin/Referer към истинския адрес (Next.js сравнява Origin при server actions)
        for h in ("Origin", "Referer"):
            if h in flow.request.headers:
                flow.request.headers[h] = flow.request.headers[h].replace(LOCAL, "https://" + HOST)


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
    ct = (h.get("Content-Type") or "").lower()
    if any(ct.startswith(t) for t in TEXT) and flow.response.content:
        t = flow.response.get_text(strict=False)
        if t and HOST in t:
            flow.response.set_text(_swap(t))
