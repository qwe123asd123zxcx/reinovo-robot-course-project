#!/bin/bash
# 元宝语音对话系统一键启动
# 自动修复机器人工作区路径（目录名带空格）、音频默认设备、唤醒/ASR/TTS 服务。


DIR="$(cd "$(dirname "$0")" && pwd)"
WS="$HOME/bobac2_ws "          # 注意: 实际目录名结尾有一个空格
ROS_HOME="$HOME/.ros"

source /opt/ros/kinetic/setup.bash
if [ -f "$WS/devel/setup.bash" ]; then
    source "$WS/devel/setup.bash"
fi

# devel/setup.bash 里记录的路径不含结尾空格，需要手动补上真实路径
export ROS_PACKAGE_PATH="$WS/src:$ROS_PACKAGE_PATH"
export PYTHONPATH="$WS/devel/lib/python2.7/dist-packages:$DIR/scripts:$PYTHONPATH"
export LD_LIBRARY_PATH="$WS/devel/lib:$WS/src/bobac2_audio/awake/libs:$WS/src/bobac2_audio/voice_control/libs:$WS/src/bobac2_audio/voice_nav/libs:$WS/src/bobac2_audio/mode_choose/libs:$WS/src/bobac2_audio/speech_synthesis/libs:$WS/src/bobac2_audio/ifly_package/ifly_source/lib:$LD_LIBRARY_PATH"

# 配置音频默认设备：Astra 麦克风 + PCH 模拟扬声器
if command -v pactl >/dev/null 2>&1; then
    SRC=$(pactl list short sources 2>/dev/null | awk '/ORBBEC_ASTRA_Pro.*analog-stereo/ {print $2; exit}')
    SNK=$(pactl list short sinks 2>/dev/null | awk '/pci-0000_00_1b.0.analog-stereo/ {print $2; exit}')
    if [ -n "$SRC" ]; then
        pactl set-default-source "$SRC" >/dev/null 2>&1
        pactl set-source-mute "$SRC" 0 >/dev/null 2>&1
        pactl set-source-volume "$SRC" 100% >/dev/null 2>&1
    fi
    if [ -n "$SNK" ]; then
        pactl set-default-sink "$SNK" >/dev/null 2>&1
        pactl set-sink-mute "$SNK" 0 >/dev/null 2>&1
        pactl set-sink-volume "$SNK" 100% >/dev/null 2>&1
        # 机器人扬声器实际接在模拟耳机口（后置 HP Out）
        pactl set-sink-port "$SNK" analog-output-headphones >/dev/null 2>&1 || true
    fi
    # 顺便取消 HDMI 等其它输出的静音，避免默认设备切换后无声
    for S in $(pactl list short sinks 2>/dev/null | awk '{print $2}'); do
        pactl set-sink-mute "$S" 0 >/dev/null 2>&1 || true
    done
fi
amixer -c 2 sset Mic 100% cap >/dev/null 2>&1 || true
amixer -c 1 sset Master 100% unmute >/dev/null 2>&1 || true
amixer -c 1 sset PCM 100% >/dev/null 2>&1 || true

# 启动 ROS master（如果还没有）
if ! timeout 3 rosnode list >/dev/null 2>&1; then
    echo "启动 roscore ..."
    (cd "$ROS_HOME" && nohup roscore >/tmp/voice_dialog_roscore.log 2>&1 &)
    sleep 3
fi

PIDS=""
cleanup() {
    for p in $PIDS; do
        kill "$p" >/dev/null 2>&1 || true
    done
}
trap cleanup EXIT INT TERM

start_service() {
    local svc="$1" pkg="$2" launch="$3" log="$4"
    if ! timeout 3 rosservice list 2>/dev/null | grep -q "^$svc$"; then
        echo "启动 $pkg ..."
        (cd "$ROS_HOME" && exec roslaunch "$pkg" "$launch" >"$log" 2>&1) &
        PIDS="$PIDS $!"
        sleep 2
    fi
}

start_service "/awake" "awake" "awake.launch" "/tmp/voice_dialog_awake.log"
start_service "/aiui" "ifly_package" "aiui_semantic.launch" "/tmp/voice_dialog_aiui.log"
start_service "/tts" "speech_synthesis" "speech_synthesis.launch" "/tmp/voice_dialog_tts.log"

cd "$ROS_HOME"
python "$DIR/scripts/dialog_node.py" "$@"
RC=$?
cleanup
exit $RC
