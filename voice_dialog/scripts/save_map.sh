#!/bin/bash
# 保存当前 /map 到项目 maps/ 目录，并把它设为项目当前使用的地图
# 用法: ./save_map.sh [地图名]   默认 lab_map
source "$(cd "$(dirname "$0")" && pwd)/env.sh"
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
MAPS="$ROOT/maps"
MAP_NAME="${1:-lab_map}"

mkdir -p "$MAPS"

if ! timeout 3 rostopic list 2>/dev/null | grep -qx '/map'; then
    echo "没有检测到 /map 话题。请先运行 start_mapping.sh 并完成建图。"
    exit 1
fi

echo "保存地图到: $MAPS/$MAP_NAME.pgm / .yaml"
TMP="/tmp/voice_dialog_map_$MAP_NAME"
rm -f "$TMP.pgm" "$TMP.yaml"
rosrun map_server map_saver -f "$TMP"

if [ ! -f "$TMP.yaml" ] || [ ! -f "$TMP.pgm" ]; then
    echo "保存失败。"
    exit 1
fi

mv "$TMP.pgm" "$MAPS/$MAP_NAME.pgm"
mv "$TMP.yaml" "$MAPS/$MAP_NAME.yaml"
# map_saver 生成的 image 名指向 /tmp 下的临时名，改成项目内的文件名
sed -i "s|^image:.*|image: $MAP_NAME.pgm|" "$MAPS/$MAP_NAME.yaml"

# 项目只使用这一张地图
cp "$MAPS/$MAP_NAME.yaml" "$MAPS/active_map.yaml"
echo "已设为项目当前地图: $MAPS/active_map.yaml"
echo "下一步设置机器人起始位置:"
echo "  $DIR/set_initial_pose.sh --x <x> --y <y> --yaw-deg <角度>"
echo "然后启动项目导航:"
echo "  $DIR/start_navigation.sh"
