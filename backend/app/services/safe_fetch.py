"""SSRF-safe HTTP fetcher, robots.txt checker, HTML extractor, and bounded crawler.

Security guarantees:
- Allows only http:// and https:// schemes.
- Resolves DNS before every request AND every redirect hop; blocks private, loopback,
  link-local (incl. cloud metadata 169.254.169.254), multicast, reserved, and unspecified IPs.
- Enforces strict timeout, max redirect count, and max response byte cap.
- Respects robots.txt (Disallow rules for '*' / 'VistaroMuseBot').
- Uses Python stdlib html.parser (no unsafe eval/regex DoS or extra C deps).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
import ipaddress
import re
import socket
from typing import Callable
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import settings

USER_AGENT = "VistaroMuseBot/1.0 (+https://vistaro.ai)"


class SafeFetchError(ValueError):
    """Raised when a URL fails SSRF validation, robots.txt, size, or fetch checks."""


@dataclass
class ExtractedPage:
    url: str
    status_code: int
    title: str = ""
    meta_description: str = ""
    canonical_url: str = ""
    og_title: str = ""
    og_description: str = ""
    h1_headings: list[str] = field(default_factory=list)
    h2_headings: list[str] = field(default_factory=list)
    text: str = ""
    internal_links: list[str] = field(default_factory=list)
    word_count: int = 0
    has_viewport: bool = False
    has_json_ld: bool = False
    images_without_alt: int = 0
    total_images: int = 0


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_public_url(
    url: str,
    *,
    resolver: Callable[[str], list[str]] | None = None,
    allow_private: bool = False,
) -> str:
    """Validate URL scheme, hostname, and resolved IPs against SSRF rules."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise SafeFetchError("Only http:// and https:// URLs are allowed.")
    host = parsed.hostname
    if not host:
        raise SafeFetchError("URL must include a valid hostname.")
    if host.lower() in ("localhost", "metadata.google.internal") and not allow_private:
        raise SafeFetchError(f"Blocked internal hostname '{host}'.")

    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if not allow_private and _is_blocked_ip(host):
            raise SafeFetchError(f"Blocked private or reserved IP address '{host}'.")
        return cleaned
    except ValueError:
        pass

    if allow_private:
        return cleaned

    try:
        if resolver is not None:
            ips = resolver(host)
        else:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
            ips = sorted({info[4][0] for info in infos})
    except OSError as exc:
        raise SafeFetchError(f"Could not resolve hostname '{host}'.") from exc

    if not ips:
        raise SafeFetchError(f"Hostname '{host}' did not resolve to any IP address.")
    for ip_str in ips:
        if _is_blocked_ip(ip_str):
            raise SafeFetchError(f"Blocked target resolving to private/reserved IP ({ip_str}).")
    return cleaned


def _check_robots_allowed(
    client: httpx.Client,
    url: str,
    *,
    resolver: Callable[[str], list[str]] | None = None,
) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        validate_public_url(robots_url, resolver=resolver, allow_private=settings.MUSE_FETCH_ALLOW_PRIVATE_IN_TEST)
        resp = client.get(robots_url, timeout=min(5.0, settings.MUSE_FETCH_TIMEOUT_SECONDS))
        if resp.status_code >= 400:
            return True
        rp = RobotFileParser()
        rp.parse(resp.text.splitlines())
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        # Fail open only if robots.txt is unreachable/unavailable, while SSRF validation remains strict
        return True


def _read_bounded_text(resp: httpx.Response, max_bytes: int) -> str:
    content_length = resp.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise SafeFetchError(f"Response exceeds {max_bytes} byte safety limit.")
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise SafeFetchError(f"Response exceeded {max_bytes} byte safety limit.")
        chunks.append(chunk)
    raw = b"".join(chunks)
    encoding = resp.encoding or "utf-8"
    return raw.decode(encoding, errors="replace")


def safe_fetch_html(
    url: str,
    *,
    respect_robots: bool = True,
    max_redirects: int | None = None,
    max_bytes: int | None = None,
    timeout_seconds: float | None = None,
    resolver: Callable[[str], list[str]] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> tuple[str, int, str]:
    """Fetch a public HTML page safely, validating every redirect hop against SSRF rules.

    Returns (final_url, status_code, html_text).
    """
    redirects_left = max_redirects if max_redirects is not None else settings.MUSE_FETCH_MAX_REDIRECTS
    cap_bytes = max_bytes if max_bytes is not None else settings.MUSE_FETCH_MAX_BYTES
    timeout = timeout_seconds if timeout_seconds is not None else settings.MUSE_FETCH_TIMEOUT_SECONDS
    allow_private = settings.MUSE_FETCH_ALLOW_PRIVATE_IN_TEST

    current_url = validate_public_url(url, resolver=resolver, allow_private=allow_private)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9"}

    with httpx.Client(follow_redirects=False, timeout=timeout, headers=headers, transport=transport) as client:
        if respect_robots and not _check_robots_allowed(client, current_url, resolver=resolver):
            raise SafeFetchError(f"Fetching '{current_url}' is disallowed by robots.txt.")

        while True:
            with client.stream("GET", current_url) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    if redirects_left <= 0:
                        raise SafeFetchError("Too many redirects while fetching URL.")
                    location = resp.headers.get("location")
                    if not location:
                        raise SafeFetchError("Redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = validate_public_url(next_url, resolver=resolver, allow_private=allow_private)
                    redirects_left -= 1
                    continue

                if resp.status_code >= 400:
                    raise SafeFetchError(f"Target URL returned HTTP {resp.status_code}.")

                content_type = (resp.headers.get("content-type") or "").lower()
                if content_type and not any(t in content_type for t in ("text/html", "application/xhtml", "text/plain")):
                    raise SafeFetchError(f"Unsupported content type '{content_type}'.")

                html_text = _read_bounded_text(resp, cap_bytes)
                return current_url, resp.status_code, html_text


class _PageParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.base_netloc = urlparse(base_url).netloc.lower()
        self.skip_depth = 0
        self.in_title = False
        self.in_h1 = False
        self.in_h2 = False
        self.title_parts: list[str] = []
        self.h1_buf: list[str] = []
        self.h2_buf: list[str] = []
        self.h1s: list[str] = []
        self.h2s: list[str] = []
        self.text_parts: list[str] = []
        self.meta_description = ""
        self.og_title = ""
        self.og_description = ""
        self.canonical_url = ""
        self.has_viewport = False
        self.has_json_ld = False
        self.total_images = 0
        self.images_without_alt = 0
        self.internal_links: list[str] = []
        self._seen_links: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): (v or "") for k, v in attrs}
        if t == "script":
            if "ld+json" in amap.get("type", "").lower():
                self.has_json_ld = True
            self.skip_depth += 1
        elif t in ("style", "noscript", "svg"):
            self.skip_depth += 1
        elif t == "title":
            self.in_title = True
        elif t == "h1":
            self.in_h1 = True
            self.h1_buf = []
        elif t == "h2":
            self.in_h2 = True
            self.h2_buf = []
        elif t == "meta":
            name = amap.get("name", "").lower()
            prop = amap.get("property", "").lower()
            content = amap.get("content", "").strip()
            if name == "description" and content and not self.meta_description:
                self.meta_description = content
            elif prop == "og:title" and content and not self.og_title:
                self.og_title = content
            elif prop == "og:description" and content and not self.og_description:
                self.og_description = content
            elif name == "viewport":
                self.has_viewport = True
        elif t == "link":
            if amap.get("rel", "").lower() == "canonical" and amap.get("href"):
                self.canonical_url = urljoin(self.base_url, amap["href"])
        elif t == "img":
            self.total_images += 1
            if not amap.get("alt", "").strip():
                self.images_without_alt += 1
        elif t == "a" and amap.get("href"):
            href = amap["href"].strip()
            if href.startswith(("#", "mailto:", "tel:", "javascript:")):
                return
            absolute = urljoin(self.base_url, href).split("#", 1)[0]
            parsed = urlparse(absolute)
            if parsed.scheme in ("http", "https") and parsed.netloc.lower() == self.base_netloc:
                if absolute not in self._seen_links and len(self.internal_links) < 40:
                    self._seen_links.add(absolute)
                    self.internal_links.append(absolute)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg") and self.skip_depth > 0:
            self.skip_depth -= 1
        elif t == "title":
            self.in_title = False
        elif t == "h1":
            self.in_h1 = False
            heading = _normalize_ws(" ".join(self.h1_buf))
            if heading:
                self.h1s.append(heading[:200])
        elif t == "h2":
            self.in_h2 = False
            heading = _normalize_ws(" ".join(self.h2_buf))
            if heading:
                self.h2s.append(heading[:200])

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.in_title:
            self.title_parts.append(data)
        if self.in_h1:
            self.h1_buf.append(data)
        if self.in_h2:
            self.h2_buf.append(data)
        cleaned = data.strip()
        if cleaned:
            self.text_parts.append(cleaned)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_page(url: str, status_code: int, html: str, *, max_text_chars: int = 8000) -> ExtractedPage:
    parser = _PageParser(url)
    parser.feed(html)
    body_text = _normalize_ws(" ".join(parser.text_parts))
    return ExtractedPage(
        url=url,
        status_code=status_code,
        title=_normalize_ws(" ".join(parser.title_parts))[:300],
        meta_description=parser.meta_description[:500],
        canonical_url=parser.canonical_url[:500],
        og_title=parser.og_title[:300],
        og_description=parser.og_description[:500],
        h1_headings=parser.h1s[:10],
        h2_headings=parser.h2s[:15],
        text=body_text[:max_text_chars],
        internal_links=parser.internal_links,
        word_count=len(body_text.split()),
        has_viewport=parser.has_viewport,
        has_json_ld=parser.has_json_ld,
        images_without_alt=parser.images_without_alt,
        total_images=parser.total_images,
    )


def crawl_site_bounded(
    start_url: str,
    *,
    max_pages: int = 1,
    respect_robots: bool = True,
    resolver: Callable[[str], list[str]] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> list[ExtractedPage]:
    """Fetch start_url plus optionally up to max_pages-1 same-origin internal pages."""
    limit = max(1, min(max_pages, settings.MUSE_FETCH_MAX_CRAWL_PAGES))
    final_url, code, html = safe_fetch_html(
        start_url, respect_robots=respect_robots, resolver=resolver, transport=transport
    )
    first = extract_page(final_url, code, html)
    pages = [first]
    visited = {final_url.rstrip("/")}

    if limit == 1:
        return pages

    for link in first.internal_links:
        if len(pages) >= limit:
            break
        key = link.rstrip("/")
        if key in visited:
            continue
        visited.add(key)
        try:
            u, c, h = safe_fetch_html(link, respect_robots=respect_robots, resolver=resolver, transport=transport)
            pages.append(extract_page(u, c, h, max_text_chars=4000))
        except SafeFetchError:
            continue
    return pages


def build_seo_snapshot(pages: list[ExtractedPage]) -> dict:
    """Basic deterministic on-page SEO checks (deeper SEO/GEO belongs in Clarity)."""
    home = pages[0]
    issues: list[str] = []
    if not home.title:
        issues.append("Missing <title> tag.")
    elif len(home.title) > 65:
        issues.append(f"Title is long ({len(home.title)} chars; aim for <= 60).")
    if not home.meta_description:
        issues.append("Missing meta description.")
    if not home.h1_headings:
        issues.append("Missing <h1> heading.")
    elif len(home.h1_headings) > 1:
        issues.append(f"Multiple <h1> headings detected ({len(home.h1_headings)}).")
    if not home.canonical_url:
        issues.append("No canonical link tag found.")
    if not home.has_viewport:
        issues.append("Missing responsive viewport meta tag.")
    if not home.has_json_ld:
        issues.append("No JSON-LD structured data detected.")
    if home.images_without_alt > 0:
        issues.append(f"{home.images_without_alt} of {home.total_images} images missing alt text.")

    score = max(20, 100 - len(issues) * 10)
    return {
        "score": score,
        "pages_scanned": len(pages),
        "title": home.title,
        "meta_description": home.meta_description,
        "h1": home.h1_headings[0] if home.h1_headings else "",
        "word_count": home.word_count,
        "has_json_ld": home.has_json_ld,
        "has_canonical": bool(home.canonical_url),
        "has_viewport": home.has_viewport,
        "internal_links_found": len(home.internal_links),
        "issues": issues,
        "note": "Basic on-page snapshot only. Deep SEO/GEO audits belong in Vistaro Clarity.",
    }
