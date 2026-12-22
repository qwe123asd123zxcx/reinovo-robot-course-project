#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成只加载项目 active_map.yaml 的导航 launch 文件（避开中文路径的 roslaunch 包搜索问题）。"""
from __future__ import print_function

import os
import sys

try:
    from xml.sax.saxutils import escape
except ImportError:
    escape = lambda s: s


def main():
    if len(sys.argv) < 2:
        print("usage: make_nav_launch.py <map.yaml> [output.launch]")
        return 1
    map_yaml = os.path.abspath(sys.argv[1])
    output = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser(
        "~/.ros/voice_dialog/nav_my_map.launch")
    out_dir = os.path.dirname(output)
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    content = """<launch>
  <!-- 由 voice_dialog/scripts/make_nav_launch.py 生成 -->
  <!-- 项目专用地图: {map_yaml} -->
  <param name="robot_description" textfile="$(find bobac2_description)/urdf/bobac2_description.urdf" />

  <node name="joint_state_publisher" pkg="joint_state_publisher" type="joint_state_publisher" />
  <node name="robot_state_publisher" pkg="robot_state_publisher" type="state_publisher" />

  <!-- 底盘和雷达 -->
  <include file="$(find bobac2_base)/launch/bobac2_base.launch" />
  <include file="$(find rplidar_ros)/launch/bobac2_laser.launch" />

  <!-- 只加载项目自己的地图 -->
  <node name="map_server" pkg="map_server" type="map_server"
        args="{map_yaml}">
    <param name="frame_id" value="map" />
  </node>

  <include file="$(find bobac2_navigation)/launch/move_base.launch" />
  <include file="$(find bobac2_navigation)/launch/amcl.launch" />
</launch>
""".format(map_yaml=escape(map_yaml))

    with open(output, "w") as f:
        f.write(content)
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
