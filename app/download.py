"""下载代理的域名白名单。

只放行各图源自己的图片 CDN，避免这个接口被当成任意 URL 抓取器。
"""

from __future__ import annotations

from urllib.parse import urlparse

# 精确主机。*.giphy.com 和 *.redd.it 在下面按后缀放行。
ALLOWED_DOWNLOAD_HOSTS = frozenset(
    {
        "giphy.com",
        "media.giphy.com",
        "i.giphy.com",
        "media0.giphy.com",
        "media1.giphy.com",
        "media2.giphy.com",
        "media3.giphy.com",
        "media4.giphy.com",
        "i.redd.it",
        "preview.redd.it",
        "external-preview.redd.it",
        "i.imgur.com",
        "i.4cdn.org",
    }
)


def is_allowed_download_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False
    if host in ALLOWED_DOWNLOAD_HOSTS:
        return True
    # 只放行图片 CDN 的子域，不放行 reddit.com / 4chan.org 网页本身。
    return host.endswith(".giphy.com") or host.endswith(".redd.it")
