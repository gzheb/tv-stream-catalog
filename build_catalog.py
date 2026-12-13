import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

# 1. M3U sources (live channels across more countries + curated/open VOD playlists)
M3U_SOURCES = [
    ("Live Sports", "https://iptv-org.github.io/iptv/categories/sports.m3u", 75, "live"),
    ("Live TV", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8", 100, "live"),
    ("News", "https://iptv-org.github.io/iptv/categories/news.m3u", 60, "live"),
    ("Documentary", "https://iptv-org.github.io/iptv/categories/documentary.m3u", 60, "live"),
    ("Science", "https://iptv-org.github.io/iptv/categories/science.m3u", 50, "live"),
    # North & South America
    ("Canada", "https://iptv-org.github.io/iptv/countries/ca.m3u", 60, "live"),
    ("USA", "https://iptv-org.github.io/iptv/countries/us.m3u", 60, "live"),
    ("Mexico", "https://iptv-org.github.io/iptv/countries/mx.m3u", 50, "live"),
    ("Brazil", "https://iptv-org.github.io/iptv/countries/br.m3u", 50, "live"),
    ("Argentina", "https://iptv-org.github.io/iptv/countries/ar.m3u", 50, "live"),
    ("Chile", "https://iptv-org.github.io/iptv/countries/cl.m3u", 40, "live"),
    ("Colombia", "https://iptv-org.github.io/iptv/countries/co.m3u", 40, "live"),
    ("Peru", "https://iptv-org.github.io/iptv/countries/pe.m3u", 40, "live"),
    # Europe
    ("UK", "https://iptv-org.github.io/iptv/countries/gb.m3u", 60, "live"),
    ("Albania", "https://iptv-org.github.io/iptv/countries/al.m3u", 60, "live"),
    ("France", "https://iptv-org.github.io/iptv/countries/fr.m3u", 50, "live"),
    ("Germany", "https://iptv-org.github.io/iptv/countries/de.m3u", 50, "live"),
    ("Italy", "https://iptv-org.github.io/iptv/countries/it.m3u", 50, "live"),
    ("Spain", "https://iptv-org.github.io/iptv/countries/es.m3u", 50, "live"),
    ("Portugal", "https://iptv-org.github.io/iptv/countries/pt.m3u", 40, "live"),
    ("Netherlands", "https://iptv-org.github.io/iptv/countries/nl.m3u", 40, "live"),
    ("Belgium", "https://iptv-org.github.io/iptv/countries/be.m3u", 40, "live"),
    ("Switzerland", "https://iptv-org.github.io/iptv/countries/ch.m3u", 40, "live"),
    ("Austria", "https://iptv-org.github.io/iptv/countries/at.m3u", 40, "live"),
    ("Sweden", "https://iptv-org.github.io/iptv/countries/se.m3u", 40, "live"),
    ("Norway", "https://iptv-org.github.io/iptv/countries/no.m3u", 40, "live"),
    ("Denmark", "https://iptv-org.github.io/iptv/countries/dk.m3u", 40, "live"),
    ("Finland", "https://iptv-org.github.io/iptv/countries/fi.m3u", 40, "live"),
    ("Poland", "https://iptv-org.github.io/iptv/countries/pl.m3u", 40, "live"),
    ("Romania", "https://iptv-org.github.io/iptv/countries/ro.m3u", 40, "live"),
    ("Greece", "https://iptv-org.github.io/iptv/countries/gr.m3u", 40, "live"),
    ("Turkey", "https://iptv-org.github.io/iptv/countries/tr.m3u", 40, "live"),
    ("Russia", "https://iptv-org.github.io/iptv/countries/ru.m3u", 40, "live"),
    ("Ukraine", "https://iptv-org.github.io/iptv/countries/ua.m3u", 40, "live"),
    # Asia-Pacific & Middle East / Africa
    ("Australia", "https://iptv-org.github.io/iptv/countries/au.m3u", 50, "live"),
    ("New Zealand", "https://iptv-org.github.io/iptv/countries/nz.m3u", 40, "live"),
    ("Japan", "https://iptv-org.github.io/iptv/countries/jp.m3u", 40, "live"),
    ("South Korea", "https://iptv-org.github.io/iptv/countries/kr.m3u", 40, "live"),
    ("India", "https://iptv-org.github.io/iptv/countries/in.m3u", 50, "live"),
    ("UAE", "https://iptv-org.github.io/iptv/countries/ae.m3u", 40, "live"),
    ("Saudi Arabia", "https://iptv-org.github.io/iptv/countries/sa.m3u", 40, "live"),
    ("Egypt", "https://iptv-org.github.io/iptv/countries/eg.m3u", 40, "live"),
    # VOD M3U playlists
    ("Nexonic Movies", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/vod/movies.m3u", 90, "vod"),
    ("Nexonic Series", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/vod/series.m3u", 90, "vod"),
    ("Legal Free Movies", "https://biskyt.github.io/legalFreeIPTVplaylist/movies.m3u", 90, "vod"),
    ("Legal Free Series", "https://biskyt.github.io/legalFreeIPTVplaylist/series.m3u", 90, "vod"),
]

# 2. Custom JSON catalog URLs (must return {"items": [...]})
JSON_SOURCES = [
    # ("Custom VOD JSON", "https://example.com/custom-vod.json", "vod", "Custom Catalog"),
]

# 3. Official / Open REST APIs & Archives
NASA_SEARCH_QUERIES = [
    ("apollo launch", "Documentaries", 20),
    ("earth from space", "Documentaries", 20),
    ("hubble telescope", "Documentaries", 20),
]

LOC_VIDEO_QUERIES = [
    ("https://www.loc.gov/film-and-videos/?q=history&fo=json&c=25", "Documentaries"),
    ("https://www.loc.gov/film-and-videos/?q=silent+film&fo=json&c=25", "Classic Movies"),
]

COMMONS_VIDEO_QUERIES = [
    ("nature documentary", "Documentaries", 20),
    ("science experiment", "Documentaries", 20),
]

ARCHIVE_FEEDS = [
    (
        "https://archive.org/advancedsearch.php"
        "?q=collection:(feature_films)+AND+mediatype:(movies)"
        "&fl[]=identifier,title,year&rows=75&page=1&output=json",
        "Classic Movies",
    ),
    (
        "https://archive.org/advancedsearch.php"
        "?q=collection:(opensource_movies)+AND+mediatype:(movies)"
        "&fl[]=identifier,title,year&rows=75&page=1&output=json",
        "Documentaries",
    ),
    (
        "https://archive.org/advancedsearch.php"
        "?q=mediatype:(movies)+AND+(subject:(%22television+series%22)+OR+collection:(classic_tv))"
        "&fl[]=identifier,title,year&rows=75&page=1&output=json",
        "Classic Series",
    ),
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) UniversalStreamImporter/1.0"
}


def is_valid_http_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def detect_format(url: str) -> str:
    lower = url.lower().split("?", 1)[0]
    if lower.endswith(".m3u8"):
        return "hls"
    if lower.endswith(".mp4"):
        return "mp4"
    if lower.endswith(".webm"):
        return "webm"
    return "stream"


def normalize_title_key(title: str, year: int | None = None) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    return f"{cleaned}::{year or ''}"


def dedupe_key(entry: dict) -> str:
    imdb = (entry.get("imdbId") or "").strip().lower()
    if imdb:
        return f"imdb:{imdb}"
    tmdb = (entry.get("tmdbId") or "").strip().lower()
    if tmdb:
        return f"tmdb:{tmdb}"
    return f"title:{normalize_title_key(entry.get('title', ''), entry.get('year'))}"


def make_stable_id(prefix: str, key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def fetch_text(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def fetch_json(url: str, timeout: int = 15) -> dict:
    return json.loads(fetch_text(url, timeout=timeout))


def parse_m3u(url: str, default_category: str, limit: int, forced_type: str) -> list[dict]:
    lines = fetch_text(url).splitlines()
    items: list[dict] = []
    meta: dict[str, str] | None = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            logo_match = re.search(r'tvg-logo="([^"]*)"', line)
            imdb_match = re.search(r'tvg-imdb="([^"]*)"', line)
            tmdb_match = re.search(r'tvg-tmdb="([^"]*)"', line)
            title = re.sub(r"\s+", " ", line.split(",")[-1]).strip()
            logo = (logo_match.group(1) if logo_match else "").strip()
            meta = {
                "title": title or "Untitled",
                "posterUrl": logo if is_valid_http_url(logo) else "",
                "category": default_category or "General",
                "imdbId": (imdb_match.group(1) if imdb_match else "").strip(),
                "tmdbId": (tmdb_match.group(1) if tmdb_match else "").strip(),
            }
        elif not line.startswith("#") and meta is not None:
            if is_valid_http_url(line):
                items.append({
                    "title": meta["title"],
                    "type": forced_type,
                    "category": meta["category"],
                    "year": None,
                    "imdbId": meta["imdbId"],
                    "tmdbId": meta["tmdbId"],
                    "license": "Playlist / Provider Terms",
                    "source": default_category,
                    "posterUrl": meta["posterUrl"],
                    "streamUrl": line,
                })
            meta = None
            if len(items) >= limit:
                break

    return items


def fetch_json_catalog(url: str, default_type: str, default_category: str) -> list[dict]:
    data = fetch_json(url)
    raw_list = data.get("items") if isinstance(data, dict) else data
    if not isinstance(raw_list, list):
        return []

    items: list[dict] = []
    for obj in raw_list:
        if not isinstance(obj, dict):
            continue
        stream_url = (obj.get("streamUrl") or "").strip()
        title = re.sub(r"\s+", " ", (obj.get("title") or "")).strip()
        if not title or not is_valid_http_url(stream_url):
            continue
        year_val = obj.get("year")
        year = int(year_val) if str(year_val or "").isdigit() else None
        poster = (obj.get("posterUrl") or "").strip()
        items.append({
            "title": title,
            "type": (obj.get("type") or default_type).lower(),
            "category": (obj.get("category") or default_category).strip(),
            "year": year,
            "imdbId": (obj.get("imdbId") or "").strip(),
            "tmdbId": (obj.get("tmdbId") or "").strip(),
            "license": (obj.get("license") or "Custom JSON Source").strip(),
            "source": (obj.get("source") or default_category).strip(),
            "posterUrl": poster if is_valid_http_url(poster) else "",
            "streamUrl": stream_url,
        })
    return items


def fetch_nasa_videos(query: str, category: str, limit: int) -> list[dict]:
    search_url = (
        f"https://images-api.nasa.gov/search"
        f"?q={urllib.parse.quote(query)}&media_type=video"
    )
    data = fetch_json(search_url)
    entries = ((data.get("collection") or {}).get("items") or [])[:limit]
    results: list[dict] = []

    for entry in entries:
        data_arr = entry.get("data") or []
        links_arr = entry.get("links") or []
        if not data_arr:
            continue
        info = data_arr[0]
        title = re.sub(r"\s+", " ", (info.get("title") or "")).strip()
        nasa_id = (info.get("nasa_id") or "").strip()
        if not title or not nasa_id:
            continue

        poster_url = ""
        for lnk in links_arr:
            href = (lnk.get("href") or "").strip()
            if is_valid_http_url(href):
                poster_url = href
                break

        try:
            manifest = fetch_json(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(nasa_id)}", timeout=10)
        except Exception:
            continue

        mp4_url = ""
        for asset in manifest.get("collection", {}).get("items", []):
            href = (asset.get("href") or "").strip()
            if href.lower().endswith(".mp4") and is_valid_http_url(href):
                mp4_url = href
                break

        if not mp4_url:
            continue

        date_str = str(info.get("date_created") or "")
        year_match = re.search(r"\b(19\d{2}|20\d{2})\b", date_str)
        year = int(year_match.group(1)) if year_match else None

        results.append({
            "title": title,
            "type": "vod",
            "category": category,
            "year": year,
            "imdbId": "",
            "tmdbId": "",
            "license": "NASA Media Usage Guidelines (Public Domain / Non-Commercial Notice)",
            "source": "NASA Image and Video Library",
            "posterUrl": poster_url,
            "streamUrl": mp4_url,
        })

    return results


def fetch_loc_videos(query_url: str, category: str) -> list[dict]:
    data = fetch_json(query_url)
    results_list = data.get("results") or []
    items: list[dict] = []

    for row in results_list:
        title = re.sub(r"\s+", " ", (row.get("title") or "")).strip()
        if not title:
            continue

        poster_url = ""
        imgs = row.get("image_url") or []
        for candidate in imgs:
            if is_valid_http_url(candidate):
                poster_url = candidate
                break

        stream_url = ""
        for field in ("url", "id"):
            val = (row.get(field) or "").strip()
            if val.lower().endswith((".mp4", ".m3u8")) and is_valid_http_url(val):
                stream_url = val
                break

        if not stream_url:
            continue

        date_str = str(row.get("date") or "")
        year_match = re.search(r"\b(18\d{2}|19\d{2}|20\d{2})\b", date_str)
        year = int(year_match.group(1)) if year_match else None

        items.append({
            "title": title,
            "type": "vod",
            "category": category,
            "year": year,
            "imdbId": "",
            "tmdbId": "",
            "license": "Library of Congress Rights & Access Terms",
            "source": "Library of Congress",
            "posterUrl": poster_url,
            "streamUrl": stream_url,
        })

    return items


def fetch_commons_videos(query: str, category: str, limit: int) -> list[dict]:
    params = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:video",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|thumburl|extmetadata",
        "iiurlwidth": "480",
    })
    api_url = f"https://commons.wikimedia.org/w/api.php?{params}"
    data = fetch_json(api_url)
    pages = (data.get("query") or {}).get("pages") or {}
    items: list[dict] = []

    for _, page in pages.items():
        raw_title = (page.get("title") or "").removeprefix("File:")
        clean_title = re.sub(r"\.[a-z0-9]{2,5}$", "", raw_title, flags=re.I)
        clean_title = re.sub(r"[_\s]+", " ", clean_title).strip()
        ii_list = page.get("imageinfo") or []
        if not ii_list or not clean_title:
            continue
        info = ii_list[0]
        stream_url = (info.get("url") or "").strip()
        if not is_valid_http_url(stream_url):
            continue
        if not stream_url.lower().endswith((".webm", ".ogv", ".ogg", ".mp4")):
            continue

        poster_url = (info.get("thumburl") or "").strip()
        ext = info.get("extmetadata") or {}
        license_short = ((ext.get("LicenseShortName") or {}).get("value") or "Wikimedia Commons Open License").strip()

        items.append({
            "title": clean_title,
            "type": "vod",
            "category": category,
            "year": None,
            "imdbId": "",
            "tmdbId": "",
            "license": license_short,
            "source": "Wikimedia Commons",
            "posterUrl": poster_url if is_valid_http_url(poster_url) else "",
            "streamUrl": stream_url,
        })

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
        year_val = doc.get("year")
        year = int(year_val) if str(year_val or "").isdigit() else None
        poster_url = f"https://archive.org/services/img/{urllib.parse.quote(ident)}"

        items.append({
            "title": title,
            "type": "vod",
            "category": category,
            "year": year,
            "imdbId": "",
            "tmdbId": "",
            "license": "Internet Archive Public Domain / Open License",
            "source": "Internet Archive",
            "posterUrl": poster_url,
            "streamUrl": stream_url,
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


def merge_and_normalize(raw_items: list[dict], check_reachability: bool = False, workers: int = 16) -> list[dict]:
    grouped: dict[str, dict] = {}
    order: list[str] = []

    for item in raw_items:
        url = (item.get("streamUrl") or "").strip()
        title = re.sub(r"\s+", " ", (item.get("title") or "")).strip()
        if not title or not is_valid_http_url(url):
            continue

        item_type = "live" if item.get("type") == "live" else "vod"
        source_name = (item.get("source") or item.get("category") or "General").strip()[:60]
        license_info = (item.get("license") or "Unspecified").strip()[:120]
        poster = (item.get("posterUrl") or "").strip()
        valid_poster = poster if is_valid_http_url(poster) else ""

        candidate = {
            "title": title[:120],
            "type": item_type,
            "category": (item.get("category") or "General").strip()[:60],
            "year": item.get("year"),
            "imdbId": (item.get("imdbId") or "").strip(),
            "tmdbId": (item.get("tmdbId") or "").strip(),
            "license": license_info,
            "source": source_name,
            "posterUrl": valid_poster,
            "streamUrl": url,
        }

        key = f"{item_type}:{dedupe_key(candidate)}"
        source_obj = {
            "source": source_name,
            "license": license_info,
            "streamUrl": url,
            "format": detect_format(url),
        }

        if key not in grouped:
            order.append(key)
            grouped[key] = {
                "id": make_stable_id(item_type, key),
                "title": candidate["title"],
                "type": item_type,
                "category": candidate["category"],
                "year": candidate["year"],
                "imdbId": candidate["imdbId"],
                "tmdbId": candidate["tmdbId"],
                "license": candidate["license"],
                "source": candidate["source"],
                "posterUrl": candidate["posterUrl"],
                "streamUrl": candidate["streamUrl"],
                "sources": [source_obj],
            }
        else:
            existing = grouped[key]
            if not existing["posterUrl"] and candidate["posterUrl"]:
                existing["posterUrl"] = candidate["posterUrl"]
            if not existing["imdbId"] and candidate["imdbId"]:
                existing["imdbId"] = candidate["imdbId"]
            if not existing["tmdbId"] and candidate["tmdbId"]:
                existing["tmdbId"] = candidate["tmdbId"]
            existing_urls = {s["streamUrl"] for s in existing["sources"]}
            if url not in existing_urls:
                existing["sources"].append(source_obj)

    merged = [grouped[k] for k in order]

    if not check_reachability or not merged:
        return merged

    alive: list[dict] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(probe_url, item): item for item in merged}
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                alive.append(result)

    alive_ids = {x["id"] for x in alive}
    return [x for x in merged if x["id"] in alive_ids]


def main() -> None:
    collected: list[dict] = []

    for category, m3u_url, limit, forced_type in M3U_SOURCES:
        try:
            collected.extend(parse_m3u(m3u_url, category, limit, forced_type))
        except Exception as exc:
            print(f"[WARN] M3U failed ({m3u_url}): {exc}")

    for category, json_url, default_type, default_cat in JSON_SOURCES:
        try:
            collected.extend(fetch_json_catalog(json_url, default_type, default_cat))
        except Exception as exc:
            print(f"[WARN] JSON source failed ({json_url}): {exc}")

    for query, category, limit in NASA_SEARCH_QUERIES:
        try:
            collected.extend(fetch_nasa_videos(query, category, limit))
        except Exception as exc:
            print(f"[WARN] NASA search failed ({query}): {exc}")

    for query_url, category in LOC_VIDEO_QUERIES:
        try:
            collected.extend(fetch_loc_videos(query_url, category))
        except Exception as exc:
            print(f"[WARN] Library of Congress failed ({category}): {exc}")

    for query, category, limit in COMMONS_VIDEO_QUERIES:
        try:
            collected.extend(fetch_commons_videos(query, category, limit))
        except Exception as exc:
            print(f"[WARN] Wikimedia Commons failed ({query}): {exc}")

    for query_url, category in ARCHIVE_FEEDS:
        try:
            collected.extend(fetch_archive_items(query_url, category))
        except Exception as exc:
            print(f"[WARN] Archive feed failed ({category}): {exc}")

    final_items = merge_and_normalize(collected, check_reachability=False)

    output = {
        "items": final_items,
    }
    with open("streams.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(final_items)} deduplicated items (from {len(collected)} raw) to streams.json")


if __name__ == "__main__":
    main()


