@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONPATH=src
set NW_STUDIO_SUPERVISED=1
echo ========================================================
echo   叙事 · 小说生产客户端 v3
echo   首页 / 制作台 / 成品仓库 / 类型图鉴 / 知识库 / 预存库
echo   写作和自动拆解需要配置可用模型；书库与人工审核可离线使用。
echo ========================================================
:run_studio
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m nw --config "%~dp0studio.config.toml" studio --host 127.0.0.1 --port 8767 --open-browser
) else (
    python -m nw --config "%~dp0studio.config.toml" studio --host 127.0.0.1 --port 8767 --open-browser
)
set "studio_exit=%errorlevel%"
if "%studio_exit%"=="75" (
    echo [客户端] 正在加载新版代码并刷新全部资料，请稍候...
    set NW_STUDIO_NO_BROWSER=1
    set NW_STUDIO_POST_UPDATE_SYNC=1
    goto run_studio
)
if not "%studio_exit%"=="0" pause
exit /b %studio_exit%
