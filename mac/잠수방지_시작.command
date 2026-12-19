#!/bin/bash
# 더블클릭하면 터미널이 열리면서 잠수 방지가 시작됩니다. 끄려면 터미널 창을 닫으세요.
cd "$(dirname "$0")"
python3 roblox_anti_afk_mac.py --interval 8
