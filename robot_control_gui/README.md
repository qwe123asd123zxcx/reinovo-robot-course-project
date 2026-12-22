# 元宝机器人控制台（PyQt5 简单版）

一个控制机器人做课程设计任务的简单图形界面，和 `robot_face_recognition/`、
`voice_dialog/` 并列放在 `实验项目/` 下。

## 功能

- 启动后先进行**人脸识别验证**，通过后才进入主控制界面；
- 默认使用 **SFace 深度学习**识别（Python3 本地服务），准确率高于 LBPH；
- 支持采集人脸照片、重新训练 LBPH 模型，并同步重建 SFace 特征库；
- 启动/停止建图，保存地图；
- 启动/停止项目专用导航（只使用项目自己的 `active_map.yaml`）；
- 设置机器人初始位姿；
- 编辑、删除、查看目标地点；
- 启动/停止中文语音导航。

## 运行

```bash
cd ~/桌面/实验项目/robot_control_gui
./run_gui.sh
```

`run_gui.sh` 会自动：

- 加载 ROS Kinetic 环境；
- 把 `DISPLAY` 回退到机器人本机 `:0`；
- 启动 SFace 本地识别服务（127.0.0.1:8765），日志在
  `/tmp/sface_service.log`；
- 启动 PyQt5 主界面。

首次使用如果还没有人脸模型，请在人脸验证界面输入英文/拼音姓名，点
“采集人脸并训练”，正对摄像头完成采集。

## 界面说明

### 人脸验证

- 默认通过本地 SFace 服务识别，SFace 不可用时自动回退 LBPH；
- 摄像头实时预览，检测人脸并显示识别结果；
- 连续 3 帧识别为同一人后进入主界面；
- 人脸照片保存在 `robot_face_recognition/face_data/姓名/`；
- 采集完成会同时训练 LBPH 并重建 `models/sface_db.npz`。

SFace 服务由 `run_gui.sh` 启动，也可以单独运行：

```bash
cd ~/桌面/实验项目/robot_face_recognition
python3 sface_service.py
```

服务日志：`/tmp/sface_service.log`。

### 建图 / 地图

- **开始建图**：启动底盘、雷达、gmapping 和 RViz，并自动打开键盘遥控终端；
- **键盘遥控**：也可以随时手动点击，默认用键盘控制：
  - `i` 前进
  - `,` 后退
  - `j` 左转
  - `l` 右转
  - `k` 停止
  - `q` 退出
- 键盘终端会自动等待/启动 ROS master，不会再提示
  `master may not be running yet`；
- **保存地图**：保存为 `voice_dialog/maps/地图名.*` 并设为项目当前地图；
- **停止建图**：结束 gmapping；
- **启动导航**：加载项目 `active_map.yaml`，启动 AMCL、move_base 和 RViz；
- **停止导航**：结束项目导航。

### 初始位姿

输入 x、y、朝向角后点“设置初始位姿”，等价于 RViz 的 2D Pose Estimate。
需要先启动导航并确认地图、激光已经对齐。

### 目标地点

- “按坐标保存”：手动输入地点名、别名、x、y、朝向，直接写入
  `voice_dialog/config/positions.yaml`；
- “用当前位姿保存”：需要导航定位已启动，自动读取机器人当前位置；
- 选中列表地点可回填表单，支持覆盖和删除。

### 语音导航

点“启动语音导航”运行 `voice_dialog/run_dialog.sh`。
唤醒词是“元宝”，例如：

```text
元宝
导航到前门
```

语音日志显示在窗口底部。

## 在自己电脑上显示界面

可以，使用 SSH X11 转发：

1. 在自己的电脑上安装 X 服务器：
   - Windows：MobaXterm（自带 X 服务器）或 VcXsrv；
   - macOS：XQuartz；
   - Linux：一般已带 X。
2. 用支持 X11 转发的 SSH 登录机器人：

```bash
ssh -X bobac2@192.168.126.174
```

3. 在 SSH 终端里运行：

```bash
cd ~/桌面/实验项目/robot_control_gui
./run_gui_remote.sh
```

`run_gui_remote.sh` 会把 `DISPLAY` 保留为 SSH 转发地址，界面显示到自己电脑，
但程序、摄像头和 SFace 服务仍然运行在机器人上。

注意：

- 如果 `echo $DISPLAY` 为空，说明 SSH 没有开启 X11 转发；
- 摄像头预览通过 X11 传输，画面较实时，但网络较差时可能卡顿；
- 如果希望完整桌面（包括 RViz）都显示到电脑上，更推荐远程桌面/VNC；
  机器人目前没有安装 VNC Server，需要时再安装。

## 说明

- 简单版使用 Python2 + PyQt5，和 ROS Kinetic、`voice_msgs` 兼容；
- 摄像头用 OpenCV，不使用缺失的 `PyQt5.QtMultimedia`；
- 深度学习 SFace 仍在 Python3，默认由本地服务调用；服务不可用时门禁回退到 LBPH；
- RViz 仍然是独立窗口，没有强行嵌入主界面；
- 建图、导航、语音都通过子进程调用现有脚本，日志统一显示在界面下方。
