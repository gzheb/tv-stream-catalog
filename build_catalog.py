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
    ("News", "https://iptv-org.github.io/iptv/categories/news.m3u", 75),
    ("Movies", "https://iptv-org.github.io/iptv/categories/movies.m3u", 75),
    ("Music", "https://iptv-org.github.io/iptv/categories/music.m3u", 75),
    ("Entertainment", "https://iptv-org.github.io/iptv/categories/entertainment.m3u", 75),
    ("Documentary", "https://iptv-org.github.io/iptv/categories/documentary.m3u", 75),
    ("Kids", "https://iptv-org.github.io/iptv/categories/kids.m3u", 75),
    ("Science", "https://iptv-org.github.io/iptv/categories/science.m3u", 75),
    ("Travel", "https://iptv-org.github.io/iptv/categories/travel.m3u", 75),
    ("Business", "https://iptv-org.github.io/iptv/categories/business.m3u", 75),
    ("Cooking", "https://iptv-org.github.io/iptv/categories/cooking.m3u", 75),
    ("Canada", "https://iptv-org.github.io/iptv/countries/ca.m3u", 75),
    ("USA", "https://iptv-org.github.io/iptv/countries/us.m3u", 75),
    ("UK", "https://iptv-org.github.io/iptv/countries/gb.m3u", 75),
    ("France", "https://iptv-org.github.io/iptv/countries/fr.m3u", 75),
    ("Germany", "https://iptv-org.github.io/iptv/countries/de.m3u", 75),
    ("Italy", "https://iptv-org.github.io/iptv/countries/it.m3u", 75),
    ("Albania", "https://iptv-org.github.io/iptv/countries/al.m3u", 75),
    ("English", "https://iptv-org.github.io/iptv/languages/eng.m3u", 75),
    ("French", "https://iptv-org.github.io/iptv/languages/fra.m3u", 75),
    ("Albanian", "https://iptv-org.github.io/iptv/languages/sqi.m3u", 75),
    ("Italian", "https://iptv-org.github.io/iptv/languages/ita.m3u", 75),
    ("German", "https://iptv-org.github.io/iptv/languages/deu.m3u", 75),
    ("Spanish", "https://iptv-org.github.io/iptv/languages/spa.m3u", 75),
    ("Public Domain Series", "https://raw.githubusercontent.com/onlinem3u/publicdomainm3u/main/series.m3u", 100),
    ("Nexonic Movies", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/vod/movies.m3u", 90),
    ("Nexonic Series", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/vod/series.m3u", 90),
    ("Open Media", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/media/all.m3u", 85),
    ("Legal Free Movies", "https://biskyt.github.io/legalFreeIPTVplaylist/movies.m3u", 90),
    ("Legal Free Series", "https://biskyt.github.io/legalFreeIPTVplaylist/series.m3u", 90),
    ("VOD Org", "https://vod-org.github.io/vod/index.m3u", 75),
]

ARCHIVE_FEEDS = [
    (
        "https://archive.org/advancedsearch.php"
        "?q=collection:(feature_films)+AND+mediatype:(movies)"
        "&fl[]=identifier,title&rows=100&page=1&output=json",
        "Classic Movies",
    ),
    (
        "https://archive.org/advancedsearch.php"
        "?q=collection:(moviesandfilms)+AND+mediatype:(movies)"
        "&fl[]=identifier,title&rows=100&page=1&output=json",
        "Movies & Films",
    ),
    (
        "https://archive.org/advancedsearch.php"
        "?q=collection:(opensource_movies)+AND+mediatype:(movies)"
        "&fl[]=identifier,title&rows=100&page=1&output=json",
        "Open Source Movies",
    ),
    (
        "https://archive.org/advancedsearch.php"
        "?q=mediatype:(movies)+AND+(subject:(%22television+series%22)+OR+collection:(classic_tv))"
        "&fl[]=identifier,title&rows=100&page=1&output=json",
        "Classic Series",
    ),
]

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


def infer_item_type(category: str, url: str) -> str:
    combined = f"{category} {url}".lower()
    if any(token in combined for token in ("vod", "movie", "movies", "series", "public domain", "archive.org")):
        if "live" not in combined and ".m3u8" not in combined:
            return "vod"
    return "live"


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
                "category": default_category or group or "General",
            }
        elif not line.startswith("#") and meta is not None:
            if is_valid_http_url(line):
                item_type = infer_item_type(meta["category"], line)
                prefix = "vod" if item_type == "vod" else "live"
                items.append({
                    "id": make_stable_id(prefix, line),
                    "title": meta["title"],
                    "type": item_type,
                    "category": meta["category"],
                    "streamUrl": line,
                    "posterUrl": meta["posterUrl"],
                })
            meta = None
            if len(items) >= limit:
                break

    return items


def resolve_archive_mp4(identifier: str) -> str | None:
    try:
        meta = fetch_json(f"https://archive.org/metadata/{urllib.parse.quote(identifier)}", timeout=10)
    except Exception:
        return None

    files = meta.get("files") or []
    mp4_names: list[str] = []
    for f in files:
        name = (f.get("name") or "").strip()
        if name.lower().endswith(".mp4") and "/" not in name:
            mp4_names.append(name)

    if not mp4_names:
        return None

    preferred = f"{identifier}.mp4"
    chosen = preferred if preferred in mp4_names else mp4_names[0]
    return f"https://archive.org/download/{urllib.parse.quote(identifier)}/{urllib.parse.quote(chosen)}"


def fetch_archive_items(query_url: str, category: str) -> list[dict]:
    data = fetch_json(query_url)
    docs = data.get("response", {}).get("docs", [])
    items: list[dict] = []

    for doc in docs:
        ident = (doc.get("identifier") or "").strip()
        title = re.sub(r"\s+", " ", (doc.get("title") or "")).strip()
        if not ident or not title:
            continue
        stream_url = resolve_archive_mp4(ident)
        if not stream_url:
            continue
        poster_url = f"https://archive.org/services/img/{urllib.parse.quote(ident)}"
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
            if err.code in (403, 405, 416):
                return item
            if method == "GET":
                return None
        except Exception:
            if method == "GET":
                return None
    return None


def validate_and_filter(raw_items: list[dict], check_reachability: bool = False, workers: int = 16) -> list[dict]:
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

    alive_ids = {x["id"] for x in alive}
    return [x for x in normalized if x["id"] in alive_ids]


def main() -> None:
    collected: list[dict] = []

    for category, m3u_url, limit in M3U_SOURCES:
        try:
            collected.extend(parse_m3u(m3u_url, category, limit))
        except Exception as exc:
            print(f"[WARN] M3U failed ({m3u_url}): {exc}")

    for query_url, category in ARCHIVE_FEEDS:
        try:
            collected.extend(fetch_archive_items(query_url, category))
        except Exception as exc:
            print(f"[WARN] Archive feed failed ({category}): {exc}")

    final_items = validate_and_filter(collected, check_reachability=False)

    output = {
        "items": final_items,
    }
    with open("streams.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(final_items)} items (from {len(collected)} raw) to streams.json")


if __name__ == "__main__":
    main()
 
