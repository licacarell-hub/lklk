import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
import hashlib
from urllib.parse import urljoin, urlparse
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup, CData, NavigableString
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options

import berita_utils as bu

SOURCES_FILE = "sources.json"
RAW_OUTPUT = "raw_articles.json"

MAX_AGE_DAYS = 10
MAX_ARTICLES_PER_SOURCE = 100
MAX_FEED_PER_SOURCE = 50

BLOCKED_URL_PATTERNS = re.compile(
    r"(^|/)(profil|visi-misi|struktur-organisasi|unduhan|download|layanan|agenda|galeri|foto|video|"
    r"kontak|hubungi-kami|privacy-policy|sitemap|login|register|search|cari|kategori|category|tag|author|"
    r"page/\d+|wp-json|feed|rss|jdih|lpse|produk-hukum|informasi-setiap-saat|informasi-serta-merta|"
    r"informasi-dikecualikan)(/|$)",
    re.IGNORECASE,
)

BLOCKED_TITLE_PATTERNS = re.compile(
    r"^(tugas dan fungsi|profil |visi dan misi|struktur organisasi|informasi setiap saat|informasi serta merta|informasi dikecualikan|"
    r"informasi pengadaan barang dan jasa|sk penetapan ppid|"
    r"alur mekanisme penyelesaian sengketa|tata cara pengaduan)",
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



def is_driver_alive(driver) -> bool:
    if driver is None:
        return False
    try:
        _ = driver.current_url
        return True
    except Exception:
        return False


def ensure_driver(driver):
    if not is_driver_alive(driver):
        print("  [RECOVER] ChromeDriver mati/terputus, menyalakan ulang sesi baru...")
        safe_quit_driver(driver)
        return create_headless_driver()
    return driver


def load_full_html(driver, url: str, wait_sec: int = 3) -> str:
    try:
        driver.get(url)
    except TimeoutException:
        print("  [WARN] Halaman lambat, memakai isi yang sudah termuat.")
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
    # Tunggu sampai teks halaman berhenti bertambah (situs yang dirender JavaScript)
    last = -1
    for _ in range(12):
        size = driver.execute_script("return document.body ? document.body.innerText.length : 0")
        if size == last and size > 500:
            break
        last = size
        time.sleep(1)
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
    for script in soup.find_all("script", type="application/ld+json"):
        m = re.search(r'"datePublished"\s*:\s*"(\d{4})-(\d{2})-(\d{2})', script.get_text())
        if m:
            return datetime(*map(int, m.groups()))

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


BLOCK_TAGS = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote",
              "table", "tr", "section", "article", "figure", "figcaption", "main"}
NOISE = ("script, style, noscript, iframe, nav, footer, header, aside, figcaption, .sidebar, .related, "
         ".baca-juga, .share, .social, .sharedaddy, .jp-relatedposts, .breadcrumb, .comments, "
         ".comment-list, .pagination, .page-links, .ads, .advertisement, .widget")


def extract_paragraphs_from_container(container) -> list[str]:
    """Ambil SEMUA teks berurutan, termasuk yang dipisah <br> atau ditaruh langsung di <div>."""
    blocks, buf, link_len = [], [], 0

    def flush():
        nonlocal link_len
        text = " ".join("".join(buf).split())
        # Blok pendek yang hampir seluruhnya tautan = daftar berita lain
        if text and not (len(text) < 200 and link_len > 0.8 * len(text)):
            blocks.append(text)
        buf.clear()
        link_len = 0

    def walk(node, in_link=False):
        nonlocal link_len
        for child in node.children:
            if isinstance(child, NavigableString):
                if type(child) in (NavigableString, CData):
                    buf.append(str(child))
                    if in_link:
                        link_len += len(child.strip())
            elif child.name == "br":
                flush()
            else:
                is_block = child.name in BLOCK_TAGS
                if is_block:
                    flush()
                walk(child, in_link or child.name == "a")
                if is_block:
                    flush()

    walk(container)
    flush()
    return bu.clean_paragraphs(blocks)


def find_content(soup):
    """Selector khusus isi artikel didahulukan; <main>/<article> hanya cadangan."""
    selectors = ["div[itemprop='articleBody']", ".govspeak", ".field--name-field-text-column", ".entry-content", ".post-content", ".td-post-content",
                 ".article-content", ".detail-content", ".isi-berita", ".content-detail",
                 ".single-content", ".news-content", ".body-content", "article", "main", "body"]
    for sel in selectors:
        found = [(c, extract_paragraphs_from_container(c)) for c in soup.select(sel)]
        if found:
            container, paras = max(found, key=lambda x: sum(map(len, x[1])))
            if sum(map(len, paras)) >= 500:
                return container, paras
    return None, []


def extract_article(html: str, url: str, source_meta: dict, cutoff_dt: datetime,
                    extra_pages=()) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    pub_dt = source_meta.get("feed_date") or extract_published_date(soup, url)
    if not pub_dt:
        print("    alasan: tanggal terbit tidak ditemukan")
        return None
    if pub_dt < cutoff_dt:
        return None

    title_el = soup.select_one("meta[property='og:title']") or soup.select_one("h1")
    h1 = soup.select_one("h1")
    if h1 and len(h1.get_text(strip=True)) >= 20:
        title_el = h1
    if not title_el:
        return None
    title = title_el.get("content", "") if title_el.name == "meta" else title_el.get_text(" ", strip=True)
    title = " ".join(title.split())
    if len(title) < 20 or BLOCKED_TITLE_PATTERNS.search(title):
        return None

    images = []
    og_img = soup.select_one("meta[property='og:image']")
    if og_img and og_img.get("content"):
        images.append(urljoin(url, og_img["content"].strip()))

    for noise in soup.select(NOISE):
        noise.decompose()
    container, paras = find_content(soup)
    if not container:
        print("    alasan: isi berita kurang dari 500 karakter")
        return None
    for img in container.find_all("img"):
        src = img.get("data-src") or img.get("data-lazy-src") or img.get("src") or ""
        if src and not src.startswith("data:"):
            images.append(urljoin(url, src.strip()))
    images = [i for i in dict.fromkeys(images)
              if not re.search(r"logo|icon|avatar|banner|emoji|gravatar|default", i, re.I)]

    for page_html in extra_pages:  # artikel WordPress yang dibagi beberapa halaman
        page = BeautifulSoup(page_html, "html.parser")
        for noise in page.select(NOISE):
            noise.decompose()
        paras = bu.clean_paragraphs(paras + find_content(page)[1])

    if len(paras) < 3:
        print("    alasan: paragraf kurang dari 3")
        return None
    return {
        "versi": bu.VERSI,
        "bahasa": source_meta.get("bahasa", "id"),
        "negara": source_meta.get("negara", "Indonesia"),
        "id": hashlib.md5(url.encode("utf-8")).hexdigest()[:12],
        "source": source_meta.get("name", "Sumber"),
        "category": source_meta.get("category", "Berita"),
        "region": source_meta.get("region", "Indonesia"),
        "url": url,
        "raw_title": title,
        "raw_content": "\n\n".join(paras),
        "images": images[:3],
        "published_at": pub_dt.isoformat(),
        "scraped_at": datetime.now().isoformat(),
    }


def scrape_one(driver, url, src, cutoff_dt):
    html = load_full_html(driver, url, wait_sec=2)
    links = BeautifulSoup(html, "html.parser").select(".page-links a[href], a.post-page-numbers[href]")
    pages = [p for p in dict.fromkeys(urljoin(url, a["href"]) for a in links) if p != url]
    extra = [load_full_html(driver, p, wait_sec=2) for p in pages[:5]]
    return extract_article(html, url, src, cutoff_dt, extra)


def read_feed(feed_url):
    """Baca RSS/Atom resmi -> {url: tanggal terbit (UTC)}."""
    req = urllib.request.Request(feed_url, headers={"User-Agent": "Mozilla/5.0 LiputanKabarKota"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        root = ET.fromstring(resp.read())
    items = {}
    for node in root.iter():
        if node.tag.split("}")[-1] not in ("item", "entry"):
            continue
        link, date = "", None
        for child in node:
            tag = child.tag.split("}")[-1]
            if tag == "link":
                link = (child.get("href") or child.text or "").strip()
            elif tag in ("pubDate", "published", "updated") and child.text and not date:
                try:
                    text = child.text.strip()
                    dt = (parsedate_to_datetime(text) if tag == "pubDate"
                          else datetime.fromisoformat(text.replace("Z", "+00:00")))
                    date = dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
                except (ValueError, TypeError):
                    pass
        if link and date:
            items[link] = date
    return items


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
                seen_urls = {a["url"] for a in existing if a.get("versi") == bu.VERSI}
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
            driver = ensure_driver(driver)

            if src.get("feed"):
                try:
                    recent = datetime.now() - timedelta(days=3)
                    fresh = [(u, d) for u, d in read_feed(src["feed"]).items() if d >= recent and u not in seen_urls]
                    print(f"  {len(fresh)} berita baru di feed")
                    for art_url, date in fresh[:MAX_FEED_PER_SOURCE]:
                        try:
                            driver = ensure_driver(driver)
                            art = scrape_one(driver, art_url, {**src, "feed_date": date}, recent)
                            if art:
                                existing = [a for a in existing if a.get("url") != art_url] + [art]
                                seen_urls.add(art_url)
                                new_count += 1
                                print(f"  [OK] {art['raw_title'][:65]}")
                            else:
                                print(f"  [SKIP] {art_url}")
                        except Exception as e:
                            print(f"  [ERR-ART] {art_url}: {e}")
                            if "10061" in str(e) or "Max retries exceeded" in str(e) or "session" in str(e).lower():
                                driver = ensure_driver(None)
                except Exception as e:
                    print(f"  [ERR-SRC] feed {src['feed']}: {e}")
                continue

            try:
                index_html = load_full_html(driver, list_url, wait_sec=3)
                index_soup = BeautifulSoup(index_html, "html.parser")
                links = []
                for a in index_soup.find_all("a", href=True):
                    full_url = urljoin(list_url, a["href"].split("#")[0].strip())
                    if is_valid_news_url(full_url, base_domain) and full_url not in seen_urls and full_url not in links:
                        links.append(full_url)

                # Scrape ulang data lama (mungkin terpotong) dari sumber yang sama
                links = [a["url"] for a in existing
                         if a.get("source") == name and a.get("versi") != bu.VERSI] + links
                links = list(dict.fromkeys(links))
                print(f"  Ditemukan {len(links)} tautan calon berita")
                if not links:
                    print("  [PERIKSA] 0 tautan: alamat daftar berita di sources.json mungkin sudah berubah")

                for art_url in links[:MAX_ARTICLES_PER_SOURCE]:
                    try:
                        driver = ensure_driver(driver)
                        art = scrape_one(driver, art_url, src, cutoff_dt)
                        if art:
                            existing = [a for a in existing if a.get("url") != art_url] + [art]
                            seen_urls.add(art_url)
                            new_count += 1
                            print(f"  [OK] {art['raw_title'][:65]}... ({len(art['raw_content'])} char | {art['published_at'][:10]})")
                        else:
                            print(f"  [SKIP] >{MAX_AGE_DAYS} hari / non-berita / konten pendek: {art_url}")
                    except Exception as e:
                        print(f"  [ERR-ART] {art_url}: {e}")
                        if "10061" in str(e) or "Max retries exceeded" in str(e) or "session" in str(e).lower():
                            driver = ensure_driver(None)
            except Exception as e:
                print(f"  [ERR-SRC] {list_url}: {e}")
                if "10061" in str(e) or "Max retries exceeded" in str(e) or "session" in str(e).lower():
                    driver = ensure_driver(None)
    finally:
        safe_quit_driver(driver)

    with open(RAW_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    print(f"\n[SELESAI] Berita baru valid: {new_count} | Total di {RAW_OUTPUT}: {len(existing)}")


if __name__ == "__main__":
    main()
