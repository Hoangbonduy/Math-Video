"""Research provenance and a bounded public-HTML reader (no API credentials)."""

from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
from urllib.error import URLError
from urllib.parse import quote, urlencode, urlsplit, urljoin, urlunsplit
import urllib.request

from src.shared._workflow_store import WorkflowError, atomic_write, read_json
from src.shared.ai_utils import response_text

MAX_BYTES = 2_000_000
MAX_TEXT = 20_000
MAX_SOURCES = 2
_WIKIPEDIA_ENDPOINTS = (
    ("https://en.wikipedia.org/w/api.php", "https://en.wikipedia.org/wiki/"),
    ("https://vi.wikipedia.org/w/api.php", "https://vi.wikipedia.org/wiki/"),
)


class PageText(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "noscript", "form", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skipped = []
        self.parts = []
        self.title = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipped.append(tag)
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag in self.skipped:
            self.skipped = self.skipped[:self.skipped.index(tag)]
        if tag == "title":
            self.in_title = False

    def handle_data(self, text):
        if self.in_title:
            self.title.append(text)
        elif not self.skipped:
            self.parts.append(text)


def _public_target(url):
    try:
        if not isinstance(url, str) or len(url) > 4096:
            raise ValueError("Source URL is invalid or too long")
        parsed = urlsplit(url)
        if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Only public HTTP(S) URLs without credentials are allowed")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if port not in (80, 443):
            raise ValueError("Only standard web ports are allowed")
        addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global or ipaddress.ip_address(row[4][0]).is_multicast for row in addresses):
            raise ValueError("Private, loopback and reserved addresses are not allowed")
        return parsed, port, addresses[0][4][0]
    except (ValueError, OSError) as exc:
        raise WorkflowError("SOURCE_URL_REJECTED", str(exc)) from None


def fetch_html(url):
    original = url
    for _ in range(4):
        parsed, port, address = _public_target(url)
        connection_class = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
        connection = connection_class(parsed.hostname, port, timeout=15)
        # Pin the already checked IP, keeping Host and TLS SNI on the hostname.
        connection._create_connection = lambda target, timeout, source_address=None, ip=address, p=port: socket.create_connection((ip, p), timeout, source_address)
        try:
            connection.request("GET", urlunsplit(("", "", parsed.path or "/", parsed.query, "")),
                               headers={"User-Agent": "AI-Create-Video/Checkpoint4", "Accept": "text/html"})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if not location:
                    raise WorkflowError("SOURCE_FETCH_FAILED", "Redirect has no location")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise WorkflowError("SOURCE_FETCH_FAILED", f"Source returned HTTP {response.status}")
            content_type = response.getheader("Content-Type", "").lower()
            if not any(kind in content_type for kind in ("text/html", "application/xhtml+xml")):
                raise WorkflowError("SOURCE_UNSUPPORTED", "Only public HTML is supported")
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise WorkflowError("SOURCE_TOO_LARGE", "Source exceeds 2 MB")
            match = re.search(r"charset=([\w-]+)", content_type)
            encoding = match.group(1) if match else "utf-8"
            parser = PageText()
            parser.feed(raw.decode(encoding, errors="replace"))
            full_text = " ".join(" ".join(parser.parts).split())
            text = full_text[:MAX_TEXT]
            if len(text) < 200:
                raise WorkflowError("SOURCE_EMPTY", "Too little readable HTML text")
            return dict(url=original, final_url=url, title=" ".join(" ".join(parser.title).split()),
                        text=text, sha256=hashlib.sha256(text.encode()).hexdigest(),
                        raw_sha256=hashlib.sha256(raw).hexdigest(), truncated=len(full_text) > MAX_TEXT,
                        retrieved_at=datetime.now(timezone.utc).isoformat(), status="success")
        except (OSError, http.client.HTTPException, LookupError) as exc:
            raise WorkflowError("SOURCE_FETCH_FAILED", str(exc)) from None
        finally:
            connection.close()
    raise WorkflowError("SOURCE_FETCH_FAILED", "Too many redirects")


def citations(response):
    response_text(response)
    trace=response.get('codex',{})
    # Old cached responses counted every web tool item, including page opens.
    # Recompute from their durable CLI trace without altering response checksums.
    activity = trace
    if trace.get('trace_path'):
        try:
            events = [json.loads(line) for line in
                      (Path(trace['trace_path']) / 'events.jsonl').read_text(encoding='utf-8').splitlines()
                      if line.strip()]
            completed = any(event.get('type') == 'turn.completed' for event in events)
            session_matches = any(event.get('type') == 'thread.started' and
                                  event.get('thread_id') == trace.get('session_id') for event in events)
            if not completed or not session_matches:
                raise WorkflowError('RESEARCH_UNVERIFIED', 'Trace tìm kiếm chưa hoàn tất hoặc không khớp phiên Codex.')
            from src.shared.codex_client import search_activity
            activity = search_activity(events)
        except (OSError, ValueError, TypeError) as exc:
            raise WorkflowError('RESEARCH_UNVERIFIED', 'Không đọc được trace tìm kiếm Codex đã lưu.') from exc
    if response.get('usage',{}).get('billing_source') != 'codex_subscription':
        raise WorkflowError('RESEARCH_UNVERIFIED', 'Research response must come from the configured Codex subscription.')
    # A completed model response may suggest URLs without live search events.
    # These remain candidates until collect_sources fetches readable HTML.
    discovery = ('codex_search_candidate' if activity.get('search_performed')
                 else 'codex_url_candidate')
    found=[];seen=set()
    for source in trace.get('sources',[]):
        if not isinstance(source,dict):continue
        url=source.get('url');excerpt=source.get('excerpt')
        if isinstance(url,str) and url not in seen and isinstance(excerpt,str) and excerpt.strip():
            found.append(dict(url=url,title=source.get('title',''),search_excerpt=excerpt,discovery=discovery))
            seen.add(url)
    if not found:
        raise WorkflowError('RESEARCH_UNVERIFIED','Codex returned no independently verifiable source candidates.')
    return found[:10]


def _wiki_get_json(api_url, params, timeout):
    request = urllib.request.Request(
        f"{api_url}?{urlencode(params)}",
        headers={"User-Agent": "MathVideoResearch/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


_STOPWORDS = frozenset({
    "tại", "sao", "vì", "là", "gì", "như", "thế", "nào", "có", "thể", "lại",
    "của", "và", "hoặc", "trong", "cho", "với", "khi", "một", "những", "các",
    "này", "đó", "thì", "mà", "để", "không", "được", "bị", "về", "ra", "vào",
    "the", "and", "for", "why", "how", "what", "is", "are", "of", "in", "to",
})


def _wiki_queries_and_keywords(topic):
    raw = (topic or "").strip()
    paren_parts = [part.strip() for part in re.findall(r"\(([^()]{3,80})\)", raw) if part.strip()]
    main = re.sub(r"\([^()]*\)", " ", raw)
    cleaned_main = " ".join(re.findall(r"[^\W_]+", main))
    all_words = [w.lower() for w in re.findall(r"[^\W_]+", raw)]
    keywords = []
    seen_kw = set()
    for w in all_words:
        if len(w) >= 2 and w not in _STOPWORDS and w not in seen_kw:
            keywords.append(w)
            seen_kw.add(w)
    queries = []
    for candidate in paren_parts + [" ".join(keywords), cleaned_main]:
        q = " ".join(candidate.split())
        if len(q) >= 3 and q.lower() not in {x.lower() for x in queries}:
            queries.append(q)
    return queries[:3], keywords


def _is_wiki_relevant(title, text, keywords):
    if not keywords:
        return True
    haystack = f"{title} {text[:1200]}".lower()
    hits = sum(1 for kw in keywords if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", haystack))
    required = len(keywords) if len(keywords) <= 2 else max(2, (len(keywords) + 1) // 2)
    return hits >= required


def search_wikipedia(topic, brief=None, *, max_sources=MAX_SOURCES, timeout=5):
    """Fetch bounded, topic-relevant Wikipedia plain-text extracts via Action API without LLM tokens."""
    queries, keywords = _wiki_queries_and_keywords(topic if isinstance(topic, str) else "")
    if not queries or max_sources <= 0:
        return []
    has_vi = bool(re.search(r"[^\x00-\x7f]", topic or ""))
    endpoints = (_WIKIPEDIA_ENDPOINTS[1], _WIKIPEDIA_ENDPOINTS[0]) if has_vi else _WIKIPEDIA_ENDPOINTS
    for api_url, wiki_base in endpoints:
        for query in queries:
            try:
                search_data = _wiki_get_json(
                    api_url,
                    dict(action="query", list="search", srsearch=query, srlimit=3, format="json", utf8=1),
                    timeout,
                )
                hits = search_data.get("query", {}).get("search", [])
                titles = [item["title"] for item in hits[:3] if isinstance(item, dict) and item.get("title")]
                if not titles:
                    continue
                extract_data = _wiki_get_json(
                    api_url,
                    dict(
                        action="query",
                        prop="extracts|info",
                        inprop="url",
                        explaintext=1,
                        exchars=4000,
                        redirects=1,
                        titles="|".join(titles),
                        format="json",
                        utf8=1,
                    ),
                    timeout,
                )
            except (OSError, URLError, http.client.HTTPException, ValueError, TypeError, KeyError, TimeoutError):
                return []
            pages = extract_data.get("query", {}).get("pages", {})
            if not isinstance(pages, dict):
                continue
            by_title = {
                page.get("title"): page
                for page in pages.values()
                if isinstance(page, dict) and page.get("title")
            }
            ordered = []
            seen_ids = set()
            for title in titles:
                page = by_title.get(title)
                if page and id(page) not in seen_ids:
                    ordered.append(page)
                    seen_ids.add(id(page))
            for page in pages.values():
                if isinstance(page, dict) and id(page) not in seen_ids:
                    ordered.append(page)
                    seen_ids.add(id(page))
            sources = []
            for page in ordered:
                if len(sources) >= max_sources or "missing" in page:
                    break
                raw_extract = page.get("extract") or ""
                text = " ".join(raw_extract.split())[:MAX_TEXT]
                if len(text) < 120:
                    continue
                title = (page.get("title") or "").strip()
                if not _is_wiki_relevant(title, text, keywords):
                    continue
                page_url = page.get("fullurl") or page.get("canonicalurl") or (
                    wiki_base + quote(title.replace(" ", "_"))
                )
                sources.append(dict(
                    source_id=f"source_{len(sources) + 1:02}",
                    url=page_url,
                    final_url=page_url,
                    title=title,
                    text=text,
                    sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    raw_sha256=hashlib.sha256(raw_extract.encode("utf-8")).hexdigest(),
                    truncated=len(raw_extract) >= 3950 or len(text) >= MAX_TEXT,
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                    status="success",
                    discovery="wikipedia_api",
                ))
            if sources:
                return sources
    return []


def collect_sources(job_dir, response, *, fetcher=None, previous=None, exclude_urls=(), max_sources=MAX_SOURCES, min_sources=2):
    fetcher = fetcher or fetch_html
    sources = []
    for source in previous or []:
        if source.get("status") == "success" and hashlib.sha256(source["text"].encode()).hexdigest() == source["sha256"]:
            sources.append(dict(source))
    attempts_dir = job_dir / "sources"
    attempts_dir.mkdir(exist_ok=True)
    attempts = []
    for index, candidate in enumerate(citations(response)):
        if len(sources) >= max_sources:
            break
        if candidate["url"] in {s["url"] for s in sources} or candidate["url"] in exclude_urls:
            continue
        cache = attempts_dir / f"fetch_{index:02}.json"
        cached_attempts = 0
        retry = False
        if cache.exists():
            item = read_json(cache)
            if item.get("url") != candidate["url"]:
                raise WorkflowError("CACHE_CORRUPT", "Cached source does not match its citation")
            if item.get("status") == "success" and hashlib.sha256(item["text"].encode()).hexdigest() != item["sha256"]:
                raise WorkflowError("CACHE_CORRUPT", "Cached source text checksum changed")
            cached_attempts = item.get("fetch_attempts", 1)
            retry = item.get("status") == "failed" and cached_attempts < 2
        if not cache.exists() or retry:
            try:
                if urlsplit(candidate['url']).path.lower().endswith('.pdf'):
                    raise WorkflowError('SOURCE_UNSUPPORTED', 'PDF source skipped; trying the remaining HTML citations')
                item = fetcher(candidate["url"])
                if item.get("status") != "success" or hashlib.sha256(item["text"].encode()).hexdigest() != item["sha256"]:
                    raise WorkflowError("SOURCE_INVALID", "Fetched source checksum does not match text")
                item = dict(item, search_excerpt=candidate["search_excerpt"], discovery=candidate.get("discovery","codex_search_candidate"))
            except WorkflowError as exc:
                item = dict(url=candidate["url"], status="failed", error=str(exc))
            item["fetch_attempts"] = cached_attempts + 1
            atomic_write(cache, item)
        attempts.append(item)
        if item["status"] == "success":
            sources.append(item)
    for index, item in enumerate(sources):
        item["source_id"] = f"source_{index + 1:02}"
    atomic_write(job_dir / "source_attempts.json", attempts)
    if len(sources) < min_sources:
        msg = ("Need at least two successfully read HTML sources" if min_sources == 2
               else f"Need at least {min_sources} successfully read HTML sources")
        raise WorkflowError("RESEARCH_INSUFFICIENT", msg)
    return sources
