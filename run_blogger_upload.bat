@echo off
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"

echo [1/3] Bersihkan sisa proses chromedriver lama...
taskkill /f /im chromedriver.exe >nul 2>&1

del /f /q "chrome_bot_profile_lkk\SingletonLock" >nul 2>&1
del /f /q "chrome_bot_profile_lkk\SingletonCookie" >nul 2>&1
del /f /q "chrome_bot_profile_lkk\SingletonSocket" >nul 2>&1

echo [2/3] Menjalankan Auto-Upload Blogger dari queue.json...
python blogger_selenium_auto_upload.py

echo [3/3] Menutup sisa chromedriver setelah selesai...
taskkill /f /im chromedriver.exe >nul 2>&1
