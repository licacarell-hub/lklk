import json
import os
import re
import time
import hashlib
from urllib.parse import urljoin, urlparse
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

SOURCES_FILE = "sources.json"
RAW_OUTPUT = "raw_articles.json"

MAX_AGE_DAYS = 10
MAX_ARTICLES_PER_SOURCE = 50

BLOCKED_URL_PATTERNS = re.compile(
    r"(profil|visi-misi|struktur|organisasi|unduhan|download|layanan|"
    r"pengumuman-lelang|lpse|jdih|produk-hukum|agenda|galeri|foto|video|"
    r"kontak|hubungi|privacy|kebijakan|sitemap|login|register|search|cari|"
    r"kategori|category|tag|author|page/\d+|wp-json|feed|rss|index\.php|"
    r"informasi-setiap-saat|informasi-serta-merta|informasi-dikecualikan|"
    r"sengketa-informasi|penyalahgunaan-wewenang|pengadaan-barang)",
    re.IGNORECASE,
)

BLOCKED_TITLE_PATTERNS = re.compile(
    r"^(informasi setiap saat|informasi serta merta|informasi dikecualikan|"
    r"informasi pengadaan barang dan jasa|sk penetapan ppid|"
    r"alur mekanisme penyelesaian sengketa|tata cara pengaduan)",
    re.IGNORECASE,
)

GARBAGE_LINE_PATTERNS = re.compile(
    r"(©|copyright|hak cipta|all rights reserved|"
    r"alamat\s*:|telepon\s*:|telp\.|email\s*:|fax\s*:|jalan\s+raya|"
    r"bagikan artikel|share this|baca juga|artikel terkait|tag\s*:|"
    r"komentar|tinggalkan balasan|powered by|privacy policy|syarat dan ketentuan|"
    r"klik di sini|download aplikasi|ikuti kami|pengunjung hari ini|"
    r"berita lainnya|arsip berita|terpopuler|pilihan redaksi)",
    re.IGNORECASE,
)

TRAILING_ATTR_PATTERN = re.compile(
    r"\s*\([^)]{2,45}(diskom|humas|jateng|jepara|polri|kemen|ri|red|tim)[^)]{0,30}\)\s*$",
    re.IGNORECASE,
)

INDO_MONTHS = {
    "januari": 1, "jan": 1, "februari": 2, "feb": 2, "maret": 3, "mar": 3,
    "april": 4, "apr": 4, "mei": 5, "juni": 6, "jun": 6, "juli": 7, "jul": 7,
    "agustus": 8, "agu": 8, "agt": 8, "september": 9, "sep": 9,
    "oktober": 10, "okt": 10, "november": 11, "nov": 11, "desember": 12, "des": 12,
}


def create_headless_driver():
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1366,768")
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
    opts.page_load_strategy = "eager"
    driver = webdriver.Chrome(options=opts)
    driver.set_page_load_timeout(45)
    return driver


def safe_quit_driver(driver):
    if driver is None:
        return
    try:
        driver.close()
    except Exception:
        pass
    try:
        driver.quit()
    except Exception:
        pass


def load_full_html(driver, url: str, wait_sec: int = 3) -> str:
    driver.get(url)
    time.sleep(wait_sec)
    # Scroll bertahap untuk memicu lazy-load paragraf & gambar berita
    for pos in (0.25, 0.5, 0.75, 1.0):
        driver.execute_script(f"window.scrollTo(0, document.body.scrollHeight * {pos});")
        time.sleep(0.5)
    # Klik tombol "Baca Selengkapnya" / "Read More" / "Lihat Semua" bila ada di dalam artikel
    try:
        driver.execute_script("""
            const btns = Array.from(document.querySelectorAll('button, a'));
            for (const b of btns) {
                const t = (b.innerText || '').trim().toLowerCase();
                if (t === 'baca selengkapnya' || t === 'selengkapnya' || t === 'load more' || t === 'read more') {
                    const rect = b.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0 && rect.top < 3000) {
                        b.click();
                    }
                }
            }
        """)
        time.sleep(0.8)
    except Exception:
        pass
    return driver.page_source


def is_valid_news_url(url: str, base_domain: str) -> bool:
    parsed = urlparse(url)
    if not parsed.scheme.startswith("http"):
        return False
    if base_domain not in parsed.netloc:
        return False
    path = parsed.path.lower().strip("/")
    if not path or len(path) < 12:
        return False
    if path.endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".jpg", ".jpeg", ".png")):
        return False
    if BLOCKED_URL_PATTERNS.search(path):
        return False
    if path.count("-") < 2:
        return False
    return True


def extract_published_date(soup: BeautifulSoup, url: str) -> datetime | None:
    meta_selectors = [
        ("meta", {"property": "article:published_time"}),
        ("meta", {"name": "article:published_time"}),
        ("meta", {"name": "publish_date"}),
        ("meta", {"name": "pubdate"}),
        ("meta", {"property": "og:published_time"}),
        ("time", {"datetime": True}),
    ]
    for tag, attrs in meta_selectors:
        el = soup.find(tag, attrs=attrs)
        if not el:
            continue
        raw = (el.get("content") or el.get("datetime") or "").strip()
        if raw:
            try:
                iso = raw.replace("Z", "+00:00")
                dt = datetime.fromisoformat(iso)
                if dt.tzinfo is not None:
                    dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
                return dt
            except ValueError:
                m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
                if m:
                    return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m_url = re.search(r"/(20\d{2})/(\d{1,2})/(\d{1,2})/", url)
    if m_url:
        try:
            return datetime(int(m_url.group(1)), int(m_url.group(2)), int(m_url.group(3)))
        except ValueError:
            pass

    text_sample = soup.get_text(" ", strip=True)[:2500].lower()
    m_id = re.search(
        r"(\d{1,2})\s+(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember|jan|feb|mar|apr|jun|jul|agu|agt|sep|okt|nov|des)\s+(20\d{2})",
        text_sample,
    )
    if m_id:
        day = int(m_id.group(1))
        month = INDO_MONTHS.get(m_id.group(2))
        year = int(m_id.group(3))
        if month:
            try:
                return datetime(year, month, day)
            except ValueError:
                pass
    return None


def clean_paragraph(text: str) -> str:
    text = " ".join(text.split())
    text = TRAILING_ATTR_PATTERN.sub("", text).strip()
    return text


def extract_paragraphs_from_container(container) -> list[str]:
    """Ekstrak paragraf secara utuh termasuk <p>, <h2>, <h3>, <blockquote>, <li>, dan teks panjang."""
    paras = []
    seen = set()
    for el in container.find_all(["p", "h2", "h3", "blockquote", "li"]):
        # Hindari duplikasi jika <p> berada di dalam <blockquote> atau <li>
        if el.name == "p" and el.find_parent(["blockquote", "li"]):
            continue
        txt = clean_paragraph(el.get_text(" ", strip=True))
        # Ambang batas diturunkan ke 18 char agar kutipan/kalimat pendek tetap ikut utuh
        if len(txt) < 18:
            continue
        if GARBAGE_LINE_PATTERNS.search(txt):
            continue
        norm = txt.lower()
        if norm not in seen:
            seen.add(norm)
            paras.append(txt)
    return paras


def extract_article(html: str, url: str, source_meta: dict, cutoff_dt: datetime) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    pub_dt = extract_published_date(soup, url)
    if pub_dt and pub_dt < cutoff_dt:
        return None

    title_el = soup.select_one("h1") or soup.select_one("meta[property='og:title']")
    if not title_el:
        return None
    title = title_el.get("content", "").strip() if title_el.name == "meta" else title_el.get_text(" ", strip=True)
    title = re.sub(r"\s+", " ", title).strip()
    if len(title) < 20 or BLOCKED_TITLE_PATTERNS.search(title):
        return None

    images = []
    og_img = soup.select_one("meta[property='og:image']")
    if og_img and og_img.get("content"):
        images.append(urljoin(url, og_img["content"].strip()))

    # Hapus elemen noise dengan hati-hati (tidak menghapus tag <article> atau <main>)
    for noise in soup.select(
        "script, style, noscript, iframe, nav, footer, header, aside, "
        ".sidebar, .related, .baca-juga, .share, .social, .breadcrumb, "
        ".comments, .comment-list, .pagination, .ads, .advertisement, .widget"
    ):
        noise.decompose()

    selectors = [
        "article .entry-content",
        "article .post-content",
        "div.entry-content",
        "div.post-content",
        "div.article-content",
        "div.detail-content",
        "div.isi-berita",
        "div.content-detail",
        "div.td-post-content",
        "div.single-content",
        "div.news-content",
        "div.body-content",
        "div[itemprop='articleBody']",
        "main article",
        "article",
        "main",
    ]

    best_paras = []
    best_len = 0
    best_container = None

    for sel in selectors:
        for container in soup.select(sel):
            paras = extract_paragraphs_from_container(container)
            total_len = sum(len(p) for p in paras)
            if total_len > best_len:
                best_len = total_len
                best_paras = paras
                best_container = container

    # Fallback jika selector utama gagal menemukan teks lengkap (cari div dengan total <p> terpanjang)
    if best_len < 450:
        for div in soup.find_all("div"):
            p_tags = div.find_all("p", recursive=False)
            if len(p_tags) >= 3:
                paras = extract_paragraphs_from_container(div)
                total_len = sum(len(p) for p in paras)
                if total_len > best_len:
                    best_len = total_len
                    best_paras = paras
                    best_container = div

    if best_container:
        for img in best_container.find_all("img"):
            src = img.get("src") or img.get("data-src") or img.get("data-lazy-src") or ""
            if src:
                full_img = urljoin(url, src.strip())
                low = full_img.lower()
                if full_img not in images and not any(k in low for k in ("logo", "icon", "avatar", "banner", "emoji", "gravatar")):
                    images.append(full_img)

    best_content = "\n\n".join(best_paras)
    valid_paras = [p for p in best_paras if len(p.strip()) >= 30]
    if len(best_content) < 400 or len(valid_paras) < 3:
        return None

    return {
        "id": hashlib.md5(url.encode("utf-8")).hexdigest()[:12],
        "source": source_meta.get("name", "Sumber"),
        "category": source_meta.get("category", "Berita"),
        "region": source_meta.get("region", "Indonesia"),
        "url": url,
        "raw_title": title,
        "raw_content": best_content,
        "images": images[:6],
        "published_at": pub_dt.isoformat() if pub_dt else datetime.now().isoformat(),
        "scraped_at": datetime.now().isoformat(),
    }


def main():
    if not os.path.exists(SOURCES_FILE):
        print(f"File {SOURCES_FILE} tidak ditemukan.")
        return

    with open(SOURCES_FILE, "r", encoding="utf-8") as f:
        sources = json.load(f)

    cutoff_dt = datetime.now() - timedelta(days=MAX_AGE_DAYS)
    print(f"[INFO] Scrape {MAX_AGE_DAYS} hari terakhir (sejak {cutoff_dt.strftime('%Y-%m-%d')}) | Maks/sumber: {MAX_ARTICLES_PER_SOURCE}")

    existing = []
    seen_urls = set()
    if os.path.exists(RAW_OUTPUT):
        with open(RAW_OUTPUT, "r", encoding="utf-8") as f:
            try:
                existing = json.load(f)
                seen_urls = {a["url"] for a in existing if "url" in a}
            except json.JSONDecodeError:
                existing = []

    driver = None
    new_count = 0

    try:
        driver = create_headless_driver()
        source_list = []
        if isinstance(sources, dict):
            for grp in sources.values():
                if isinstance(grp, list):
                    source_list.extend(grp)
        elif isinstance(sources, list):
            source_list = sources

        for src in source_list:
            name = src.get("name", "Sumber")
            list_url = src.get("url", "")
            if not list_url:
                continue
            base_domain = src.get("base_domain") or urlparse(list_url).netloc
            print(f"\n[SCAN] {name} ({src.get('region', '-')}) -> {list_url}")

            try:
                index_html = load_full_html(driver, list_url, wait_sec=3)
                index_soup = BeautifulSoup(index_html, "html.parser")
                links = []
                for a in index_soup.find_all("a", href=True):
                    full_url = urljoin(list_url, a["href"].split("#")[0].strip())
                    if is_valid_news_url(full_url, base_domain) and full_url not in seen_urls and full_url not in links:
                        links.append(full_url)

                for art_url in links[:MAX_ARTICLES_PER_SOURCE]:
                    try:
                        art_html = load_full_html(driver, art_url, wait_sec=2)
                        art = extract_article(art_html, art_url, src, cutoff_dt)
                        if art:
                            existing.append(art)
                            seen_urls.add(art_url)
                            new_count += 1
                            print(f"  [OK] {art['raw_title'][:65]}... ({len(art['raw_content'])} char | {art['published_at'][:10]})")
                        else:
                            print(f"  [SKIP] >{MAX_AGE_DAYS} hari / non-berita / konten pendek: {art_url}")
                    except Exception as e:
                        print(f"  [ERR-ART] {art_url}: {e}")
            except Exception as e:
                print(f"  [ERR-SRC] {list_url}: {e}")
    finally:
        safe_quit_driver(driver)

    with open(RAW_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    print(f"\n[SELESAI] Berita baru valid: {new_count} | Total di {RAW_OUTPUT}: {len(existing)}")


if __name__ == "__main__":
    main()
