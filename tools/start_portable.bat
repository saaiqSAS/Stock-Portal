@echo off
setlocal
cd /d "%~dp0.."
if not exist "StockPortalManager.exe" (
  echo Put this script in the tools folder beside StockPortalManager.exe one level up.
  pause
  exit /b 1
)
start "Stock Portal Manager" "%~dp0..\StockPortalManager.exe"
