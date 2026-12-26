import json
import os
from datetime import date
import config
from history_db import is_already_processed, mark_as_processed
from ollama_processor import format_with_ollama
from queue_manager import enqueue_article, load_queue
from scraper import NewsArticle

RAW_FILES = [
    os.path.join(config.BASE_DIR, "raw_fast.json"),
    os.path.join(config.BASE_DIR, "raw_spa.json"),
    config.RAW_PATH,
]


def _load_json(path: str):
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_json(path: str, items):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)



def _remove_url_from_raw(url: str):
    for path in RAW_FILES:
        if not os.path.exists(path):
            continue
        items = _load_json(path)
        kept = [x for x in items if x.get("url") != url]
        if len(kept) != len(items):
            _save_json(path, kept)


def run_ollama_on_raw():
    combined = []
    for path in RAW_FILES:
        for item in _load_json(path):
            combined.append((path, item))

    if not combined:
        print("[OLLAMA] Semua file raw kosong. Tidak ada yang perlu diolah.")
        return

    max_batch = 50
    batch = combined[:max_batch]
    print(f"[OLLAMA] Mengolah {len(batch)} dari {len(combined)} berita mentah menggunakan {config.OLLAMA_MODEL}...")

    processed_urls = set()
    failed_urls = set()

    for _, item in batch:
        url = item["url"]
        if is_already_processed(url, item["title"]):
            processed_urls.add(url)
            _remove_url_from_raw(url)
            continue

        art = NewsArticle(
            title=item["title"],
            url=url,
            published_date=date.fromisoformat(item["published_date"]),
            body_text=item["body_text"],
            image_url=item.get("image_url"),
            queued_image_relpath=item.get("queued_image_relpath"),
            source_name=item["source_name"],
            city_byline=item.get("city_byline", "JAKARTA"),
            default_labels=item.get("default_labels", ["Nasional", "Pemerintahan"]),
        )
        if len(art.body_text.strip()) < 350:
            print(f"[SKIP-PENDEK] Isi berita terlalu pendek (<350 char), tidak dimasukkan antrean: {art.title}")
            mark_as_processed(
                url=art.url,
                title=art.title,
                source_name=art.source_name,
                published_date=art.published_date.isoformat(),
                blogger_status="SKIPPED_SHORT",
            )
            processed_urls.add(url)
            _remove_url_from_raw(url)
            continue
        print(f"[OLLAMA] Memformat: {art.title}")
        try:
            formatted = format_with_ollama(art)
            q_item = {
                "source_url": art.url,
                "source_name": art.source_name,
                "original_title": art.title,
                "published_date": art.published_date.isoformat(),
                "image_url": art.image_url,
                "queued_image_relpath": art.queued_image_relpath,
                "formatted": formatted,
            }
            if enqueue_article(q_item):
                mark_as_processed(
                    url=art.url,
                    title=art.title,
                    source_name=art.source_name,
                    published_date=art.published_date.isoformat(),
                    blogger_status="QUEUED",
                )
                print(f"[QUEUE+] Siap posting PC: {formatted['judul']}")
            processed_urls.add(url)
            _remove_url_from_raw(url)
        except Exception as e:
            print(f"[ERROR] Gagal olah Ollama '{art.title}': {e}")
            failed_urls.add(url)

    # Bersihkan item yang sukses diolah dari masing-masing file raw
    for path in RAW_FILES:
        if not os.path.exists(path):
            continue
        items = _load_json(path)
        kept = [x for x in items if x.get("url") not in processed_urls]
        _save_json(path, kept)

    print(f"[OLLAMA SELESAI] Total antrean queue.json: {len(load_queue())}")


if __name__ == "__main__":
    run_ollama_on_raw()
