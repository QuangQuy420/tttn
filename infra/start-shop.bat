@echo off
chcp 65001 >nul
title Start eyewear shop
cd /d "%~dp0"
set /a n=0

docker info >nul 2>&1 && goto up
echo Đang mở Docker Desktop, đợi một lát...
start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
:docker
ping -n 6 127.0.0.1 >nul
docker info >nul 2>&1 && goto up
set /a n+=1
if %n% lss 60 goto docker
echo Docker chưa chạy sau 5 phút. Mở Docker Desktop xem nó báo lỗi gì, rồi chạy lại file này.
goto fail

:up
echo Đang bật shop...
docker compose up -d
if errorlevel 1 (
  echo Có dịch vụ chưa bật được, xem dòng báo lỗi ở trên.
  goto fail
)
set /a n=0
:web
curl -sf -o nul http://localhost:8088/health && curl -sf -o nul http://localhost:3000/ && goto ok
set /a n+=1
if %n% geq 60 (
  echo Đợi 5 phút mà trang web chưa trả lời. Trạng thái các dịch vụ:
  docker compose ps
  goto fail
)
ping -n 6 127.0.0.1 >nul
goto web

:ok
echo.
echo Shop đã chạy: http://localhost:3000
pause
exit /b 0

:fail
pause
exit /b 1
