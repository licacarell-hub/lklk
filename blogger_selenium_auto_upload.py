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

# Ganti BLOG_ID dengan ID blog Liputan Kabar Kota di URL dashboard Blogger
BLOG_ID = "ISI_BLOG_ID_LIPUTANKABARKOTA"
CHROME_PROFILE_DIR = r"F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger\chrome_bot_profile_lkk"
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


def create_driver():
    clean_profile_locks(CHROME_PROFILE_DIR)
    opts = Options()
    opts.add_argument(f"--user-data-dir={CHROME_PROFILE_DIR}")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1366,900")
    return webdriver.Chrome(options=opts)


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


def post_to_blogger(driver, item: dict) -> bool:
    wait = WebDriverWait(driver, 25)
    driver.get(f"https://www.blogger.com/blog/posts/{BLOG_ID}")
    time.sleep(3)

    new_btn = wait.until(
        EC.element_to_be_clickable(
            (By.XPATH, "//span[contains(.,'Postingan baru') or contains(.,'New post')]/ancestor::*[@role='button' or self::button]")
        )
    )
    new_btn.click()
    time.sleep(4)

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
        return False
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
    return True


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

    driver = None
    try:
        driver = create_driver()
        for item in pending:
            print(f"[UPLOAD] {item['seo_title']}")
            if post_to_blogger(driver, item):
                posted_ids.add(item["id"])
                with open(POSTED_LOG, "w", encoding="utf-8") as f:
                    json.dump(list(posted_ids), f, indent=2)
                print("  [OK] Berhasil dipublikasikan.")
            else:
                print("  [SKIP] Gagal upload.")
    finally:
        safe_quit_driver(driver)
        clean_profile_locks(CHROME_PROFILE_DIR)


if __name__ == "__main__":
    main()
