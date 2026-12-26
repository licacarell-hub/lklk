@echo off
cd /d "%~dp0"
git checkout -- queue.json 2>nul
git pull --rebase --autostash origin main
echo [1/3] Scrape...
python scrape_local.py || exit /b 1
echo [2/3] Kirim ke GitHub (Ollama berjalan di GitHub Actions)...
git add raw_articles.json
git commit -m "chore(local-scrape): update raw_articles.json"
git pull --rebase --autostash origin main
git push origin main
echo [3/3] Upload berita yang sudah selesai diolah...
python blogger_selenium_auto_upload.py
