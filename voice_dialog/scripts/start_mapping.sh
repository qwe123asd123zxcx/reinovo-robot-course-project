#!/bin/bash
# 启动建图（默认 gmapping），包含底盘、雷达、手柄和 RViz
# 用法: ./start_mapping.sh [gmapping|cartographer|hector|karto]
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"

SLAM_METHOD="${1:-gmapping}"

if timeout 3 rosnode list 2>/dev/null | grep -Eq 'map_server|amcl|move_base'; then
    echo "检测到已有导航在运行，请先关闭导航再建图。"
    exit 1
fi

clean_stale_ros

echo "开始建图: $SLAM_METHOD"
if [ -e /dev/input/js0 ]; then
    echo "检测到手柄设备 /dev/input/js0"
    echo "遥控方式：左摇杆上下控制前进/后退，右摇杆左右控制转向。"
    echo "如果提示 'Couldn't open joystick force feedback'，可以忽略，不影响遥控。"
else
    echo "没有检测到 /dev/input/js0，手柄不可用。"
    echo "可在另一个终端使用键盘遥控：$DIR/start_teleop_keyboard.sh"
fi
echo "请遥控机器人走完整个场地；建完后在另一个终端运行:"
echo "  $DIR/save_map.sh 地图名"
echo

# 工作区目录名带空格，roslaunch 里 $(find ...) 的 RViz 配置路径会被空格拆开，
# 导致 RViz 只加载默认的 Grid。这里用无空格的软链接，并单独启动 RViz。
mkdir -p "$HOME/.ros/voice_dialog"
ln -sf "$WS/src/bobac2_slam/rviz/bobac2_gmapping.rviz" \
       "$HOME/.ros/voice_dialog/mapping.rviz"
( sleep 5; cd "$HOME/.ros"; \
  rosrun rviz rviz -d "$HOME/.ros/voice_dialog/mapping.rviz" \
  >/tmp/mapping_rviz.log 2>&1 ) &

cd "$HOME/.ros"
exec roslaunch bobac2_slam bobac2_slam.launch \
    slam_methods:="$SLAM_METHOD" open_rviz:=false
