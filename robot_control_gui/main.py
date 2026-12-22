#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
元宝机器人控制台（简单版）
功能：人脸识别门禁、添加人脸、建图/保存地图、启动导航、初始位姿、地点标注、语音导航。
运行前请使用 run_gui.sh，它会加载 ROS 环境和 DISPLAY。
"""
from __future__ import unicode_literals, print_function

import os
import sys
import io
import re
import json
import time
import subprocess
import urllib2

import yaml
from PyQt5.QtCore import Qt, QTimer, QProcess
from PyQt5.QtGui import QImage, QPixmap, QFont
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QStackedWidget, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QTabWidget,
    QPlainTextEdit, QListWidget, QListWidgetItem, QDoubleSpinBox, QMessageBox,
    QSplitter, QFrame, QSizePolicy,
)

GUI_DIR = os.path.dirname(os.path.abspath(__file__))
if isinstance(GUI_DIR, bytes):
    GUI_DIR = GUI_DIR.decode("utf-8")
PROJECT_DIR = os.path.dirname(GUI_DIR)
FACE_DIR = os.path.join(PROJECT_DIR, "robot_face_recognition")
VOICE_DIR = os.path.join(PROJECT_DIR, "voice_dialog")
POSITIONS_FILE = os.path.join(VOICE_DIR, "config", "positions.yaml")
SFACE_URL = os.environ.get("SFACE_URL", "http://127.0.0.1:8765")

sys.path.insert(0, FACE_DIR)
try:
    import robot_face as rf
except Exception as exc:
    rf = None
    RF_IMPORT_ERROR = exc
else:
    RF_IMPORT_ERROR = None


def to_text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    return value


def to_utf8(value):
    if isinstance(value, unicode):
        return value.encode("utf-8")
    return value


def exc_text(exc):
    """把异常安全地转成 unicode，避免中文错误信息触发 ascii 编码崩溃。"""
    try:
        if exc is None:
            return u""
        if isinstance(exc, bytes):
            return exc.decode("utf-8", "ignore")
        if isinstance(exc, unicode):
            return exc
        args = getattr(exc, "args", None) or ()
        parts = []
        for arg in args:
            if isinstance(arg, bytes):
                parts.append(arg.decode("utf-8", "ignore"))
            elif isinstance(arg, unicode):
                parts.append(arg)
            else:
                parts.append(to_text(unicode(arg)))
        if parts:
            return u" ".join(parts)
        return u"未知错误"
    except Exception:
        try:
            return to_text(repr(exc))
        except Exception:
            return u"未知错误"


def append_text(widget, text):
    text = to_text(text)
    if text:
        widget.appendPlainText(text.rstrip())
        widget.verticalScrollBar().setValue(
            widget.verticalScrollBar().maximum())


def load_positions():
    if not os.path.isfile(POSITIONS_FILE):
        return []
    with io.open(POSITIONS_FILE, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data.get("positions") or []


def save_positions(positions):
    data = {"positions": positions}
    try:
        text = yaml.safe_dump(data, allow_unicode=True,
                              default_flow_style=False, sort_keys=False)
    except TypeError:
        text = yaml.safe_dump(data, allow_unicode=True,
                              default_flow_style=False)
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    with io.open(POSITIONS_FILE, "w", encoding="utf-8") as f:
        f.write(text)


class RobotControlWindow(QMainWindow):
    def __init__(self):
        super(RobotControlWindow, self).__init__()
        self.setWindowTitle("元宝机器人控制台")
        self.resize(1280, 820)

        self.cap = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_frame)
        self.recognizer = None
        self.labels = {}
        self.auth_count = 0
        self.auth_name = None
        self.enrolling = False
        self.enroll_name = ""
        self.enroll_saved = 0
        self.enroll_target = 25
        self.enroll_start_index = 1
        self.enroll_last_save = 0.0
        self.procs = {}
        self.sface_ok = False
        self.sface_last = []
        self.sface_last_call = 0.0

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.login_page = self.build_login_page()
        self.main_page = self.build_main_page()
        self.stack.addWidget(self.login_page)
        self.stack.addWidget(self.main_page)

        self.load_face_model()
        self.sface_ok = self.check_sface()
        self.update_login_status()
        self.refresh_target_list()
        self.start_camera()

    # ---------------- 界面 ----------------
    def build_login_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("元宝机器人控制台")
        title.setFont(QFont("Sans", 26, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        subtitle = QLabel("请先进行人脸识别验证")
        subtitle.setFont(QFont("Sans", 14))
        subtitle.setAlignment(Qt.AlignCenter)

        self.camera_label = QLabel("摄像头画面")
        self.camera_label.setFixedSize(640, 480)
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.camera_label.setStyleSheet(
            "background:#202020;color:#ddd;border:1px solid #555;")

        self.face_status = QLabel("正在初始化摄像头 ...")
        self.face_status.setAlignment(Qt.AlignCenter)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("添加人脸时输入英文/拼音姓名")
        self.btn_enroll = QPushButton("采集人脸并训练")
        self.btn_enroll.clicked.connect(self.start_enroll)
        self.btn_train = QPushButton("重新训练模型")
        self.btn_train.clicked.connect(self.train_model)
        enroll_row = QHBoxLayout()
        enroll_row.addWidget(QLabel("姓名:"))
        enroll_row.addWidget(self.name_edit)
        enroll_row.addWidget(self.btn_enroll)
        enroll_row.addWidget(self.btn_train)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.camera_label, alignment=Qt.AlignCenter)
        layout.addWidget(self.face_status)
        layout.addLayout(enroll_row)
        layout.addStretch()
        return page

    def build_main_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        header = QHBoxLayout()
        title = QLabel("元宝机器人控制台")
        title.setFont(QFont("Sans", 20, QFont.Bold))
        self.auth_label = QLabel("人脸验证已通过")
        self.auth_label.setStyleSheet("color:green;")
        btn_lock = QPushButton("锁定")
        btn_lock.clicked.connect(self.lock_ui)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.auth_label)
        header.addWidget(btn_lock)
        layout.addLayout(header)

        tabs = QTabWidget()
        tabs.addTab(self.build_map_tab(), "建图 / 地图")
        tabs.addTab(self.build_pose_tab(), "初始位姿")
        tabs.addTab(self.build_target_tab(), "目标地点")
        tabs.addTab(self.build_voice_tab(), "语音导航")
        layout.addWidget(tabs, 1)

        log_box = QGroupBox("运行日志")
        log_layout = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setMinimumHeight(140)
        log_layout.addWidget(self.log_view)
        layout.addWidget(log_box)
        return page

    def build_map_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        row = QHBoxLayout()
        self.map_name_edit = QLineEdit("lab_map")
        self.map_name_edit.setMaximumWidth(180)
        btn_start = QPushButton("开始建图")
        btn_start.clicked.connect(self.start_mapping)
        btn_stop = QPushButton("停止建图")
        btn_stop.clicked.connect(lambda: self.stop_proc("mapping"))
        btn_save = QPushButton("保存地图")
        btn_save.clicked.connect(self.save_map)
        row.addWidget(QLabel("地图名:"))
        row.addWidget(self.map_name_edit)
        row.addWidget(btn_start)
        row.addWidget(btn_stop)
        row.addWidget(btn_save)
        row.addStretch()
        layout.addLayout(row)

        nav_row = QHBoxLayout()
        btn_nav = QPushButton("启动导航")
        btn_nav.clicked.connect(self.start_navigation)
        btn_nav_stop = QPushButton("停止导航")
        btn_nav_stop.clicked.connect(lambda: self.stop_proc("navigation"))
        nav_row.addWidget(btn_nav)
        nav_row.addWidget(btn_nav_stop)
        btn_keyboard = QPushButton("键盘遥控")
        btn_keyboard.clicked.connect(self.open_keyboard_terminal)
        nav_row.addWidget(btn_keyboard)
        nav_row.addStretch()
        layout.addLayout(nav_row)

        info = QLabel(
            "建图会启动底盘、雷达、gmapping 和 RViz。默认可用键盘遥控："
            "点“键盘遥控”打开终端，按 i 前进、, 后退、j 左转、l 右转、k 停止。\n"
            "建图完成后点“保存地图”，保存成功后点“停止建图”。")
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addStretch()
        return w

    def build_pose_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        form = QFormLayout()
        self.pose_x = QDoubleSpinBox()
        self.pose_y = QDoubleSpinBox()
        self.pose_yaw = QDoubleSpinBox()
        for box, low, high in [(self.pose_x, -100, 100),
                               (self.pose_y, -100, 100),
                               (self.pose_yaw, -180, 180)]:
            box.setRange(low, high)
            box.setDecimals(3)
            box.setSingleStep(0.1)
        form.addRow("x 坐标:", self.pose_x)
        form.addRow("y 坐标:", self.pose_y)
        form.addRow("朝向（度）:", self.pose_yaw)
        layout.addLayout(form)
        btn = QPushButton("设置初始位姿")
        btn.clicked.connect(self.set_initial_pose)
        layout.addWidget(btn)
        note = QLabel(
            "先启动“建图/地图”里的导航，再设置初始位姿。\n"
            "等价于 RViz 的 2D Pose Estimate；也可以直接在 RViz 里设置。")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        return w

    def build_target_tab(self):
        w = QWidget()
        layout = QHBoxLayout(w)
        left = QVBoxLayout()
        self.target_list = QListWidget()
        self.target_list.itemClicked.connect(self.on_target_selected)
        left.addWidget(QLabel("已配置地点:"))
        left.addWidget(self.target_list)
        btn_refresh = QPushButton("刷新列表")
        btn_refresh.clicked.connect(self.refresh_target_list)
        btn_del = QPushButton("删除选中地点")
        btn_del.clicked.connect(self.delete_target)
        left.addWidget(btn_refresh)
        left.addWidget(btn_del)

        right = QVBoxLayout()
        form = QFormLayout()
        self.tgt_name = QLineEdit()
        self.tgt_aliases = QLineEdit()
        self.tgt_desc = QLineEdit()
        self.tgt_x = QDoubleSpinBox()
        self.tgt_y = QDoubleSpinBox()
        self.tgt_yaw = QDoubleSpinBox()
        for box, low, high in [(self.tgt_x, -100, 100),
                               (self.tgt_y, -100, 100),
                               (self.tgt_yaw, -180, 180)]:
            box.setRange(low, high)
            box.setDecimals(3)
            box.setSingleStep(0.1)
        form.addRow("地点名:", self.tgt_name)
        form.addRow("别名:", self.tgt_aliases)
        form.addRow("介绍:", self.tgt_desc)
        form.addRow("x:", self.tgt_x)
        form.addRow("y:", self.tgt_y)
        form.addRow("朝向(度):", self.tgt_yaw)
        right.addLayout(form)
        btn_save = QPushButton("按坐标保存")
        btn_save.clicked.connect(self.save_target_by_coords)
        btn_current = QPushButton("用当前位姿保存")
        btn_current.clicked.connect(self.save_target_by_current_pose)
        right.addWidget(btn_save)
        right.addWidget(btn_current)
        note = QLabel(
            "“按坐标保存”直接写入 positions.yaml；"
            "“用当前位姿保存”需要导航/定位已启动，由 annotate_place.sh 读取机器人当前位置。")
        note.setWordWrap(True)
        right.addWidget(note)
        right.addStretch()

        layout.addLayout(left, 1)
        layout.addLayout(right, 1)
        return w

    def build_voice_tab(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        row = QHBoxLayout()
        btn_start = QPushButton("启动语音导航")
        btn_start.clicked.connect(self.start_voice)
        btn_stop = QPushButton("停止语音导航")
        btn_stop.clicked.connect(lambda: self.stop_proc("voice"))
        row.addWidget(btn_start)
        row.addWidget(btn_stop)
        row.addStretch()
        layout.addLayout(row)
        info = QLabel(
            "启动后先说“元宝”唤醒，然后说“导航到前门”“你在哪里”“有什么服务”等。\n"
            "语音日志会显示在下方。需要先启动地图/导航，语音导航才能找到目标点。")
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addStretch()
        return w

    # ---------------- 日志和进程 ----------------
    def log(self, source, text):
        if not hasattr(self, "log_view"):
            return
        if not isinstance(text, (bytes, unicode)):
            text = exc_text(text)
        for line in to_text(text).splitlines():
            if line.strip():
                append_text(self.log_view, "[%s] %s" % (source, line))

    def run_script(self, key, script, args=None):
        if key in self.procs and self.procs[key].state() != QProcess.NotRunning:
            self.log(key, "已有任务在运行，请先停止")
            return
        path = os.path.join(VOICE_DIR, "scripts", script)
        proc = QProcess(self)
        proc.setWorkingDirectory(VOICE_DIR)
        proc.setProgram("/bin/bash")
        proc.setArguments([path] + list(args or []))
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.readyReadStandardOutput.connect(
            lambda p=proc, k=key: self._read_proc(p, k))
        proc.finished.connect(
            lambda code, status, p=proc, k=key: self._proc_finished(p, k, code))
        self.procs[key] = proc
        self.log(key, "启动: %s %s" % (script, " ".join(args or [])))
        proc.start()

    def _read_proc(self, proc, key):
        data = proc.readAllStandardOutput()
        try:
            text = data.data().decode("utf-8", "ignore")
        except Exception:
            text = to_text(data)
        self.log(key, text)

    def _proc_finished(self, proc, key, code):
        self.log(key, "进程结束，返回码 %s" % code)
        if self.procs.get(key) is proc:
            del self.procs[key]
        if key == "annotate":
            self.refresh_target_list()

    def stop_proc(self, key):
        proc = self.procs.get(key)
        if proc is None or proc.state() == QProcess.NotRunning:
            self.log(key, "没有正在运行的任务")
            return
        self.log(key, "正在停止 ...")
        proc.terminate()
        if not proc.waitForFinished(2000):
            proc.kill()
            self.log(key, "已强制结束")

    # ---------------- 摄像头与人脸 ----------------
    def load_face_model(self):
        if rf is None:
            self.face_status.setText("OpenCV/人脸模块加载失败: %s" % exc_text(RF_IMPORT_ERROR))
            return
        try:
            self.recognizer, self.labels = rf.load_recognizer()
        except Exception as exc:
            self.recognizer, self.labels = None, {}
            self.face_status.setText("人脸模型加载失败: %s" % exc_text(exc))
            return

    def update_login_status(self):
        if rf is None:
            self.face_status.setText("OpenCV/人脸模块加载失败: %s" % exc_text(RF_IMPORT_ERROR))
            return
        names = ", ".join(to_text(v) for v in (self.labels or {}).values())
        if self.sface_ok:
            self.face_status.setText(
                "SFace 深度学习已连接（%s），请正对摄像头。" %
                (names or "人脸库待建"))
        elif self.recognizer is not None:
            self.face_status.setText(
                "SFace 服务未连接，使用 LBPH 识别（%s）。" % names)
        else:
            self.face_status.setText(
                "还没有人脸模型，请先输入姓名采集人脸。")

    def check_sface(self):
        try:
            resp = urllib2.urlopen(SFACE_URL + "/health", timeout=1.0)
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("ok"))
        except Exception:
            return False

    def recognize_sface(self, frame):
        path = "/tmp/robot_control_gui_sface.jpg"
        if not rf.cv2.imwrite(path, frame):
            return None
        payload = json.dumps({"image": path, "threshold": 0.363})
        req = urllib2.Request(SFACE_URL + "/recognize",
                              payload.encode("utf-8"),
                              {"Content-Type": "application/json"})
        resp = urllib2.urlopen(req, timeout=3.0)
        return json.loads(resp.read().decode("utf-8"))

    def rebuild_sface(self):
        try:
            req = urllib2.Request(SFACE_URL + "/rebuild",
                                  b"{}",
                                  {"Content-Type": "application/json"})
            resp = urllib2.urlopen(req, timeout=15.0)
            data = json.loads(resp.read().decode("utf-8"))
            self.sface_ok = True
            self.log("face", "SFace 特征库已更新: %s 人" %
                     data.get("people", 0))
        except Exception as exc:
            self.log("face", "SFace 特征库更新失败: %s" % exc_text(exc))

    def start_camera(self):
        if rf is None:
            return
        if self.cap is None:
            try:
                self.cap = rf.open_camera(0)
            except Exception as exc:
                self.face_status.setText("摄像头打开失败: %s" % exc_text(exc))
                return
        self.auth_count = 0
        self.auth_name = None
        self.sface_last = []
        self.sface_last_call = 0.0
        self.enrolling = False
        self.timer.start(40)

    def release_camera(self):
        self.timer.stop()
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def update_frame(self):
        if self.cap is None:
            return
        try:
            frame = rf.read_frame(self.cap)
            if frame is None:
                return
            if self.enrolling:
                self.handle_enroll_frame(frame)
            else:
                self.handle_login_frame(frame)
            self.show_frame(frame)
        except Exception as exc:
            self.log("face", "画面处理失败: %s" % exc_text(exc))

    def handle_login_frame(self, frame):
        if self.sface_ok:
            now = time.time()
            if now - self.sface_last_call >= 0.25:
                try:
                    data = self.recognize_sface(frame)
                    self.sface_last_call = now
                    self.sface_last = data.get("faces", [])
                except Exception as exc:
                    self.sface_ok = False
                    self.log("face", "SFace 服务调用失败，回退 LBPH: %s" % exc_text(exc))
                    self.update_login_status()
            for face in self.sface_last:
                box = face.get("box") or []
                if len(box) != 4:
                    continue
                name = face.get("name")
                score = float(face.get("score", 0.0))
                rf.draw_face_box(frame, tuple(int(v) for v in box),
                                 to_utf8(name) if name else None,
                                 score * 100.0, trained=True)
            recognized = [f for f in self.sface_last if f.get("name")]
            if recognized:
                best = max(recognized, key=lambda f: f.get("score", 0.0))
                self.record_auth(best["name"], "SFace",
                                 float(best.get("score", 0.0)) * 100.0)
            elif self.sface_last:
                self.auth_count = 0
                self.auth_name = None
                self.face_status.setText("SFace 未识别，请正对摄像头重试")
            else:
                self.auth_count = 0
                self.auth_name = None
                self.face_status.setText("请正对摄像头 ...")
            return

        # SFace 不可用时回退到原来的 LBPH
        _, rects = rf.detect_faces(frame, self._cascade())
        if not rects:
            self.face_status.setText("请正对摄像头 ...")
            self.auth_count = 0
            return
        rect = rects[0]
        if self.recognizer is not None:
            face = rf.crop_face(frame, rect)
            name, conf, dist = rf.recognize_face(self.recognizer, self.labels,
                                                 face)
            if name:
                rf.draw_face_box(frame, rect, name, conf, trained=True)
                self.record_auth(name, "LBPH", conf)
            else:
                rf.draw_face_box(frame, rect, None, conf, trained=True)
                self.face_status.setText("未识别，请正对摄像头重试")
                self.auth_count = 0
        else:
            rf.draw_face_box(frame, rect, trained=False)
            self.face_status.setText(
                "检测到人脸，但还没有模型，请先采集人脸。")

    def record_auth(self, name, source, confidence):
        name_text = to_text(name)
        self.face_status.setText("%s 识别: %s  可信度 %.1f%%" %
                                 (source, name_text, confidence))
        if self.auth_name == name_text:
            self.auth_count += 1
        else:
            self.auth_name = name_text
            self.auth_count = 1
        if self.auth_count >= 3:
            self.on_authenticated(name_text)

    def _cascade(self):
        if not hasattr(self, "_cascade_obj"):
            self._cascade_obj = rf.load_cascade()
        return self._cascade_obj

    def show_frame(self, frame):
        rgb = rf.cv2.cvtColor(frame, rf.cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        image = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(image).scaled(
            self.camera_label.width(), self.camera_label.height(),
            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.camera_label.setPixmap(pix)

    def on_authenticated(self, name):
        self.timer.stop()
        self.auth_label.setText("人脸验证通过: %s" % name)
        self.log("face", "验证通过: %s" % name)
        self.stack.setCurrentWidget(self.main_page)
        self.release_camera()

    def lock_ui(self):
        self.stack.setCurrentWidget(self.login_page)
        self.load_face_model()
        self.sface_ok = self.check_sface()
        self.update_login_status()
        self.start_camera()

    # ---------------- 添加人脸 ----------------
    def start_enroll(self):
        name = to_text(self.name_edit.text()).strip()
        if not re.match(r"^[A-Za-z][A-Za-z0-9_\-]{0,19}$", name):
            QMessageBox.warning(self, "姓名错误",
                                "请输入英文或拼音姓名，以字母开头。")
            return
        person_dir = os.path.join(FACE_DIR, "face_data", name)
        if not os.path.isdir(person_dir):
            os.makedirs(person_dir)
        exist = len([f for f in os.listdir(person_dir)
                     if f.lower().endswith(".jpg")])
        self.enroll_name = name
        self.enroll_saved = 0
        self.enroll_start_index = exist + 1
        self.enroll_last_save = 0.0
        self.enrolling = True
        self.btn_enroll.setEnabled(False)
        self.face_status.setText("采集中，请正对摄像头并稍微变换角度 ...")
        self.log("face", "开始采集 %s 的人脸" % name)

    def handle_enroll_frame(self, frame):
        _, rects = rf.detect_faces(frame, self._cascade())
        if not rects:
            self.face_status.setText("采集中：未检测到人脸，请正对摄像头")
            return
        rect = rects[0]
        x, y, w, h = rect
        rf.cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 0), 2)
        rf.cv2.putText(frame, "%d/%d" % (self.enroll_saved, self.enroll_target),
                       (x + 4, max(y - 8, 20)),
                       rf.cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 0), 2)
        now = time.time()
        if now - self.enroll_last_save >= 0.2:
            face = rf.crop_face(frame, rect)
            if face is not None:
                filename = "%s_%04d.jpg" % (self.enroll_name,
                                            self.enroll_start_index +
                                            self.enroll_saved)
                path = os.path.join(FACE_DIR, "face_data",
                                    self.enroll_name, filename)
                if rf.cv2.imwrite(path, face):
                    self.enroll_saved += 1
                    self.enroll_last_save = now
                    self.face_status.setText(
                        "采集中: %d/%d" % (self.enroll_saved,
                                          self.enroll_target))
        if self.enroll_saved >= self.enroll_target:
            self.finish_enroll()

    def finish_enroll(self):
        self.enrolling = False
        self.btn_enroll.setEnabled(True)
        self.log("face", "采集完成: %d 张，开始训练模型" % self.enroll_saved)
        self.train_model()

    def train_model(self):
        if rf is None:
            return
        self.face_status.setText("正在训练模型 ...")
        QApplication.processEvents()
        try:
            proc = subprocess.Popen([sys.executable, "train.py"],
                                    cwd=FACE_DIR,
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT)
            out, _ = proc.communicate()
            out = to_text(out)
            self.log("face", out)
            self.load_face_model()
            self.rebuild_sface()
            self.update_login_status()
            if self.recognizer is not None:
                self.face_status.setText("模型训练完成，可以开始识别。")
        except Exception as exc:
            self.face_status.setText("训练失败: %s" % exc_text(exc))

    # ---------------- 建图 / 导航 ----------------
    def start_mapping(self):
        self.run_script("mapping", "start_mapping.sh", ["gmapping"])
        # 默认使用键盘遥控：建图启动后自动打开键盘终端
        QTimer.singleShot(1200, self.open_keyboard_terminal)

    def open_keyboard_terminal(self):
        script = os.path.join(VOICE_DIR, "scripts", "start_teleop_keyboard.sh")
        shell_cmd = ("cd '%s' && '%s'; echo; echo '按回车关闭终端'; read"
                     % (VOICE_DIR, script))
        commands = [
            ["gnome-terminal", "--title=键盘遥控", "--", "bash", "-c", shell_cmd],
            ["xterm", "-T", "键盘遥控", "-e", "bash", "-c", shell_cmd],
        ]
        for cmd in commands:
            try:
                subprocess.Popen(cmd)
                self.log("keyboard", "已打开键盘遥控终端")
                self.log("keyboard", "按键: i 前进, , 后退, j 左转, l 右转, k 停止")
                return
            except OSError:
                continue
        QMessageBox.warning(self, "键盘遥控",
                            "找不到 gnome-terminal/xterm，请在终端手动运行 start_teleop_keyboard.sh")

    def save_map(self):
        name = to_text(self.map_name_edit.text()).strip()
        if not re.match(r"^[A-Za-z0-9_\-]+$", name):
            QMessageBox.warning(self, "地图名", "地图名只能用英文、数字、下划线。")
            return
        self.run_script("save_map", "save_map.sh", [name])

    def set_initial_pose(self):
        self.run_script("pose", "set_initial_pose.sh", [
            "--x", "%.3f" % self.pose_x.value(),
            "--y", "%.3f" % self.pose_y.value(),
            "--yaw-deg", "%.3f" % self.pose_yaw.value(),
        ])

    def start_navigation(self):
        self.run_script("navigation", "start_navigation.sh", [])

    # ---------------- 地点 ----------------
    def refresh_target_list(self):
        self.target_list.clear()
        try:
            for pos in load_positions():
                item = QListWidgetItem(pos.get("name", "?"))
                item.setData(Qt.UserRole, pos)
                self.target_list.addItem(item)
        except Exception as exc:
            self.log("target", "读取地点失败: %s" % exc_text(exc))

    def on_target_selected(self, item):
        pos = item.data(Qt.UserRole) or {}
        self.tgt_name.setText(pos.get("name", ""))
        self.tgt_aliases.setText("，".join(pos.get("aliases") or []))
        self.tgt_desc.setText(pos.get("description", ""))
        self.tgt_x.setValue(float(pos.get("x", 0.0)))
        self.tgt_y.setValue(float(pos.get("y", 0.0)))
        self.tgt_yaw.setValue(float(pos.get("yaw", 0.0)) * 180.0 / 3.1415926)

    def _target_from_form(self):
        name = to_text(self.tgt_name.text()).strip()
        if not name:
            QMessageBox.warning(self, "地点", "请输入地点名")
            return None
        aliases = [a for a in re.split("[,，、;；\\s]+",
                                       to_text(self.tgt_aliases.text())) if a]
        if name not in aliases:
            aliases.insert(0, name)
        return {
            "name": name,
            "aliases": aliases,
            "x": round(self.tgt_x.value(), 3),
            "y": round(self.tgt_y.value(), 3),
            "yaw": round(self.tgt_yaw.value() * 3.1415926 / 180.0, 3),
            "description": to_text(self.tgt_desc.text()).strip(),
        }

    def save_target_by_coords(self):
        entry = self._target_from_form()
        if not entry:
            return
        try:
            positions = load_positions()
            for i, pos in enumerate(positions):
                if pos.get("name") == entry["name"]:
                    positions[i] = entry
                    break
            else:
                positions.append(entry)
            save_positions(positions)
            self.refresh_target_list()
            self.log("target", "已保存地点: %s" % entry["name"])
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", exc_text(exc))

    def save_target_by_current_pose(self):
        name = to_text(self.tgt_name.text()).strip()
        if not name:
            QMessageBox.warning(self, "地点", "请输入地点名")
            return
        aliases = to_text(self.tgt_aliases.text()).strip()
        desc = to_text(self.tgt_desc.text()).strip()
        args = ["--name", name]
        if aliases:
            args += ["--aliases", aliases]
        if desc:
            args += ["--desc", desc]
        self.run_script("annotate", "annotate_place.sh", args)

    def delete_target(self):
        item = self.target_list.currentItem()
        if item is None:
            return
        pos = item.data(Qt.UserRole) or {}
        name = pos.get("name")
        if not name:
            return
        if QMessageBox.question(self, "删除地点",
                                "确定删除“%s”吗？" % name) != QMessageBox.Yes:
            return
        try:
            positions = [p for p in load_positions()
                         if p.get("name") != name]
            save_positions(positions)
            self.refresh_target_list()
            self.log("target", "已删除地点: %s" % name)
        except Exception as exc:
            QMessageBox.warning(self, "删除失败", exc_text(exc))

    # ---------------- 语音 ----------------
    def start_voice(self):
        self.run_script("voice", os.path.join("..", "run_dialog.sh"), [])

    def closeEvent(self, event):
        self.release_camera()
        for key in list(self.procs.keys()):
            try:
                proc = self.procs[key]
                if proc.state() != QProcess.NotRunning:
                    proc.terminate()
            except Exception:
                pass
        event.accept()


def main():
    if rf is None:
        app = QApplication(sys.argv)
        QMessageBox.critical(None, "环境错误",
                             "无法加载人脸模块，请用 run_gui.sh 启动。\n%s"
                             % exc_text(RF_IMPORT_ERROR))
        return 1
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = RobotControlWindow()
    win.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
