# REINOVO 元宝机器人课程设计项目

本仓库是机器人课程设计项目的代码与文档整理版，包含三个可独立运行、又通过文件与子进程协同的子项目：

| 子项目 | 作用 | 运行环境 |
| --- | --- | --- |
| [`robot_control_gui/`](robot_control_gui/) | PyQt5 机器人控制台：人脸验证、建图/导航、地点管理、语音导航入口 | Python 2.7 + PyQt5 + ROS Kinetic |
| [`robot_face_recognition/`](robot_face_recognition/) | 摄像头人脸检测与识别：LBPH 传统方法 + SFace 深度学习（含本地 HTTP 服务） | Python 2.7（LBPH）/ Python 3.5（SFace）+ OpenCV |
| [`voice_dialog/`](voice_dialog/) | 中文语音对话与导航：唤醒、语音识别、意图理解、语音合成、地点导航 | Python 2.7 + ROS Kinetic |

项目运行在 REINOVO 元宝机器人上（Ubuntu 16.04 + ROS Kinetic），使用 Astra Pro 摄像头、机器人自带麦克风/扬声器以及 `bobac2` 工作区中的语音与导航包。

## 快速开始

三个子项目可以分别启动，完整使用通常从控制台进入：

```bash
# 1. 机器人控制台（内含人脸验证，并会自动启动 SFace 服务）
cd robot_control_gui
./run_gui.sh

# 2. 单独使用人脸识别（SFace，推荐）
cd robot_face_recognition
./run_sface.sh

# 3. 单独使用中文语音对话
cd voice_dialog
./run_dialog.sh
```

首次使用人脸功能前需要采集照片并训练模型：

```bash
cd robot_face_recognition
python enroll.py 姓名拼音        # 收集照片
python train.py                  # 训练 LBPH，并生成 SFace 特征库
```

更详细的运行说明、参数和常见问题分别见各子项目的 README：

- [robot_control_gui/README.md](robot_control_gui/README.md)
- [robot_face_recognition/README.md](robot_face_recognition/README.md)
- [voice_dialog/README.md](voice_dialog/README.md)

## 仓库内容说明

为了让仓库保持轻量并避免公开个人生物特征数据，以下文件**未提交到 Git**，但在机器人上运行项目时需要准备好：

| 未入库内容 | 原因 | 准备方式 |
| --- | --- | --- |
| `robot_face_recognition/face_data/` 中的人脸照片 | 包含个人照片，涉及隐私 | 用 `python enroll.py 姓名` 重新采集；或从原实验环境拷贝 |
| `robot_face_recognition/models/` 中的 `face_lbph.yml`、`sface_db.npz`、`labels.json` | 训练/运行后自动生成 | 运行 `train.py`，或首次运行 SFace 时自动重建 |
| `robot_face_recognition/third_party/` 中的 OpenCV 4.2（Python 3） | 二进制体积大（约 70 MB） | 从原机器人项目目录整体拷贝 `third_party/` 到同路径；或安装兼容的 OpenCV 4.x |
| `__pycache__/`、`*.pyc`、运行截图、日志 | 自动生成，无版本管理价值 | 运行时自动生成 |

仓库中**保留**了：

- 全部源码、启动脚本、配置文件和地图（`voice_dialog/maps/`）；
- SFace 与 YuNet 的 ONNX 模型文件（`robot_face_recognition/*.onnx`，约 37 MB）；
- 三个子项目的 README 文档。

> 注意：目录名 `bobac2_ws ` 在机器人上结尾带有一个空格；相关启动脚本已处理该问题。克隆项目后建议放在 `~/桌面/实验项目/` 下，或自行修改 README/脚本中的绝对路径。

## 目录结构

```text
.
├── README.md
├── .gitignore
├── .gitattributes
├── robot_control_gui/
│   ├── main.py
│   ├── run_gui.sh / run_gui_remote.sh
│   └── README.md
├── robot_face_recognition/
│   ├── robot_face.py / sface_engine.py / sface_service.py
│   ├── enroll.py / train.py
│   ├── face_demo.py / face_demo_sface.py
│   ├── *.onnx
│   ├── face_data/（本地照片，不入库）
│   ├── models/（本地模型，不入库）
│   ├── third_party/（本地 OpenCV，不入库）
│   └── README.md
└── voice_dialog/
    ├── run_dialog.sh
    ├── scripts/（对话节点、NLU/NLG、建图/导航脚本）
    ├── config/（地点与服务配置）
    ├── launch/、maps/
    ├── package.xml、CMakeLists.txt
    └── README.md
```

## 说明

- 本项目依赖机器人自带的 `/awake`、`/aiui`、`/tts` 服务、`bobac2` 工作区和 `voice_msgs` 等包，脱离机器人环境只能运行部分离线测试：

  ```bash
  cd voice_dialog
  python scripts/test_dialog.py
  ```

- 讯飞语音服务的 appid 等本地环境配置请放在自己的机器人环境中，不要提交到公开仓库。
- 仓库仅用于课程设计学习与展示。
