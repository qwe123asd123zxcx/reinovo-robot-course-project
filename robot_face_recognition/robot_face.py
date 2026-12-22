#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
机器人摄像头人脸检测 / 识别核心模块
环境: Ubuntu 16.04 + ROS Kinetic + OpenCV 3.3 (Python 2.7)

采用 Haar 级联人脸检测 + LBPH 人脸识别，完全离线，无需 dlib/网络。
摄像头 (Astra Pro) 倒装，默认旋转 180 度，可用 ROTATE_180 修改。
"""
from __future__ import print_function

import os
import sys
import json
import time
import subprocess

import numpy as np

# 优先使用 ROS 自带的 OpenCV 3.3（含 cv2.face 人脸识别）。
# 未 source ROS 环境时系统默认的 cv2 2.4 没有 face 模块，这里把 ROS 路径放到最前。
_CV2_HINTS = [
    "/opt/ros/kinetic/lib/python2.7/dist-packages",
]
for _p in reversed(_CV2_HINTS):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
try:
    import cv2
except ImportError:
    for _p in _CV2_HINTS:
        if os.path.isdir(_p) and _p not in sys.path:
            sys.path.append(_p)
    import cv2

if not hasattr(cv2, "face"):
    raise ImportError("当前 cv2 版本没有 face 模块, 请先执行: "
                      "source /opt/ros/kinetic/setup.bash")

# 关闭 OpenCL, 避免部分机器上初始化 OpenCL 时卡住
try:
    cv2.ocl.setUseOpenCL(False)
except Exception:
    pass


try:
    _text_type = unicode
except NameError:
    _text_type = str


def _to_utf8(value):
    """Python2 下把 json 读出的 unicode 转成 UTF-8 字节串, 避免中文格式化报错。"""
    if isinstance(value, _text_type):
        return value.encode("utf-8")
    return value


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "face_data")      # 人脸照片库: face_data/姓名/*.jpg
MODEL_DIR = os.path.join(BASE_DIR, "models")        # 训练好的模型
CAPTURE_DIR = os.path.join(BASE_DIR, "captures")    # 运行截图
MODEL_PATH = os.path.join(MODEL_DIR, "face_lbph.yml")
LABELS_PATH = os.path.join(MODEL_DIR, "labels.json")

ROTATE_180 = False         # 画面上下颠倒时改为 True
DEFAULT_CAMERA = 0
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
DISTANCE_THRESHOLD = 65.0  # LBPH 距离阈值, 越小越严格 (距离 > 阈值判为陌生人)
FACE_SIZE = (100, 100)


def ensure_dirs():
    for d in (DATA_DIR, MODEL_DIR, CAPTURE_DIR):
        if not os.path.isdir(d):
            os.makedirs(d)


def load_cascade(cascade_path=None):
    """加载 Haar 人脸检测器。"""
    candidates = []
    if cascade_path:
        candidates.append(cascade_path)
    candidates += [
        os.path.join(BASE_DIR, "haarcascade_frontalface_default.xml"),
        "/opt/ros/kinetic/share/OpenCV-3.3.1-dev/haarcascades/haarcascade_frontalface_default.xml",
        "/usr/share/opencv/haarcascades/haarcascade_frontalface_default.xml",
    ]
    data = getattr(cv2, "data", None)
    if data is not None and hasattr(data, "haarcascades"):
        candidates.append(os.path.join(data.haarcascades,
                                       "haarcascade_frontalface_default.xml"))
    for path in candidates:
        if path and os.path.isfile(path):
            cascade = cv2.CascadeClassifier(path)
            if not cascade.empty():
                return cascade
    raise IOError("找不到 haarcascade_frontalface_default.xml，请检查 OpenCV 安装")


def _display_works(display):
    """用 xdpyinfo 测试显示是否真的能连上 (防止 DISPLAY 指向无效的 SSH 转发)。"""
    env = os.environ.copy()
    env["DISPLAY"] = display
    devnull = open(os.devnull, "w")
    try:
        try:
            rc = subprocess.call(["timeout", "3", "xdpyinfo"],
                                 stdout=devnull, stderr=devnull, env=env)
        except OSError:
            # 没有 timeout 命令时直接调用 xdpyinfo
            rc = subprocess.call(["xdpyinfo"], stdout=devnull,
                                 stderr=devnull, env=env)
        return rc == 0
    except OSError:
        return True  # 没有 xdpyinfo 时只能假定 DISPLAY 可用
    finally:
        devnull.close()


def ensure_display(force=None):
    """
    确保有可用的图形显示。
    - 指定 force (如 ":0") 时优先使用;
    - 当前 DISPLAY 无效 (常见于 SSH 转发的 localhost:10.0) 时自动回退到机器人本机 :0;
    - 完全没有图形界面时返回 False, 调用方改用无窗口模式。
    """
    if force:
        os.environ["DISPLAY"] = force
    current = os.environ.get("DISPLAY", "")
    forwarded = (current.startswith("localhost:") or
                 current.startswith("127.0.0.1:"))
    # 本机显示器优先; SSH 转发的 DISPLAY 不作为首选, 除非机器人没有本机屏幕
    if current and not forwarded and _display_works(current):
        return True
    if os.path.exists("/tmp/.X11-unix/X0") and _display_works(":0"):
        os.environ["DISPLAY"] = ":0"
        return True
    if current and forwarded and _display_works(current):
        return True
    return False


def open_camera(camera=DEFAULT_CAMERA, width=FRAME_WIDTH, height=FRAME_HEIGHT,
                warmup=5):
    """打开摄像头并预热, 失败时抛出异常。"""
    cap = cv2.VideoCapture(camera)
    if not cap.isOpened():
        raise RuntimeError("无法打开摄像头 /dev/video%d" % camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    for _ in range(warmup):
        cap.read()
    return cap


def read_frame(cap, rotate_180=ROTATE_180):
    """读取一帧并纠正摄像头倒装。读不到返回 None。"""
    ok, frame = cap.read()
    if not ok or frame is None:
        return None
    if rotate_180:
        frame = cv2.flip(frame, -1)
    return frame


def detect_faces(frame, cascade, min_size=(60, 60)):
    """返回人脸矩形列表 [(x, y, w, h), ...], 按面积从大到小排序。"""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    rects = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6,
                                     minSize=min_size, flags=cv2.CASCADE_SCALE_IMAGE)
    rects = sorted(list(rects), key=lambda r: r[2] * r[3], reverse=True)
    return gray, rects


def crop_face(frame, rect, margin=0.15):
    """按检测框裁剪人脸, 适当外扩, 返回 200x200 的彩色图。"""
    x, y, w, h = rect
    mx = int(w * margin)
    my = int(h * margin)
    fh, fw = frame.shape[:2]
    x1 = max(0, x - mx)
    y1 = max(0, y - my)
    x2 = min(fw, x + w + mx)
    y2 = min(fh, y + h + my)
    face = frame[y1:y2, x1:x2]
    if face.size == 0:
        return None
    return cv2.resize(face, (200, 200))


def preprocess_face(face_bgr, size=FACE_SIZE):
    """识别输入: 灰度 + 直方图均衡 + 统一尺寸。"""
    gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, size)
    return cv2.equalizeHist(gray)


def load_recognizer():
    """加载已训练模型, 没有模型时返回 (None, {})。"""
    if not (os.path.isfile(MODEL_PATH) and os.path.isfile(LABELS_PATH)):
        return None, {}
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(MODEL_PATH)
    with open(LABELS_PATH, "r") as f:
        raw = json.load(f)
    labels = dict((int(k), _to_utf8(v)) for k, v in raw.items())
    return recognizer, labels


def recognize_face(recognizer, labels, face_bgr,
                   threshold=DISTANCE_THRESHOLD):
    """
    识别人脸。
    返回 (name, confidence, distance):
      name      识别出的姓名; 陌生人/未训练为 None
      confidence 可信度 0~100 (由 LBPH 距离换算, 越大越可信)
      distance  原始 LBPH 距离 (越小越像)
    """
    if recognizer is None:
        return None, 0.0, None
    gray = preprocess_face(face_bgr)
    label, distance = recognizer.predict(gray)
    name = labels.get(int(label), "id_%d" % label)
    confidence = max(0.0, min(100.0, 100.0 - float(distance)))
    if distance > threshold:
        return None, confidence, float(distance)
    return name, confidence, float(distance)


def draw_face_box(frame, rect, name=None, confidence=None, trained=True):
    """画人脸框和文字. 绿=已识别, 红=陌生人, 橙=未训练模型."""
    x, y, w, h = rect
    if not trained:
        color = (0, 165, 255)
        text = "Face (no model)"
    elif name:
        color = (0, 200, 0)
        text = "%s %.1f%%" % (name, confidence)
    else:
        color = (0, 0, 255)
        text = "Unknown %.1f%%" % (confidence or 0.0)

    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.6
    thickness = 2
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    ty = max(y - 8, th + 6)
    cv2.rectangle(frame, (x, ty - th - 6), (x + tw + 8, ty + baseline - 2),
                  color, -1)
    cv2.putText(frame, text, (x + 4, ty - 2), font, scale, (255, 255, 255),
                thickness, cv2.LINE_AA)


def put_status(frame, lines, color=(255, 255, 255)):
    """在左上角显示状态信息 (OpenCV 只支持英文)。"""
    font = cv2.FONT_HERSHEY_SIMPLEX
    y = 25
    for line in lines:
        cv2.putText(frame, line, (10, y), font, 0.6, (0, 0, 0), 4,
                    cv2.LINE_AA)
        cv2.putText(frame, line, (10, y), font, 0.6, color, 1,
                    cv2.LINE_AA)
        y += 26


def save_snapshot(frame, prefix="face", out_dir=None):
    """保存带框截图, 返回文件路径。"""
    out_dir = out_dir or CAPTURE_DIR
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    filename = "%s_%s.jpg" % (prefix, time.strftime("%Y%m%d_%H%M%S"))
    path = os.path.join(out_dir, filename)
    cv2.imwrite(path, frame)
    return path
