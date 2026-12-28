"""Opens a web page the person linked to, and turns it into plain text for the workers.

This is the riskiest thing the app does, because a link can point anywhere. So:
- Only http and https pages on public internet addresses are opened. This computer, the home
  network and other reserved addresses are refused.
- The address that was checked is the one connected to, and every redirect is checked again.
- Time, size and redirects are limited. No cookies, keys or sign-ins are ever sent.
- The page is only read as text. Nothing on it is run.
"""

import asyncio
import codecs
import ipaddress
import re
import socket
import zlib
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpcore
import httpx

from . import config
from .errors import AIError

MOST_LINKS = 3
SECONDS = 25
MOST_BYTES = 2_000_000
MOST_REDIRECTS = 5
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AI-Factory/1.0; opens a page when its user asks)",
    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
    "Accept-Language": "*",
    "Accept-Encoding": "gzip",
    "Connection": "close",
}

LINK = re.compile(r"https?://[^\s<>\"'`]+", re.IGNORECASE)


class LinkError(AIError):
    """A page that can't be read, and why."""


# ---- Finding and checking links ----

def find_links(text):
    """The web addresses written in a message, without the punctuation around them."""
    found = []
    for link in LINK.findall(text):
        link = link.rstrip(".,;:!?*_")
        while link.endswith((")", "]", "}")) and link.count(link[-1]) > link.count(
            {")": "(", "]": "[", "}": "{"}[link[-1]]
        ):
            link = link[:-1].rstrip(".,;:!?*_")
        if link not in found:
            found.append(link)
    return found


def check_link(link):
    """Refuse what can be refused without the network, and return the address to open."""
    link = link.strip()
    if "://" not in link and not re.match(r"[a-z][a-z0-9+.-]*:(?!\d)", link, re.IGNORECASE):
        link = f"https://{link}"
    if len(link) > 2000:
        raise LinkError("That link is too long to open.")
    if any(ord(letter) < 33 or ord(letter) == 127 or letter == "\\" for letter in link):
        raise LinkError("That link has spaces or symbols that don't belong in a web address.")
    try:
        url = httpx.URL(link)
        host = url.host
        url.raw_host  # noqa: B018 - raises for names that can't exist
    except (httpx.InvalidURL, UnicodeError, ValueError):
        raise LinkError("That doesn't look like a web address.") from None
    if url.scheme not in ("http", "https"):
        raise LinkError("Only links that start with http:// or https:// can be opened.")
    if url.userinfo:
        raise LinkError("That link holds a user name or password, so it wasn't opened.")
    if not host:
        raise LinkError("That doesn't look like a web address.")
    name = host.rstrip(".").lower()
    if name == "localhost" or name.endswith((".localhost", ".local", ".internal", ".home.arpa")):
        raise not_public(host)
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        if "." not in name and ":" not in name:
            raise not_public(host) from None
    else:
        if not is_public(address):
            raise not_public(host)
    return str(url.copy_with(fragment=None))


def not_public(host):
    return LinkError(
        f"{host} is on this {config.DEVICE} or a private network. Only public web pages can be opened."
    )


def is_public(address):
    """True only for ordinary addresses on the public internet."""
    if isinstance(address, str):
        address = ipaddress.ip_address(address.partition("%")[0])
    if address.version == 6:
        # Some IPv6 addresses carry an IPv4 address inside. That one has to be public too.
        inside = address.ipv4_mapped or address.sixtofour
        if address in ipaddress.ip_network("64:ff9b::/96"):
            inside = ipaddress.ip_address(int(address) & 0xFFFFFFFF)
        if inside is not None:
            return is_public(inside)
        if address.teredo or address.is_site_local:
            return False
    return address.is_global and not (
        address.is_multicast or address.is_private or address.is_reserved
        or address.is_loopback or address.is_link_local or address.is_unspecified
    )


async def look_up(host, port):
    found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(info[4][0] for info in found))


class PublicOnly(httpcore.AsyncNetworkBackend):
    """Makes every connection. It looks the name up, checks the addresses it gets, and then
    connects to one of those same addresses, so the name can't lead elsewhere in between."""

    def __init__(self, look_up, network):
        self.look_up = look_up
        self.network = network

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            addresses = await self.look_up(host, port)
        except (OSError, UnicodeError):
            raise LinkError(f"There is no website at {host}. Check the link.") from None
        if not addresses or not all(is_public(address) for address in addresses):
            raise not_public(host)
        problem = None
        for address in addresses[:4]:
            try:
                return await self.network.connect_tcp(
                    address, port, timeout, local_address, socket_options
                )
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as error:
                problem = error
        raise problem

    async def connect_unix_socket(self, *args, **kwargs):
        raise LinkError("Only web pages can be opened.")

    async def sleep(self, seconds):
        await self.network.sleep(seconds)


# ---- Opening a page ----

class LinkReader:
    def __init__(self, look_up=look_up, network=None):
        # The tests pass their own of these two, to use pages on this computer as stand-ins.
        self.backend = PublicOnly(look_up, network or httpcore.AnyIOBackend())

    async def read(self, link, tell=lambda status: None):
        """Return {"url", "title", "text", "cut"}. `tell` hears "opening" and "reading"."""
        try:
            return await asyncio.wait_for(self._read(check_link(link), tell), SECONDS)
        except (TimeoutError, asyncio.TimeoutError):
            raise LinkError(f"{host_of(link)} took too long to answer, so the page wasn't read.") from None

    async def _read(self, url, tell):
        for _ in range(MOST_REDIRECTS + 1):
            tell("opening")
            status, headers, body, cut = await self._open(url, tell)
            if status not in (301, 302, 303, 307, 308):
                self._explain(status, url)
                title, text = to_text(body, headers, url)
                return {"url": url, "title": title or host_of(url), "text": text, "cut": cut}
            if not headers.get("location"):
                break
            url = check_link(urljoin(url, headers["location"]))
        raise LinkError(f"{host_of(url)} kept sending the app to other addresses, so the page wasn't read.")

    async def _open(self, url, tell):
        """One request, without following redirects."""
        host = host_of(url)
        parsed = httpx.URL(url)
        limits = {"connect": 10, "read": 15, "write": 10, "pool": 5}
        try:
            async with httpcore.AsyncConnectionPool(network_backend=self.backend) as pool:
                async with pool.stream(
                    "GET", httpcore.URL(
                        scheme=parsed.raw_scheme, host=parsed.raw_host, port=parsed.port,
                        target=parsed.raw_path,
                    ),
                    headers={"Host": parsed.netloc.decode("ascii"), **HEADERS},
                    extensions={"timeout": limits},
                ) as reply:
                    headers = {
                        name.decode("latin-1").lower(): value.decode("latin-1")
                        for name, value in reply.headers
                    }
                    if reply.status != 200:
                        return reply.status, headers, b"", False
                    check_kind(headers.get("content-type", ""), host)
                    tell("reading")
                    body, cut = bytearray(), False
                    async for piece in reply.aiter_stream():
                        body += piece
                        if len(body) > MOST_BYTES:
                            cut = True
                            break
        except LinkError:
            raise
        except (httpcore.TimeoutException):
            raise LinkError(f"{host} took too long to answer, so the page wasn't read.") from None
        except (httpcore.NetworkError, httpcore.ProtocolError, OSError):
            raise LinkError(f"The app couldn't connect to {host}, so the page wasn't read.") from None
        body, more = unpack(bytes(body[:MOST_BYTES]), headers.get("content-encoding", ""), host)
        return 200, headers, body, cut or more

    @staticmethod
    def _explain(status, url):
        host = host_of(url)
        if status == 200:
            return
        if status in (401, 407):
            raise LinkError(f"{host} asks for a sign-in, so the page wasn't read. You can paste its text instead.")
        if status in (403, 429, 451, 999):
            raise LinkError(f"{host} doesn't let this app open the page. You can paste its text instead.")
        if status in (404, 410):
            raise LinkError(f"{host} says that page doesn't exist. Check the link.")
        raise LinkError(f"{host} answered with error {status}, so the page wasn't read.")


def host_of(url):
    try:
        return httpx.URL(url).host or "That site"
    except httpx.InvalidURL:
        return "That site"


def check_kind(content_type, host):
    kind = content_type.partition(";")[0].strip().lower()
    if kind in ("", "text/html", "application/xhtml+xml", "text/plain", "text/markdown"):
        return
    what = {"application/pdf": "a PDF file"}.get(kind) or {
        "image": "a picture", "video": "a video", "audio": "a sound file",
    }.get(kind.partition("/")[0], "a file, not a web page")
    raise LinkError(f"The link to {host} is {what}. Only web pages and plain text can be read.")


def unpack(body, encoding, host):
    """Undo compression, but never past the size limit."""
    encoding = encoding.strip().lower()
    if encoding in ("", "identity"):
        return body, False
    if encoding not in ("gzip", "x-gzip", "deflate"):
        raise LinkError(f"{host} sent the page in a form this app can't read.")
    try:
        opener = zlib.decompressobj(zlib.MAX_WBITS | 32)
        return opener.decompress(body, MOST_BYTES), bool(opener.unconsumed_tail)
    except zlib.error:
        raise LinkError(f"{host} sent the page in a form this app can't read.") from None


# ---- From a page to its text ----

SKIPPED = {"script", "style", "noscript", "template", "svg", "math", "iframe", "object", "canvas",
           "select", "button", "textarea", "audio", "video", "head"}
AROUND = {"nav", "footer", "aside", "form", "dialog"}  # rarely part of what a page says
EMPTY = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
         "track", "wbr"}
BLOCKS = {"p", "div", "section", "article", "main", "header", "h1", "h2", "h3", "h4", "h5", "h6",
          "ul", "ol", "li", "table", "tr", "blockquote", "pre", "figure", "figcaption", "dl", "dt",
          "dd", "br", "hr", "address", "details", "summary"}


class PageText(HTMLParser):
    def __init__(self, skipped):
        super().__init__(convert_charrefs=True)
        self.skipped = skipped
        self.hiding = None  # the tag that hides what is inside it, and how deep we are in it
        self.depth = 0
        self.main_depth = 0
        self.in_title = False
        self.title = ""
        self.better_title = ""
        self.parts = []
        self.main_parts = []
        self.scripts = 0
        self.password = False

    def _add(self, text):
        self.parts.append(text)
        if self.main_depth:
            self.main_parts.append(text)

    def handle_starttag(self, tag, attributes):
        found = {name: value or "" for name, value in attributes}
        if tag == "script":
            self.scripts += 1
        if tag == "input" and found.get("type", "").lower() == "password":
            self.password = True
        if tag == "meta" and found.get("property") == "og:title":
            self.better_title = found.get("content", "")
        if tag == "title" and not self.title and self.hiding in (None, "head"):
            self.in_title = True
        if self.hiding:
            if tag == "body" and self.hiding == "head":
                self.hiding = None
            else:
                self.depth += tag == self.hiding
                return
        style = found.get("style", "").replace(" ", "").lower()
        hidden = (
            "hidden" in found or found.get("aria-hidden") == "true"
            or "display:none" in style or "visibility:hidden" in style
        )
        if tag not in EMPTY and (tag in self.skipped or (hidden and tag not in ("html", "body"))):
            self.hiding, self.depth = tag, 1
            return
        if tag in ("main", "article"):
            self.main_depth += 1
        if tag in BLOCKS:
            self._add("\n- " if tag == "li" else "\n")
        elif tag in ("td", "th"):
            self._add(" ")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.hiding:
            if tag == self.hiding:
                self.depth -= 1
                if not self.depth:
                    self.hiding = None
            return
        if tag in BLOCKS:
            self._add("\n")
        if tag in ("main", "article") and self.main_depth:
            self.main_depth -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.hiding:
            self._add(data)


def tidy(text):
    """Drop characters that can't be seen, and squeeze spaces and empty lines."""
    text = "".join(
        letter for letter in text.replace("\r", "\n").replace("\xa0", " ")
        if letter in "\n\t" or (letter.isprintable() and not "\u200b" <= letter <= "\u200f")
    )
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line for line in lines if line != "-")).strip()


def decode(body, content_type):
    names = re.findall(r"charset=[\"']?([\w.:-]+)", content_type, re.IGNORECASE)
    names += [n.decode() for n in re.findall(rb"<meta[^>]+charset=[\"']?([\w.:-]+)", body[:4000], re.IGNORECASE)]
    if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        names.insert(0, "utf-16")
    for name in [*names, "utf-8"]:
        try:
            if codecs.lookup(name)._is_text_encoding:
                return body.decode(name, "replace")
        except (LookupError, UnicodeError):
            continue
    return body.decode("utf-8", "replace")


def to_text(body, headers, url):
    """Return the page's title and its readable text, or say why there is none."""
    host = host_of(url)
    kind = headers.get("content-type", "").partition(";")[0].strip().lower()
    raw = decode(body, headers.get("content-type", ""))
    if kind in ("text/plain", "text/markdown") or (not kind and "<" not in raw[:2000]):
        if "\0" in raw:
            raise LinkError(f"The link to {host} isn't text, so it wasn't read.")
        text = tidy(raw)
        if not text:
            raise LinkError(f"The page at {host} is empty.")
        return "", text

    page = PageText(SKIPPED | AROUND)
    page.feed(raw)
    text, main = tidy("".join(page.parts)), tidy("".join(page.main_parts))
    if len(main) > 400:
        text = main  # the article itself, without what stands around it
    elif len(text) < 200:
        whole = PageText(SKIPPED)  # some pages keep everything in a form or a menu
        whole.feed(raw)
        text = tidy("".join(whole.parts))
    title = " ".join(tidy(page.better_title or page.title).split())[:200]

    short = len(text) < 600
    if page.password and len(text) < 1500:
        raise LinkError(f"{host} asks for a sign-in, so the page wasn't read. You can paste its text instead.")
    if short and (len(text) < 40 or re.search(r"(enable|requires?|turn on|need)[^.]{0,30}javascript|just a moment", text, re.IGNORECASE)
                  or (page.scripts and len(text) < 200)):
        if not page.scripts and not text:
            raise LinkError(f"The page at {host} has no text to read.")
        raise LinkError(
            f"The page at {host} only shows its text in a full browser (it needs JavaScript), "
            "so it wasn't read. You can paste its text instead."
        )
    return title, text


def shorten_page(text, limit):
    """The beginning of a page that is too long, up to the end of a paragraph or sentence."""
    if len(text) <= limit:
        return text
    part = text[:limit]
    ends = [part.rfind("\n"), max(part.rfind(end) for end in (". ", "! ", "? "))+1, part.rfind(" ")]
    return part[:next((end for end in ends if end > limit * 0.7), limit)].rstrip()
