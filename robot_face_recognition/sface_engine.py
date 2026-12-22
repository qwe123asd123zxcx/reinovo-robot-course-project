#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SFace 深度学习人脸识别核心模块
运行环境: Python 3.5 + 项目内置 OpenCV 4.2（third_party/opencv4_py35）

- 检测: OpenCV Haar 级联（实时、无需额外模型）
- 对齐: Haar 眼睛检测 + 相似变换到 112x112（SFace 需要对齐人脸）
- 识别: SFace ONNX (face_recognition_sface_2021dec.onnx) 提取 128 维特征,
        与人脸库中每个人的平均特征做余弦相似度。

注意: SFace 模型内部自带归一化, 输入必须是 0~255 的 BGR 图并 swapRB=True,
      不能再除以 255（scale=1.0）, 否则相似度会全部挤在 0.9 以上。
"""
from __future__ import print_function

import os
import sys
import json
import math
import time
import subprocess

import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CV4_DIR = os.path.join(BASE_DIR, "third_party", "opencv4_py35")
if os.path.isdir(CV4_DIR):
    sys.path.insert(0, CV4_DIR)

import cv2  # noqa: E402  (必须在插入内置 OpenCV 路径之后导入)

DATA_DIR = os.path.join(BASE_DIR, "face_data")
MODELS_DIR = os.path.join(BASE_DIR, "models")
CAPTURE_DIR = os.path.join(BASE_DIR, "captures")
SFACE_MODEL = os.path.join(BASE_DIR, "face_recognition_sface_2021dec.onnx")
DB_PATH = os.path.join(MODELS_DIR, "sface_db.npz")

FACE_SIZE = (112, 112)
DEFAULT_THRESHOLD = 0.363  # OpenCV 官方 SFace 余弦阈值
ROTATE_180 = False

# SFace 官方 5 点参考位置, 这里用左右眼两点做简化对齐
REF_LEFT_EYE = (38.29, 51.69)
REF_RIGHT_EYE = (73.53, 51.50)
REF_EYE_MID = ((REF_LEFT_EYE[0] + REF_RIGHT_EYE[0]) / 2.0,
               (REF_LEFT_EYE[1] + REF_RIGHT_EYE[1]) / 2.0)
REF_EYE_DIST = math.hypot(REF_RIGHT_EYE[0] - REF_LEFT_EYE[0],
                          REF_RIGHT_EYE[1] - REF_LEFT_EYE[1])


def log(msg):
    print(msg)
    sys.stdout.flush()


def ensure_dirs():
    for d in (DATA_DIR, MODELS_DIR, CAPTURE_DIR):
        if not os.path.isdir(d):
            os.makedirs(d)


def _display_works(display):
    env = os.environ.copy()
    env["DISPLAY"] = display
    devnull = open(os.devnull, "w")
    try:
        try:
            rc = subprocess.call(["timeout", "3", "xdpyinfo"],
                                 stdout=devnull, stderr=devnull, env=env)
        except OSError:
            rc = subprocess.call(["xdpyinfo"], stdout=devnull,
                                 stderr=devnull, env=env)
        return rc == 0
    except OSError:
        return True
    finally:
        devnull.close()


def ensure_display(force=None):
    """优先机器人本机屏幕 :0, 兼容 SSH 的 DISPLAY=localhost:10.0。"""
    if force:
        os.environ["DISPLAY"] = force
    current = os.environ.get("DISPLAY", "")
    forwarded = (current.startswith("localhost:") or
                 current.startswith("127.0.0.1:"))
    if current and not forwarded and _display_works(current):
        return True
    if os.path.exists("/tmp/.X11-unix/X0") and _display_works(":0"):
        os.environ["DISPLAY"] = ":0"
        return True
    if current and forwarded and _display_works(current):
        return True
    return False


def open_camera(camera=0, width=640, height=480, warmup=5):
    cap = cv2.VideoCapture(camera)
    if not cap.isOpened():
        raise RuntimeError("无法打开摄像头 /dev/video%d" % camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    for _ in range(warmup):
        cap.read()
    return cap


def read_frame(cap, rotate_180=ROTATE_180):
    ok, frame = cap.read()
    if not ok or frame is None:
        return None
    if rotate_180:
        frame = cv2.flip(frame, -1)
    return frame


def load_detector():
    path = os.path.join(cv2.data.haarcascades,
                        "haarcascade_frontalface_default.xml")
    cascade = cv2.CascadeClassifier(path)
    if cascade.empty():
        raise IOError("无法加载 Haar 人脸检测器: %s" % path)
    return cascade


def detect_faces(frame, cascade, min_size=(60, 60)):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    rects = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6,
                                     minSize=min_size)
    return sorted(list(rects), key=lambda r: r[2] * r[3], reverse=True)


def crop_face(frame, rect, margin=0.15):
    x, y, w, h = rect
    mx = int(w * margin)
    my = int(h * margin)
    fh, fw = frame.shape[:2]
    x1 = max(0, x - mx)
    y1 = max(0, y - my)
    x2 = min(fw, x + w + mx)
    y2 = min(fh, y + h + my)
    face = frame[y1:y2, x1:x2]
    return face if face.size else None


class EyeAligner(object):
    """用眼睛位置旋转、缩放人脸, 近似 SFace 的 5 点对齐。"""

    def __init__(self):
        base = cv2.data.haarcascades
        self.eye_glasses = cv2.CascadeClassifier(
            os.path.join(base, "haarcascade_eye_tree_eyeglasses.xml"))
        self.eye = cv2.CascadeClassifier(
            os.path.join(base, "haarcascade_eye.xml"))

    def find_eyes(self, face_bgr):
        h, w = face_bgr.shape[:2]
        gray = cv2.equalizeHist(cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY))
        roi = gray[:int(h * 0.78), :]
        min_side = max(8, min(w, h) // 18)
        for cascade in (self.eye_glasses, self.eye):
            eyes = cascade.detectMultiScale(roi, 1.1, 4,
                                            minSize=(min_side, min_side))
            if len(eyes) >= 2:
                eyes = sorted(eyes, key=lambda r: r[0])[:2]
                pts = [(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0) for r in eyes]
                if abs(pts[0][0] - pts[1][0]) > w * 0.1:
                    return pts
        return None

    def align(self, face_bgr):
        """返回 (112x112 对齐人脸, 是否找到眼睛)。"""
        pts = self.find_eyes(face_bgr)
        if pts is None:
            return cv2.resize(face_bgr, FACE_SIZE), False
        (lx, ly), (rx, ry) = pts
        angle = math.atan2(ry - ly, rx - lx)
        dist = math.hypot(rx - lx, ry - ly)
        if dist < 1e-6:
            return cv2.resize(face_bgr, FACE_SIZE), False
        scale = REF_EYE_DIST / dist
        c = math.cos(angle)
        s = math.sin(angle)
        mx = (lx + rx) / 2.0
        my = (ly + ry) / 2.0
        matrix = np.array([
            [scale * c, scale * s,
             REF_EYE_MID[0] - scale * (c * mx + s * my)],
            [-scale * s, scale * c,
             REF_EYE_MID[1] - scale * (-s * mx + c * my)],
        ], dtype=np.float32)
        aligned = cv2.warpAffine(face_bgr, matrix, FACE_SIZE,
                                 borderMode=cv2.BORDER_REPLICATE)
        return aligned, True


def load_sface():
    if not os.path.isfile(SFACE_MODEL):
        raise IOError("找不到模型: %s" % SFACE_MODEL)
    net = cv2.dnn.readNetFromONNX(SFACE_MODEL)
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    return net


def embedding(net, aligner, face_bgr):
    """返回 (L2 归一化的 128 维特征, 是否对齐成功)。"""
    aligned, eye_ok = aligner.align(face_bgr)
    # 关键: scale=1.0, swapRB=True。模型内部已做归一化。
    blob = cv2.dnn.blobFromImage(aligned, 1.0, FACE_SIZE, (0, 0, 0),
                                 swapRB=True, crop=False)
    net.setInput(blob)
    vec = net.forward().flatten().astype(np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 1e-9:
        vec /= norm
    return vec, eye_ok


def _dataset_files():
    items = []
    if not os.path.isdir(DATA_DIR):
        return items
    for name in sorted(os.listdir(DATA_DIR)):
        person_dir = os.path.join(DATA_DIR, name)
        if not os.path.isdir(person_dir):
            continue
        for filename in sorted(os.listdir(person_dir)):
            if filename.lower().endswith((".jpg", ".jpeg", ".png")):
                path = os.path.join(person_dir, filename)
                items.append((name, path))
    return items


def _signature(items):
    parts = []
    for _, path in items:
        st = os.stat(path)
        parts.append([os.path.relpath(path, BASE_DIR), st.st_size,
                      int(st.st_mtime)])
    model_mtime = int(os.path.getmtime(SFACE_MODEL)) if os.path.isfile(
        SFACE_MODEL) else 0
    return json.dumps([model_mtime, parts], sort_keys=True)


def build_database(net, aligner, rebuild=False):
    """
    从 face_data/姓名/ 提取特征, 每个人的特征取平均后归一化。
    结果缓存到 models/sface_db.npz, 照片或模型有变化时自动重建。
    返回 (names, protos, counts)。
    """
    ensure_dirs()
    items = _dataset_files()
    if not items:
        return [], np.zeros((0, 128), dtype=np.float32), {}

    signature = _signature(items)
    if not rebuild and os.path.isfile(DB_PATH):
        try:
            cache = np.load(DB_PATH, allow_pickle=True)
            if str(cache["signature"].item()) == signature:
                names = [str(n) for n in cache["names"]]
                protos = cache["protos"].astype(np.float32)
                counts = dict(cache["counts"].item())
                log("已加载 SFace 特征缓存: %d 人, %d 张照片" %
                    (len(names), sum(counts.values())))
                return names, protos, counts
        except Exception as e:
            log("特征缓存读取失败, 重新提取: %s" % e)

    log("正在提取 SFace 特征: %d 张照片 ..." % len(items))
    groups = {}
    eye_ok_count = 0
    started = time.time()
    for idx, (name, path) in enumerate(items):
        image = cv2.imread(path)
        if image is None:
            continue
        vec, eye_ok = embedding(net, aligner, image)
        eye_ok_count += 1 if eye_ok else 0
        groups.setdefault(name, []).append(vec)
        if (idx + 1) % 10 == 0:
            log("  已处理 %d/%d" % (idx + 1, len(items)))

    names = []
    protos = []
    counts = {}
    for name in sorted(groups.keys()):
        mat = np.array(groups[name], dtype=np.float32)
        if len(mat) == 0:
            continue
        proto = mat.mean(axis=0)
        proto /= (np.linalg.norm(proto) + 1e-9)
        names.append(name)
        protos.append(proto.astype(np.float32))
        counts[name] = len(mat)

    protos = np.array(protos, dtype=np.float32)
    try:
        np.savez_compressed(DB_PATH, names=np.array(names), protos=protos,
                            signature=np.array(signature),
                            counts=np.array(counts))
    except Exception as e:
        log("保存特征缓存失败: %s" % e)

    log("SFace 特征库就绪: %d 人, %d 张照片, 眼睛对齐成功 %d 张, 用时 %.1fs" %
        (len(names), len(items), eye_ok_count, time.time() - started))
    return names, protos, counts


def match_face(protos, names, vec, threshold=DEFAULT_THRESHOLD):
    """返回 (姓名或 None, 相似度 0~1)。相似度越大越像。"""
    if len(names) == 0:
        return None, 0.0
    sims = protos.dot(vec)
    best = int(np.argmax(sims))
    score = float(sims[best])
    if score < threshold:
        return None, score
    return names[best], score


def draw_face_box(frame, rect, name=None, confidence=0.0, trained=True):
    """绿=识别成功, 红=陌生人, 橙=没有人脸库。置信度为相似度百分比。"""
    x, y, w, h = rect
    if not trained:
        color = (0, 165, 255)
        text = "Face (no database)"
    elif name:
        color = (0, 200, 0)
        text = "%s %.0f%%" % (name, confidence * 100.0)
    else:
        color = (0, 0, 255)
        text = "Unknown %.0f%%" % (confidence * 100.0)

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
    font = cv2.FONT_HERSHEY_SIMPLEX
    y = 25
    for line in lines:
        cv2.putText(frame, line, (10, y), font, 0.6, (0, 0, 0), 4,
                    cv2.LINE_AA)
        cv2.putText(frame, line, (10, y), font, 0.6, color, 1, cv2.LINE_AA)
        y += 26


def save_snapshot(frame, prefix="sface"):
    ensure_dirs()
    path = os.path.join(CAPTURE_DIR, "%s_%s.jpg" %
                        (prefix, time.strftime("%Y%m%d_%H%M%S")))
    cv2.imwrite(path, frame)
    return path
