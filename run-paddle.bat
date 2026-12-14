@echo off
setlocal
pushd "%~dp0"
rem PaddleOCR trial disabled: use the original lightweight Windows OCR.
set BA_OCR_ENGINE=windows
call run.bat
if errorlevel 1 goto failed
popd
exit /b 0
:failed
echo Could not start Windows OCR. Check the error above.
pause
popd
exit /b 1
