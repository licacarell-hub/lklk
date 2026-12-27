import base64
import html
import io
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import urllib.request
from urllib.parse import urlparse

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import config

BLOG_ID = "727239341501858476"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHROME_PROFILES = [
    os.path.join(BASE_DIR, "chrome_profile"),
    os.path.join(BASE_DIR, "chrome_profile_2"),
]

QUEUE_FILE = "queue.json"
RAW_FILE = "raw_articles.json"
POSTED_LOG = "posted_ids.json"


def load_queue_from_github() -> list:
    """Baca queue.json hasil GitHub Actions tanpa mengubah file lokal (bebas konflik git)."""
    subprocess.run(["git", "fetch", "origin", "main"], check=False)
    remote = subprocess.run(["git", "show", f"origin/main:{QUEUE_FILE}"], capture_output=True, check=False)
    if remote.returncode != 0:
        print("[ERR] Tidak bisa membaca queue.json dari GitHub.")
        return []
    return json.loads(remote.stdout.decode("utf-8"))


def kill_chrome_for_profile(profile_dir: str):
    """Kill proses chrome.exe yang hanya memakai folder profile_dir tertentu."""
    profile_name = os.path.basename(profile_dir)
    ps_cmd = (
        f"Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{profile_name}*' }} | "
        f"ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def clean_profile_locks(profile_dir: str):
    """Hapus file lock sisa crash pada folder profil Chrome bot."""
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        lock_path = os.path.join(profile_dir, name)
        if os.path.exists(lock_path):
            try:
                os.remove(lock_path)
            except OSError:
                pass


def safe_quit_driver(driver):
    """Tutup Chrome & ChromeDriver secara bersih tanpa crash."""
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


def create_driver(profile_dir: str, headless: bool = config.HEADLESS):
    kill_chrome_for_profile(profile_dir)
    clean_profile_locks(profile_dir)
    opts = Options()
    opts.add_argument(f"--user-data-dir={profile_dir}")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1366,900")
    opts.add_argument("--lang=id-ID")
    if headless:
        opts.add_argument("--headless=new")
    driver = webdriver.Chrome(options=opts)
    if headless:
        ua = driver.execute_script("return navigator.userAgent").replace("HeadlessChrome", "Chrome")
        driver.execute_cdp_cmd("Network.setUserAgentOverride", {"userAgent": ua})
    driver.set_page_load_timeout(60)
    return driver


def login():
    """Sekali saja: buka tiap profil dengan jendela terlihat untuk login manual."""
    for profile_dir in CHROME_PROFILES:
        driver = create_driver(profile_dir, headless=False)
        driver.get(f"https://www.blogger.com/blog/posts/{BLOG_ID}")
        input(f"Login di jendela {os.path.basename(profile_dir)}, lalu tekan Enter di sini... ")
        safe_quit_driver(driver)


def is_limit_or_auth_error(driver) -> bool:
    """Deteksi akurat apakah akun minta login ulang atau benar-benar kena limit publish Blogger."""
    try:
        url = (driver.current_url or "").lower()
        if "accounts.google.com" in url or "servicelogin" in url:
            print(f"  [DEBUG] Redirect ke login Google: {url}")
            return True

        page_text = driver.execute_script(
            "return document.body ? document.body.innerText.toLowerCase() : '';"
        )
        specific_phrases = [
            "you have reached the maximum number of posts",
            "you've reached the maximum number of posts",
            "anda telah mencapai jumlah maksimum postingan",
            "anda telah mencapai batas postingan",
            "unable to publish right now",
            "tidak dapat mempublikasikan saat ini",
            "too many posts published today",
        ]
        for phrase in specific_phrases:
            if phrase in page_text:
                print(f"  [DEBUG] Terdeteksi pesan limit Blogger: {phrase}")
                return True
        return False
    except Exception:
        return False


def download_image_as_data_uri(img_url: str) -> str | None:
    """Unduh gambar dan konversi ke base64 data URI (diperkecil agar cepat diunggah Blogger)."""
    try:
        parsed = urlparse(img_url)
        if not parsed.scheme.startswith("http"):
            return None
        req = urllib.request.Request(
            img_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                )
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status != 200:
                return None
            data = resp.read()
            if not data or len(data) < 1024:
                return None
            try:
                from PIL import Image, ImageOps
                im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
                im.thumbnail((1200, 1200))
                out = io.BytesIO()
                im.save(out, "JPEG", quality=82)
                return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
            except ImportError:
                pass
            except Exception as e:
                print(f"  [WARN] Bukan gambar valid: {e}")
                return None
            content_type = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if not content_type.startswith("image/"):
                guessed, _ = mimetypes.guess_type(img_url)
                content_type = guessed if guessed and guessed.startswith("image/") else "image/jpeg"
            b64 = base64.b64encode(data).decode("ascii")
            return f"data:{content_type};base64,{b64}"
    except Exception as e:
        print(f"  [WARN] Gagal unduh gambar ({img_url}): {e}")
        return None


def resolve_valid_image_src(images: list) -> str | None:
    if not images:
        return None
    for url in images:
        if not isinstance(url, str) or not url.strip():
            continue
        data_uri = download_image_as_data_uri(url.strip())
        if data_uri:
            return data_uri
    return None


def build_post_html(item: dict) -> str | None:
    """Bangun full HTML artikel bersih TANPA schema JSON-LD dan tepat 1 foto."""
    parts = []
    title = html.escape(item.get("seo_title", "").strip())
    alt = html.escape(item.get("image_alt", item.get("seo_title", "")).strip())
    caption = html.escape(item.get("image_caption", "").strip())

    img_src = resolve_valid_image_src(item.get("images", []))
    if not img_src:
        return None

    fig_html = (
        f'<figure class="separator" style="clear:both;text-align:center;margin:0 0 18px 0;">'
        f'<img src="{img_src}" alt="{alt or title}" title="{title}" '
        f'loading="lazy" style="max-width:100%;height:auto;border-radius:6px;" />'
    )
    if caption:
        fig_html += (
            f'<figcaption style="font-size:13px;color:#555;margin-top:6px;font-style:italic;">'
            f'{caption}</figcaption>'
        )
    fig_html += "</figure>"
    parts.append(fig_html)

    article_html = (item.get("article_html") or "").strip()
    article_html = re.sub(r"<script[^>]*ld\+json[^>]*>.*?</script>", "", article_html, flags=re.IGNORECASE | re.DOTALL).strip()
    article_html = re.sub(r"<img\b[^>]*>", "", article_html, flags=re.IGNORECASE)

    if article_html:
        parts.append(article_html)

    src_name = html.escape(item.get("source_name", "").strip())
    src_url = (item.get("source_url") or "").strip()
    if src_name and src_url.startswith("http"):
        parts.append(
            f'<p style="font-size:13px;color:#666;margin-top:16px;">'
            f'Sumber: <a href="{html.escape(src_url)}" target="_blank" rel="nofollow noopener">{src_name}</a></p>'
        )

    return "\n".join(parts).strip()


def click_new_post_button(driver, timeout: int = 15) -> bool:
    end_time = time.time() + timeout
    while time.time() < end_time:
        clicked = driver.execute_script("""
            const candidates = Array.from(document.querySelectorAll('div[role="button"], button, a, span'));
            for (const el of candidates) {
                const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                const aria = (el.getAttribute('aria-label') || '').trim().toLowerCase();
                if (
                    txt === 'postingan baru' || txt === '+ postingan baru' ||
                    txt === 'new post' || txt === '+ new post' ||
                    aria.includes('postingan baru') || aria.includes('new post')
                ) {
                    const target = el.closest('[role="button"], button, a') || el;
                    const rect = target.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        target.click();
                        return true;
                    }
                }
            }
            return false;
        """)
        if clicked:
            return True
        time.sleep(1)
    return False


def dismiss_notifications(driver):
    """Tutup banner notifikasi biru Blogger agar tidak menutupi tombol/kolom input."""
    try:
        driver.execute_script("""
            const closeBtns = Array.from(document.querySelectorAll('div[role="button"], button, span[aria-label]'));
            for (const b of closeBtns) {
                const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                const txt = (b.innerText || '').trim();
                const rect = b.getBoundingClientRect();
                if ((aria.includes('tutup') || aria.includes('dismiss') || aria.includes('close') || txt === '×' || txt === 'X')
                    && rect.top < 360 && rect.width > 0 && rect.left > window.innerWidth * 0.8) {
                    b.click();
                }
            }
        """)
    except Exception:
        pass


def is_html_view_active(driver) -> bool:
    try:
        return bool(driver.execute_script("""
            const cm = document.querySelector('.CodeMirror');
            if (!cm) return false;
            const rect = cm.getBoundingClientRect();
            return rect.width > 100 && rect.height > 100;
        """))
    except Exception:
        return False


def ensure_html_view(driver, timeout: int = 18) -> bool:
    """Paksa berpindah dari Tampilan Menulis (ikon pensil) ke Tampilan HTML (< >)."""
    if is_html_view_active(driver):
        print("  [DEBUG] Editor sudah di Tampilan HTML.")
        return True

    print("  [DEBUG] Berpindah ke Tampilan HTML...")
    for attempt in range(3):
        clicked_dropdown = driver.execute_script("""
            const btns = Array.from(document.querySelectorAll('[role="button"], [role="listbox"], button'));
            for (const b of btns) {
                const label = (
                    (b.getAttribute('aria-label') || '') + ' ' +
                    (b.getAttribute('data-tooltip') || '') + ' ' +
                    (b.getAttribute('title') || '')
                ).toLowerCase();
                const rect = b.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0 && rect.top > 80 && rect.top < 260 && rect.left < 120) {
                    if (
                        label.includes('mode edit') ||
                        label.includes('beralih tampilan') ||
                        label.includes('switch view') ||
                        label.includes('tampilan menulis') ||
                        label.includes('compose view') ||
                        label.includes('toggle view') ||
                        b.getAttribute('aria-haspopup') === 'listbox' ||
                        b.getAttribute('aria-haspopup') === 'menu'
                    ) {
                        b.click();
                        return true;
                    }
                }
            }
            const leftBtns = btns.filter(b => {
                const r = b.getBoundingClientRect();
                return r.width >= 20 && r.height >= 20 && r.top > 100 && r.top < 240 && r.left >= 0 && r.left < 90;
            }).sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
            if (leftBtns.length > 0) {
                leftBtns[0].click();
                return true;
            }
            return false;
        """)
        if clicked_dropdown:
            time.sleep(1.2)

        xpath_candidates = [
            "//*[@role='menuitem' and contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'tampilan html')]",
            "//*[@role='option' and contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'tampilan html')]",
            "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'tampilan html') and not(self::script) and not(self::style)]",
            "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'html view') and not(self::script) and not(self::style)]",
        ]
        for xp in xpath_candidates:
            try:
                els = [e for e in driver.find_elements(By.XPATH, xp) if e.is_displayed()]
                if els:
                    target = els[-1]
                    try:
                        ActionChains(driver).move_to_element(target).click().perform()
                    except Exception:
                        driver.execute_script("arguments[0].click();", target)
                    print(f"  [DEBUG] Klik 'Tampilan HTML' berhasil (percobaan {attempt + 1}).")
                    break
            except Exception:
                continue

        end_wait = time.time() + max(4, timeout // 3)
        while time.time() < end_wait:
            if is_html_view_active(driver):
                print("  [DEBUG] Berhasil pindah ke Tampilan HTML.")
                return True
            time.sleep(0.5)

        time.sleep(1)

    return is_html_view_active(driver)


def inject_full_html(driver, html_content: str) -> bool:
    res = driver.execute_script(
        """
        const cmEl = document.querySelector('.CodeMirror');
        if (!cmEl || !cmEl.CodeMirror) return { ok: false, len: 0 };
        const cm = cmEl.CodeMirror;
        cm.focus();
        cm.setValue(arguments[0]);
        cm.save();
        cm.refresh();
        const val = cm.getValue() || '';
        const ta = cmEl.parentElement ? cmEl.parentElement.querySelector('textarea') : null;
        if (ta) {
            ta.value = val;
            ta.dispatchEvent(new Event('input', { bubbles: true }));
            ta.dispatchEvent(new Event('change', { bubbles: true }));
        }
        return { ok: val.length > 50, len: val.length };
        """,
        html_content,
    )
    if res and res.get("ok"):
        print(f"  [DEBUG] Full HTML berhasil disuntikkan ke editor ({res.get('len')} karakter).")
        return True
    print(f"  [WARN] Gagal menyuntikkan HTML ke CodeMirror (len={res.get('len') if res else 0}).")
    return False


def fill_labels(driver, labels) -> bool:
    """Isi kolom Label per item agar benar-benar tersimpan oleh Blogger UI."""
    if not labels:
        return True
    dismiss_notifications(driver)
    selector = "textarea[aria-label*='label' i], input[aria-label*='label' i], input[placeholder*='Pisahkan label' i], textarea[placeholder*='Pisahkan label' i]"

    def find_field():
        els = [e for e in driver.find_elements(By.CSS_SELECTOR, selector) if e.is_displayed()]
        return els[0] if els else None

    field = find_field()
    if not field:
        driver.execute_script("""
            const el = Array.from(document.querySelectorAll('span, div, button'))
                .find(e => (e.innerText || '').trim().toLowerCase() === 'label' && e.offsetParent);
            if (el) el.click();
        """)
        time.sleep(1.0)
        field = find_field()

    if not field:
        print("  [WARN] Kolom input Label tidak ditemukan.")
        return False

    clean_labels = [str(l).strip().replace(",", "") for l in labels if str(l).strip()][:10]
    label_text = ", ".join(clean_labels) + ", "

    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", field)
        time.sleep(0.3)
        ActionChains(driver).move_to_element(field).click().perform()
        time.sleep(0.2)
        field.send_keys(Keys.CONTROL, "a")
        field.send_keys(Keys.BACKSPACE)
        time.sleep(0.2)
        field.send_keys(label_text)
        time.sleep(0.4)
        field.send_keys(Keys.ENTER)
        time.sleep(0.3)
        field.send_keys(Keys.ESCAPE)
        driver.execute_script("document.activeElement && document.activeElement.blur();")
        time.sleep(0.8)
        print(f"  [DEBUG] Label diisi: {', '.join(clean_labels)}")
        return True
    except Exception as e:
        print(f"  [WARN] Input Label via Selenium gagal ({type(e).__name__}), memakai JS...")
        try:
            driver.execute_script("""
                const el = arguments[0];
                el.focus();
                el.value = arguments[1];
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                el.blur();
            """, field, label_text)
            time.sleep(0.8)
            return True
        except Exception as e2:
            print(f"  [WARN] Gagal isi Label via JS: {e2}")
            return False


def fill_search_description(driver, meta_desc: str):
    if not meta_desc:
        return
    try:
        driver.execute_script("""
            const headers = Array.from(document.querySelectorAll('span, div, button'));
            for (const el of headers) {
                const txt = (el.innerText || '').trim().toLowerCase();
                if (txt === 'deskripsi penelusuran' || txt === 'search description') {
                    el.click();
                    break;
                }
            }
        """)
        time.sleep(0.8)
        desc_input = driver.find_elements(
            By.CSS_SELECTOR,
            "textarea[aria-label*='penelusuran' i], textarea[aria-label*='description' i]"
        )
        if desc_input:
            desc_input[0].clear()
            desc_input[0].send_keys(meta_desc[:155])
            time.sleep(0.5)
    except Exception:
        pass


def handle_base64_modal_if_present(driver, max_wait: int = 35):
    """Tutup popup 'Mengupload gambar base64' dan tunggu hingga upload ke server Blogger selesai."""
    clicked_modal = False
    for _ in range(5):
        found = driver.execute_script("""
            const dialogs = Array.from(document.querySelectorAll('div[role="dialog"], div[role="alertdialog"]'));
            for (const dlg of dialogs) {
                const txt = (dlg.innerText || '').toLowerCase();
                if (txt.includes('base64') || txt.includes('mengupload gambar') || txt.includes('uploading')) {
                    const btns = Array.from(dlg.querySelectorAll('div[role="button"], button, span'));
                    for (const el of btns) {
                        const bt = (el.innerText || el.textContent || '').trim().toLowerCase();
                        if (bt === 'konfirmasi' || bt === 'confirm' || bt === 'ok') {
                            const target = el.closest('[role="button"], button') || el;
                            target.click();
                            return true;
                        }
                    }
                }
            }
            return false;
        """)
        if found:
            clicked_modal = True
            print("  [DEBUG] Popup 'Mengupload gambar base64' terdeteksi & dikonfirmasi. Menunggu upload selesai...")
            break
        time.sleep(1)

    if not clicked_modal:
        return

    end_time = time.time() + max_wait
    while time.time() < end_time:
        still_uploading = driver.execute_script("""
            const dialogs = Array.from(document.querySelectorAll('div[role="dialog"], div[role="alertdialog"]'));
            for (const dlg of dialogs) {
                const txt = (dlg.innerText || '').toLowerCase();
                if (txt.includes('base64') || txt.includes('mengupload gambar') || txt.includes('uploading')) {
                    return true;
                }
            }
            const cmEl = document.querySelector('.CodeMirror');
            if (cmEl && cmEl.CodeMirror) {
                const val = cmEl.CodeMirror.getValue() || '';
                if (val.includes('data:image/')) return true;
            }
            return false;
        """)
        if not still_uploading:
            print("  [DEBUG] Upload gambar base64 ke server Blogger selesai.")
            break
        time.sleep(1.5)


def click_publish_and_confirm(driver) -> bool:
    """Klik Publikasikan / Perbarui di pojok kanan atas, tangani popup base64, lalu Konfirmasi."""
    for _ in range(3):
        handle_base64_modal_if_present(driver, max_wait=25)

        clicked_pub = driver.execute_script("""
            const candidates = Array.from(document.querySelectorAll('div[role="button"], button, span'));
            for (const el of candidates) {
                const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                const aria = (el.getAttribute('aria-label') || '').trim().toLowerCase();
                const isPub = (
                    aria === 'publikasikan' || aria === 'publish' ||
                    txt === 'publikasikan' || txt === 'publish' ||
                    aria === 'perbarui' || aria === 'update' ||
                    txt === 'perbarui' || txt === 'update'
                );
                if (isPub) {
                    const target = el.closest('[role="button"], button') || el;
                    const rect = target.getBoundingClientRect();
                    if (rect.width > 40 && rect.height > 20 && rect.left > window.innerWidth * 0.5 && rect.top < 300) {
                        target.click();
                        return true;
                    }
                }
            }
            return false;
        """)
        if not clicked_pub:
            print("  [DEBUG] Tombol Publikasikan/Perbarui tidak ditemukan.")
            return False

        time.sleep(2.5)
        handle_base64_modal_if_present(driver, max_wait=60)

        dialog_type = driver.execute_script("""
            const dialogs = Array.from(document.querySelectorAll('div[role="dialog"], div[role="alertdialog"]'));
            for (const dlg of dialogs) {
                const txt = (dlg.innerText || '').toLowerCase();
                const btns = Array.from(dlg.querySelectorAll('div[role="button"], button, span'));
                const confirmBtn = btns.find(el => {
                    const bt = (el.innerText || el.textContent || '').trim().toLowerCase();
                    return bt === 'konfirmasi' || bt === 'confirm';
                });
                if (!confirmBtn) continue;
                const target = confirmBtn.closest('[role="button"], button') || confirmBtn;
                target.click();
                if (txt.includes('base64') || txt.includes('mengupload gambar') || txt.includes('uploading')) {
                    return 'BASE64';
                }
                return 'PUBLISH';
            }
            return 'NONE';
        """)

        if dialog_type == "BASE64":
            handle_base64_modal_if_present(driver, max_wait=25)
            continue
        elif dialog_type == "PUBLISH":
            time.sleep(4)
            return True
        else:
            time.sleep(2)
            if "/blog/posts/" in (driver.current_url or ""):
                return True

    print("  [DEBUG] Tombol Konfirmasi publikasi tidak ditemukan setelah 3 percobaan.")
    return False


def post_to_blogger(driver, item: dict) -> str:
    html_content = build_post_html(item)
    if not html_content:
        print("  [SKIP] Foto tidak bisa diunduh; berita tidak dipublikasikan tanpa foto.")
        return "FAIL"

    wait = WebDriverWait(driver, 30)
    driver.get(f"https://www.blogger.com/blog/posts/{BLOG_ID}")
    time.sleep(4)

    if is_limit_or_auth_error(driver):
        return "LIMIT"

    print(f"  [DEBUG] URL dashboard: {driver.current_url}")

    if not click_new_post_button(driver, timeout=15):
        print(f"  [DEBUG] Tombol '+ POSTINGAN BARU' tidak ditemukan di {driver.current_url}")
        return "LIMIT" if is_limit_or_auth_error(driver) else "FAIL"

    print("  [DEBUG] Tombol '+ POSTINGAN BARU' berhasil diklik.")
    time.sleep(4)
    dismiss_notifications(driver)
    time.sleep(0.8)

    try:
        title_input = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "input[aria-label='Judul'], input[aria-label='Title']"))
        )
        title_input.clear()
        title_input.send_keys(item["seo_title"])
        time.sleep(1)
    except Exception as e:
        print(f"  [DEBUG] Kolom judul tidak ditemukan: {e}")
        return "FAIL"

    if not ensure_html_view(driver, timeout=18):
        print("  [WARN] Gagal pindah ke Tampilan HTML / CodeMirror tidak ditemukan.")
        return "FAIL"

    if not inject_full_html(driver, html_content):
        return "FAIL"
    time.sleep(2)

    if not fill_labels(driver, item.get("labels", [])):
        print("  [WARN] Kolom label tidak ditemukan; berita ditahan.")
        return "FAIL"

    fill_search_description(driver, item.get("meta_description", ""))

    if item.get("status") == "draf":
        time.sleep(20)
        return "DRAFT"

    try:
        if not click_publish_and_confirm(driver):
            return "LIMIT" if is_limit_or_auth_error(driver) else "FAIL"
    except Exception as e:
        print(f"  [DEBUG] Gagal menekan tombol Publikasikan/Konfirmasi: {e}")
        return "LIMIT" if is_limit_or_auth_error(driver) else "FAIL"

    return "LIMIT" if is_limit_or_auth_error(driver) else "OK"


def main():
    queue = load_queue_from_github()

    posted_ids = set()
    if os.path.exists(POSTED_LOG):
        with open(POSTED_LOG, "r", encoding="utf-8") as f:
            try:
                posted_ids = set(json.load(f))
            except json.JSONDecodeError:
                posted_ids = set()

    pending = [q for q in queue if q.get("versi") == 3 and q.get("id") not in posted_ids]
    print(f"[INFO] Total queue: {len(queue)} | Belum di-upload: {len(pending)}")
    if not pending:
        return

    idx = 0
    for profile_dir in CHROME_PROFILES:
        if idx >= len(pending):
            break

        profile_name = os.path.basename(profile_dir)
        print(f"\n[AKUN] Membuka profil: {profile_name} ({profile_dir})")
        driver = None
        try:
            driver = create_driver(profile_dir)
            while idx < len(pending):
                item = pending[idx]
                print(f"[UPLOAD via {profile_name}] {item['seo_title']}")
                status = post_to_blogger(driver, item)

                if status in ("OK", "DRAFT"):
                    posted_ids.add(item["id"])
                    with open(POSTED_LOG, "w", encoding="utf-8") as f:
                        json.dump(list(posted_ids), f, indent=2)
                    print("  [OK] Berhasil dipublikasikan." if status == "OK" else "  [DRAF] Disimpan sebagai draf, mohon ditinjau.")
                    idx += 1
                elif status == "LIMIT":
                    print(f"  [LIMIT/LOGIN] {profile_name} kena limit atau butuh login. Ganti ke akun berikutnya...")
                    break
                else:
                    try:
                        driver.save_screenshot(f"error_{item['id']}.png")
                    except Exception:
                        pass
                    print("  [SKIP] Gagal upload item ini, lanjut item berikutnya.")
                    idx += 1
        except Exception as e:
            print(f"  [ERR] {profile_name} bermasalah: {e}. Ganti ke akun berikutnya...")
        finally:
            safe_quit_driver(driver)
            kill_chrome_for_profile(profile_dir)
            clean_profile_locks(profile_dir)

    print(f"\n[SELESAI] Sisa belum ter-upload: {max(0, len(pending) - idx)}")


if __name__ == "__main__":
    login() if "--login" in sys.argv else main()
