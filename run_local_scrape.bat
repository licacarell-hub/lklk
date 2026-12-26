@echo off
cd /d "%~dp0"
git checkout -- queue.json 2>nul
git pull --rebase --autostash origin main
python scrape_local.py || exit /b 1
git add raw_articles.json
git commit -m "chore(local-scrape): update raw_articles.json"
git pull --rebase --autostash origin main
git push origin main
