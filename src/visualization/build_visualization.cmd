@echo off
rem 将当前脚本的环境设置限定在本次构建内。
setlocal
rem 切换到脚本所在目录，让双击运行和命令行运行使用相同相对路径。
pushd "%~dp0" || exit /b 1
rem 使用随项目提供的依赖包离线安装导出工具，失败时跳到错误出口。
call npm.cmd install --offline --ignore-scripts --no-audit --no-fund
if errorlevel 1 goto failed
rem 生成网页、图注以及全部报告 PNG，失败则返回非零状态。
rem build.py 先从结果表生成 HTML，再通过 --png 调用浏览器截图。下一行检查整个流程的退出状态，供双击或命令行运行时识别失败。
python build.py --png
if errorlevel 1 goto failed
popd
exit /b 0

rem 失败分支恢复原工作目录并将错误码 1 传给调用者。
:failed
popd
exit /b 1

