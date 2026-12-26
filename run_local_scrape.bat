@echo off
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"

echo [1/3] Menjalankan Scrape Lokal (10 hari, 50/sumber, anti-terpotong)...
python scrape_local.py

echo [2/3] Membersihkan sisa proses ChromeDriver...
taskkill /f /im chromedriver.exe >nul 2>&1

echo [3/3] Sinkronisasi dan Push raw_articles.json ke GitHub...
git pull --rebase --autostash origin main
git add raw_articles.json
git commit -m "chore(local-scrape): update raw_articles.json" || exit /b 0
git push origin main
