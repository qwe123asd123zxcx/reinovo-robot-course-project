#!/bin/bash
# 把 PyQt5 界面显示到发起 SSH 的电脑上（需要 ssh -X / ssh -Y）
DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -z "$DISPLAY" ]; then
    echo "当前没有 DISPLAY。请用支持 X11 转发的 SSH 连接："
    echo "  ssh -X bobac2@192.168.126.174"
    echo "并在电脑上安装 X 服务器（Windows 可用 MobaXterm / VcXsrv，macOS 用 XQuartz）。"
    exit 1
fi
echo "将界面显示到: DISPLAY=$DISPLAY"
export ROBOT_GUI_DISPLAY="$DISPLAY"
exec "$DIR/run_gui.sh"
