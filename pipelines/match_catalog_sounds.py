"""
Searches TikTok (via TikWM) for each catalog track by "artist track" name
and picks the video whose SOUND best matches the query. Validates each
match before saving it — a search-based lookup can return the wrong song,
so a bad match is discarded rather than trusted.
"""
import os
from difflib import SequenceMatcher
from supabase import create_client

from tikwm import search_videos, music_info

sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

MAX_TRACKS_PER_RUN = 150  # covers the full ~97-track catalog in one run
MATCH_CONFIDENCE_THRESHOLD = 0.45  # below this, the match is discarded


def search_sound(query, debug=False):
    """Returns the best-matching sound among search results, as a dict with
    title / authorName / musicId / videoCount keys."""
    videos = search_videos(query, max_items=30, max_age_days=180)
    best, best_conf = None, 0.0
    for v in videos:
        if not v.get("sound_id"):
            continue
        item = {"title": v.get("sound_title") or "", "authorName": v.get("sound_author") or "", "musicId": v["sound_id"]}
        conf = match_confidence(query, item)
        if conf > best_conf:
            best, best_conf = item, conf
    if not best:
        print(f"  (no result for query: {query!r})")
        return None
    info = music_info(best["musicId"]) or {}
    count = info.get("video_count") or info.get("videoCount")
    if isinstance(count, int):
        best["videoCount"] = count
    if debug:
        print(f"=== DEBUG best match for {query!r}: {best}")
    return best


def extract_sound_id(item):
    for key in ["musicId", "music_id", "id", "soundId"]:
        if key in item:
            return item[key]
    return None


def extract_video_count(item):
    for key in ["videoCount", "video_count", "usageCount"]:
        val = item.get(key)
        if isinstance(val, int):
            return val
    return None


def match_confidence(query, item):
    """Compares the search query against the matched item's own title +
    artist text. Returns a 0-1 similarity score — low scores mean the
    search likely returned the wrong song entirely."""
    title = item.get("title") or item.get("musicName") or ""
    artist = item.get("authorName") or item.get("artist") or item.get("musicAuthor") or ""
    candidate_text = f"{artist} {title}".lower().strip()
    query_text = query.lower().strip()
    if not candidate_text:
        return 0.0
    return SequenceMatcher(None, query_text, candidate_text).ratio()


def main():
    tracks = sb.table("label_playlist_tracks").select("id, track_name, artist_names") \
        .is_("tiktok_sound_id_match", "null") \
        .limit(MAX_TRACKS_PER_RUN).execute().data or []

    print(f"Matching {len(tracks)} catalog tracks (capped at {MAX_TRACKS_PER_RUN})")

    matched, skipped, no_result = 0, 0, 0

    for i, t in enumerate(tracks):
        first_artist = (t["artist_names"] or "").split(",")[0].strip()
        query = f"{first_artist} {t['track_name']}"

        try:
            item = search_sound(query, debug=(i == 0))
            if not item:
                no_result += 1
                continue

            confidence = match_confidence(query, item)
            title = item.get("title") or item.get("musicName") or "?"

            if confidence < MATCH_CONFIDENCE_THRESHOLD:
                print(f"  SKIPPED (low confidence {confidence:.2f}): {query!r} -> {title!r}")
                skipped += 1
                continue

            sound_id = extract_sound_id(item)
            video_count = extract_video_count(item)
            print(f"  MATCHED (confidence {confidence:.2f}): {query!r} -> {title!r} (sound_id={sound_id}, videos={video_count})")

            sb.table("label_playlist_tracks").update({
                "tiktok_sound_id_match": sound_id,
                "tiktok_video_count": video_count,
            }).eq("id", t["id"]).execute()
            matched += 1
        except Exception as e:
            print(f"  Error matching {query!r}: {e}")

    print(f"Done — {matched} matched, {skipped} skipped as low-confidence, {no_result} had no result")


if __name__ == "__main__":
    main()
