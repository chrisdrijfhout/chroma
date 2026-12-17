"""Hits of today: which SOUNDS are taking off right now, per genre.

Reads today's collection (raw_tiktok.json) and ranks sounds, not single
videos. A sound scores high when:
  - several different creators use it within the last few days (spread),
  - its videos get views fast (views per hour since posting),
  - it looks like an unsigned internet producer: the sound is an
    "original sound", the uploader is also the sound's author, or the
    captions mention producing (fl studio, prod, unreleased ...).

Output:
  - reports/daily_hits.json + reports/daily_hits.md (published to the
    `reports` branch by the workflow, so the daily Claude task can read it)
  - a row in the `insights` table (report_type = 'daily_hits')
  - the GitHub run summary page
"""
import json
import math
import os
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

TOP_PER_GENRE = 15
PRODUCER_WORDS = ["fl studio", "flstudio", "ableton", "prod", "producer", "unreleased", "my new", "new song",
                  "new track", "made this", "i made", "beat", "snippet", "out now", "out friday", "dropping"]


def producer_signal(sound, videos):
    reasons = []
    if sound["is_original"]:
        reasons.append("original sound")
    creators = {v["creator_username"] for v in videos if v.get("creator_username")}
    author = (sound["author"] or "").lower().replace(" ", "")
    if author and any(author in (c or "").lower() or (c or "").lower() in author for c in creators):
        reasons.append("uploader is the artist")
    text = " ".join((v.get("caption") or "").lower() for v in videos)
    words = [w for w in PRODUCER_WORDS if w in text]
    if words:
        reasons.append("captions: " + ", ".join(words[:3]))
    return reasons


def build(items, now=None):
    now = now or time.time()
    by_sound = defaultdict(list)
    for v in items:
        if v.get("sound_id"):
            by_sound[v["sound_id"]].append(v)

    rows = []
    for sid, vids in by_sound.items():
        first = vids[0]
        sound = {"id": sid, "title": first.get("sound_title"), "author": first.get("sound_author"),
                 "is_original": bool(first.get("sound_is_original"))}
        creators = {v.get("creator_username") for v in vids if v.get("creator_username")}
        views = sum(v.get("views") or 0 for v in vids)
        vph = sum((v.get("views") or 0) / max((now - v["created_at"]) / 3600, 1) for v in vids if v.get("created_at"))
        genres = defaultdict(int)
        for v in vids:
            genres[v.get("genre")] += 1
        reasons = producer_signal(sound, vids)
        # log scale so one mega-viral video can't drown out real spread
        score = math.log10(vph + 1) * 10 + min(len(creators), 10) * 6 + (12 if reasons else 0)
        best = max(vids, key=lambda v: v.get("views") or 0)
        rows.append({
            "sound_id": sid,
            "sound_title": sound["title"],
            "sound_author": sound["author"],
            "sound_url": f"https://www.tiktok.com/music/x-{sid}",
            "genre": max(genres, key=genres.get),
            "score": round(score, 1),
            "creators_using": len(creators),
            "videos": len(vids),
            "total_views": views,
            "views_per_hour": round(vph),
            "unsigned_signals": reasons,
            "likely_unsigned_producer": bool(reasons),
            "top_video": best.get("url"),
            "top_video_creator": best.get("creator_username"),
            "creators": sorted(c for c in creators if c)[:10],
        })

    report = {"date": date.today().isoformat(), "generated_at": datetime.now(timezone.utc).isoformat(), "genres": {}}
    for genre in sorted({r["genre"] for r in rows}):
        ranked = sorted((r for r in rows if r["genre"] == genre), key=lambda r: r["score"], reverse=True)
        report["genres"][genre] = ranked[:TOP_PER_GENRE]
    return report


def to_markdown(report):
    lines = [f"# Hits of today — {report['date']}", ""]
    for genre, rows in report["genres"].items():
        lines += [f"## {genre}", "", "| # | Sound | Creators using | Views/hour | Unsigned signals | Top video |",
                  "|---|---|---|---|---|---|"]
        for i, r in enumerate(rows, 1):
            sig = "; ".join(r["unsigned_signals"]) or "—"
            lines.append(f"| {i} | {r['sound_title']} — {r['sound_author']} | {r['creators_using']} | "
                         f"{r['views_per_hour']:,} | {sig} | [{r['top_video_creator']}]({r['top_video']}) |")
        lines.append("")
    return "\n".join(lines)


def main():
    items = json.loads(Path("raw_tiktok.json").read_text())
    report = build(items)
    md = to_markdown(report)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/daily_hits.json").write_text(json.dumps(report, indent=1))
    Path("reports/daily_hits.md").write_text(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(md)
    try:
        from supabase import create_client
        sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
        sb.table("insights").insert({
            "report_type": "daily_hits", "period_start": report["date"], "period_end": report["date"],
            "summary": md, "full_report": report,
        }).execute()
    except Exception as e:
        print(f"(could not save daily_hits to Supabase: {e})")
    print(md[:3000])


if __name__ == "__main__":
    main()
