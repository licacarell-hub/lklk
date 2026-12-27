@echo off
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"

echo [1/4] Kill khusus Chrome untuk chrome_profile dan chrome_profile_2 (sebelum digunakan)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
taskkill /f /im chromedriver.exe >nul 2>&1

del /f /q "chrome_profile\SingletonLock" >nul 2>&1
del /f /q "chrome_profile\SingletonCookie" >nul 2>&1
del /f /q "chrome_profile\SingletonSocket" >nul 2>&1

del /f /q "chrome_profile_2\SingletonLock" >nul 2>&1
del /f /q "chrome_profile_2\SingletonCookie" >nul 2>&1
del /f /q "chrome_profile_2\SingletonSocket" >nul 2>&1

echo [2/4] Menjalankan Auto-Upload Blogger (24 jam)...
python blogger_selenium_auto_upload.py

echo [3/4] Kill khusus Chrome untuk chrome_profile dan chrome_profile_2 (sesudah digunakan)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*chrome_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
taskkill /f /im chromedriver.exe >nul 2>&1

echo [4/4] Hapus sisa file lock...
del /f /q "chrome_profile\SingletonLock" >nul 2>&1
del /f /q "chrome_profile\SingletonCookie" >nul 2>&1
del /f /q "chrome_profile\SingletonSocket" >nul 2>&1

del /f /q "chrome_profile_2\SingletonLock" >nul 2>&1
del /f /q "chrome_profile_2\SingletonCookie" >nul 2>&1
del /f /q "chrome_profile_2\SingletonSocket" >nul 2>&1