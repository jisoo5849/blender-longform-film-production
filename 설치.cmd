@echo off
chcp 65001 >nul
title BLOCKOUT 스튜디오 설치
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist "설치.py" (
  echo.
  echo  압축을 먼저 풀어 주세요. 받은 zip 파일을 오른쪽 단추로 누르고 '압축 풀기'를 고른 뒤, 풀린 폴더의 설치.cmd 를 눌러 주세요.
  echo.
  pause
  exit /b 1
)
call :find
if defined PY goto go
echo.
echo  파이썬이 없습니다. 지금 설치합니다. 계속하면 파이썬의 이용 약관에 동의하는 것이 됩니다. 그만두려면 이 창을 닫으세요.
pause
winget install -e --id Python.Python.3.13 --scope user --accept-source-agreements --accept-package-agreements
call :find
if defined PY goto go
echo.
echo  파이썬을 설치하지 못했습니다. https://www.python.org/downloads/ 에서 설치한 뒤 이 파일을 다시 눌러 주세요.
pause
exit /b 1

:go
"%PY%" "설치.py" %*
echo.
pause
exit /b

:find
set "PY="
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%ProgramFiles%\Python313\python.exe" py.exe python.exe "%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe") do if not defined PY %%P -c "import sys, venv; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=%%~P"
exit /b
