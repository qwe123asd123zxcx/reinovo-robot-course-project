#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/env.sh"
exec python "$DIR/set_initial_pose.py" "$@"
