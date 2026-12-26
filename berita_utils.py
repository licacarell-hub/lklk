"""Aturan bersama: pembersihan paragraf, lokasi terbit, label, dan susunan HTML."""
import html
import re

VERSI = 3  # data dengan versi lama akan di-scrape / diolah ulang

# Penanda akhir artikel: semua teks sesudahnya dibuang
STOP_RE = re.compile(r"^(berita terkait|artikel terkait|related posts?|berita lainnya|"
                     r"related content|more on this|more from|share this page|tinggalkan (balasan|komentar)|leave a (reply|comment)|berita terpopuler)\b", re.I)
# Baris sampah: hanya berlaku untuk baris PENDEK agar paragraf berita tidak ikut hilang
SHORT_JUNK_RE = re.compile(r"(©|copyright|hak cipta|all rights reserved|baca juga|bagikan|share this|"
                           r"ikuti kami|klik di sini|^tags?\s*:|^link counter|^https?://\S+$|powered by|"
                           r"^(alamat|telepon|telp|email|fax)\b)", re.I)
ATTR_RE = re.compile(r"\s*\((?=[^)]*(?:diskominfo|diskomdigi|humas|red\b|tim\b|/))[^)]{2,45}\)\s*$", re.I)

CITIES = [
    "Jakarta Pusat", "Jakarta Selatan", "Jakarta Barat", "Jakarta Timur", "Jakarta Utara", "Jakarta",
    "Banda Aceh", "Jepara", "Semarang", "Kudus", "Demak", "Pati", "Rembang", "Blora", "Grobogan",
    "Surakarta", "Solo", "Salatiga", "Magelang", "Pekalongan", "Tegal", "Brebes", "Pemalang", "Batang",
    "Kendal", "Boyolali", "Klaten", "Sukoharjo", "Wonogiri", "Karanganyar", "Sragen", "Temanggung",
    "Wonosobo", "Purworejo", "Kebumen", "Banjarnegara", "Purbalingga", "Banyumas", "Purwokerto",
    "Cilacap", "Karimunjawa", "Yogyakarta", "Bandung", "Surabaya", "Medan", "Makassar", "Denpasar",
    "Palembang", "Batam", "Bogor", "Depok", "Tangerang", "Bekasi", "Malang", "Kupang", "Manado",
    "Balikpapan", "Samarinda", "Pontianak", "Banjarmasin", "Ambon", "Jayapura", "Mataram", "Padang",
    "Pekanbaru", "Jambi", "Bengkulu", "Bandar Lampung", "Serang", "Palu", "Kendari", "Gorontalo",
    "Ternate", "Sorong", "Merauke", "Cirebon", "Nusantara",
]
CITY_ALT = "|".join(map(re.escape, CITIES))
DATELINE_RE = re.compile(
    rf"^\s*(?i:({CITY_ALT}))(?:\s*,\s*[A-Za-z .]{{2,20}})?"
    r"(?:\s*[,(]\s*\d{1,2}[ /]\w+[ /]\d{4}\)?)?\s*(?:[–—]|-\s|\|)\s*")
UPPER_DATELINE_RE = re.compile(r"^\s*([A-Z][A-Z .]{2,25}?)(?:\s*,\s*[A-Z .]{2,20})?\s*[–—]\s*")

TOPICS = {
    "Kesehatan": r"kesehatan|puskesmas|rumah sakit|stunting|vaksin|penyakit",
    "Pendidikan": r"pendidikan|sekolah|siswa|mahasiswa|guru",
    "Ekonomi": r"ekonomi|umkm|harga|sembako|investasi|perdagangan|pajak|anggaran",
    "Pariwisata": r"wisata|wisatawan|pariwisata",
    "Teknologi": r"digital|teknologi|internet|siber|kecerdasan buatan",
    "Hukum": r"polisi|pengadilan|tersangka|hukum|narkoba|korupsi",
    "Bencana": r"bencana|banjir|gempa|longsor|kebakaran",
    "Budaya": r"budaya|seni|tradisi|wastra",
    "Pertanian": r"pertanian|petani|pupuk|panen|nelayan",
    "Lingkungan": r"lingkungan|sampah|iklim|emisi",
    "Olahraga": r"olahraga|atlet|turnamen|kejuaraan",
    "Politik": r"parlemen|pemilu|diplomasi|perang|sanksi",
}
JATENG = set("Jepara Semarang Kudus Demak Pati Rembang Blora Grobogan Surakarta Solo Salatiga Magelang "
             "Pekalongan Tegal Brebes Pemalang Batang Kendal Boyolali Klaten Sukoharjo Wonogiri Karanganyar "
             "Sragen Temanggung Wonosobo Purworejo Kebumen Banjarnegara Purbalingga Banyumas Purwokerto "
             "Cilacap Karimunjawa".split())
PROVINSI = {"Banda Aceh": "Aceh", "Bandung": "Jawa Barat", "Surabaya": "Jawa Timur", "Malang": "Jawa Timur",
            "Yogyakarta": "DI Yogyakarta", "Medan": "Sumatera Utara", "Makassar": "Sulawesi Selatan",
            "Denpasar": "Bali"}


def clean_paragraphs(paragraphs):
    result, seen = [], set()
    for p in paragraphs:
        p = ATTR_RE.sub("", " ".join(p.split())).strip()
        if len(p) < 100 and STOP_RE.search(p):
            break
        if len(p) < 3 or (len(p) < 140 and SHORT_JUNK_RE.search(p)) or p.lower() in seen:
            continue
        seen.add(p.lower())
        result.append(p)
    return result


def split_content(text):
    return clean_paragraphs(re.split(r"\n\s*\n+", text or ""))


def is_hoax(article):
    return bool(re.search(r"/berita-hoaks/|/hoaks-|^\s*\[?hoaks", 
                          article.get("url", "") + "\n" + article.get("raw_title", ""), re.I)
                or article.get("raw_title", "").upper().startswith("[HOAKS]"))


def detect_location(paragraphs, region="Indonesia"):
    """Return (lokasi, paragraf tanpa dateline lama). Lokasi diambil dari isi berita."""
    if not paragraphs:
        return region, paragraphs
    paras = list(paragraphs)
    m = DATELINE_RE.match(paras[0]) or UPPER_DATELINE_RE.match(paras[0])
    if m:
        paras[0] = paras[0][m.end():]
        return m.group(1).strip().title(), paras
    body = " ".join(paras[:6])
    days = r"(?:Senin|Selasa|Rabu|Kamis|Jumat|Jum’at|Sabtu|Minggu|Ahad)"
    m = (re.search(rf"\b({CITY_ALT})\b\s*,\s*(?:pada\s+)?(?:hari\s+)?{days}", body)
         or re.search(rf"\bdi\s+(?:Kota\s+|Kabupaten\s+)?({CITY_ALT})\b", body)
         or re.search(rf"\b({CITY_ALT})\b", body))
    return (m.group(1) if m else region), paras


def pick_topics(title, paragraphs):
    """Judul berbobot 3; topik hanya dipakai bila benar-benar dibahas (skor >= 3)."""
    lead = " ".join(paragraphs[:4]).lower()
    score = {}
    for name, pat in TOPICS.items():
        rx = rf"\b(?:{pat})\b"
        score[name] = 3 * len(re.findall(rx, title.lower())) + len(re.findall(rx, lead))
    return [n for n, v in sorted(score.items(), key=lambda x: -x[1]) if v >= 3][:2]


def make_labels(article, lokasi, paragraphs, title=None):
    title = title or article.get("raw_title", "")
    region = article.get("region", "Indonesia")
    if region == "Internasional":
        labels = ["Internasional", article.get("negara", "Dunia")]
    elif region in ("Jepara", "Jawa Tengah") or lokasi in JATENG:
        labels = ["Daerah", "Jawa Tengah"]
        if lokasi in JATENG:
            labels.append(lokasi)
        if region == "Jepara" or "Jepara" in title:
            labels.append("Jepara")
    else:
        labels = ["Nasional"]
        if lokasi != "Indonesia":
            labels += [PROVINSI.get(lokasi, "DKI Jakarta" if lokasi.startswith("Jakarta") else lokasi), lokasi]
    labels += pick_topics(title, paragraphs)
    if is_hoax(article):
        labels.append("Cek Fakta")
    return list(dict.fromkeys(labels))[:7]


def build_article_html(lokasi, ringkasan, paragraphs):
    """Ringkasan -> dateline Liputan Kabar Kota -> seluruh isi asli."""
    parts = [f'<div style="border-left:4px solid #c00;background:#f6f6f6;color:#222;padding:10px 14px;'
             f'margin:0 0 18px 0;"><b>Ringkasan Berita:</b> {html.escape(ringkasan)}</div>']
    for i, p in enumerate(paragraphs):
        prefix = f"<b>{html.escape(lokasi.upper())}, Liputan Kabar Kota</b> — " if i == 0 else ""
        parts.append(f"<p>{prefix}{html.escape(p)}</p>")
    return "\n".join(parts)
