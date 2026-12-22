#!/bin/bash
# 启动 PyQt5 机器人控制台 + SFace 本地识别服务
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
source "$DIR/../voice_dialog/scripts/env.sh"
export PYTHONPATH="$DIR:$PYTHONPATH"

FACE_DIR="$DIR/../robot_face_recognition"
SFACE_PID=""
if command -v curl >/dev/null 2>&1; then
    if ! curl -s --max-time 1 http://127.0.0.1:8765/health >/dev/null 2>&1; then
        echo "启动 SFace 识别服务 ..."
        pushd "$FACE_DIR" >/dev/null
        nohup python3 sface_service.py >/tmp/sface_service.log 2>&1 &
        SFACE_PID=$!
        popd >/dev/null
        echo "$SFACE_PID" > /tmp/sface_service.pid
        for i in $(seq 1 20); do
            sleep 1
            if curl -s --max-time 1 http://127.0.0.1:8765/health >/dev/null 2>&1; then
                break
            fi
        done
    fi
fi

cleanup() {
    if [ -n "$SFACE_PID" ]; then
        kill "$SFACE_PID" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT INT TERM

python main.py
RC=$?
cleanup
exit $RC
