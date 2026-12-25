@echo off
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"
python scrape_local.py
git add raw_articles.json
git commit -m "chore(local-scrape): update raw_articles.json (10 hari terakhir)" || exit /b 0
git push origin main
