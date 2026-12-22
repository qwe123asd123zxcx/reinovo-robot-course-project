#!/bin/bash
# 公共 ROS 环境（供建图/导航/标注脚本 source）
WS="$HOME/bobac2_ws "          # 目录名末尾有空格
source /opt/ros/kinetic/setup.bash
if [ -f "$WS/devel/setup.bash" ]; then
    source "$WS/devel/setup.bash"
fi
export ROS_PACKAGE_PATH="$WS/src:$ROS_PACKAGE_PATH"
export PYTHONPATH="$WS/devel/lib/python2.7/dist-packages:$PYTHONPATH"
export LD_LIBRARY_PATH="$WS/devel/lib:$WS/src/bobac2_base/modbus/lib:$WS/src/bobac2_audio/awake/libs:$WS/src/bobac2_audio/speech_synthesis/libs:$WS/src/bobac2_audio/ifly_package/ifly_source/lib:$LD_LIBRARY_PATH"
export PYTHONIOENCODING=utf-8

# 清理无响应的旧 rosmaster，避免 roslaunch 出现 run_id mismatch
clean_stale_ros() {
    if pgrep -x rosmaster >/dev/null 2>&1; then
        if ! timeout 3 rosnode list >/dev/null 2>&1; then
            echo "检测到无响应的旧 rosmaster，正在清理 ..."
            pkill -x roslaunch >/dev/null 2>&1 || true
            pkill -x rosout >/dev/null 2>&1 || true
            pkill -x rosmaster >/dev/null 2>&1 || true
            sleep 2
        fi
    fi
}
# 指定 ROBOT_GUI_DISPLAY 时优先使用（例如 SSH X11 转发的 localhost:10.0）
# 未指定时默认使用机器人本机 :0，保证机器人屏幕弹窗。
if [ -n "${ROBOT_GUI_DISPLAY:-}" ]; then
    export DISPLAY="$ROBOT_GUI_DISPLAY"
else
    case "$DISPLAY" in
        ""|localhost:*|127.0.0.1:*)
            if [ -S /tmp/.X11-unix/X0 ] && DISPLAY=:0 timeout 2 xdpyinfo >/dev/null 2>&1; then
                export DISPLAY=:0
            fi
            ;;
    esac
fi
