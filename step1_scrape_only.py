import argparse
import json
import os
import config
from history_db import is_already_processed
from queue_manager import is_in_queue
from scraper import fetch_all_sources


def _get_raw_path(group: str) -> str:
    if group == "fast":
        return os.path.join(config.BASE_DIR, "raw_fast.json")
    if group == "spa":
        return os.path.join(config.BASE_DIR, "raw_spa.json")
    return config.RAW_PATH


def _load_raw(path: str):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_raw(path: str, items):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def run_scrape_only(group: str = "all"):
    with open(config.SOURCES_PATH, "r", encoding="utf-8") as f:
        sources = json.load(f)

    raw_path = _get_raw_path(group)
    raw_list = _load_raw(raw_path)

    # Kumpulkan seluruh URL & judul dari raw_fast, raw_spa, raw_articles, dan queue.json agar 0% duplikat
    seen_urls = set()
    seen_titles = set()
    for p in (
        os.path.join(config.BASE_DIR, "raw_fast.json"),
        os.path.join(config.BASE_DIR, "raw_spa.json"),
        config.RAW_PATH,
    ):
        for x in _load_raw(p):
            if x.get("url"):
                seen_urls.add(x["url"])
            if x.get("title"):
                seen_titles.add(" ".join(x["title"].lower().split()))
    for q in _load_raw(config.QUEUE_PATH):
        if q.get("source_url"):
            seen_urls.add(q["source_url"])
        if q.get("original_title"):
            seen_titles.add(" ".join(q["original_title"].lower().split()))

    articles = fetch_all_sources(sources, group=group)
    added = 0

    for art in articles:
        norm_t = " ".join(art.title.lower().split())
        if (
            is_already_processed(art.url, art.title)
            or is_in_queue(art.url)
            or art.url in seen_urls
            or norm_t in seen_titles
        ):
            continue
        seen_urls.add(art.url)
        seen_titles.add(norm_t)

        raw_list.append(
            {
                "title": art.title,
                "url": art.url,
                "published_date": art.published_date.isoformat(),
                "body_text": art.body_text,
                "image_url": art.image_url,
                "queued_image_relpath": art.queued_image_relpath,
                "source_name": art.source_name,
                "city_byline": art.city_byline,
                "default_labels": art.default_labels,
            }
        )
        added += 1
        print(f"[RAW+:{group}] {art.title} ({art.published_date})")

    _save_raw(raw_path, raw_list)
    print(f"[SCRAPE {group.upper()} SELESAI] Baru: {added} | Total di {os.path.basename(raw_path)}: {len(raw_list)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", choices=["all", "fast", "spa"], default="all")
    args = parser.parse_args()
    run_scrape_only(group=args.group)
