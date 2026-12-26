import json
import os
import re
import html
import urllib.request
from datetime import datetime, timedelta

RAW_FILE = "raw_articles.json"
QUEUE_FILE = "queue.json"
MAX_AGE_DAYS = 10
BATCH_LIMIT = int(os.getenv("BATCH_LIMIT", "8"))
MIN_LENGTH_RATIO = 0.65

OLLAMA_URL = (os.getenv("OLLAMA_URL") or "http://127.0.0.1:11434/api/generate").strip()
OLLAMA_MODEL = (os.getenv("OLLAMA_MODEL") or "llama3.2:3b").strip()


def call_ollama(prompt: str) -> str:
    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.2,
            "num_ctx": 8192,
            "num_predict": 2048,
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


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def build_full_html_from_raw(article: dict) -> str:
    """Fallback & merge anti-terpotong: susun seluruh paragraf asli sumber secara utuh tanpa schema JSON-LD."""
    region = (article.get("region") or "Indonesia").upper()
    raw_content = (article.get("raw_content") or "").strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n+", raw_content) if len(p.strip()) >= 18]
    if not paras:
        return ""
    html_parts = []
    for i, p in enumerate(paras):
        esc = html.escape(p)
        if i == 0:
            html_parts.append(f"<p><strong>{html.escape(region)}, Liputan Kabar Kota</strong> — {esc}</p>")
        else:
            html_parts.append(f"<p>{esc}</p>")
    return "\n".join(html_parts)


def build_editorial_prompt(article: dict, strict_retry: bool = False) -> str:
    extra_rule = ""
    if strict_retry:
        extra_rule = (
            "\nPERINGATAN KERAS: Jawaban sebelumnya TERPOTONG/TERLALU PENDEK. "
            "Tulis ulang SELURUH paragraf sumber dari awal sampai akhir tanpa satu pun paragraf yang dihilangkan!\n"
        )
    return f"""
Anda adalah Editor Senior di media berita Liputan Kabar Kota (https://www.liputankabarkota.com).
Tugas Anda: menyunting ulang berita mentah berikut secara LENGKAP DAN UTUH sesuai Kode Etik Jurnalistik (KEJ), kaidah 5W1H, EYD, dan SEO Google News.
{extra_rule}
ATURAN WAJIB:
1. Fakta 100% sesuai teks sumber. Dilarang menambah fakta, angka, nama, atau kutipan yang tidak ada di sumber.
2. Terapkan KEJ: netral, faktual, tidak menghakimi, gunakan asas praduga tak bersalah bila ada kasus hukum.
3. DILARANG MERINGKAS ATAU MEMOTONG ISI BERITA. Tulis ulang seluruh paragraf sumber secara lengkap — pertahankan semua nama, jabatan, tanggal, lokasi, angka, kutipan langsung, dan detail kegiatan.
4. Hapus embel-embel sumber lama di akhir paragraf (seperti "(Ak/Ul, Diskomdigi)" atau copyright).
5. Gunakan Bahasa Indonesia jurnalistik yang rapi, paragraf pendek (2-3 kalimat per paragraf), dan sisipkan subjudul <h2> yang relevan secara SEO untuk membagi bagian isi berita yang panjang.
6. JANGAN sertakan script schema JSON-LD di dalam article_html.

Keluarkan HANYA JSON valid dengan format:
{{
  "seo_title": "Judul SEO faktual 55-85 karakter mengandung kata kunci utama",
  "meta_description": "Ringkasan SEO 140-155 karakter mengandung kata kunci utama",
  "focus_keywords": ["kata kunci 1", "kata kunci 2", "kata kunci 3", "kata kunci 4"],
  "labels": ["{article.get('region', 'Jepara')}", "{article.get('category', 'Berita')}"],
  "image_caption": "1 kalimat faktual menjelaskan konteks foto",
  "image_alt": "Alt text singkat deskriptif untuk SEO gambar",
  "article_html": "<p><strong>{article.get('region', 'INDONESIA').upper()}, Liputan Kabar Kota</strong> — Paragraf pembuka 5W1H lengkap...</p><h2>Subjudul SEO Relevan</h2><p>Paragraf isi lengkap...</p>"
}}

WILAYAH: {article.get('region', 'Indonesia')}
KATEGORI: {article.get('category', 'Berita')}
SUMBER JUDUL: {article['raw_title']}
SUMBER INSTANSI: {article['source']}
SUMBER ISI:
{article['raw_content']}
""".strip()


def extract_json_block(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def remove_any_schema(html_text: str) -> str:
    """Pastikan tidak ada tag <script type='application/ld+json'> yang lolos."""
    return re.sub(r"<script[^>]*ld\+json[^>]*>.*?</script>", "", html_text or "", flags=re.IGNORECASE | re.DOTALL).strip()


def process_article(article: dict, llm_caller=call_ollama) -> dict | None:
    raw_len = len(strip_html(article.get("raw_content", "")))
    edited = None

    for attempt in (1, 2):
        prompt = build_editorial_prompt(article, strict_retry=(attempt == 2))
        raw_resp = llm_caller(prompt)
        candidate = extract_json_block(raw_resp)
        if not candidate or not candidate.get("article_html"):
            continue
        candidate["article_html"] = remove_any_schema(candidate["article_html"])
        out_len = len(strip_html(candidate["article_html"]))
        if out_len >= int(raw_len * MIN_LENGTH_RATIO):
            edited = candidate
            break
        edited = candidate

    if not edited:
        return None

    out_len = len(strip_html(edited.get("article_html", "")))
    if out_len < int(raw_len * MIN_LENGTH_RATIO):
        print(f"  [FALLBACK-UTUH] Output Ollama pendek ({out_len}/{raw_len} char), pakai isi penuh sumber + SEO Ollama.")
        final_html = build_full_html_from_raw(article)
    else:
        final_html = edited["article_html"]

    return {
        "id": article["id"],
        "region": article.get("region", "Indonesia"),
        "category": article.get("category", "Berita"),
        "source_url": article["url"],
        "source_name": article["source"],
        "images": article.get("images", []),
        "seo_title": edited.get("seo_title") or article["raw_title"],
        "meta_description": (edited.get("meta_description") or "")[:155],
        "focus_keywords": edited.get("focus_keywords", []),
        "labels": edited.get("labels", [article.get("region", "Indonesia"), article.get("category", "Berita")]),
        "image_caption": edited.get("image_caption", ""),
        "image_alt": edited.get("image_alt", article["raw_title"]),
        "article_html": final_html,
        "published_at": article.get("published_at", datetime.now().isoformat()),
        "processed_at": datetime.now().isoformat(),
    }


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
        if len(art.get("raw_content", "")) < 400:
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
            item = process_article(art)
            if not item:
                print(f"[SKIP] Output JSON tidak valid: {art['raw_title']}")
                continue

            queue.append(item)
            processed_ids.add(art["id"])
            save_queue(queue)
            new_edited += 1
            print(f"[OK {new_edited}/{min(len(pending), BATCH_LIMIT)}] {item['seo_title']} ({len(strip_html(item['article_html']))} char)")
        except Exception as e:
            print(f"[ERR] {art.get('raw_title')}: {e}")

    print(f"\n[SELESAI] Baru diedit siklus ini: {new_edited} | Total queue.json: {len(queue)} | Sisa antrean: {max(0, len(pending) - BATCH_LIMIT)}")


if __name__ == "__main__":
    main()
