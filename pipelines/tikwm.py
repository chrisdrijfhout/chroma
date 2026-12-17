"""Small TikWM client shared by the collectors.

Two ways to call it:
- Free: https://www.tikwm.com/api/ (about 1 request per second, no key)
- Paid via RapidAPI: set RAPIDAPI_KEY and the same endpoints are called on
  tiktok-scraper7.p.rapidapi.com, with a higher rate limit.

Every function returns plain dicts in ONE normalized shape (see
normalize_video), so the rest of the pipeline never has to care which
API or field names were used.
"""
import os
import time
import requests

RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY")
RAPIDAPI_HOST = "tiktok-scraper7.p.rapidapi.com"
BASE_URL = f"https://{RAPIDAPI_HOST}" if RAPIDAPI_KEY else "https://www.tikwm.com/api"
MIN_SECONDS_BETWEEN_CALLS = 0.3 if RAPIDAPI_KEY else 1.2

_last_call = 0.0


def _get(path, params, retries=3):
    global _last_call
    headers = {"User-Agent": "Mozilla/5.0"}
    if RAPIDAPI_KEY:
        headers["X-RapidAPI-Key"] = RAPIDAPI_KEY
        headers["X-RapidAPI-Host"] = RAPIDAPI_HOST

    for attempt in range(retries):
        wait = MIN_SECONDS_BETWEEN_CALLS - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()
        try:
            resp = requests.get(f"{BASE_URL}/{path.lstrip('/')}", params=params, headers=headers, timeout=20)
            resp.raise_for_status()
            body = resp.json()
        except Exception as e:
            print(f"  TikWM {path} failed (attempt {attempt + 1}): {e}")
            time.sleep(2 * (attempt + 1))
            continue
        if body.get("code") == 0:
            return body.get("data") or {}
        # code -1 = rate limited on the free tier ("Free Api Limit: 1 request/second")
        print(f"  TikWM {path} returned code {body.get('code')}: {body.get('msg')}")
        time.sleep(2 * (attempt + 1))
    return {}


def normalize_video(v, found_by=None):
    """TikWM video -> Chroma's own shape."""
    author = v.get("author") or {}
    music = v.get("music_info") or {}
    username = author.get("unique_id") or ""
    video_id = str(v.get("video_id") or v.get("aweme_id") or v.get("id") or "")
    create_time = v.get("create_time")
    return {
        "video_id": video_id,
        "url": f"https://www.tiktok.com/@{username}/video/{video_id}" if username and video_id else None,
        "caption": v.get("title") or "",
        "created_at": int(create_time) if create_time else None,  # unix seconds
        "cover": v.get("origin_cover") or v.get("cover"),
        "views": v.get("play_count") or 0,
        "likes": v.get("digg_count") or 0,
        "comments": v.get("comment_count") or 0,
        "shares": v.get("share_count") or 0,
        "creator_username": username or None,
        "creator_id": str(author.get("id")) if author.get("id") else None,
        "sound_id": str(music.get("id")) if music.get("id") else None,
        "sound_title": music.get("title"),
        "sound_author": music.get("author"),
        "sound_is_original": music.get("original"),
        "found_by": found_by,
    }


def search_videos(keyword, max_items=60, max_age_days=7, region=None, sort_type=0):
    """Keyword search. publish_time asks TikTok for recent videos only;
    the caller ALSO filters on created_at, because the API filter isn't
    always respected."""
    # TikTok only accepts these publish windows (in days)
    allowed = [1, 7, 30, 90, 180]
    publish_time = next((d for d in allowed if d >= max_age_days), 180)

    results, cursor = [], 0
    while len(results) < max_items:
        params = {
            "keywords": keyword,
            "count": 30,
            "cursor": cursor,
            "publish_time": publish_time,
            "sort_type": sort_type,  # 0 = relevance, 1 = most liked, 3 = newest
        }
        if region:
            params["region"] = region
        data = _get("feed/search", params)
        videos = data.get("videos") or []
        if not videos:
            break
        results.extend(normalize_video(v, found_by=keyword) for v in videos)
        if not data.get("hasMore"):
            break
        cursor = data.get("cursor") or cursor + len(videos)
    return results[:max_items]


def music_info(sound_id):
    """Details for one sound, incl. how many videos use it (when TikWM returns it)."""
    return _get("music/info", {"url": sound_id})
