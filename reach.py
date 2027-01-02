"""Things BB fetches from the internet: search, web pages, news, money and speed."""
import json
import ssl
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

try:
    import certifi
    CAFILE = certifi.where()
except ImportError:
    CAFILE = None

CURRENCIES = ("usd", "npr", "inr", "eur", "gbp", "aud", "cad", "jpy", "cny",
              "aed", "qar", "sar", "myr", "krw")


def _get(url, data=None, headers=None, timeout=20, limit=2_000_000):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "BB/4.0", **(headers or {})})
    ctx = ssl.create_default_context(cafile=CAFILE)
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read(limit)


def parse_exa(raw):
    """Text from an Exa MCP reply, which is JSON or a server-sent event."""
    lines = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
    msg = json.loads(lines[-1] if lines else raw)
    result = msg.get("result") or {}
    if "error" in msg or result.get("isError"):
        raise ValueError("the search service refused the request")
    return "\n".join(c.get("text", "") for c in result.get("content", [])
                     if c.get("type") == "text").strip()


def search(query):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "web_search_exa", "arguments": {"query": query, "numResults": 5}}}
    raw = _get("https://mcp.exa.ai/mcp", json.dumps(body).encode(),
               {"Content-Type": "application/json",
                "Accept": "application/json, text/event-stream"}).decode("utf-8", "replace")
    return parse_exa(raw)[:6000]


def read_page(url):
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    private = (host in ("localhost", "") or "." not in host
               or host.startswith(("127.", "10.", "192.168.", "169.254.")))
    if parts.scheme not in ("http", "https") or private or parts.username:
        raise ValueError("I can only read public web links")
    return _get("https://r.jina.ai/" + url, timeout=30).decode("utf-8", "replace")[:12000]


def parse_news(xml, count=6):
    return [i.findtext("title", "") for i in ET.fromstring(xml).findall(".//item")[:count]]


def news(topic=""):
    base = "https://news.google.com/rss"
    if topic:
        base += "/search?q=" + urllib.parse.quote(topic) + "&"
    else:
        base += "?"
    titles = parse_news(_get(base + "hl=en-NP&gl=NP&ceid=NP:en"))
    return "\n".join(f"{n}. {t}" for n, t in enumerate(titles, 1)) or "No news found."


def convert(amount, source, target):
    data = json.loads(_get("https://open.er-api.com/v6/latest/" + source.upper()))
    rate = data["rates"][target.upper()]
    return (f"{amount:g} {source.upper()} = {amount * rate:,.2f} {target.upper()} "
            f"(rates from open.er-api.com, {data.get('time_last_update_utc', '')[:16]})")


def speed():
    start = time.time()
    size = len(_get("https://speed.cloudflare.com/__down?bytes=5000000", timeout=60, limit=5_000_000))
    return f"Download speed: about {size * 8 / max(time.time() - start, 0.01) / 1e6:.1f} Mbps."
