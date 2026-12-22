#!/bin/bash
# 启动项目专用导航：只加载 maps/active_map.yaml
# 用法: ./start_navigation.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
MAP="$ROOT/maps/active_map.yaml"
LAUNCH="$HOME/.ros/voice_dialog/nav_my_map.launch"

source "$DIR/env.sh"

if [ ! -f "$MAP" ]; then
    echo "没有找到项目地图: $MAP"
    echo "请先运行 start_mapping.sh 建图，再运行 save_map.sh 保存。"
    exit 1
fi

if timeout 3 rosnode list 2>/dev/null | grep -Eq 'bobac2_slam|amcl|map_server|move_base'; then
    echo "检测到建图/导航节点已在运行，请先关闭旧建图或旧导航。"
    exit 1
fi

clean_stale_ros

python "$DIR/make_nav_launch.py" "$MAP" "$LAUNCH" >/dev/null
echo "项目地图: $MAP"
echo "启动导航和 RViz ..."
echo "在 RViz 中可用 2D Pose Estimate 设置初始位置，或运行:"
echo "  $DIR/set_initial_pose.sh --x <x> --y <y> --yaw-deg <角度>"
echo

# 同样用无空格的软链接启动 RViz，避免工作区路径里的空格导致配置加载失败
mkdir -p "$HOME/.ros/voice_dialog"
ln -sf "$WS/src/bobac2_navigation/rviz/robot_navigation.rviz" \
       "$HOME/.ros/voice_dialog/nav.rviz"
( sleep 5; cd "$HOME/.ros"; \
  rosrun rviz rviz -d "$HOME/.ros/voice_dialog/nav.rviz" \
  >/tmp/nav_rviz.log 2>&1 ) &

cd "$HOME/.ros"
exec roslaunch "$LAUNCH"
