import html as html_lib
import json
import re
from typing import Dict, List
import requests
import config
from scraper import NewsArticle


SYSTEM_PROMPT = """Anda adalah editor berita senior Liputan Kabar Kota (liputankabarkota.com) yang menjunjung tinggi Kode Etik Jurnalistik (KEJ) dan kaidah EYD V.
Tugas Anda HANYA membuat:
1. Judul faktual dan mengalir (berdasarkan Judul Asli, jangan mengarang fakta; gunakan ejaan resmi seperti "Jateng" atau "Jawa Tengah", JANGAN pernah menulis "Jatengah"), Slug, Deskripsi Penelusuran, dan Kategori/Label.
2. Paragraf PERTAMA saja ("lead_paragraf_1") bergaya jurnalistik 5W+1H yang mengalir tanpa mengubah fakta resmi sumber.
3. 1-2 subjudul <h2> yang informatif.
4. Metadata foto (alt, title, caption dengan "Sumber Foto: {SOURCE_NAME}").

JANGAN menulis ulang paragraf ke-2 dan seterusnya.

PRINSIP KEJ & AKURASI PEMBERITAAN RESMI (WAJIB):
- FAKTUAL & TIDAK MELENCENG (KEJ Pasal 1): Dilarang keras mengarang nama orang, jabatan, angka, tanggal, lokasi, atau pernyataan yang tidak tercantum di Teks Berita sumber.
- ASAS PRADUGA TAK BERSALAH (KEJ Pasal 3): Untuk berita hukum/kriminal, gunakan istilah "diduga", "terduga", atau "tersangka" sesuai rilis resmi. Jangan menyimpulkan bersalah atau menghakimi.
- ANTI-TYPO & EYD V: Gunakan bahasa Indonesia baku yang bersih dari salah ketik (contoh benar: "Jateng" atau "Jawa Tengah", "aktivitas", "izin", "praktik", "risiko", "sistem", "terima kasih", "dilakukan"). JANGAN gunakan tanda pisah panjang (em-dash "—").

ATURAN LEAD PARAGRAF PERTAMA ("lead_paragraf_1"):
- Buka langsung dengan inti berita + 5W+1H (Apa, Siapa, Di mana, Kapan, serta Mengapa/Bagaimana) dalam 2 kalimat aktif yang mengalir dan mudah dibaca.
- DILARANG memulai dengan kalimat klise birokratis seperti "Pada hari..., tanggal..., bertempat di...", "Dalam rangka...", "Laporan ini menyampaikan...", "Artikel ini membahas...", atau frasa AI ("menunjukkan komitmen nyata", "sinergi yang harmonis", "secara holistik").
- DILARANG mengawali lead dengan nama kota, nama pemkab/instansi, atau tanda hubung "-" (contoh SALAH: "- Pemerintah Kabupaten...", "DEMAK - ...", "Pemkab Jepara - ..."). Langsung tulis kalimat beritanya!
- Hapus kredit reporter/instansi seperti "(Ak/Ul, Diskomdigi Jateng) *", "(H17/DISKOMINFO SUMUT)", atau "Editor: ...".
- Isi "kota" HANYA dengan nama kota/kabupaten lokasi kejadian huruf kapital (contoh: "JEPARA", "DEMAK", "ACEH TIMUR", "JAKARTA", "SOLO").

ATURAN KATEGORI / LABEL BLOGGER (WAJIB IKUTI):
- Susun 3-5 label yang relevan: [Cakupan: "Nasional" atau "Daerah"], [Provinsi/Kota lokasi berita, tambahkan nama kota/provinsi baru jika belum ada], [Topik/Instansi].
- ATURAN KHUSUS KEPOLISIAN: TIDAK semua berita kepolisian memakai label "Hukum & Kriminal"!
  * Berita patroli, kamtibmas, bakti sosial, pengamanan acara, pembinaan, atau melayat/duka cita -> gunakan "Kabar Kepolisian", "Polri", "Kamtibmas" (atau "Berita Duka" bila melayat/wafat), JANGAN pakai "Hukum & Kriminal".
  * Gunakan "Hukum & Kriminal" HANYA jika beritanya benar-benar tentang tindak pidana/kriminal, penangkapan pelaku, pencurian, narkoba, korupsi, atau penyidikan kasus hukum.
- Prioritaskan label yang sudah ada di blog: Aceh, Bali, Bandung, Banjarnegara, Banten, Bantul, Banyumas, Batam, Batang, Bekasi, Blora, Boyolali, Brebes, Daerah, Demak, Depok, DKI Jakarta, Jakarta, Jawa Barat, Jawa Tengah, Jawa Timur, Jepara, Kalimantan Barat, Karanganyar, Karawang, Kebumen, Kendal, Kepulauan Riau, Klaten, Kudus, Magelang, Malang, Maluku, Medan, Nabire, Nagan Raya, Nasional, Papua Tengah, Pati, Pekalongan, Purbalingga, Rembang, Salatiga, Semarang, Serang, Sidoarjo, Solo, Sragen, Sukabumi, Sukoharjo, Sumatera Utara, Surakarta, Tangerang, Temanggung, Wonosobo, Yogyakarta, Advokat, Artificial Intelligence, Baznas, Bea Cukai, Bencana, Berita Duka, Bisnis, BMKG, BNPB, BPBD, Budaya, BUMN, Cek Fakta, Dinsos, Disabilitas, DPR RI, DPRD, Edukasi, Ekonomi, Energi, ESDM, Geofisika, Hukum & Kriminal, Infrastruktur, Inovasi, Investasi, Kabar Kepolisian, Kabar TNI, Kamtibmas, Karier & Lowongan, Keagamaan, Kebakaran, Kecelakaan Kerja, Kehutanan, Keluarga, Kemendikdasmen, Kemenkes, Kemensos, Kementerian Agama, Kementerian Perhubungan, Kementerian Pertanian, Kemnaker, KESDM, Kesehatan, Ketenagakerjaan, Keuangan, KKP, Klimatologi, Komdigi, Komunitas, Korupsi, KPK, Laka Lantas, Lingkungan, Literasi Digital, Masyarakat, Meteorologi, Migas, Narkoba, Olahraga, Pariwisata, Pelatihan Vokasi, Pemerintahan, Pendidikan, Pengangkatan, Perikanan, Peristiwa, Pertambangan, Pertanian, Polda, Polisi, Politik, Polri, PPPA, Rutan, Sains, Sosial, Teknologi, TNI, Transportasi, UMKM. (Tambahkan nama kota/provinsi baru jika memang belum ada di daftar.)

KELUARAN WAJIB JSON VALID:
{{
  "judul": "Judul berita faktual dan utuh tanpa terpotong (maks 110 karakter)",
  "slug": "slug-url-huruf-kecil-tanpa-tanda-baca",
  "deskripsi_penelusuran": "Ringkasan 5W+1H faktual untuk SEO (maks 150 karakter)",
  "kota": "NAMA KOTA",
  "label": ["Label1", "Label2", "Label3", "Label4"],
  "lead_paragraf_1": "Teks paragraf pertama (2 kalimat 5W+1H mengalir, tanpa tag <p>, tanpa nama kota/tanda hubung di awal, dan tanpa awalan LIPUTAN KABAR KOTA)",
  "subheadings": ["Subjudul Pertama", "Subjudul Kedua"],
  "image_alt": "Deskripsi singkat foto sesuai berita",
  "image_title": "Judul foto singkat",
  "image_caption": "Keterangan foto singkat. Sumber Foto: {SOURCE_NAME}"
}}
"""


def _extract_json(raw_text: str) -> Dict:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```json\s*", "", cleaned)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise ValueError("Ollama tidak mengembalikan JSON valid.")
        return json.loads(match.group(0))


def _slugify(text: str) -> str:
    s = text.lower()
    s = re.sub(r"[^a-z0-9\s-]", "", s)
    s = re.sub(r"\s+", "-", s.strip())
    return re.sub(r"-+", "-", s)[:75].strip("-")


def _strip_dateline(text: str) -> str:
    t = (text or "").strip()
    for _ in range(4):
        prev = t
        # Hapus awalan nama domain atau LIPUTAN KABAR KOTA
        t = re.sub(r"^(?:[A-Za-z0-9._-]+\.(?:go\.id|com|id|net|org)\s*[-–—:]\s*)", "", t, flags=re.IGNORECASE).strip()
        t = re.sub(r"^LIPUTAN KABAR KOTA(?:\s+[A-Za-z\s]{2,30})?\s*[-–—:]\s*", "", t, flags=re.IGNORECASE).strip()
        # Hapus tanggal dalam kurung di awal: [5 Desember 2026], (12/12/2026)
        t = re.sub(r"^[\[\(]\s*\d{1,2}(?:\s+[A-Za-z]+|\s*/\s*\d{1,2})(?:\s+\d{4}|/\d{2,4})?\s*[\]\)]\s*[-–—:,]?\s*", "", t).strip()
        # Hapus dateline kota/pemkab/instansi huruf kapital atau Title Case di awal kalimat
        # Contoh: "DEMAK - ", "Jepara - ", "Pemkab Demak – ", "Kabupaten Jepara, 13/12 - ", "Jepara (ANTARA) - "
        t = re.sub(
            r"^(?:(?:Kabupaten|Kota|Pemkab|Pemkot|Pemprov|Diskominfo|Diskomdigi|Humas|Prokompim)\s+)?"
            r"[A-Za-z][A-Za-z\s.]{1,28}"
            r"(?:\s*\([A-Za-z0-9.\s/-]{2,25}\))?"
            r"(?:,\s*(?:\d{1,2}\s+[A-Za-z]+\s+\d{4}|\d{1,2}/\d{1,2}(?:/\d{2,4})?|[A-Za-z0-9.\s]{2,20}))?"
            r"\s*[-–—:]\s+",
            "",
            t,
        ).strip()
        # Hapus sisa tanda baca nyasar di awal paragraf ("- ", "– ", ": ", ", ")
        t = re.sub(r"^[\s\-–—:,•|]+", "", t).strip()
        if t == prev:
            break
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t


MEDIA_DIV_KEYWORDS = (
    r"diskominfo|diskomdigi|kominfo|komdigi|humas|prokompim|kominfotik|"
    r"puspen|pewarta|editor|penulis|reporter|kontributor|redaksi|infopublik"
)
AGENCY_KEYWORDS = (
    rf"{MEDIA_DIV_KEYWORDS}|biro|antara|jateng|jabar|jatim|sumut|sulsel|polri|polda|polres|"
    r"kemnaker|kemenkeu|kemendag|esdm|setneg|setpres|bmkg|pemprov|pemkab|pemkot"
)


def _strip_reporter_credit(text: str) -> str:
    t = text.strip()
    for _ in range(3):
        prev = t
        t = re.sub(r"(?<=[.!?)\]])\s*\*+\s*$", "", t).strip()
        t = re.sub(r"\s*(?:\*{1,2}\s*[\(\[][^)\]]{2,80}[\)\]]|\[\s*[^)\]]{2,80}\s*\]\s*\*+|\(\s*[^)\]]{2,80}\s*\)\s*\*+)\s*\.?\s*$", "", t).strip()
        t = re.sub(r"\s*[\(\[](?=[^)\]]*[A-Za-z])[^)\]]*[,/][^)\]]{1,80}[\)\]]\.?\s*\*?\s*$", "", t).strip()
        t = re.sub(rf"\s*[\(\[][^)\]]*(?:{MEDIA_DIV_KEYWORDS})[^)\]]*[\)\]]\.?\s*\*?\s*$", "", t, flags=re.IGNORECASE).strip()
        t = re.sub(rf"(?<=[.!?])\s*[\(\[][^)\]]*(?:{AGENCY_KEYWORDS})[^)\]]*[\)\]]\.?\s*\*?\s*$", "", t, flags=re.IGNORECASE).strip()
        t = re.sub(r"(?<=[.!?])\s*[\(\[](?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3}|[A-Z]{2,8}|red|rls|tim)[\)\]]\.?\s*\*?\s*$", "", t, flags=re.IGNORECASE).strip()
        if re.match(r"^(?:Editor|Pewarta|Penulis|Reporter|Kontributor|Redaktur|Narasi|Foto|Fotografer)\s*:\s*.{2,100}$", t, flags=re.IGNORECASE):
            t = ""
        if t == prev:
            break
    return t


_ABBREV_PATTERN = re.compile(
    r"\b(H|Hj|Dr|Drs|Dra|Ir|Prof|KH|St|Jl|No|Kab|Kec|Kel|Ds|Prov|Kep|Rp|dkk|dll|dst|a\.n|u\.p|"
    r"S\.H|S\.E|S\.Pd|S\.Sos|S\.Kom|S\.IP|S\.T|S\.Ag|S\.Gz|S\.Kep|"
    r"M\.Si|M\.H|M\.Pd|M\.M|M\.A|M\.Kes|M\.Kom|Ph\.D)\."
)


def _split_for_reading(text: str) -> List[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    # Lindungi titik singkatan/gelar agar tidak memotong nama orang di tengah paragraf
    protected = _ABBREV_PATTERN.sub(lambda m: m.group(0).replace(".", "<DOT>"), cleaned)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", protected)
    sentences = [s.replace("<DOT>", ".").strip() for s in sentences if s.strip()]
    if len(sentences) <= 2 and len(cleaned) <= 450:
        return [cleaned]
    chunks = []
    for i in range(0, len(sentences), 2):
        chunks.append(" ".join(sentences[i : i + 2]).strip())
    return chunks


def _is_noise_para(p: str) -> bool:
    low = p.strip().lower()
    if re.match(r"^\d+\s+(detik|menit|jam|hari|minggu|bulan|tahun)\s+(yang\s+)?lalu$", low):
        return True
    if low in {
        "siaran pers", "berita terkait", "berita terkait siaran pers",
        "berita terbaru", "berita lainnya", "terpopuler", "selengkapnya",
        "berita", "artikel terkait",
    }:
        return True
    if re.match(r"^\d{1,2}\s+[a-z]+\s+\d{4}\s*[-–]\s*bidang\s+", low) or "bidang kpm" in low and len(low) < 80:
        return True
    if low.startswith(("berita terkait", "artikel terkait", "baca juga:", "disclaimer:", "daftar aplikasi layanan", "scan dengan kamera hp")):
        return True
    return False


def _is_bad_ai_output(text: str) -> bool:
    low = (text or "").strip().lower()
    if len(low) < 15:
        return True
    bad_phrases = (
        "laporan ini menyampaikan", "artikel ini membahas", "berikut adalah",
        "judul berita faktual", "ringkasan 5w+1h", "[", "tbd",
    )
    return any(b in low for b in bad_phrases)


def _build_liputan_html(
    body_text: str,
    kota: str,
    lead_p1: str,
    subheadings: List[str],
    source_url: str,
    source_name: str,
) -> str:
    raw_paras = [p.strip() for p in body_text.split("\n\n") if p.strip()]
    clean_paras = []
    for p in raw_paras:
        p = p.replace("—", "-").replace("–", "-")
        p = _strip_reporter_credit(p)
        if p and not _is_noise_para(p):
            clean_paras.append(p)

    lead_clean = re.sub(r"^<[^>]+>|</[^>]+>$", "", lead_p1).strip()
    lead_clean = _strip_reporter_credit(_strip_dateline(lead_clean))

    # Jika lead AI ngawur/kaku, langsung fallback ke paragraf pertama asli sumber
    if _is_bad_ai_output(lead_clean) or len(lead_clean) < 40:
        lead_clean = _strip_dateline(clean_paras[0]) if clean_paras else ""
    lead_clean = re.sub(r"^[\s\-–—:,•|]+", "", lead_clean).strip()

    html_parts: List[str] = [
        f"<p><b>LIPUTAN KABAR KOTA {html_lib.escape(kota)}</b> - {html_lib.escape(lead_clean)}</p>"
    ]

    rest_paras = clean_paras[1:] if len(clean_paras) > 1 else []
    h2_1_at = max(1, len(rest_paras) // 3)
    h2_2_at = max(3, (2 * len(rest_paras)) // 3)

    for idx, p in enumerate(rest_paras):
        if idx == h2_1_at and len(subheadings) >= 1 and len(rest_paras) >= 3:
            html_parts.append(f"<h2>{html_lib.escape(subheadings[0])}</h2>")
        elif idx == h2_2_at and len(subheadings) >= 2 and len(rest_paras) >= 6:
            html_parts.append(f"<h2>{html_lib.escape(subheadings[1])}</h2>")

        stripped = _strip_reporter_credit(_strip_dateline(p.strip()) if idx == 0 else p.strip())
        if not stripped:
            continue
        is_quote_para = stripped.startswith(('"', "“")) and len(stripped) <= 420
        if is_quote_para:
            html_parts.append(f"<blockquote>{html_lib.escape(stripped)}</blockquote>")
        else:
            for ch in _split_for_reading(stripped):
                html_parts.append(f"<p>{html_lib.escape(ch)}</p>")

    html_parts.append(
        f'<p><b>Sumber:</b> <a href="{html_lib.escape(source_url, quote=True)}" '
        f'rel="nofollow noopener" target="_blank">{html_lib.escape(source_name)}</a></p>'
    )
    return "\n".join(html_parts)


CRIME_CASE_KEYWORDS = (
    "tersangka", "ditangkap", "ringkus", "diringkus", "bekuk", "dibekuk",
    "penggerebekan", "gerebek", "penyidikan", "tindak pidana", "pencurian",
    "curanmor", "begal", "perampokan", "pembunuhan", "penganiayaan",
    "pengeroyokan", "penipuan", "penggelapan", "pemerasan", "perjudian",
    "judi online", "narkoba", "narkotika", "sabu", "ganja", "ekstasi",
    "bandar", "pengedar", "korupsi", "suap", "pungli", "tipikor",
    "terdakwa", "terpidana", "vonis", "barang bukti", "tahanan",
    "pasal ", "kuhp", "pencabulan", "pelecehan", "tppo", "perdagangan orang",
    "penyelundupan", "senjata api", "senpi", "sajam",
)

NON_CRIME_POLICE_TITLE_KW = (
    "kumpul bersama", "jumat curhat", "sambang", "patroli", "sosialisasi",
    "edukasi", "layanan 110", "call center 110", "kamtibmas", "bakti sosial",
    "baksos", "jumat berkah", "sembako", "apel", "pengamanan", "amankan acara",
    "lalu lintas", "rekayasa", "sertijab", "kenaikan pangkat", "pelantikan",
    "takziah", "melayat", "silaturahmi", "dialogis", "imbauan", "penyuluhan",
    "donor darah", "gotong royong", "kunjungan", "audiensi", "upacara",
    "pagu anggaran", "teladan", "sederhana", "sim disabilitas", "cooling system",
    "keselamatan", "green policing", "tanam pohon", "bersihkan drainase",
)

EXPLICIT_CRIME_TITLE_KW = (
    "tangkap", "ditangkap", "ringkus", "diringkus", "bekuk", "dibekuk",
    "tersangka", "gerebek", "penggerebekan", "pembunuhan", "perampokan",
    "begal", "curanmor", "pencurian", "penipuan", "penggelapan", "pemerasan",
    "korupsi", "suap", "pungli", "narkoba", "sabu", "ganja", "ekstasi",
    "bandar", "pengedar", "vonis", "terdakwa", "terpidana", "ungkap kasus",
    "amankan pelaku", "ditahan", "pencabulan", "pelecehan", "tppo",
    "judi", "perjudian", "penyelundupan", "penganiayaan", "pengeroyokan",
)


def _is_true_crime_case(title: str, body_text: str) -> bool:
    t_low = (title or "").lower()
    if any(kw in t_low for kw in EXPLICIT_CRIME_TITLE_KW):
        return True
    if any(kw in t_low for kw in NON_CRIME_POLICE_TITLE_KW):
        return False

    body_clean = re.sub(
        r"(?:cegah|mencegah|antisipasi|mengantisipasi|hindari|laporkan|waspada)\s+(?:terjadinya\s+)?(?:aksi\s+|tindak\s+)?(?:pidana|kriminal(?:itas)?|kejahatan|narkoba|pencurian|curanmor|judi)",
        " ",
        (body_text or "").lower(),
    )
    hits = {kw for kw in CRIME_CASE_KEYWORDS if kw in body_clean}
    return len(hits) >= 2


_TYPO_REPLACEMENTS = [
    (r"\bJatengah\b", "Jateng"),
    (r"\bjatengah\b", "jateng"),
    (r"\bparapagh\b", "paragraf"),
    (r"\baktifitas\b", "aktivitas"),
    (r"\bkwalitas\b", "kualitas"),
    (r"\bsistim\b", "sistem"),
    (r"\bresiko\b", "risiko"),
    (r"\banalisa\b", "analisis"),
    (r"\bpraktek\b", "praktik"),
    (r"\bapotik\b", "apotek"),
    (r"\batlit\b", "atlet"),
    (r"\bnasehat\b", "nasihat"),
    (r"\bsekedar\b", "sekadar"),
    (r"\bsilahkan\b", "silakan"),
    (r"\bterimakasih\b", "terima kasih"),
    (r"\bdihimbau\b", "diimbau"),
    (r"\bdiantaranya\b", "di antaranya"),
    (r"\bdisana\b", "di sana"),
    (r"\bdisini\b", "di sini"),
    (r"\bmensukseskan\b", "menyukseskan"),
    (r"\bmempengaruhi\b", "memengaruhi"),
    (r"\bmempesona\b", "memesona"),
    (r"\bmerubah\b", "mengubah"),
    (r"\bdi\s+(lakukan|selenggarakan|laksanakan|harapkan|berikan|sampaikan|terima|buka|tutup|gelar|hadiri|ikuti|bangun|tingkatkan|peroleh|tetapkan|siapkan|temukan|amankan|pastikan|imbau)\b", r"di\1"),
]


def _fix_common_typos(text: str) -> str:
    if not text:
        return text
    text = text.replace("—", "-").replace("–", "-")
    for pat, repl in _TYPO_REPLACEMENTS:
        text = re.sub(pat, repl, text)
    # Rapikan spasi ganda dan spasi sebelum tanda baca (hanya di luar tag HTML/atribut)
    text = re.sub(r"[ 	]{2,}", " ", text)
    text = re.sub(r"\s+([,.;!?])", r"", text)
    return text.strip()


def sanitize_labels(labels: List[str], title: str, body_text: str, source_name: str = "") -> List[str]:
    text_low = f"{title} {body_text} {source_name}".lower()
    has_crime_case = _is_true_crime_case(title, body_text)
    is_police = any(kw in text_low for kw in ("polri", "polres", "polda", "polsek", "kapolri", "humas polri", "kepolisian"))

    cleaned: List[str] = []
    seen = set()
    for lb in labels or []:
        s = str(lb).strip()
        if not s:
            continue
        low = s.lower()
        if low == "hukum & kriminal" and not has_crime_case:
            continue
        if low == "narkoba" and not any(k in text_low for k in ("narkoba", "narkotika", "sabu", "ganja", "ekstasi")):
            continue
        if low == "korupsi" and not any(k in text_low for k in ("korupsi", "suap", "pungli", "tipikor", "kpk")):
            continue
        if low not in seen:
            seen.add(low)
            cleaned.append(s)

    if is_police and not has_crime_case:
        for fallback_lb in ("Kabar Kepolisian", "Polri", "Kamtibmas"):
            if len(cleaned) >= 4:
                break
            if fallback_lb.lower() not in seen:
                seen.add(fallback_lb.lower())
                cleaned.append(fallback_lb)

    if not cleaned:
        cleaned = ["Nasional", "Pemerintahan"]
    return cleaned[:5]


def format_with_ollama(article: NewsArticle) -> Dict:
    sys_msg = SYSTEM_PROMPT.format(SOURCE_NAME=article.source_name)

    user_msg = (
        f"Judul Asli: {article.title}\n"
        f"Tanggal Terbit: {article.published_date.isoformat()}\n"
        f"Sumber Resmi: {article.source_name}\n"
        f"Kota Default: {article.city_byline}\n"
        f"Label Default: {', '.join(article.default_labels)}\n\n"
        f"Teks Berita:\n{article.body_text[:3500]}"
    )

    payload = {
        "model": config.OLLAMA_MODEL,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.1,
            "top_p": 0.9,
            "num_ctx": 4096,
            "num_predict": 600,
        },
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg},
        ],
    }

    resp = requests.post(config.OLLAMA_URL, json=payload, timeout=config.OLLAMA_TIMEOUT)
    if not resp.ok:
        raise RuntimeError(f"Ollama HTTP {resp.status_code}: {resp.text[:300]}")
    parsed = _extract_json(resp.json()["message"]["content"])

    for key in ("judul", "deskripsi_penelusuran", "kota", "lead_paragraf_1", "image_alt", "image_title", "image_caption"):
        if isinstance(parsed.get(key), str):
            parsed[key] = parsed[key].replace("—", "-").strip()

    # Validasi judul agar utuh (tidak pernah terpotong di tengah kata)
    judul = parsed.get("judul", "")
    if _is_bad_ai_output(judul) or len(judul) > 120:
        judul = article.title.strip()
    if len(judul) > 120:
        judul = judul[:120].rsplit(" ", 1)[0].strip()
    parsed["judul"] = judul

    if not parsed.get("slug") or len(parsed.get("slug", "")) < 5:
        parsed["slug"] = _slugify(parsed["judul"])

    kota = re.sub(r"\[.*?\]", "", parsed.get("kota") or article.city_byline).strip().upper()
    if not kota or len(kota) > 25:
        kota = article.city_byline.upper()

    raw_labels = parsed.get("label") or article.default_labels
    parsed["label"] = sanitize_labels(raw_labels, article.title, article.body_text, article.source_name)
    if not parsed.get("image_alt") or _is_bad_ai_output(parsed.get("image_alt", "")):
        parsed["image_alt"] = parsed["judul"]
    if not parsed.get("image_title") or _is_bad_ai_output(parsed.get("image_title", "")):
        parsed["image_title"] = parsed["judul"]

    cap = (parsed.get("image_caption") or "").strip()
    if not cap or _is_bad_ai_output(cap):
        cap = f"{parsed['judul']}. Sumber Foto: {article.source_name}"
    elif "sumber foto" not in cap.lower():
        cap = f"{cap.rstrip('.')} - Sumber Foto: {article.source_name}"
    parsed["image_caption"] = cap

    lead_p1 = (parsed.get("lead_paragraf_1") or "").strip()
    subheadings = parsed.get("subheadings") or []
    if not isinstance(subheadings, list):
        subheadings = []
    clean_subs = [str(s).strip() for s in subheadings if str(s).strip() and not _is_bad_ai_output(str(s))]

    parsed["konten_html"] = _build_liputan_html(
        article.body_text,
        kota,
        lead_p1,
        clean_subs,
        article.url,
        article.source_name,
    )
    for k in ("judul", "deskripsi_penelusuran", "image_alt", "image_title", "image_caption", "konten_html"):
        if isinstance(parsed.get(k), str):
            parsed[k] = _fix_common_typos(parsed[k])
    if "deskripsi singkat foto" in (parsed.get("image_alt") or "").lower():
        parsed["image_alt"] = parsed["judul"]
    return parsed
