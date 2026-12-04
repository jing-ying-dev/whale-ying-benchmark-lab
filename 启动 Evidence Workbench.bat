@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0"

set "APP_PORT=8765"
set "APP_URL=http://127.0.0.1:8765/"
set "VENV_DIR=%CD%\.venv"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"
set "READY_MARKER=%VENV_DIR%\.evidence_workbench_ready"
set "WORKBENCH_REQUIREMENTS=requirements-workbench.txt"
set "EXPECTED_MARKER=httpx=0.28.1;httpcore=1.0.9;trafilatura=2.4.0;rank-bm25=0.2.2"

cls
:language_menu
echo ========================================
echo        Evidence Workbench
echo ========================================
echo.
call :say_zh Q2hvb3NlIHlvdXIgbGFuZ3VhZ2UgLyDpgInmi6nnlYzpnaLor63oqIA
echo.
echo   [1] English (Default)
call :say_zh ICBbMl0g5Lit5paH
echo.
echo Press Enter for English.
echo.
set "LANG_CHOICE="
set /p "LANG_CHOICE=> "
if "%LANG_CHOICE%"=="" goto select_english
if "%LANG_CHOICE%"=="1" goto select_english
if "%LANG_CHOICE%"=="2" goto select_chinese
echo.
call :say_zh SW52YWxpZCBjaG9pY2UuIEVudGVyIDEsIDIsIG9yIHByZXNzIEVudGVyLiAvIOmAiemhueaXoOaViO+8jOivt+i+k+WFpSAx44CBMu+8jOaIluebtOaOpeaMiSBFbnRlcuOAgg
echo.
goto language_menu

:select_english
set "UI_LANG=EN"
goto language_selected

:select_chinese
set "UI_LANG=ZH"
goto language_selected

:language_selected
cls
if /I "%UI_LANG%"=="ZH" goto environment_chinese

echo Checking the local environment...
goto check_python_launcher

:environment_chinese
call :say_zh 5q2j5Zyo5qOA5p+l5pys5Zyw6L+Q6KGM546v5aKD4oCm4oCm

:check_python_launcher
where py >nul 2>&1
if errorlevel 1 goto python_launcher_missing

py -3.14 -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1
if errorlevel 1 goto python_314_missing

if not exist "%WORKBENCH_REQUIREMENTS%" goto requirements_missing

if exist "%VENV_PYTHON%" goto validate_existing_venv
if exist "%VENV_DIR%\" goto invalid_existing_venv

goto create_venv

:python_launcher_missing
if /I "%UI_LANG%"=="ZH" goto python_launcher_missing_chinese
echo.
echo Windows Python Launcher ^(py^) was not found.
echo Python 3.14 is required. Please install it from:
echo https://www.python.org/downloads/
echo Then run this launcher again.
goto fail_and_wait

:python_launcher_missing_chinese
echo.
call :say_zh 5pyq5qOA5rWL5YiwIFdpbmRvd3MgUHl0aG9uIExhdW5jaGVyIChweSnjgII
call :say_zh 5pys56iL5bqP6ZyA6KaBIFB5dGhvbiAzLjE044CC
call :say_zh 6K+35LuO5Lul5LiL5a6Y5pa55Zyw5Z2A5LiL6L295a6J6KOF77ya
echo https://www.python.org/downloads/
call :say_zh 5a6J6KOF5a6M5oiQ5ZCO6YeN5paw6L+Q6KGM5pys5ZCv5Yqo5Zmo44CC
goto fail_and_wait

:python_314_missing
if /I "%UI_LANG%"=="ZH" goto python_314_missing_chinese
echo.
echo Python 3.14 is required but was not found.
echo Please install Python 3.14 from:
echo https://www.python.org/downloads/
echo Then run this launcher again.
goto fail_and_wait

:python_314_missing_chinese
echo.
call :say_zh 5pyq5qOA5rWL5YiwIFB5dGhvbiAzLjE044CC
call :say_zh 6K+35LuO5Lul5LiL5a6Y5pa55Zyw5Z2A5LiL6L295a6J6KOF77ya
echo https://www.python.org/downloads/
call :say_zh 5a6J6KOF5a6M5oiQ5ZCO6YeN5paw6L+Q6KGM5pys5ZCv5Yqo5Zmo44CC
goto fail_and_wait

:requirements_missing
if /I "%UI_LANG%"=="ZH" goto requirements_missing_chinese
echo.
echo %WORKBENCH_REQUIREMENTS% was not found in the project directory.
echo Download the complete project and run this launcher from its root directory.
goto fail_and_wait

:requirements_missing_chinese
echo.
call :say_zh 6aG555uu55uu5b2V5Lit57y65bCRIHJlcXVpcmVtZW50cy13b3JrYmVuY2gudHh044CC
call :say_zh 6K+35LiL6L295a6M5pW06aG555uu77yM5bm25LuO6aG555uu5qC555uu5b2V6L+Q6KGM5pys5ZCv5Yqo5Zmo44CC
goto fail_and_wait

:create_venv
if /I "%UI_LANG%"=="ZH" goto create_venv_chinese
echo Creating an isolated Python environment in .venv...
goto run_venv_creation

:create_venv_chinese
call :say_zh 5q2j5ZyoIC52ZW52IOS4reWIm+W7uueLrOeriyBQeXRob24g546v5aKD4oCm4oCm

:run_venv_creation
py -3.14 -m venv "%VENV_DIR%"
if errorlevel 1 goto venv_creation_failed
goto install_dependencies

:validate_existing_venv
"%VENV_PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1
if errorlevel 1 goto invalid_existing_venv

if /I "%UI_LANG%"=="ZH" goto existing_venv_chinese
echo Reusing the existing .venv environment.
goto validate_existing_dependencies

:existing_venv_chinese
call :say_zh 5q2j5Zyo5aSN55So546w5pyJIC52ZW52IOeOr+Wig+OAgg

:validate_existing_dependencies
set "MARKER_VALUE="
if exist "%READY_MARKER%" set /p "MARKER_VALUE="<"%READY_MARKER%"
"%VENV_PYTHON%" -c "import importlib.metadata as m; import httpx, httpcore, trafilatura, rank_bm25; raise SystemExit(0 if m.version('httpx') == '0.28.1' and m.version('httpcore') == '1.0.9' and m.version('trafilatura') == '2.4.0' and m.version('rank-bm25') == '0.2.2' else 1)" >nul 2>&1
if errorlevel 1 goto incompatible_existing_dependencies
if /I not "%MARKER_VALUE%"=="%EXPECTED_MARKER%" > "%READY_MARKER%" echo %EXPECTED_MARKER%

if /I "%UI_LANG%"=="ZH" goto dependencies_ready_chinese
echo Required Evidence Workbench dependencies are already installed.
goto check_application

:dependencies_ready_chinese
call :say_zh 5omA6ZyA5L6d6LWW5bey57uP5a6J6KOF5a6M5oiQ44CC
goto check_application

:incompatible_existing_dependencies
if /I "%UI_LANG%"=="ZH" goto incompatible_existing_dependencies_chinese
echo.
echo The existing .venv does not match %WORKBENCH_REQUIREMENTS%.
echo No packages were changed. Rename or remove .venv manually, then run this launcher again.
goto fail_and_wait

:incompatible_existing_dependencies_chinese
echo.
call :say_zh 546w5pyJIC52ZW52IOS4jeespuWQiCByZXF1aXJlbWVudHMtd29ya2JlbmNoLnR4dCDnmoTniYjmnKzopoHmsYLjgII
call :say_zh 5pys5ZCv5Yqo5Zmo5rKh5pyJ5L+u5pS55Lu75L2V5YyF44CC6K+35omL5Yqo6YeN5ZG95ZCN5oiW56e76ZmkIC52ZW5277yM54S25ZCO6YeN5paw6L+Q6KGM44CC
goto fail_and_wait

:invalid_existing_venv
if /I "%UI_LANG%"=="ZH" goto invalid_existing_venv_chinese
echo.
echo The existing .venv is incomplete or does not use Python 3.14.
echo Rename or remove that .venv manually, then run this launcher again.
goto fail_and_wait

:invalid_existing_venv_chinese
echo.
call :say_zh 546w5pyJIC52ZW52IOS4jeWujOaVtO+8jOaIluacquS9v+eUqCBQeXRob24gMy4xNOOAgg
call :say_zh 6K+35omL5Yqo6YeN5ZG95ZCN5oiW56e76Zmk6K+lIC52ZW5277yM54S25ZCO6YeN5paw6L+Q6KGM5pys5ZCv5Yqo5Zmo44CC
goto fail_and_wait

:venv_creation_failed
if /I "%UI_LANG%"=="ZH" goto venv_creation_failed_chinese
echo.
echo The isolated Python environment could not be created.
echo Check the Python 3.14 installation, then run this launcher again.
goto fail_and_wait

:venv_creation_failed_chinese
echo.
call :say_zh 5peg5rOV5Yib5bu654us56uLIFB5dGhvbiDnjq/looPjgII
call :say_zh 6K+35qOA5p+lIFB5dGhvbiAzLjE0IOWuieijheaYr+WQpuWujOaVtO+8jOeEtuWQjumHjeaWsOi/kOihjOacrOWQr+WKqOWZqOOAgg
goto fail_and_wait

:install_dependencies
if /I "%UI_LANG%"=="ZH" goto install_dependencies_chinese
echo.
echo Installing dependencies from %WORKBENCH_REQUIREMENTS%...
echo The first launch requires an internet connection and may take several minutes.
goto run_dependency_install

:install_dependencies_chinese
echo.
call :say_zh 5q2j5Zyo5qC55o2uIHJlcXVpcmVtZW50cy13b3JrYmVuY2gudHh0IOWuieijheS+nei1luKApuKApg
call :say_zh 6aaW5qyh5ZCv5Yqo6ZyA6KaB6IGU572R77yM5a6J6KOF6L+H56iL5Y+v6IO96ZyA6KaB5Yeg5YiG6ZKf44CC

:run_dependency_install
"%VENV_PYTHON%" -m pip install -r "%WORKBENCH_REQUIREMENTS%"
if errorlevel 1 goto dependency_install_failed

"%VENV_PYTHON%" -c "import importlib.metadata as m; import httpx, httpcore, trafilatura, rank_bm25; raise SystemExit(0 if m.version('httpx') == '0.28.1' and m.version('httpcore') == '1.0.9' and m.version('trafilatura') == '2.4.0' and m.version('rank-bm25') == '0.2.2' else 1)" >nul 2>&1
if errorlevel 1 goto dependency_install_failed

> "%READY_MARKER%" echo %EXPECTED_MARKER%

if /I "%UI_LANG%"=="ZH" goto dependency_install_success_chinese
echo Dependencies installed successfully inside .venv.
goto check_application

:dependency_install_success_chinese
call :say_zh 5L6d6LWW5bey5oiQ5Yqf5a6J6KOF5YiwIC52ZW52IOS4reOAgg
goto check_application

:dependency_install_failed
if /I "%UI_LANG%"=="ZH" goto dependency_install_failed_chinese
echo.
echo Dependency installation failed.
echo Check your internet connection and the error message above.
echo The .venv may be incomplete. Rename or remove it manually before trying again.
echo No packages were installed into the global Python environment.
goto fail_and_wait

:dependency_install_failed_chinese
echo.
call :say_zh 5L6d6LWW5a6J6KOF5aSx6LSl44CC
call :say_zh 6K+35qOA5p+l572R57uc6L+e5o6l5ZKM5LiK5pa56ZSZ6K+v5L+h5oGv44CC
call :say_zh 6K+lIC52ZW52IOWPr+iDveS4jeWujOaVtOOAguivt+aJi+WKqOmHjeWRveWQjeaIluenu+mZpOWQjuWGjemHjeivleOAgg
call :say_zh 5pys5ZCv5Yqo5Zmo5rKh5pyJ5L+u5pS55YWo5bGAIFB5dGhvbiDnjq/looPjgII
goto fail_and_wait

:check_application
"%VENV_PYTHON%" -c "import evidence_workbench.vertical_slice.app" >nul 2>&1
if errorlevel 1 goto application_load_failed

"%VENV_PYTHON%" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1', %APP_PORT%)); s.close()" >nul 2>&1
if errorlevel 1 goto port_in_use

goto start_service

:application_load_failed
if /I "%UI_LANG%"=="ZH" goto application_load_failed_chinese
echo.
echo Evidence Workbench could not be loaded from this project directory.
echo Verify that the project download is complete, then run this launcher again.
goto fail_and_wait

:application_load_failed_chinese
echo.
call :say_zh 5peg5rOV5LuO5b2T5YmN6aG555uu55uu5b2V5Yqg6L29IEV2aWRlbmNlIFdvcmtiZW5jaOOAgg
call :say_zh 6K+356Gu6K6k6aG555uu5LiL6L295a6M5pW077yM54S25ZCO6YeN5paw6L+Q6KGM5pys5ZCv5Yqo5Zmo44CC
goto fail_and_wait

:port_in_use
if /I "%UI_LANG%"=="ZH" goto port_in_use_chinese
echo.
echo Port %APP_PORT% is already in use.
echo Close the existing Evidence Workbench instance or other program using this port, then try again later.
echo No process was stopped by this launcher.
goto fail_and_wait

:port_in_use_chinese
echo.
call :say_zh 56uv5Y+jICVBUFBfUE9SVCUg5bey6KKr5Y2g55So44CC
call :say_zh 6K+35YWz6Zet5bey6L+Q6KGM55qEIEV2aWRlbmNlIFdvcmtiZW5jaCDmiJblhbbku5bljaDnlKjor6Xnq6/lj6PnmoTnqIvluo/vvIznhLblkI7nqI3lkI7ph43or5XjgII
call :say_zh 5pys5ZCv5Yqo5Zmo5LiN5Lya57uT5p2f5Lu75L2V6L+b56iL44CC
goto fail_and_wait

:start_service
if /I "%UI_LANG%"=="ZH" goto start_service_chinese
echo.
echo Startup checks passed. Starting Evidence Workbench...
echo Open %APP_URL% in your browser after the service reports that it is listening.
echo Press Ctrl+C or close this window to stop the local service.
echo.
goto run_service

:start_service_chinese
echo.
call :say_zh 5ZCv5Yqo5qOA5p+l5bey6YCa6L+H44CCRXZpZGVuY2UgV29ya2JlbmNoIOato+WcqOWQr+WKqO+8jOaIkOWKn+WQjuWPr+iuv+mXruS7peS4i+WcsOWdgO+8mg
call :say_zh 5pyN5Yqh5pi+56S65q2j5Zyo55uR5ZCs5ZCO77yM6K+35Zyo5rWP6KeI5Zmo5Lit5omT5byAICVBUFBfVVJMJQ
call :say_zh 5oyJIEN0cmwrQyDmiJblhbPpl63mraTnqpflj6PljbPlj6/lgZzmraLmnKzlnLDmnI3liqHjgII
echo.

:run_service
if /I "%UI_LANG%"=="ZH" goto run_service_chinese
"%VENV_PYTHON%" -m evidence_workbench.vertical_slice.app --port %APP_PORT%
set "SERVICE_EXIT=%ERRORLEVEL%"
goto handle_service_exit

:run_service_chinese
"%VENV_PYTHON%" -m evidence_workbench.vertical_slice.app --port %APP_PORT% >nul
set "SERVICE_EXIT=%ERRORLEVEL%"

:handle_service_exit
if not "%SERVICE_EXIT%"=="0" goto service_failed
if /I "%UI_LANG%"=="ZH" goto service_stopped_chinese
echo.
echo Evidence Workbench has stopped. Your research content remained on this computer.
goto success_and_wait

:service_stopped_chinese
echo.
call :say_zh RXZpZGVuY2UgV29ya2JlbmNoIOW3suWBnOatouOAgueglOeptuWGheWuueWni+e7iOS/neeVmeWcqOacrOacuuOAgg
goto success_and_wait

:service_failed
if /I "%UI_LANG%"=="ZH" goto service_failed_chinese
echo.
echo Evidence Workbench exited with an error.
echo Review the message above, then run this launcher again.
goto fail_and_wait

:service_failed_chinese
echo.
call :say_zh RXZpZGVuY2UgV29ya2JlbmNoIOWboOmUmeivr+mAgOWHuuOAgg
call :say_zh 6K+35p+l55yL5LiK5pa56ZSZ6K+v5L+h5oGv77yM54S25ZCO6YeN5paw6L+Q6KGM5pys5ZCv5Yqo5Zmo44CC
goto fail_and_wait

:success_and_wait
set "EXIT_CODE=0"
goto wait_and_exit

:fail_and_wait
set "EXIT_CODE=1"

:wait_and_exit
if /I "%UI_LANG%"=="ZH" goto wait_chinese
echo Press any key to close this window.
goto do_pause

:wait_chinese
call :say_zh 5oyJ5Lu75oSP6ZSu5YWz6Zet5q2k56qX5Y+j44CC

:do_pause
pause >nul
popd
endlocal & exit /b %EXIT_CODE%

:say_zh
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$s='%~1'; $s += '=' * ((4 - $s.Length %% 4) %% 4); [Console]::OutputEncoding=[Text.UTF8Encoding]::new(); [Console]::WriteLine([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($s)))"
exit /b
