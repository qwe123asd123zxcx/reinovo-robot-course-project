#!/bin/bash
# 一键启动人脸识别（自动加载 ROS 环境中的 cv2）
cd "$(dirname "$0")"
if [ -f /opt/ros/kinetic/setup.bash ]; then
    source /opt/ros/kinetic/setup.bash
fi
# 从 SSH / VS Code 终端启动时没有 DISPLAY, 自动使用机器人本机屏幕
if [ -z "$DISPLAY" ] && [ -S /tmp/.X11-unix/X0 ]; then
    export DISPLAY=:0
fi
python face_demo.py "$@"
