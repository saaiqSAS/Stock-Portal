@echo off
setlocal
for %%I in ("%~dp0..\..") do set "APP_HOME=%%~fI"
set "BUILD=%APP_HOME%\source\build"
copy /y "%BUILD%\service_package\StockPortalService.exe" "%APP_HOME%\runtime\StockPortalService.exe" >nul || goto failed
copy /y "%BUILD%\service_package\StockPortalServiceSetup.exe" "%APP_HOME%\runtime\StockPortalServiceSetup.exe" >nul || goto failed
copy /y "%BUILD%\manager_package\StockPortalManagerPackage.exe" "%APP_HOME%\runtime\StockPortalControlPanel.exe" >nul || goto failed
copy /y "%BUILD%\launcher_package\StockPortalManager.exe" "%APP_HOME%\StockPortalManager.exe" >nul || goto failed
copy /y "%APP_HOME%\source\start_portal_gui.bat" "%APP_HOME%\start_portal_gui.bat" >nul || goto failed
echo Portable components installed.
pause
exit /b 0
:failed
echo Installation failed. Stop the portal service and exit the control panel from the system tray, then run this script as administrator.
pause
exit /b 1
