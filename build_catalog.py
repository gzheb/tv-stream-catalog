import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

M3U_SOURCES = [
    ("Live Sports", "https://iptv-org.github.io/iptv/categories/sports.m3u", 75),
    ("Live TV", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8", 100),
]

ARCHIVE_MOVIES_URL = (
    "https://archive.org/advancedsearch.php"
    "?q=collection:(feature_films)+AND+mediatype:(movies)"
    "&fl[]=identifier,title&rows=30&page=1&output=json"
)

ARCHIVE_SERIES_URL = (
    "https://archive.org/advancedsearch.php"
    "?q=mediatype:(movies)+AND+(subject:(%22television+series%22)+OR+collection:(classic_tv))"
    "&fl[]=identifier,title&rows=30&page=1&output=json"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) StreamCatalogBuilder/1.0"
}


def is_valid_http_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def make_stable_id(prefix: str, url: str) -> str:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def fetch_text(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def fetch_json(url: str, timeout: int = 15) -> dict:
    return json.loads(fetch_text(url, timeout=timeout))


def parse_m3u(url: str, default_category: str, limit: int) -> list[dict]:
    lines = fetch_text(url).splitlines()
    items: list[dict] = []
    meta: dict[str, str] | None = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            logo_match = re.search(r'tvg-logo="([^"]*)"', line)
            group_match = re.search(r'group-title="([^"]*)"', line)
            title = re.sub(r"\s+", " ", line.split(",")[-1]).strip()
            logo = (logo_match.group(1) if logo_match else "").strip()
            group = (group_match.group(1) if group_match else "").strip()
            meta = {
                "title": title or "Live Channel",
                "posterUrl": logo if is_valid_http_url(logo) else "",
                "category": group or default_category,
            }
        elif not line.startswith("#") and meta is not None:
            if is_valid_http_url(line):
                items.append({
                    "id": make_stable_id("live", line),
                    "title": meta["title"],
                    "type": "live",
                    "category": meta["category"],
                    "streamUrl": line,
                    "posterUrl": meta["posterUrl"],
                })
            meta = None
            if len(items) >= limit:
                break

    return items


def fetch_archive_items(query_url: str, category: str) -> list[dict]:
    data = fetch_json(query_url)
    docs = data.get("response", {}).get("docs", [])
    items: list[dict] = []

    for doc in docs:
        ident = (doc.get("identifier") or "").strip()
        title = re.sub(r"\s+", " ", (doc.get("title") or "")).strip()
        if not ident or not title:
            continue
        stream_url = f"https://archive.org/download/{ident}/{ident}.mp4"
        poster_url = f"https://archive.org/services/img/{ident}"
        items.append({
            "id": make_stable_id("vod", stream_url),
            "title": title,
            "type": "vod",
            "category": category,
            "streamUrl": stream_url,
            "posterUrl": poster_url,
        })

    return items


def probe_url(item: dict, timeout: int = 5) -> dict | None:
    """Keeps items whose stream URL responds without a 404/410 or network failure."""
    url = item["streamUrl"]
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(
            url,
            headers={**HEADERS, "Range": "bytes=0-1023"} if method == "GET" else HEADERS,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if 200 <= status < 400:
                    return item
        except urllib.error.HTTPError as err:
            # Some live HLS servers reject HEAD or Range requests with 405/403/416
            if err.code in (403, 405, 416):
                return item
            if method == "GET":
                return None
        except Exception:
            if method == "GET":
                return None
    return None


def validate_and_filter(raw_items: list[dict], check_reachability: bool = True, workers: int = 16) -> list[dict]:
    seen_urls: set[str] = set()
    normalized: list[dict] = []

    for item in raw_items:
        url = item["streamUrl"].strip()
        if not is_valid_http_url(url) or url in seen_urls:
            continue
        seen_urls.add(url)
        normalized.append({
            "id": item["id"],
            "title": item["title"][:120],
            "type": "live" if item["type"] == "live" else "vod",
            "category": item["category"][:60] or "General",
            "streamUrl": url,
            "posterUrl": item["posterUrl"] if is_valid_http_url(item.get("posterUrl", "")) else "",
        })

    if not check_reachability or not normalized:
        return normalized

    alive: list[dict] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(probe_url, item): item for item in normalized}
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                alive.append(result)

    # Preserve original ordering after parallel probing
    alive_ids = {x["id"] for x in alive}
    return [x for x in normalized if x["id"] in alive_ids]


def main() -> None:
    collected: list[dict] = []

    for category, m3u_url, limit in M3U_SOURCES:
        try:
            collected.extend(parse_m3u(m3u_url, category, limit))
        except Exception as exc:
            print(f"[WARN] M3U failed ({m3u_url}): {exc}")

    for query_url, category in [
        (ARCHIVE_MOVIES_URL, "Classic Movies"),
        (ARCHIVE_SERIES_URL, "Classic Series"),
    ]:
        try:
            collected.extend(fetch_archive_items(query_url, category))
        except Exception as exc:
            print(f"[WARN] Archive feed failed ({category}): {exc}")

    final_items = validate_and_filter(collected, check_reachability=True)

    output = {
        "items": final_items,
    }
    with open("streams.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(final_items)} verified items (from {len(collected)} raw) to streams.json")


if __name__ == "__main__":
    main() 

Add build_catalog.py
