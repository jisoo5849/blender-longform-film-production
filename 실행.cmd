@echo off
chcp 65001 >nul
title BLOCKOUT 스튜디오
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY="
for %%P in ("%~dp0.venv\Scripts\python.exe" "%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "%ProgramData%\anaconda3\python.exe") do if not defined PY if exist %%P %%P -c "import numpy, scipy, PIL" >nul 2>nul && set "PY=%%~P"
for %%P in (python.exe py.exe) do if not defined PY %%P -c "import numpy, scipy, PIL" >nul 2>nul && set "PY=%%P"
if not defined PY (
  echo.
  echo  아직 설치하지 않았습니다. 이 폴더의 설치.cmd 를 먼저 두 번 눌러 주세요.
  echo.
  pause
  exit /b 1
)
where ffmpeg >nul 2>nul || echo  알림: ffmpeg 가 없어 영상을 다룰 수 없습니다. 설치.cmd 를 다시 눌러 주세요.
"%PY%" server.py %*
if errorlevel 1 pause
