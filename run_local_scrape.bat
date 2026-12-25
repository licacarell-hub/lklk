@echo off
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"
echo [1/2] Menjalankan Scrape Lokal (10 hari, 50/sumber)...
python scrape_local.py
echo [2/2] Sinkronisasi dan Push raw_articles.json ke GitHub...
git pull origin main --rebase
git add raw_articles.json
git commit -m "chore(local-scrape): update raw_articles.json" || exit /b 0
git push origin main
