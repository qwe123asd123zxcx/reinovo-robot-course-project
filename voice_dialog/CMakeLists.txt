cmake_minimum_required(VERSION 3.0.2)
project(voice_dialog)

find_package(catkin REQUIRED COMPONENTS
  rospy
  std_msgs
  geometry_msgs
  nav_msgs
  actionlib
  actionlib_msgs
  move_base_msgs
  voice_msgs
)

catkin_package()

catkin_install_python(PROGRAMS
  scripts/dialog_node.py
  scripts/dialog_nlu.py
  scripts/dialog_nlg.py
  scripts/audio_io.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)
