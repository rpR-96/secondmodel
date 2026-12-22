"""Stage 1 — Opportunity Hunter.

Pulls public signals for each theme from two reachable sources:
  * Hacker News (Algolia search API) — stories and comments, relevance + recent.
  * Google News RSS — recent headlines (`when:30d`) for change signals.

Reddit blocks this workspace (403), so it is not wired in; fetchers are plain
functions so another source can be added without touching the pipeline.
"""
import concurrent.futures
import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from . import vocab

UA = "discovery-cycle/0.1 (personal research tool)"
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/rss+xml, application/xml;q=0.9, */*;q=0.8"})
    last = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - network errors are data, not crashes
            last = e
            time.sleep(1.0 + attempt)
    raise last


def _clean(text, limit=280):
    text = html.unescape(TAG_RE.sub(" ", text or ""))
    text = WS_RE.sub(" ", text).strip()
    return text[:limit]


def _is_recent(date_str, days):
    try:
        d = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return False
    return d >= datetime.now(timezone.utc) - timedelta(days=days)


def _relevant(theme, blob):
    b = (blob or "").lower()
    return any(term in b for term in theme.get("relevance", []))


def fetch_hn(query, theme, days, recent=False, limit=8):
    """Return normalized HN signals for one query."""
    theme_id = theme["id"]
    params = {"query": query, "tags": "story", "hitsPerPage": str(limit)}
    endpoint = "search"
    if recent:
        endpoint = "search_by_date"
        cutoff = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
        params["numericFilters"] = "created_at_i>%d" % cutoff
    url = "https://hn.algolia.com/api/v1/" + endpoint + "?" + urllib.parse.urlencode(params)
    data = json.loads(_get(url).decode("utf-8"))
    out = []
    for h in data.get("hits") or []:
        title = h.get("title") or ""
        text = _clean("%s %s" % (title, h.get("story_text") or h.get("url") or ""))
        date = h.get("created_at") or ""
        if not _relevant(theme, title + " " + text):
            continue
        kind = classify("hn_story", title, text)
        if not kind:
            continue
        obj = str(h.get("objectID") or "")
        out.append({
            "id": "hn:" + obj,
            "theme": theme_id,
            "source": "hn_story",
            "type": kind,
            "title": _clean(title, 160),
            "text": text,
            "url": "https://news.ycombinator.com/item?id=" + obj,
            "author": h.get("author"),
            "date": date,
            "points": h.get("points"),
            "comments": h.get("num_comments"),
            "recent": bool(recent and _is_recent(date, days)),
        })
    return out


def fetch_hn_comments(query, theme, days, limit=6):
    """Recent HN comments for one query (people describing pain in their own words)."""
    theme_id = theme["id"]
    cutoff = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    params = {"query": query, "tags": "comment", "hitsPerPage": str(limit),
              "numericFilters": "created_at_i>%d" % cutoff}
    url = "https://hn.algolia.com/api/v1/search_by_date?" + urllib.parse.urlencode(params)
    data = json.loads(_get(url).decode("utf-8"))
    out = []
    for h in data.get("hits") or []:
        text = _clean(h.get("comment_text") or "", 280)
        if not _relevant(theme, (h.get("story_title") or "") + " " + text):
            continue
        kind = classify("hn_comment", h.get("story_title") or "", text)
        if not kind:
            continue
        obj = str(h.get("objectID") or "")
        out.append({
            "id": "hnc:" + obj,
            "theme": theme_id,
            "source": "hn_comment",
            "type": kind,
            "title": _clean(h.get("story_title") or "HN comment", 160),
            "text": text,
            "url": "https://news.ycombinator.com/item?id=" + obj,
            "author": h.get("author"),
            "date": h.get("created_at") or "",
            "points": None,
            "comments": None,
            "recent": True,
        })
    return out


def fetch_google_news(query, theme, limit=30):
    """Return normalized Google News RSS signals for one query (last 30 days)."""
    theme_id = theme["id"]
    q = query + " when:30d"
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    raw = _get(url)
    root = ET.fromstring(raw)
    out = []
    for item in root.iter("item"):
        title = _clean(item.findtext("title") or "", 220)
        link = (item.findtext("link") or "").strip()
        pub = item.findtext("pubDate") or ""
        outlet = _clean(item.findtext("source") or "", 60)
        # Google News titles end with " - Outlet"; drop that suffix for cleaner text.
        if outlet and title.endswith(" - " + outlet):
            title = title[: -(len(outlet) + 3)].strip()
        desc = _clean(item.findtext("description") or "", 280)
        if not _relevant(theme, title + " " + desc):
            continue
        kind = classify("google_news", title, title + " " + desc)
        if not kind:
            continue
        rid = "gn:" + hashlib.sha1(link.encode("utf-8")).hexdigest()[:12]
        out.append({
            "id": rid,
            "theme": theme_id,
            "source": "google_news",
            "type": kind,
            "title": title,
            "text": title,
            "url": link,
            "author": outlet or None,
            "date": pub,
            "points": None,
            "comments": None,
            "recent": True,
        })
        if len(out) >= limit:
            break
    return out


def classify(source, title, text):
    """Return 'pain', 'change' or None for one piece of text."""
    blob = "%s %s" % (title or "", text or "")
    if source in ("hn_story", "hn_comment"):
        if vocab.PAIN.search(blob):
            return "pain"
        if vocab.CHANGE.search(blob):
            return "change"
        if source == "hn_story" and (title or "").lower().startswith("ask hn"):
            return "pain"
        return None
    # News items count as change signals first, pain second; everything else is noise.
    if vocab.CHANGE.search(blob):
        return "change"
    if vocab.PAIN.search(blob):
        return "pain"
    return None


def _task(kind, theme, query, days):
    if kind == "hn_rel":
        return fetch_hn(query, theme, days, recent=False)
    if kind == "hn_recent":
        return fetch_hn(query, theme, days, recent=True)
    if kind == "hn_comment":
        return fetch_hn_comments(query, theme, days)
    if kind == "news":
        return fetch_google_news(query, theme)
    raise ValueError(kind)


def hunt(themes, days=180, max_workers=4, log=None):
    """Fetch all themes concurrently. Returns (signals_by_theme, stats).

    `log` is called with progress strings when provided.
    `days` is the recency window for HN recent-search soup; news uses 30 days.
    """
    tasks = []
    for t in themes:
        for q in t.get("hn_queries", []):
            tasks.append(("hn_rel", t, q))
            tasks.append(("hn_recent", t, q))
            tasks.append(("hn_comment", t, q))
        for q in t.get("news_queries", []):
            tasks.append(("news", t, q))

    by_theme = {t["id"]: [] for t in themes}
    stats = {"tasks": len(tasks), "ok": 0, "errors": [], "signals": 0}

    def run(task):
        kind, theme, q = task
        tid = theme["id"]
        try:
            return tid, kind, q, _task(kind, theme, q, days), None
        except Exception as e:  # noqa: BLE001
            return tid, kind, q, [], "%s: %s" % (type(e).__name__, e)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = [ex.submit(run, t) for t in tasks]
        for fut in concurrent.futures.as_completed(futures):
            tid, kind, q, items, err = fut.result()
            if err:
                stats["errors"].append({"theme": tid, "kind": kind, "query": q, "error": err})
            else:
                stats["ok"] += 1
            by_theme[tid].extend(items)

    # dedupe within a theme by signal id
    for tid, items in by_theme.items():
        seen = set()
        uniq = []
        for it in items:
            if it["id"] in seen:
                continue
            seen.add(it["id"])
            uniq.append(it)
        by_theme[tid] = uniq
        stats["signals"] += len(uniq)
        if log:
            log("  %-24s %3d signals" % (tid, len(uniq)))
    return by_theme, stats
