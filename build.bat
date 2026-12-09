@echo off
rem Baut das Overlay. Zwei Formen:
rem   build.bat            -> Ordner-Build dist\TarkovMapOverlay\ + ZIP (empfohlen, wenig Virenscanner-Fehlalarme)
rem   build.bat onefile    -> eine einzige dist\TarkovMapOverlay.exe (bequem, aber Fehlalarm wahrscheinlicher)
rem
rem Signieren (optional, nur mit ECHTEM Zertifikat sinnvoll):
rem   set CODESIGN_PFX=C:\pfad\zertifikat.pfx   (Passwort wird abgefragt bzw. aus CODESIGN_PFX_PASSWORD gelesen)
rem   oder Zertifikat im Speicher und  set CODESIGN_SUBJECT=CN=DeinName
rem Ohne diese Variablen wird NICHT signiert (ein selbstsigniertes Zertifikat hilft auf fremden PCs nicht).
setlocal
cd /d "%~dp0"
set APPNAME=TarkovMapOverlay
set APPVER=1.12.2
set MODE=%1

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || (echo Python 3 wurde nicht gefunden. & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller pillow || (pause & exit /b 1)
".venv\Scripts\python.exe" build\make_icon.py || (pause & exit /b 1)

if /i "%MODE%"=="onefile" goto :onefile

rem ---------------------------------------------------------------- Ordner-Build (Standard)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name %APPNAME% --icon "%~dp0build\icon.ico" ^
    --version-file "%~dp0build\version_info.txt" ^
    --add-data "%~dp0ui;ui" ^
    --distpath dist --workpath build\work --specpath build ^
    main.py || (pause & exit /b 1)
copy /y "%~dp0README.md" "dist\%APPNAME%\README.txt" >nul
call :sign "%~dp0dist\%APPNAME%\%APPNAME%.exe"
echo Packe ZIP ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$z='%~dp0dist\%APPNAME%-%APPVER%.zip'; if(Test-Path $z){Remove-Item $z}; Compress-Archive -Path '%~dp0dist\%APPNAME%' -DestinationPath $z; Write-Host ('ZIP: ' + $z)" || (pause & exit /b 1)
echo.
echo Fertig:
echo   Ordner: dist\%APPNAME%\
echo   ZIP:    dist\%APPNAME%-%APPVER%.zip   (ganze Datei weitergeben)
goto :eof

rem ---------------------------------------------------------------- Einzeldatei
:onefile
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name %APPNAME% --icon "%~dp0build\icon.ico" ^
    --version-file "%~dp0build\version_info.txt" ^
    --add-data "%~dp0ui;ui" ^
    --distpath dist --workpath build\work --specpath build ^
    main.py || (pause & exit /b 1)
call :sign "%~dp0dist\%APPNAME%.exe"
echo.
echo Fertig:
echo   Einzeldatei: dist\%APPNAME%.exe   (diese eine Datei weitergeben)
goto :eof

rem ---------------------------------------------------------------- Signieren (optional)
:sign
if defined CODESIGN_PFX (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\sign.ps1" -Exe "%~1" -PfxPath "%CODESIGN_PFX%"
) else if defined CODESIGN_SUBJECT (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\sign.ps1" -Exe "%~1" -Subject "%CODESIGN_SUBJECT%"
) else (
    echo [i] Kein Zertifikat gesetzt - Exe wird nicht signiert.
)
exit /b 0
