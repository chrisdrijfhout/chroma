"""Collect fresh TikTok videos for every genre in config/search.json.

Data source: TikWM (see pipelines/tikwm.py). No Apify.
Everything that controls WHAT gets scraped lives in config/search.json,
so there are no hidden settings on some other website.

Old videos are dropped here, before anything reaches the database:
a video counts only if it was posted within max_age_days.
"""
import json
import time
from pathlib import Path

from tikwm import search_videos

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "config" / "search.json").read_text())


def collect():
    max_age_days = CONFIG.get("max_age_days", 7)
    per_term = CONFIG.get("per_term", 60)
    region = CONFIG.get("region") or None
    oldest_allowed = time.time() - max_age_days * 86400

    by_id = {}
    stats = {}
    for genre, terms in CONFIG["genres"].items():
        for term in terms:
            found = []
            for sort_type in CONFIG.get("sort_types", [0]):
                found += search_videos(term, max_items=per_term, max_age_days=max_age_days, region=region, sort_type=sort_type)
            fresh = [v for v in found if v["video_id"] and v["created_at"] and v["created_at"] >= oldest_allowed]
            stats[f"{genre}/{term}"] = (len(found), len(fresh))
            for v in fresh:
                v["genre"] = genre
                if v["video_id"] in by_id:
                    # same video found by several terms: keep every term as a tag
                    tags = by_id[v["video_id"]].setdefault("tags", [])
                    if term not in tags:
                        tags.append(term)
                else:
                    v["tags"] = [term]
                    by_id[v["video_id"]] = v

    print(f"{'search term':<32} {'found':>6} {'fresh':>6}")
    for key, (found, fresh) in stats.items():
        print(f"{key:<32} {found:>6} {fresh:>6}")
    return list(by_id.values())


if __name__ == "__main__":
    data = collect()
    with open("raw_tiktok.json", "w") as f:
        json.dump(data, f)
    print(f"Collected {len(data)} unique fresh videos")
    if not data:
        raise SystemExit("No videos collected — TikWM may be down or blocking this runner. Check the log above.")
