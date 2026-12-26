"""Aturan bersama: pembersihan paragraf, lokasi terbit, label, dan susunan HTML."""
import html
import re

VERSI = 3  # data dengan versi lama akan di-scrape / diolah ulang

# Penanda akhir artikel: semua teks sesudahnya dibuang
STOP_RE = re.compile(
    r"^(berita terkait|artikel terkait|related posts?|related articles?|berita lainnya|"
    r"related content|more on this|more from|share this page|share this article|"
    r"you might also like|you may also like|recommended for you|trending now|"
    r"all categories|previous post|next post|post navigation|artikel sebelumnya|artikel selanjutnya|"
    r"tinggalkan (balasan|komentar)|leave a (reply|comment)|berita terpopuler|"
    r"subscribe to|berlangganan newsletter|ikuti kanal kami|tulis komentar)\b",
    re.I,
)

# Baris sampah di awal/tengah artikel (hanya baris pendek agar paragraf berita tidak ikut hilang)
SHORT_JUNK_RE = re.compile(
    r"(©|copyright|hak cipta|all rights reserved|"
    r"baca juga|lihat juga|simak juga|also read|read also|read more|selengkapnya|"
    r"bagikan|share this|share on|tweet|pin it|copy link|salin tautan|"
    r"ikuti kami|follow us|klik di sini|click here|"
    r"^tags?\s*:|^kategori\s*:|^category\s*:|^label\s*:|^topik\s*:|"
    r"^home\s*[›>»/|]|^beranda\s*[›>»/|]|^all categories\b|^uncategorized\b|"
    r"\b\d+\s*min\s*read\b|\b\d+\s*menit\s*baca\b|"
    r"^(admin|editor|redaksi|penulis|author|posted by|ditulis oleh)\b|"
    r"^diterbitkan\s*:\s*|^published\s*:\s*|^updated\s*:\s*|"
    r"^link counter|^https?://\S+$|powered by|"
    r"^(alamat|telepon|telp|email|fax|whatsapp|wa|search|cari|menu|navigation|skip to content)\b|"
    r"^(iklan|advertisement|sponsored|advertorial)$|"
    r"^(facebook|twitter|instagram|youtube|tiktok|telegram|linkedin|x)(\s+|$))",
    re.I,
)

# Hapus atribusi inisial/instansi di akhir paragraf, mis. (Ak/Ul, Diskomdigi Jateng)
ATTR_RE = re.compile(
    r"\s*\((?=[^)]*(?:diskominfo|diskomdigi|humas|red\b|tim\b|/))[^)]{2,45}\)\s*$",
    re.I,
)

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
    r"(?:\s*[,(]\s*\d{1,2}[ /]\w+[ /]\d{4}\)?)?\s*(?:[–—]|-\s|\|)\s*"
)
UPPER_DATELINE_RE = re.compile(r"^\s*([A-Z][A-Z .]{2,25}?)(?:\s*,\s*[A-Z .]{2,20})?\s*[–—]\s*")

# Selaras dengan kategori/label utama liputankabarkota.com
TOPICS = {
    "Kabar Kepolisian": r"polres|polda|polsek|polri|kapolres|kapolda|kamtibmas|sambang|pengamanan|operasi zebra|lalu lintas|satlantas",
    "Hukum & Kriminal": r"tersangka|terdakwa|pengadilan|kejaksaan|pidana|penjara|narkoba|korupsi|penipuan|pencurian|pembunuhan|pemerasan|kuhp",
    "Pemerintahan": r"pemkab|pemprov|pemkot|bupati|wabup|gubernur|walikota|sekda|diskominfo|ppid|dprd|kementerian|menteri|presiden|rkpd|apbd",
    "Ketenagakerjaan": r"ketenagakerjaan|tenaga kerja|pekerja|buruh|umk|upah|phk|disnaker|kemnaker|serikat pekerja|lowongan kerja",
    "Ekonomi": r"ekonomi|umkm|harga|sembako|investasi|perdagangan|pajak|anggaran|inflasi|ekspor|impor|keuangan",
    "Kesehatan": r"kesehatan|puskesmas|rumah sakit|rsud|stunting|vaksin|penyakit|kanker|dokter|medis",
    "Pendidikan": r"pendidikan|sekolah|siswa|mahasiswa|guru|universitas|kampus|kurikulum|belajar",
    "Teknologi": r"digital|teknologi|internet|siber|kecerdasan buatan|\bai\b|aplikasi|portal|open data|komdigi",
    "Olahraga": r"olahraga|atlet|turnamen|kejuaraan|lomba|popda|akuatik|lari|sepak bola",
    "Pariwisata": r"wisata|wisatawan|pariwisata|destinasi|hotel|tiket-el",
    "Bencana": r"bencana|banjir|gempa|longsor|kebakaran|kekeringan|cuaca ekstrem|bmkg|bnpb",
    "Budaya": r"budaya|seni|tradisi|wastra|batik|tenun|ukir",
    "Pertanian": r"pertanian|petani|pupuk|panen|nelayan|pangan",
    "Lingkungan": r"lingkungan|sampah|iklim|emisi|hutan",
    "Politik": r"parlemen|pemilu|kpu|bawaslu|diplomasi|sanksi",
}

JATENG = set(
    "Jepara Semarang Kudus Demak Pati Rembang Blora Grobogan Surakarta Solo Salatiga Magelang "
    "Pekalongan Tegal Brebes Pemalang Batang Kendal Boyolali Klaten Sukoharjo Wonogiri Karanganyar "
    "Sragen Temanggung Wonosobo Purworejo Kebumen Banjarnegara Purbalingga Banyumas Purwokerto "
    "Cilacap Karimunjawa".split()
)
PROVINSI = {
    "Banda Aceh": "Aceh",
    "Bandung": "Jawa Barat",
    "Surabaya": "Jawa Timur",
    "Malang": "Jawa Timur",
    "Yogyakarta": "DI Yogyakarta",
    "Medan": "Sumatera Utara",
    "Makassar": "Sulawesi Selatan",
    "Denpasar": "Bali",
}


def clean_paragraphs(paragraphs, title=""):
    result, seen = [], set()
    norm_title = " ".join((title or "").lower().split())
    for p in paragraphs:
        p = ATTR_RE.sub("", " ".join(p.split())).strip()
        if not p:
            continue
        # Hentikan begitu masuk area footer / artikel terkait
        if len(p) < 120 and STOP_RE.search(p):
            break
        # Buang breadcrumb, byline penulis, waktu baca, "Also Read:", sosmed, dll.
        if len(p) < 3 or (len(p) < 160 and SHORT_JUNK_RE.search(p)):
            continue
        # Buang baris yang hanya mengulang judul artikel persis
        if norm_title and p.lower() == norm_title:
            continue
        if p.lower() in seen:
            continue
        seen.add(p.lower())
        result.append(p)
    return result


def split_content(text, title=""):
    return clean_paragraphs(re.split(r"\n\s*\n+", text or ""), title=title)


def is_hoax(article):
    return bool(
        re.search(
            r"/berita-hoaks/|/hoaks-|^\s*\[?hoaks",
            article.get("url", "") + "\n" + article.get("raw_title", ""),
            re.I,
        )
        or article.get("raw_title", "").upper().startswith("[HOAKS]")
    )


def detect_location(paragraphs, region="Indonesia"):
    """Return (lokasi, paragraf bersih mulai dari paragraf ber-dateline)."""
    if not paragraphs:
        return region, paragraphs
    paras = list(paragraphs)

    # Cari dateline di 5 paragraf pertama; buang baris header/breadcrumb di atasnya
    for idx in range(min(5, len(paras))):
        m = DATELINE_RE.match(paras[idx]) or UPPER_DATELINE_RE.match(paras[idx])
        if m:
            lokasi = m.group(1).strip().title()
            paras[idx] = paras[idx][m.end():].strip()
            return lokasi, [p for p in paras[idx:] if p]

    # Fallback jika artikel tidak memiliki dateline resmi
    body = " ".join(paras[:6])
    days = r"(?:Senin|Selasa|Rabu|Kamis|Jumat|Jum’at|Sabtu|Minggu|Ahad)"
    m = (
        re.search(rf"\b({CITY_ALT})\b\s*,\s*(?:pada\s+)?(?:hari\s+)?{days}", body)
        or re.search(rf"\bdi\s+(?:Kota\s+|Kabupaten\s+)?({CITY_ALT})\b", body)
        or re.search(rf"\b({CITY_ALT})\b", body)
    )
    return (m.group(1) if m else region), paras


def pick_topics(title, paragraphs):
    """Judul berbobot 3; topik yang jelas dibahas (skor >= 2) ikut diambil."""
    lead = " ".join(paragraphs[:4]).lower()
    title_l = title.lower()
    score = {}
    for name, pat in TOPICS.items():
        rx = rf"\b(?:{pat})\b"
        score[name] = 3 * len(re.findall(rx, title_l)) + len(re.findall(rx, lead))
    return [n for n, v in sorted(score.items(), key=lambda x: -x[1]) if v >= 2][:3]


def make_labels(article, lokasi, paragraphs, title=None):
    """Pastikan label SELALU terisi dan selaras dengan kategori liputankabarkota.com."""
    title = title or article.get("raw_title", "")
    region = article.get("region", "Indonesia")
    cat = (article.get("category") or "").strip()

    if region == "Internasional":
        labels = ["Internasional", article.get("negara", "Dunia")]
    elif region in ("Jepara", "Jawa Tengah") or lokasi in JATENG:
        labels = ["Daerah", "Jawa Tengah"]
        if lokasi in JATENG:
            labels.append(lokasi)
        if region == "Jepara" or "jepara" in title.lower():
            labels.append("Jepara")
    else:
        labels = ["Nasional"]
        if lokasi and lokasi != "Indonesia":
            labels.append(PROVINSI.get(lokasi, "DKI Jakarta" if lokasi.startswith("Jakarta") else lokasi))
            labels.append(lokasi)

    # Tambahkan topik dominan dari isi & judul
    topics = pick_topics(title, paragraphs)

    # Cegah berita Humas/Kamtibmas Polri masuk ke 'Hukum & Kriminal' jika bukan tindak pidana
    if "Kabar Kepolisian" in topics and "Hukum & Kriminal" in topics:
        criminal_words = r"\b(tersangka|terdakwa|ditangkap|diringkus|pidana|penjara|narkoba|korupsi|penipuan|pencurian|pembunuhan|pemerasan|kuhp)\b"
        if not re.search(criminal_words, (title + " " + " ".join(paragraphs[:3])).lower()):
            topics.remove("Hukum & Kriminal")

    labels += topics

    # Fallback kategori dari sources.json bila topik masih kosong
    if not topics and cat and cat.lower() not in ("berita", "umum"):
        labels.append(cat)

    if is_hoax(article):
        labels.append("Cek Fakta")

    # Bersihkan duplikat & pastikan TIDAK PERNAH kosong
    labels = list(dict.fromkeys([str(x).strip() for x in labels if str(x).strip()]))
    if not labels:
        labels = ["Nasional", "Berita"]

    return labels[:7]


def build_article_html(lokasi, ringkasan, paragraphs):
    """Ringkasan -> dateline Liputan Kabar Kota -> seluruh isi asli."""
    parts = [
        f'<div style="border-left:4px solid #c00;background:#f6f6f6;color:#222;padding:10px 14px;'
        f'margin:0 0 18px 0;"><b>Ringkasan Berita:</b> {html.escape(ringkasan)}</div>'
    ]
    for i, p in enumerate(paragraphs):
        prefix = f"<b>{html.escape(lokasi.upper())}, Liputan Kabar Kota</b> — " if i == 0 else ""
        parts.append(f"<p>{prefix}{html.escape(p)}</p>")
    return "\n".join(parts)
