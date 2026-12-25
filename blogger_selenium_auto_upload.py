import json
import os
import subprocess
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

BLOG_ID = "727239341501858476"

BASE_DIR = r"F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"
CHROME_PROFILES = [
    os.path.join(BASE_DIR, "chrome_profile"),
    os.path.join(BASE_DIR, "chrome_profile_2"),
]

QUEUE_FILE = "queue.json"
POSTED_LOG = "posted_ids.json"


def sync_queue_from_github():
    subprocess.run(["git", "pull", "origin", "main", "--rebase"], check=False)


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


def create_driver(profile_dir: str):
    clean_profile_locks(profile_dir)
    opts = Options()
    opts.add_argument(f"--user-data-dir={profile_dir}")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1366,900")
    return webdriver.Chrome(options=opts)


def is_limit_or_auth_error(driver) -> bool:
    """Deteksi apakah akun terkena limit posting Blogger atau minta login ulang."""
    try:
        url = (driver.current_url or "").lower()
        if "accounts.google.com" in url or "servicelogin" in url:
            return True
        page_text = driver.execute_script(
            "return document.body ? document.body.innerText.toLowerCase() : '';"
        )
        keywords = [
            "reached the maximum",
            "limit",
            "batas",
            "too many",
            "terlalu banyak",
            "quota",
            "kuota",
            "try again later",
            "coba lagi nanti",
            "cannot publish",
            "tidak dapat mempublikasikan",
        ]
        return any(k in page_text for k in keywords)
    except Exception:
        return False


def build_post_html(item: dict) -> str:
    parts = []
    images = item.get("images", [])
    if images:
        img_url = images[0]
        alt = item.get("image_alt", item.get("seo_title", "")).replace('"', "'")
        caption = item.get("image_caption", "")
        parts.append(
            f'<figure style="text-align:center;margin:0 0 18px 0;">'
            f'<img src="{img_url}" alt="{alt}" style="max-width:100%;height:auto;border-radius:6px;" />'
            + (f'<figcaption style="font-size:13px;color:#555;margin-top:6px;">{caption}</figcaption>' if caption else "")
            + f'</figure>'
        )

    parts.append(item.get("article_html", ""))

    src_name = item.get("source_name", "")
    src_url = item.get("source_url", "")
    if src_name and src_url:
        parts.append(
            f'<p style="font-size:13px;color:#666;margin-top:16px;">'
            f'Sumber: <a href="{src_url}" target="_blank" rel="nofollow noopener">{src_name}</a></p>'
        )

    schema = item.get("schema_json_ld", "")
    if schema:
        parts.append(f'<script type="application/ld+json">{schema}</script>')

    return "\n".join(parts)


def post_to_blogger(driver, item: dict) -> str:
    """
    Return:
      "OK"    -> berhasil publish
      "LIMIT" -> akun kena limit / sesi habis (harus ganti profil ke akun berikutnya)
      "FAIL"  -> gagal biasa
    """
    wait = WebDriverWait(driver, 25)
    driver.get(f"https://www.blogger.com/blog/posts/{BLOG_ID}")
    time.sleep(3)

    if is_limit_or_auth_error(driver):
        return "LIMIT"

    try:
        new_btn = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, "//span[contains(.,'Postingan baru') or contains(.,'New post')]/ancestor::*[@role='button' or self::button]")
            )
        )
        new_btn.click()
        time.sleep(4)
    except Exception:
        return "LIMIT"

    title_input = wait.until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "input[aria-label='Judul'], input[aria-label='Title']"))
    )
    title_input.clear()
    title_input.send_keys(item["seo_title"])
    time.sleep(1)

    try:
        driver.execute_script("""
            const cm = document.querySelector('.CodeMirror');
            if (!cm) {
                const btns = Array.from(document.querySelectorAll('[aria-label], [data-tooltip]'));
                const toggle = btns.find(el => {
                    const t = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('data-tooltip') || '');
                    return t.toLowerCase().includes('mode') || t.toLowerCase().includes('view');
                });
                if (toggle) toggle.click();
            }
        """)
        time.sleep(1)
    except Exception:
        pass

    html_content = build_post_html(item)
    injected = driver.execute_script(
        """
        const cmEl = document.querySelector('.CodeMirror');
        if (cmEl && cmEl.CodeMirror) {
            cmEl.CodeMirror.setValue(arguments[0]);
            return true;
        }
        return false;
        """,
        html_content,
    )
    if not injected:
        print("  [WARN] CodeMirror tidak ditemukan. Pastikan editor Blogger disetel ke Tampilan HTML.")
        return "FAIL"
    time.sleep(1.5)

    labels = item.get("labels", [])
    if labels:
        try:
            label_input = driver.find_element(By.CSS_SELECTOR, "input[aria-label*='label' i], input[aria-label*='Label' i]")
            label_input.click()
            label_input.send_keys(", ".join(labels))
            label_input.send_keys(Keys.ENTER)
            time.sleep(1)
        except Exception:
            pass

    pub_btn = wait.until(
        EC.element_to_be_clickable(
            (By.XPATH, "//span[contains(.,'Publikasikan') or contains(.,'Publish')]/ancestor::*[@role='button' or self::button]")
        )
    )
    pub_btn.click()
    time.sleep(2)

    confirm_btn = wait.until(
        EC.element_to_be_clickable(
            (By.XPATH, "//div[@role='dialog']//span[contains(.,'Konfirmasi') or contains(.,'Confirm')]/ancestor::*[@role='button' or self::button]")
        )
    )
    confirm_btn.click()
    time.sleep(4)

    if is_limit_or_auth_error(driver):
        return "LIMIT"

    return "OK"


def main():
    sync_queue_from_github()

    if not os.path.exists(QUEUE_FILE):
        print("queue.json tidak ditemukan.")
        return

    with open(QUEUE_FILE, "r", encoding="utf-8") as f:
        queue = json.load(f)

    posted_ids = set()
    if os.path.exists(POSTED_LOG):
        with open(POSTED_LOG, "r", encoding="utf-8") as f:
            try:
                posted_ids = set(json.load(f))
            except json.JSONDecodeError:
                posted_ids = set()

    pending = [q for q in queue if q.get("id") not in posted_ids]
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

                if status == "OK":
                    posted_ids.add(item["id"])
                    with open(POSTED_LOG, "w", encoding="utf-8") as f:
                        json.dump(list(posted_ids), f, indent=2)
                    print("  [OK] Berhasil dipublikasikan.")
                    idx += 1
                elif status == "LIMIT":
                    print(f"  [LIMIT/LOGIN] {profile_name} kena limit atau butuh login. Ganti ke akun berikutnya...")
                    break
                else:
                    print("  [SKIP] Gagal upload item ini, lanjut item berikutnya.")
                    idx += 1
        except Exception as e:
            print(f"  [ERR] {profile_name} bermasalah: {e}. Ganti ke akun berikutnya...")
        finally:
            safe_quit_driver(driver)
            clean_profile_locks(profile_dir)

    print(f"\n[SELESAI] Sisa belum ter-upload: {max(0, len(pending) - idx)}")


if __name__ == "__main__":
    main()
