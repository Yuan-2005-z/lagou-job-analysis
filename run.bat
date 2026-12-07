@echo off
chcp 936 >nul
setlocal
rem 让 Python 的输出跟随当前代码页，否则 3.11+ 默认 UTF-8 会在 936 控制台里显示乱码
set PYTHONIOENCODING=gbk
cd /d "%~dp0"
title 岗位需求分析与薪资预测系统

echo ============================================================
echo    基于互联网招聘数据的岗位需求分析与薪资预测系统
echo ============================================================
echo.

set "PY="

rem ---------- 1. 找 Python：优先 PATH，其次 py 启动器 ----------
python -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=python"

if not defined PY (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)

rem ---------- 2. 再找常见的安装目录 ----------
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
    echo [错误] 没有找到 Python 解释器
    echo.
    echo   请先安装 Python 3.10 或更高版本，安装时勾选 "Add Python to PATH"
    echo   下载地址：https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo [环境] Python 解释器：%PY%
%PY% -c "import sys;print('       version: ' + sys.version.split()[0])"
echo.

rem ---------- 3. 检查依赖 ----------
%PY% -c "import flask, pandas, sklearn, joblib" >nul 2>nul
if errorlevel 1 (
    echo [提示] 缺少运行依赖，开始安装（首次运行约 1-3 分钟）...
    echo.
    %PY% -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    if errorlevel 1 (
        echo.
        echo [提示] pip 安装失败，尝试使用 uv ...
        where uv >nul 2>nul
        if not errorlevel 1 (
            uv pip install --python %PY% -r requirements.txt
        )
    )
    %PY% -c "import flask, pandas, sklearn, joblib" >nul 2>nul
    if errorlevel 1 (
        echo.
        echo [错误] 依赖安装失败，请手动执行：
        echo        %PY% -m pip install -r requirements.txt
        echo.
        pause
        exit /b 1
    )
    echo.
    echo [完成] 依赖安装成功
)

rem ---------- 4. 初始化数据库 ----------
if not exist "data\lagou.db" (
    echo [提示] 未发现数据库，正在初始化 ...
    if exist "dataset\lagou.csv" (
        %PY% app.py seed "dataset\lagou.csv"
    ) else (
        %PY% app.py init
        echo [提示] 数据库已初始化为空库，登录后请在「岗位数据导入」上传 CSV
    )
    echo.
)

rem ---------- 5. 端口占用检查 ----------
netstat -ano | findstr ":5000" | findstr "LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo [警告] 5000 端口已被占用，可能是上次启动的窗口没关
    echo        请先关闭占用该端口的程序，或直接访问 http://127.0.0.1:5000
    echo.
)

echo ============================================================
echo    访问地址：http://127.0.0.1:5000
echo    管理员  ：admin / Admin@123   （全部权限）
echo    普通用户：user / User@123     （导入 / 分析 / 预测）
echo ============================================================
echo    浏览器将在 2 秒后自动打开，关闭本窗口即停止服务
echo ============================================================
echo.

%PY% app.py

echo.
echo [服务已停止]
pause
