@echo off
chcp 65001 > nul
title 로블록스 잠수 방지 (끄려면 이 창을 닫으세요)
cd /d "%~dp0"
python roblox_anti_afk.py --interval 8
pause
