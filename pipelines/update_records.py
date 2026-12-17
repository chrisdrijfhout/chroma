import os, hashlib, json
from datetime import datetime, timezone
import requests
from supabase import create_client

sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
BUCKET = "thumbnails"

# Computed ONCE, shared by every video/creator/sound touched in this run —
# this is what makes "the latest scrape" mean exactly one run, not a
# smeared window of several minutes.
RUN_TIMESTAMP = datetime.now(timezone.utc).isoformat()

def looks_like_original_sound(title):
    # Simple, deliberate: just check for the word "original" anywhere in
    # the sound's name. Catches "original sound", "sonido original", and
    # even mixed-language variants like "som original" — since "original"
    # itself is a common loanword TikTok keeps as-is across many
    # languages, this generalizes better than trying to list every full
    # phrase translation.
    if not title:
        return False
    return "original" in title.lower()


def get_oembed_thumbnail(video_url):
    if not video_url:
        return None
    try:
        resp = requests.get("https://www.tiktok.com/oembed", params={"url": video_url}, timeout=10)
        resp.raise_for_status()
        return resp.json().get("thumbnail_url")
    except Exception as e:
        print(f"  (oEmbed lookup failed: {e})")
        return None


def mirror_thumbnail(image_url, video_id_raw):
    if not image_url:
        print(f"  (no thumbnail available for {video_id_raw})")
        return None
    try:
        resp = requests.get(image_url, timeout=10, headers={
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://www.tiktok.com/",
        })
        resp.raise_for_status()
        filename = f"{hashlib.md5(str(video_id_raw).encode()).hexdigest()}.jpg"
        sb.storage.from_(BUCKET).upload(filename, resp.content, {"content-type": "image/jpeg", "upsert": "true"})
        return sb.storage.from_(BUCKET).get_public_url(filename)
    except Exception as e:
        print(f"  (thumbnail mirror skipped for {video_id_raw}: {e})")
        return None


def upsert_creator(item):
    username = item.get("creator_username") or "unknown"
    row = {
        "tiktok_username": username,
        "tiktok_user_id": item.get("creator_id"),
        "profile_url": f"https://www.tiktok.com/@{username}",
        "last_seen_at": RUN_TIMESTAMP,
    }
    res = sb.table("creators").upsert(row, on_conflict="tiktok_username").execute()
    return res.data[0]["id"]


def upsert_sound(item):
    music_id = item.get("sound_id")
    if not music_id:
        return None
    title = item.get("sound_title")
    artist = item.get("sound_author")
    is_original = item.get("sound_is_original")
    if is_original is None:
        is_original = looks_like_original_sound(title)
    row = {
        "tiktok_sound_id": str(music_id),
        "sound_name": title,
        "original_artist": artist,
        "is_original": is_original,
        "last_seen_at": RUN_TIMESTAMP,
    }
    res = sb.table("sounds").upsert(row, on_conflict="tiktok_sound_id").execute()
    return res.data[0]["id"]


def upsert_video(item, creator_id, sound_id):
    video_url = item.get("url") or ""
    video_id_raw = item["video_id"]

    raw_thumb = item.get("cover")
    thumbnail_url = mirror_thumbnail(raw_thumb, video_id_raw) or mirror_thumbnail(
        get_oembed_thumbnail(video_url), video_id_raw
    )

    row = {
        "tiktok_video_id": str(video_id_raw),
        "video_url": video_url,
        "creator_id": creator_id,
        "sound_id": sound_id,
        "caption": item.get("caption"),
        "published_at": datetime.fromtimestamp(item["created_at"], timezone.utc).isoformat() if item.get("created_at") else None,
        "thumbnail_url": thumbnail_url,
        "like_count_snapshot": item.get("likes", 0),
        "last_collected_at": RUN_TIMESTAMP,
    }
    res = sb.table("videos").upsert(row, on_conflict="tiktok_video_id").execute()
    video_id = res.data[0]["id"]

    sb.table("video_metrics").insert({
        "video_id": video_id,
        "view_count": item.get("views", 0),
        "like_count": item.get("likes", 0),
        "comment_count": item.get("comments", 0),
        "share_count": item.get("shares", 0),
    }).execute()
    return video_id


_tag_ids = {}


def link_tags(video_id, tags):
    """Remember which search terms found this video (hashtags table)."""
    for tag in tags:
        tag = tag.lower().lstrip("#")
        if tag not in _tag_ids:
            res = sb.table("hashtags").upsert({"tag": tag, "is_tracked": True}, on_conflict="tag").execute()
            _tag_ids[tag] = res.data[0]["id"]
        sb.table("video_hashtags").upsert(
            {"video_id": video_id, "hashtag_id": _tag_ids[tag]}, on_conflict="video_id,hashtag_id"
        ).execute()


def main():
    with open("raw_tiktok.json") as f:
        items = json.load(f)

    if not items:
        print("No items in raw_tiktok.json — nothing to process")
        return

    processed = 0
    failed = 0
    for item in items:
        try:
            creator_id = upsert_creator(item)
            sound_id = upsert_sound(item)
            video_id = upsert_video(item, creator_id, sound_id)
            link_tags(video_id, item.get("tags") or [])
            processed += 1
        except Exception as e:
            failed += 1
            print(f"Skipped one item due to error: {e}")
    print(f"Processed {processed} videos, skipped {failed}")


if __name__ == "__main__":
    main()
