#!/bin/bash
# SFace 深度学习识别一键启动（使用项目内置 OpenCV 4.2 + Python3）
cd "$(dirname "$0")"
if [ -z "$DISPLAY" ] && [ -S /tmp/.X11-unix/X0 ]; then
    export DISPLAY=:0
fi
exec python3 face_demo_sface.py "$@"
