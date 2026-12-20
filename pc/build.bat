@echo off
rem Chain Alarm PC 빌드: dist\ChainAlarm.exe 생성
cd /d "%~dp0"
python -m unittest || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --icon chainalarm\assets\chainalarm.ico --add-data "chainalarm\assets\chainalarm.ico;chainalarm\assets" --name ChainAlarm run.py || exit /b 1
echo.
echo 완료: %~dp0dist\ChainAlarm.exe
