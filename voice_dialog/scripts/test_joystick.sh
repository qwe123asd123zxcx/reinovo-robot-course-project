#!/bin/bash
# 查看手柄原始轴/按键，运行后拨动摇杆即可看到数值变化
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"
if [ ! -e /dev/input/js0 ]; then
    echo "没有 /dev/input/js0，请检查 USB 接收器/手柄连接。"
    exit 1
fi
echo "按 Ctrl+C 退出。拨动左/右摇杆，观察 Axes 是否变化。"
exec jstest /dev/input/js0
