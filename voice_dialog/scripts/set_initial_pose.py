#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""设置 AMCL 初始位姿，等价于 RViz 的 2D Pose Estimate。"""
from __future__ import print_function

import argparse
import math
import sys

import rospy
from geometry_msgs.msg import PoseWithCovarianceStamped


def parse_args():
    p = argparse.ArgumentParser(description="设置机器人初始位姿")
    p.add_argument("--x", type=float, default=None, help="地图 x 坐标")
    p.add_argument("--y", type=float, default=None, help="地图 y 坐标")
    p.add_argument("--yaw", type=float, default=0.0, help="朝向，弧度")
    p.add_argument("--yaw-deg", type=float, default=None, help="朝向，角度")
    p.add_argument("--frame", default="map", help="地图坐标系，默认 map")
    return p.parse_args()


def main():
    args = parse_args()
    if args.x is None:
        args.x = float(raw_input("x 坐标: ").strip())
    if args.y is None:
        args.y = float(raw_input("y 坐标: ").strip())
    if args.yaw_deg is not None:
        args.yaw = math.radians(args.yaw_deg)

    rospy.init_node("set_initial_pose", anonymous=True)
    pub = rospy.Publisher("/initialpose", PoseWithCovarianceStamped,
                          queue_size=1)
    rospy.sleep(0.5)

    msg = PoseWithCovarianceStamped()
    msg.header.frame_id = args.frame
    msg.header.stamp = rospy.Time.now()
    msg.pose.pose.position.x = args.x
    msg.pose.pose.position.y = args.y
    msg.pose.pose.orientation.z = math.sin(args.yaw / 2.0)
    msg.pose.pose.orientation.w = math.cos(args.yaw / 2.0)
    # x, y, yaw 的方差
    msg.pose.covariance[0] = 0.25
    msg.pose.covariance[7] = 0.25
    msg.pose.covariance[35] = 0.0685

    for _ in range(5):
        msg.header.stamp = rospy.Time.now()
        pub.publish(msg)
        rospy.sleep(0.1)

    print("已发布初始位姿: x=%.3f y=%.3f yaw=%.3f rad (%.1f deg), frame=%s" % (
        args.x, args.y, args.yaw, math.degrees(args.yaw), args.frame))
    print("请确认 RViz 中激光与地图已经对齐。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
