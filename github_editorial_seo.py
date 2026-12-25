import json
import os
import re
import urllib.request
from datetime import datetime, timedelta

RAW_FILE = "raw_articles.json"
QUEUE_FILE = "queue.json"
MAX_AGE_DAYS = 10
BATCH_LIMIT = int(os.getenv("BATCH_LIMIT", "8"))

OLLAMA_URL = (os.getenv("OLLAMA_URL") or "http://127.0.0.1:11434/api/generate").strip()
OLLAMA_MODEL = (os.getenv("OLLAMA_MODEL") or "llama3.2:3b").strip()


def call_ollama(prompt: str) -> str:
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.2,
            "num_ctx": 4096,
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=240) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("response", "").strip()


def build_editorial_prompt(article: dict) -> str:
    return f"""
Anda adalah Editor Senior di media berita Liputan Kabar Kota (https://www.liputankabarkota.com).
Tugas Anda: menyunting ulang berita mentah berikut agar sesuai Kode Etik Jurnalistik (KEJ), kaidah 5W1H, EYD, dan SEO Google News.

ATURAN WAJIB:
1. Fakta 100% sesuai teks sumber. Dilarang menambah fakta, angka, nama, atau kutipan yang tidak ada di sumber.
2. Terapkan KEJ: netral, faktual, tidak menghakimi, gunakan asas praduga tak bersalah bila ada kasus hukum.
3. Jangan memotong isi berita. Pertahankan seluruh detail penting (tanggal, lokasi, pihak terlibat, angka, kutipan).
4. Hapus embel-embel sumber lama di akhir paragraf (seperti "(Ak/Ul, Diskomdigi)" atau copyright).
5. Gunakan Bahasa Indonesia jurnalistik yang rapi, paragraf pendek (2-3 kalimat per paragraf).

Keluarkan HANYA JSON valid dengan format:
{{
  "seo_title": "Judul SEO faktual 55-85 karakter",
  "meta_description": "Ringkasan SEO 140-155 karakter mengandung kata kunci utama",
  "focus_keywords": ["kata kunci 1", "kata kunci 2", "kata kunci 3"],
  "labels": ["{article.get('region', 'Jepara')}", "{article.get('category', 'Berita')}"],
  "image_caption": "1 kalimat faktual menjelaskan konteks foto",
  "image_alt": "Alt text singkat deskriptif untuk SEO gambar",
  "article_html": "<p>Paragraf pembuka 5W1H...</p><p>Paragraf isi...</p>"
}}

WILAYAH: {article.get('region', 'Indonesia')}
KATEGORI: {article.get('category', 'Berita')}
SUMBER JUDUL: {article['raw_title']}
SUMBER INSTANSI: {article['source']}
SUMBER ISI:
{article['raw_content']}
""".strip()


def build_newsarticle_schema(edited: dict, article: dict) -> dict:
    pub_date = article.get("published_at") or datetime.now().isoformat()
    return {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": edited.get("seo_title", article["raw_title"]),
        "description": edited.get("meta_description", ""),
        "image": article.get("images", []),
        "datePublished": pub_date,
        "dateModified": datetime.now().isoformat(),
        "publisher": {
            "@type": "Organization",
            "name": "Liputan Kabar Kota",
            "url": "https://www.liputankabarkota.com",
        },
        "mainEntityOfPage": "https://www.liputankabarkota.com",
    }


def extract_json_block(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def save_queue(queue: list):
    with open(QUEUE_FILE, "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)


def main():
    print(f"[INFO] Ollama: {OLLAMA_URL} | Model: {OLLAMA_MODEL} | Batch limit: {BATCH_LIMIT}")
    if not os.path.exists(RAW_FILE):
        print("raw_articles.json belum ada.")
        return

    with open(RAW_FILE, "r", encoding="utf-8") as f:
        raw_articles = json.load(f)

    cutoff_dt = datetime.now() - timedelta(days=MAX_AGE_DAYS)

    queue = []
    processed_ids = set()
    if os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, "r", encoding="utf-8") as f:
            try:
                queue = json.load(f)
                processed_ids = {q.get("id") for q in queue}
            except json.JSONDecodeError:
                queue = []

    pending = []
    for art in raw_articles:
        if art.get("id") in processed_ids:
            continue
        if len(art.get("raw_content", "")) < 450:
            continue
        pub_str = art.get("published_at")
        if pub_str:
            try:
                if datetime.fromisoformat(pub_str[:19]) < cutoff_dt:
                    continue
            except ValueError:
                pass
        pending.append(art)

    print(f"[INFO] Total antrean belum diedit: {len(pending)} | Diproses siklus ini: {min(len(pending), BATCH_LIMIT)}")
    if not pending:
        return

    new_edited = 0
    for art in pending[:BATCH_LIMIT]:
        try:
            prompt = build_editorial_prompt(art)
            raw_resp = call_ollama(prompt)
            edited = extract_json_block(raw_resp)
            if not edited or not edited.get("article_html"):
                print(f"[SKIP] Output JSON tidak valid: {art['raw_title']}")
                continue

            schema = build_newsarticle_schema(edited, art)
            item = {
                "id": art["id"],
                "region": art.get("region", "Indonesia"),
                "category": art.get("category", "Berita"),
                "source_url": art["url"],
                "source_name": art["source"],
                "images": art.get("images", []),
                "seo_title": edited["seo_title"],
                "meta_description": edited["meta_description"],
                "focus_keywords": edited.get("focus_keywords", []),
                "labels": edited.get("labels", []),
                "image_caption": edited.get("image_caption", ""),
                "image_alt": edited.get("image_alt", ""),
                "article_html": edited["article_html"],
                "published_at": art.get("published_at", datetime.now().isoformat()),
                "schema_json_ld": json.dumps(schema, ensure_ascii=False),
                "processed_at": datetime.now().isoformat(),
            }
            queue.append(item)
            processed_ids.add(art["id"])
            save_queue(queue)
            new_edited += 1
            print(f"[OK {new_edited}/{min(len(pending), BATCH_LIMIT)}] {item['seo_title']}")
        except Exception as e:
            print(f"[ERR] {art.get('raw_title')}: {e}")

    print(f"\n[SELESAI] Baru diedit siklus ini: {new_edited} | Total queue.json: {len(queue)} | Sisa antrean: {max(0, len(pending) - BATCH_LIMIT)}")


if __name__ == "__main__":
    main()
