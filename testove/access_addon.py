"""mitmproxy добавка: слага заглавките на Cloudflare Access САМО към заявките за тестовия адрес.

Стойностите идват от променливи на средата (GitHub secrets) и никога не се печатат.
"""
import os

from mitmproxy import http

HOST = os.environ.get("ACCESS_HOST", "").strip().lower()
CF_ID = os.environ.get("CF_ACCESS_CLIENT_ID", "")
CF_SECRET = os.environ.get("CF_ACCESS_CLIENT_SECRET", "")


def request(flow: http.HTTPFlow) -> None:
    if HOST and CF_ID and CF_SECRET and flow.request.pretty_host.lower() == HOST:
        flow.request.headers["CF-Access-Client-Id"] = CF_ID
        flow.request.headers["CF-Access-Client-Secret"] = CF_SECRET
