# 机器人摄像头人脸识别（ROS Kinetic + OpenCV）

在机器人本体上调用 Astra Pro 摄像头，完成 **人脸检测 + 人脸识别**，画面中标出人脸框和可信度。

> 仓库说明：`face_data/` 中的个人照片、`models/` 中的训练结果以及 `third_party/` 中的 OpenCV 二进制未纳入本仓库（隐私与体积原因），准备方式见仓库根目录 README。

提供两种识别方式：

| 方式 | 运行环境 | 特点 |
| --- | --- | --- |
| LBPH | ROS 自带 OpenCV 3.3 / Python2 | 轻量、传统方法，准确率一般 |
| **SFace 深度学习** | Python3 + 项目内置 OpenCV 4.2 | **准确率更高，推荐**，使用 SFace ONNX 模型 |

两种方式共用 `face_data/` 里的人脸照片库，完全离线运行，不需要联网。

## 目录结构

```
robot_face_recognition/
├── robot_face.py         # LBPH 核心模块（摄像头、检测、识别、画框）
├── enroll.py             # 录入人脸，照片存到 face_data/姓名/
├── train.py              # LBPH 训练
├── face_demo.py          # LBPH 实时识别
├── run_demo.sh           # LBPH 一键运行
├── sface_engine.py       # SFace 深度学习核心模块
├── face_demo_sface.py    # SFace 实时识别（推荐）
├── run_sface.sh          # SFace 一键运行
├── face_recognition_sface_2021dec.onnx   # SFace 识别模型
├── face_detection_yunet_2023mar.onnx     # YuNet（当前环境暂未使用）
├── third_party/opencv4_py35/             # OpenCV 4.2（Python3，本地准备，不入库）
├── face_data/            # 人脸照片库（按人分文件夹，不入库）
├── models/               # LBPH 模型 + SFace 特征缓存（运行时生成，不入库）
└── captures/             # 运行截图（不入库）
```

## LBPH 快速使用

打开机器人桌面终端：

```bash
cd ~/桌面/实验项目/robot_face_recognition

# 1. 录入自己，对着摄像头，弹出窗口后自动采集 30 张（按 q 提前结束）
python enroll.py zhangsan

# 2. 训练模型
python train.py

# 3. 实时识别：绿框=已识别，红框=陌生人，框上方显示姓名和可信度
python face_demo.py
```

也可以直接 `./run_demo.sh` 启动识别（脚本会自动 source `/opt/ros/kinetic/setup.bash`，并在没有 DISPLAY 时自动使用机器人本机屏幕 `:0`）。

录制多个人：重复 `python enroll.py 另一个名字`，再执行一次 `python train.py`。

## 深度学习 SFace（推荐）

仓库中的 `face_recognition_sface_2021dec.onnx` 就是 OpenCV 官方 SFace 模型。它**不能**在 ROS 自带的 OpenCV 3.3 上运行（3.3 没有 `cv2.dnn.readNetFromONNX`），所以机器人项目里内置了一份 **OpenCV 4.2 的 Python3 版本**（`third_party/opencv4_py35/`），不会影响原来的 LBPH 程序。该目录体积较大，未提交到 Git，运行前请从原机器人环境拷贝到同路径，或安装兼容的 OpenCV 4.x。

```bash
cd ~/桌面/实验项目/robot_face_recognition

# 人脸照片直接复用 face_data/；如果还没有照片，先录入：
python enroll.py li --display :0          # Python2 录入，已有照片可跳过

# SFace 识别（Python3，自动提取特征并缓存）
python3 face_demo_sface.py --display :0
# 或者
./run_sface.sh
```

第一次运行会提取 `face_data/` 中每张照片的 128 维特征（60 张约 4 秒），之后使用 `models/sface_db.npz` 缓存，启动只需零点几秒。新增/删除照片后缓存会自动失效重建，也可以手动：

```bash
python3 face_demo_sface.py --rebuild
```

常用参数：

```bash
python3 face_demo_sface.py --threshold 0.40   # 更严格（更容易判为陌生人）
python3 face_demo_sface.py --threshold 0.32   # 更宽松
python3 face_demo_sface.py --no-window --duration 10
```

**相似度与阈值**：SFace 采用余弦相似度，官方推荐同人阈值为 `0.363`。画面显示的是“姓名 + 相似度百分比”（如 `li 91%`），超过阈值显示绿框，否则显示红框 `Unknown`。相似度不是概率，值越大越像；如果同一个人经常被判成 Unknown，可适当降低阈值，如果陌生人误识别，则提高阈值。

**对齐**：SFace 需要对齐后的人脸。当前用 Haar 检测人脸 + 眼睛检测做旋转/缩放对齐；没有检测到眼睛时退化为直接缩放到 112×112。

**关于 YuNet**：`face_detection_yunet_2023mar.onnx` 在 OpenCV 4.2 的 ONNX 导入器里无法加载（`getMatFromTensor` 报错），它需要 OpenCV ≥ 4.5.4 的 `FaceDetectorYN`。所以当前版本检测仍使用 Haar 级联，YuNet 文件保留，等以后升级 OpenCV 再启用。

无桌面 / SSH 调试：

```bash
python enroll.py zhangsan --auto     # 自动采集，不弹窗
python face_demo.py --no-window --duration 10   # 识别 10 秒并保存截图到 captures/
```

## 没有窗口 / 看起来“卡住”怎么办

之前的现象通常不是程序崩溃，而是下面几个原因：

1. **DISPLAY 问题**：从 SSH、VSCode 或某些远程终端启动时，`DISPLAY` 可能为空，或指向 X11 转发地址（如 `localhost:10.0`）。窗口会尝试弹到远程电脑上，机器人屏幕上就看不到；旧代码在无窗口模式下又只在检测到人脸时才输出，所以看起来像卡住。
2. **OpenCL 信息**：`[ INFO:0] Initialize OpenCL runtime...` 只是 OpenCV 的初始化日志，不是报错；个别机器会在这里等很久。现在已默认关闭 OpenCL。
3. **没有检测到人脸**：画面里没有人脸时旧版不会打印进度；现在每 3 秒会提示一次。

现在模块会自动检测显示并回退到机器人本机屏幕 `:0`，也可以手动指定：

```bash
# 强制在机器人屏幕上弹窗
python face_demo.py --display :0
python enroll.py zhangsan --display :0

# 查看当前 DISPLAY
echo $DISPLAY
```

如果提示摄像头读取失败，说明 `/dev/video0` 被其他程序占用（例如已经启动了 ROS 的 usb_cam/astra 节点），先关掉占用进程再运行，或直接使用 `--no-window` 模式。

## 说明

- **摄像头**：Astra Pro 的 RGB 设备为 `/dev/video0`，默认 640×480，模块直接通过 OpenCV 取流，无需先启动 ROS 驱动。机器人上的画面目前是正的（`ROTATE_180 = False`）；若换装/倒装后画面上下颠倒，改成 `True` 即可。
- **检测**：OpenCV Haar 级联 `haarcascade_frontalface_default.xml`（ROS 自带）。
- **识别**：LBPH（Local Binary Patterns Histograms）。模型保存在 `models/face_lbph.yml`，姓名映射在 `models/labels.json`。增删人员后重新运行 `train.py` 即可。
- **可信度**：`可信度 = 100 - LBPH距离`，范围 0~100%，越大越可信。距离超过阈值（默认 65）判为 `Unknown`，可用 `python face_demo.py --threshold 60` 调整，越小越严格。
- **界面文字用英文**：OpenCV 的 `putText` 不支持中文，姓名请用英文/拼音（如 zhangsan），避免标签显示成问号。
- **照片库**：`enroll.py` 会自动裁剪人脸并保存为 200×200 特写。若手动往 `face_data/姓名/` 放照片，请放裁剪好的人脸图（不要放整张大图）。
- **拍摄建议**：录入时正对摄像头、光线均匀，稍微变换角度和表情；每人 15~30 张效果更好。
- 已用机器人实际摄像头测试取流，并用样例人脸图验证了检测、训练、识别和标注输出。


## SFace HTTP 服务（供 PyQt 界面调用）

`robot_control_gui` 的 PyQt5 界面运行在 Python2，而 SFace 需要 Python3 + OpenCV4，
因此用本地 HTTP 服务桥接：

```bash
cd ~/桌面/实验项目/robot_face_recognition
python3 sface_service.py
```

默认监听 `127.0.0.1:8765`：

- `GET /health`：检查服务是否就绪；
- `POST /recognize`：请求体 `{"image": "/tmp/frame.jpg", "threshold": 0.363}`，返回人脸框、姓名和相似度；
- `POST /rebuild`：重新提取 `face_data/` 的 SFace 特征并更新 `models/sface_db.npz`。

`robot_control_gui/run_gui.sh` 会自动启动该服务；服务不可用时界面回退到 LBPH。
日志在 `/tmp/sface_service.log`。
