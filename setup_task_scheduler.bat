@echo off
title Setup Task Scheduler - Liputan Kabar Kota 24 Jam

set "WORK_DIR=F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"
set "SCRAPE_BAT=%WORK_DIR%\run_local_scrape.bat"
set "UPLOAD_BAT=%WORK_DIR%\run_blogger_upload.bat"

echo ========================================================
echo  MENDAFTARKAN JADWAL OTOMATIS WINDOWS TASK SCHEDULER
echo ========================================================
echo.

net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] Klik kanan file ini lalu pilih "Run as administrator"!
    pause
    exit /b 1
)

schtasks /delete /tn "LKK_Local_Scrape" /f >nul 2>&1
schtasks /delete /tn "LKK_Blogger_Upload" /f >nul 2>&1

schtasks /create ^
  /tn "LKK_Local_Scrape" ^
  /tr "cmd /c cd /d \"%WORK_DIR%\" && call \"%SCRAPE_BAT%\"" ^
  /sc minute /mo 180 ^
  /st 00:00 ^
  /f

schtasks /create ^
  /tn "LKK_Blogger_Upload" ^
  /tr "cmd /c cd /d \"%WORK_DIR%\" && call \"%UPLOAD_BAT%\"" ^
  /sc minute /mo 60 ^
  /st 00:45 ^
  /f

echo.
echo [SELESAI] Jadwal berhasil dibuat!
echo - LKK_Local_Scrape   : Setiap 3 jam (mulai 00:00)
echo - LKK_Blogger_Upload : Setiap 1 jam (mulai 00:45)
echo.
schtasks /query /tn "LKK_Local_Scrape" /fo LIST
schtasks /query /tn "LKK_Blogger_Upload" /fo LIST
echo.
pause
