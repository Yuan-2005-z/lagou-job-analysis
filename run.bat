@echo off
chcp 936 >nul
setlocal enabledelayedexpansion
set PYTHONIOENCODING=gbk
cd /d "%~dp0"
title 岗位需求分析与薪资预测系统

echo ============================================================
echo   基于互联网招聘数据的岗位需求分析与薪资预测系统
echo ============================================================
echo.

rem ============================================================
rem  第 1 步：定位一个真实可用的 Python 解释器
rem  跳过 Microsoft Store 占位符（WindowsApps 路径执行会返回 9009）
rem ============================================================

set "PY="

for %%P in (python3.13.exe python3.12.exe python3.11.exe python3.10.exe) do (
    if not defined PY ( where %%P >nul 2>nul && set "PY=%%P" )
)

if not defined PY (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)

if not defined PY (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if not defined PY if exist "%%D\python.exe" set "PY=%%D\python.exe"
    )
)
if not defined PY (
    for /d %%D in ("C:\Python3*") do (
        if not defined PY if exist "%%D\python.exe" set "PY=%%D\python.exe"
    )
)
if not defined PY (
    if exist "C:\ProgramData\anaconda3\python.exe" set "PY=C:\ProgramData\anaconda3\python.exe"
)
if not defined PY (
    if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
)
if not defined PY (
    if exist "%USERPROFILE%\miniconda3\python.exe" set "PY=%USERPROFILE%\miniconda3\python.exe"
)

if not defined PY (
    for /f "delims=" %%R in ('where python 2^>nul') do (
        if not defined PY (
            echo %%R | findstr /i "WindowsApps" >nul || set "PY=%%R"
        )
    )
)

if not defined PY (
    echo [错误] 没有找到可用的 Python 解释器
    echo.
    echo   请安装 Python 3.10 或更高版本，安装时务必勾选 "Add Python to PATH"
    echo   下载地址：https://www.python.org/downloads/
    echo   注意：请用官网安装包，不要用 Microsoft Store 版本
    echo.
    pause
    exit /b 1
)

echo [信息] Python 解释器：%PY%
%PY% -c "import sys;print('       version: ' + sys.version.split()[0])"
%PY% -c "import sys;print('       path   : ' + sys.executable)"
echo.

rem ============================================================
rem  第 2 步：检查依赖，缺失则安装
rem  三级策略：直连 -> 显式代理 -> 项目内虚拟环境
rem  每级都加 --isolated 忽略用户 pip.ini 里的死代理配置
rem ============================================================

set "DEPS_OK="
%PY% -c "import flask, pandas, sklearn, joblib" >nul 2>nul
if not errorlevel 1 set "DEPS_OK=1"

if defined DEPS_OK goto :deps_ready

echo [提示] 缺少运行依赖，开始安装（首次运行约 2-5 分钟）...
echo.

set "PIPFLAGS=--user --break-system-packages --disable-pip-version-check --timeout 60 --retries 2"
set "MIRROR=-i https://pypi.tuna.tsinghua.edu.cn/simple"

rem 2.1 直连清华镜像
echo [1/3] 尝试直连镜像源 ...
%PY% -m pip install %PIPFLAGS% %MIRROR% -r requirements.txt
%PY% -c "import flask, pandas, sklearn, joblib" >nul 2>nul
if not errorlevel 1 goto :deps_ready

rem 2.2 自动探测本地可用代理端口
echo.
echo [2/3] 直连失败，探测本地代理 ...
set "FOUND_PROXY="
for %%P in (7890 7897 10809 10808 1080 8080 9999 1087) do (
    if not defined FOUND_PROXY (
        %PY% -c "import socket,sys; s=socket.socket(); s.settimeout(0.3); sys.exit(0 if s.connect_ex(('127.0.0.1',%%P))==0 else 1)" >nul 2>nul
        if not errorlevel 1 set "FOUND_PROXY=http://127.0.0.1:%%P"
    )
)

if defined FOUND_PROXY (
    echo       使用代理：!FOUND_PROXY!
    %PY% -m pip install %PIPFLAGS% --proxy !FOUND_PROXY! %MIRROR% -r requirements.txt
    %PY% -c "import flask, pandas, sklearn, joblib" >nul 2>nul
    if not errorlevel 1 goto :deps_ready
) else (
    echo       未探测到本地代理，跳过
)

rem 2.3 兜底：项目内独立虚拟环境，彻底绕开宿主环境限制
echo.
echo [3/3] 改用项目内虚拟环境 .venv ...
%PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto :deps_failed

set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install --disable-pip-version-check --timeout 60 --retries 2 %MIRROR% --upgrade pip
if defined FOUND_PROXY (
    "%PY%" -m pip install --disable-pip-version-check --timeout 60 --retries 2 --proxy !FOUND_PROXY! %MIRROR% -r requirements.txt
) else (
    "%PY%" -m pip install --disable-pip-version-check --timeout 60 --retries 2 %MIRROR% -r requirements.txt
)
"%PY%" -c "import flask, pandas, sklearn, joblib" >nul 2>nul
if not errorlevel 1 goto :deps_ready

:deps_failed
echo.
echo ============================================================
echo   [错误] 依赖安装失败
echo ============================================================
echo   请手动执行以下命令排查（可先在浏览器打开镜像站确认能访问）：
echo.
echo       %PY% -m pip install --user --break-system-packages -r requirements.txt
echo.
echo   如果本机开着代理软件，请确认代理端口与软件设置一致，
echo   或临时关闭代理后重试。
echo ============================================================
echo.
pause
exit /b 1

:deps_ready
echo [完成] 依赖检查通过
echo.

rem ============================================================
rem  第 3 步：初始化数据库
rem ============================================================

if not exist "data\lagou.db" (
    echo [提示] 未检测到数据库，正在初始化 ...
    if exist "dataset\lagou.csv" (
        %PY% app.py seed "dataset\lagou.csv"
    ) else (
        %PY% app.py init
        echo [提示] 已初始化为空库，请登录后在「岗位数据 - 导入」上传 CSV
    )
    echo.
) else (
    echo [信息] 数据库已存在，跳过初始化
    echo.
)

rem ============================================================
rem  第 4 步：启动服务
rem ============================================================

netstat -ano | findstr ":5000" | findstr "LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo [提示] 5000 端口已被占用，可能是上次启动的进程没有关闭
    echo        请先结束占用该端口的程序，或直接访问 http://127.0.0.1:5000
    echo.
)

echo ============================================================
echo    访问地址：http://127.0.0.1:5000
echo    管理员  ：admin / Admin@123   （全部权限）
echo    普通用户：user / User@123     （浏览 / 分析 / 预测）
echo ============================================================
echo    服务启动后约 2 秒自动打开浏览器，关闭本窗口即停止服务
echo ============================================================
echo.

%PY% app.py

echo.
echo [服务已停止]
pause
