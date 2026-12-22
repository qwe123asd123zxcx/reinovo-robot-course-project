#!/bin/bash
# 键盘遥控（手柄不可用时使用）
# 会自动等待或启动 ROS master，避免 “master may not be running yet”
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"

clean_stale_ros
if ! timeout 3 rosnode list >/dev/null 2>&1; then
    echo "ROS master 未运行，正在启动 roscore ..."
    (cd "$HOME/.ros" && nohup roscore >/tmp/keyboard_teleop_roscore.log 2>&1 &)
    for i in $(seq 1 10); do
        sleep 1
        if timeout 2 rosnode list >/dev/null 2>&1; then
            break
        fi
    done
fi

if ! timeout 3 rosnode list >/dev/null 2>&1; then
    echo "无法连接 ROS master，请检查机器人 ROS 环境。"
    exit 1
fi

echo "键盘遥控：i 前进, , 后退, j 左转, l 右转, k 停止, q 退出"
echo "如果底盘还没启动，请先在控制台点“启动导航”或启动 bobac2_base。"
exec rosrun teleop_twist_keyboard teleop_twist_keyboard.py
