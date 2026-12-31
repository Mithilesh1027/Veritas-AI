"""Fetch readable article text from a public HTTP(S) URL."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx


MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_ARTICLE_CHARS = 200_000
MAX_REDIRECTS = 5
TIMEOUT_SECONDS = 12.0
_BLOCKED_TAGS = {"script", "style", "nav", "footer", "header", "aside", "form", "noscript", "svg", "iframe"}
_BLOCK_TAGS = {"article", "section", "p", "div", "h1", "h2", "h3", "h4", "li", "br", "blockquote"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_PUBLISHER_SELECTORS = {
    "bbc.com": (("data-component", "text-block"),),
    "bbc.co.uk": (("data-component", "text-block"),),
    "reuters.com": (("data-testid", "paragraph"),),
    "apnews.com": (("class", "RichTextStoryBody"),),
    "theguardian.com": (("class", "article-body-commercial-selector"),),
    "nytimes.com": (("class", "StoryBodyCompanionColumn"),),
}


class ArticleFetchError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class FetchedArticle:
    title: str
    text: str
    url: str


class _ReadableText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.parts: list[str] = []
        self.json_ld_parts: list[str] = []
        self._in_json_ld = False
        self._in_title = False
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and any(
            key.lower() == "type" and (value or "").split(";", 1)[0].strip().lower() == "application/ld+json"
            for key, value in attrs
        ):
            self._in_json_ld = True
        if tag == "title":
            self._in_title = True
        if self._skip_depth:
            if tag not in _VOID_TAGS:
                self._skip_depth += 1
        elif tag in _BLOCKED_TAGS:
            self._skip_depth = 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if not self._skip_depth and tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_json_ld = False
        if tag == "title":
            self._in_title = False
        if self._skip_depth:
            self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self.json_ld_parts.append(data)
        elif self._in_title:
            self.title_parts.append(data)
        elif not self._skip_depth:
            self.parts.append(data)


class _PublisherText(HTMLParser):
    """Extract only known article-body containers for supported publisher templates."""

    def __init__(self, selectors: tuple[tuple[str, str], ...]) -> None:
        super().__init__(convert_charrefs=True)
        self.selectors = selectors
        self.parts: list[str] = []
        self._depth = 0
        self._skip_depth = 0

    def _matches(self, attrs: list[tuple[str, str | None]]) -> bool:
        values = {key.lower(): value or "" for key, value in attrs}
        for attr, expected in self.selectors:
            actual = values.get(attr, "")
            matches = expected in actual.split() if attr == "class" else actual == expected
            if matches:
                return True
        return False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_depth:
            if tag not in _VOID_TAGS:
                self._skip_depth += 1
            return
        if tag in _BLOCKED_TAGS:
            self._skip_depth = 1
            return
        if self._depth:
            if tag not in _VOID_TAGS:
                self._depth += 1
            if tag in _BLOCK_TAGS:
                self.parts.append("\n")
        elif self._matches(attrs):
            self._depth = 1
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._depth and tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._skip_depth:
            self._skip_depth -= 1
            return
        if not self._depth:
            return
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag not in _VOID_TAGS:
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._depth and not self._skip_depth:
            self.parts.append(data)


def _publisher_article(decoded: str, hostname: str | None) -> str | None:
    if not hostname:
        return None
    host = hostname.lower().rstrip(".")
    selectors = next((patterns for domain, patterns in _PUBLISHER_SELECTORS.items()
                      if host == domain or host.endswith("." + domain)), None)
    if not selectors:
        return None
    parser = _PublisherText(selectors)
    try:
        parser.feed(decoded)
    except Exception:
        return None
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts)).strip()
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text[:MAX_ARTICLE_CHARS] if text else None


def _structured_article(json_ld_parts: list[str]) -> tuple[str, str] | None:
    """Use publisher-provided Schema.org article text when available."""
    candidates: list[tuple[int, str, str]] = []

    def visit(value: object) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            types = value.get("@type", [])
            if isinstance(types, str):
                types = [types]
            is_article = any(
                str(item).lower().rsplit("/", 1)[-1] in {"article", "newsarticle", "blogposting", "reportage"}
                for item in types
            )
            body = value.get("articleBody")
            if is_article and isinstance(body, str):
                body = re.sub(r"\s+", " ", body).strip()
                if body:
                    candidates.append((len(body), str(value.get("headline") or "").strip(), body))
            for item in value.values():
                if isinstance(item, (dict, list)):
                    visit(item)

    for part in json_ld_parts:
        try:
            visit(json.loads(part))
        except (json.JSONDecodeError, RecursionError):
            continue
    if not candidates:
        return None
    _, title, text = max(candidates, key=lambda candidate: candidate[0])
    return title[:500], text[:MAX_ARTICLE_CHARS]


def _public_http_url(raw_url: str) -> str:
    try:
        parts = urlsplit(raw_url)
        port = parts.port
    except ValueError as exc:
        raise ArticleFetchError("Enter a valid article URL.") from exc
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ArticleFetchError("Only public HTTP or HTTPS article URLs are supported.")
    if parts.username is not None or parts.password is not None:
        raise ArticleFetchError("URLs containing a username or password are not allowed.")
    if port is not None and port not in {80, 443}:
        raise ArticleFetchError("Only standard HTTP and HTTPS ports are allowed.")

    host = parts.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal")):
        raise ArticleFetchError("Private or local network URLs cannot be fetched.")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {
                ipaddress.ip_address(result[4][0].split("%", 1)[0])
                for result in socket.getaddrinfo(host, port or (443 if parts.scheme.lower() == "https" else 80), type=socket.SOCK_STREAM)
            }
        except (OSError, ValueError) as exc:
            raise ArticleFetchError("The article host could not be resolved.", 502) from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ArticleFetchError("Private or local network URLs cannot be fetched.")

    clean = parts._replace(fragment="")
    return urlunsplit(clean)


def _read_body(response: httpx.Response) -> bytes:
    length = response.headers.get("content-length")
    if length:
        try:
            if int(length) > MAX_RESPONSE_BYTES:
                raise ArticleFetchError("The article page is larger than the 4 MB fetch limit.", 413)
        except ValueError:
            pass
    body = bytearray()
    try:
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ArticleFetchError("The article page is larger than the 4 MB fetch limit.", 413)
    except httpx.HTTPError as exc:
        raise ArticleFetchError("The article page could not be downloaded completely.", 502) from exc
    return bytes(body)


def _extract_html_article(decoded: str, hostname: str | None = None) -> tuple[str, str]:
    """Prefer a supported publisher body, structured data, optional extractor, then safe fallback."""
    parser = _ReadableText()
    try:
        parser.feed(decoded)
    except Exception as exc:
        raise ArticleFetchError("The page HTML could not be read as an article.", 422) from exc
    title = re.sub(r"\s+", " ", " ".join(parser.title_parts)).strip()[:500]
    fallback = "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())
    publisher_text = _publisher_article(decoded, hostname)
    structured = _structured_article(parser.json_ld_parts)
    if publisher_text and (not structured or len(publisher_text) >= len(structured[1])):
        return title, publisher_text
    if structured:
        structured_title, structured_text = structured
        return structured_title or title, structured_text
    try:
        import trafilatura

        extracted = trafilatura.extract(
            decoded, include_comments=False, favor_precision=True, output_format="txt",
        )
    except ImportError:
        extracted = None
    except Exception:
        # Malformed or unsupported markup uses the bounded generic parser below.
        extracted = None
    text = extracted.strip() if isinstance(extracted, str) and extracted.strip() else fallback
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        raise ArticleFetchError("No readable article text was found at that URL.", 422)
    return title, text[:MAX_ARTICLE_CHARS]


def fetch_article(raw_url: str) -> FetchedArticle:
    url = _public_http_url(raw_url)
    headers = {"User-Agent": "VeritasAI/1.0 (article text extraction)", "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9"}
    timeout = httpx.Timeout(TIMEOUT_SECONDS, connect=5.0)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False, headers=headers) as client:
            body: bytes | None = None
            content_type = ""
            encoding = "utf-8"
            for redirect_count in range(MAX_REDIRECTS + 1):
                url = _public_http_url(url)
                try:
                    response_context = client.stream("GET", url)
                    with response_context as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            location = response.headers.get("location")
                            if not location or redirect_count >= MAX_REDIRECTS:
                                raise ArticleFetchError("The article site redirected too many times.", 502)
                            url = urljoin(url, location)
                            continue
                        if response.status_code >= 400:
                            raise ArticleFetchError(f"The article site returned HTTP {response.status_code}.", 502)
                        content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                        if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
                            raise ArticleFetchError("That URL does not serve an HTML or plain-text article.", 415)
                        body = _read_body(response)
                        encoding = response.encoding or "utf-8"
                except httpx.TimeoutException as exc:
                    raise ArticleFetchError("The article site took too long to respond.", 504) from exc
                except httpx.HTTPError as exc:
                    raise ArticleFetchError("The article page could not be fetched.", 502) from exc
                if body is not None:
                    break
            if body is None:
                raise ArticleFetchError("The article page could not be fetched.", 502)
    except ArticleFetchError:
        raise
    except (httpx.HTTPError, OSError) as exc:
        raise ArticleFetchError("The article page could not be fetched.", 502) from exc

    decoded = body.decode(encoding, errors="replace")
    if content_type == "text/plain":
        title = ""
        text = decoded
    else:
        title, text = _extract_html_article(decoded, urlsplit(url).hostname)
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        raise ArticleFetchError("No readable article text was found at that URL.", 422)
    if len(text) > MAX_ARTICLE_CHARS:
        text = text[:MAX_ARTICLE_CHARS]
    return FetchedArticle(title=title[:500], text=text, url=url)
