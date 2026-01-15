@echo off
REM ============================================
REM OneDTS SpectraSim - Windows Build Script
REM ============================================
echo.
echo ========================================
echo   OneDTS SpectraSim - Build Script
echo ========================================
echo.

REM Check if running in virtual environment
if not defined VIRTUAL_ENV (
    echo [INFO] Activating virtual environment...
    if exist .venv\Scripts\activate.bat (
        call .venv\Scripts\activate.bat
    ) else (
        echo [ERROR] Virtual environment not found. Please create one first.
        echo         Run: python -m venv .venv
        pause
        exit /b 1
    )
)

REM Install PyInstaller if not present
echo [INFO] Checking PyInstaller installation...
pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing PyInstaller...
    pip install pyinstaller
)

REM Clean previous builds
echo [INFO] Cleaning previous builds...
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build

REM Build the application
echo.
echo [INFO] Building OneDTS SpectraSim executable...
echo         This may take a few minutes...
echo.
pyinstaller spectrasim.spec --clean

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed! Check the error messages above.
    pause
    exit /b 1
)

REM Copy additional files to dist folder
echo.
echo [INFO] Copying additional files...
if exist sample_card_manifest.json copy sample_card_manifest.json dist\OneDTS_SpectraSim\ >nul
if exist README.md copy README.md dist\OneDTS_SpectraSim\ >nul

REM Create a launcher batch file
echo @echo off > dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo Starting OneDTS SpectraSim... >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo. >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo The application will open in your default browser at: >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo    http://localhost:8888 >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo. >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo Keep this window open while using the application. >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo Press Ctrl+C to stop the server. >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo echo. >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo start http://localhost:8888 >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat
echo OneDTS_SpectraSim.exe >> dist\OneDTS_SpectraSim\Launch_SpectraSim.bat

echo.
echo ========================================
echo   BUILD COMPLETE!
echo ========================================
echo.
echo Output folder: dist\OneDTS_SpectraSim
echo.
echo To run the application:
echo   1. Navigate to dist\OneDTS_SpectraSim
echo   2. Double-click Launch_SpectraSim.bat
echo   3. Or run OneDTS_SpectraSim.exe directly
echo.
echo To distribute:
echo   - Zip the entire "dist\OneDTS_SpectraSim" folder
echo   - Share with users
echo.
pause
