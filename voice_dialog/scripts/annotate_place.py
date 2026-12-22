#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""在当前地图上标注地点，自动读取机器人位姿并写入 config/positions.yaml。"""
from __future__ import unicode_literals, print_function

import argparse
import io
import math
import os
import re
import sys

import rospy
import tf
import tf.transformations
import yaml
from geometry_msgs.msg import PoseWithCovarianceStamped

_FILE = os.path.abspath(__file__)
if isinstance(_FILE, bytes):
    _FILE = _FILE.decode("utf-8")
ROOT = os.path.dirname(os.path.dirname(_FILE))
CONFIG = os.path.join(ROOT, "config", "positions.yaml")


def log(msg):
    if isinstance(msg, bytes):
        sys.stdout.write(msg + b"\n")
    else:
        sys.stdout.write(msg.encode("utf-8") + b"\n")
    sys.stdout.flush()


def prompt(label, default=u""):
    sys.stdout.write(label.encode("utf-8"))
    sys.stdout.flush()
    raw = raw_input()
    text = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw
    text = text.strip()
    return text if text else default


def get_pose():
    listener = tf.TransformListener()
    try:
        listener.waitForTransform("/map", "/base_footprint",
                                  rospy.Time(0), rospy.Duration(2.0))
        trans, rot = listener.lookupTransform(
            "/map", "/base_footprint", rospy.Time(0))
        _, _, yaw = tf.transformations.euler_from_quaternion(rot)
        return trans[0], trans[1], yaw
    except Exception:
        pass
    try:
        msg = rospy.wait_for_message("/amcl_pose", PoseWithCovarianceStamped,
                                     timeout=3.0)
        p = msg.pose.pose
        q = p.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                         1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        return p.position.x, p.position.y, yaw
    except Exception:
        return None


def main():
    parser = argparse.ArgumentParser(description="标注地图地点")
    parser.add_argument("--name", default="", help="地点名")
    parser.add_argument("--aliases", default=None, help="别名，逗号分隔")
    parser.add_argument("--desc", default=None, help="地点介绍")
    parser.add_argument("--x", type=float, default=None)
    parser.add_argument("--y", type=float, default=None)
    parser.add_argument("--yaw", type=float, default=None)
    parser.add_argument("--yaw-deg", type=float, default=None)
    parser.add_argument("--config", default=CONFIG)
    args = parser.parse_args()

    if isinstance(args.name, bytes):
        args.name = args.name.decode("utf-8", "ignore")
    if isinstance(args.aliases, bytes):
        args.aliases = args.aliases.decode("utf-8", "ignore")
    if isinstance(args.desc, bytes):
        args.desc = args.desc.decode("utf-8", "ignore")

    rospy.init_node("annotate_place", anonymous=True)

    pose = None
    if args.x is None or args.y is None or (args.yaw is None and
                                            args.yaw_deg is None):
        pose = get_pose()
        if pose is None:
            log("没有读到机器人位姿。请先启动建图或导航定位。")
            return 1
        log("当前位姿: x=%.3f y=%.3f yaw=%.1f deg" % (
            pose[0], pose[1], math.degrees(pose[2])))

    if not args.name:
        args.name = prompt("地点名称: ")
    if not args.name:
        log("地点名称不能为空")
        return 1
    if args.x is None:
        args.x = pose[0]
    if args.y is None:
        args.y = pose[1]
    if args.yaw_deg is not None:
        args.yaw = math.radians(args.yaw_deg)
    elif args.yaw is None:
        args.yaw = pose[2] if pose is not None else 0.0

    if args.aliases is None:
        args.aliases = prompt("别名（可空，逗号分隔）: ", u"")
    if args.desc is None:
        args.desc = prompt("地点介绍（可空）: ", u"")

    with io.open(args.config, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    positions = data.get("positions") or []
    existing = None
    for p in positions:
        if p.get("name") == args.name:
            existing = p
            break

    aliases = []
    if args.aliases:
        aliases = [a for a in re.split(u"[,，、;；\\s]+", args.aliases) if a]
    if existing is not None and not aliases:
        aliases = list(existing.get("aliases") or [])
    if args.name not in aliases:
        aliases.insert(0, args.name)

    entry = {
        "name": args.name,
        "aliases": aliases,
        "x": round(float(args.x), 3),
        "y": round(float(args.y), 3),
        "yaw": round(float(args.yaw), 3),
        "description": args.desc or (existing or {}).get("description", u""),
    }
    if existing is None:
        positions.append(entry)
    else:
        existing.update(entry)
    data["positions"] = positions

    try:
        text = yaml.safe_dump(data, allow_unicode=True,
                              default_flow_style=False, sort_keys=False)
    except TypeError:
        text = yaml.safe_dump(data, allow_unicode=True,
                              default_flow_style=False)
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    with io.open(args.config, "w", encoding="utf-8") as f:
        f.write(text)

    log("已保存地点: %s  x=%.3f y=%.3f yaw=%.3f rad (%.1f deg)" % (
        args.name, args.x, args.y, args.yaw, math.degrees(args.yaw)))
    log("配置文件: %s" % args.config)
    log("重启对话节点后即可使用该地点。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
