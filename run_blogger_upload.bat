@echo off
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"

echo [1/3] Bersihkan sisa proses chromedriver lama...
taskkill /f /im chromedriver.exe >nul 2>&1

del /f /q "chrome_profile\SingletonLock" >nul 2>&1
del /f /q "chrome_profile\SingletonCookie" >nul 2>&1
del /f /q "chrome_profile\SingletonSocket" >nul 2>&1

del /f /q "chrome_profile_2\SingletonLock" >nul 2>&1
del /f /q "chrome_profile_2\SingletonCookie" >nul 2>&1
del /f /q "chrome_profile_2\SingletonSocket" >nul 2>&1

echo [2/3] Menjalankan Auto-Upload Blogger (v9: merge raw_articles bila terpotong + auto-switch akun)...
python blogger_selenium_auto_upload.py

echo [3/3] Menutup sisa chromedriver setelah selesai...
taskkill /f /im chromedriver.exe >nul 2>&1
