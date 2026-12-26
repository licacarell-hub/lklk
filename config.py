import os

# === PENGATURAN OLLAMA (GITHUB CLOUD) ===
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_TIMEOUT = 240  # detik

# === PENGATURAN BLOGGER & SELENIUM (PC LOKAL) ===
BLOGGER_BLOG_ID = "727239341501858476"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHROME_PROFILES = [
    os.path.join(BASE_DIR, "chrome_profile"),
    os.path.join(BASE_DIR, "chrome_profile_2"),
    os.path.join(BASE_DIR, "chrome_profile_3"),
]
CHROME_USER_DATA_DIR = CHROME_PROFILES[0]

# True = Selenium langsung klik Publikasikan + Konfirmasi di Blogger
AUTO_PUBLISH = True
# True = Chrome berjalan full headless (tanpa jendela, ringan), False = tampilkan jendela Chrome
HEADLESS = True

# === PENGATURAN ANTREAN & JEDA POSTING (PC LOKAL) ===
MAX_POSTS_PER_RUN = 0  # 0 = post semua antrean sekaligus (full)
POST_DELAY_MIN_SECONDS = 75
POST_DELAY_MAX_SECONDS = 135

# === PENGATURAN FILTER BERITA (H-0, H-1, H-2 WIB) ===
TIMEZONE = "Asia/Jakarta"
MAX_AGE_DAYS = 3

# === PENYIMPANAN & LOG ===
DB_PATH = os.path.join(BASE_DIR, "history.db")
RAW_PATH = os.path.join(BASE_DIR, "raw_articles.json")
QUEUE_PATH = os.path.join(BASE_DIR, "queue.json")
SOURCES_PATH = os.path.join(BASE_DIR, "sources.json")
QUEUED_IMAGES_DIR = os.path.join(BASE_DIR, "queued_images")