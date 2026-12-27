@echo off
title Auto Sync queue.json (Liputan Kabar Kota)
cd /d "F:\PERS\MEDIA PERS\Liputan Kabar Kota\post\porgh\auto-berita-blogger"

:LOOP
echo.
echo [%date% %time%] Mengambil update terbaru dari GitHub...
git pull --rebase --autostash origin main
echo [%date% %time%] Sinkron selesai. Cek ulang dalam 5 menit...
timeout /t 300 /nobreak >nul
goto LOOP
