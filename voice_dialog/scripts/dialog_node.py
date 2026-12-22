#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
元宝语音对话主节点
流程: 麦克风录音 -> /aiui 识别(中文 ASR + 云端语义) -> 本地 NLU -> 导航/控制/服务 ->
      本地 NLG 或 AIUI 闲聊回答 -> /tts 合成 -> aplay 播放

运行:
    rosrun voice_dialog dialog_node.py
    rosrun voice_dialog dialog_node.py --text --no-speak   # 键盘测试
    rosrun voice_dialog dialog_node.py --audio-file xxx.wav --no-speak
"""
from __future__ import unicode_literals, print_function

import os
import sys
import io
import math
import time
import argparse
import threading
import subprocess

import rospy
import actionlib
from geometry_msgs.msg import Twist, PoseWithCovarianceStamped, Quaternion
from nav_msgs.msg import Odometry
from actionlib_msgs.msg import GoalID
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from voice_msgs.srv import aiui_server, ss_server
from voice_msgs.srv import awake as AwakeSrv

try:
    from bobac2_msgs.msg import car_data
except Exception:
    car_data = None

from dialog_nlu import NLU, normalize
from dialog_nlg import NLG
from audio_io import AudioRecorder

try:
    text_type = unicode
except NameError:  # Python 3
    text_type = str

ROS_HOME = os.path.expanduser("~/.ros")
_FILE = os.path.abspath(__file__)
if isinstance(_FILE, bytes):
    _FILE = _FILE.decode("utf-8")
BASE_DIR = os.path.dirname(os.path.dirname(_FILE))
TMP_AUDIO = os.path.join("/tmp", "voice_dialog")


def to_unicode(value):
    if value is None:
        return u""
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    if isinstance(value, text_type):
        return value
    return text_type(value)


def to_utf8(value):
    if isinstance(value, text_type):
        return value.encode("utf-8")
    return value


def log(msg):
    if isinstance(msg, text_type):
        msg = msg.encode("utf-8")
    print(msg)
    sys.stdout.flush()


def resolve_audio_path(path):
    if not path:
        return path
    path = to_unicode(path)
    if os.path.isabs(path):
        return path
    if path.startswith(u"./"):
        path = path[2:]
    return os.path.join(ROS_HOME, path)


def quaternion_from_yaw(yaw):
    q = Quaternion()
    q.z = math.sin(yaw / 2.0)
    q.w = math.cos(yaw / 2.0)
    return q


class RobotState(object):
    def __init__(self):
        self.lock = threading.Lock()
        self.amcl = None
        self.amcl_time = 0.0
        self.odom = None
        self.odom_time = 0.0
        self.car = None
        self.car_time = 0.0
        self.topic_ok = {}

        # 订阅时忽略缺失的类型/话题，保证没有底盘时也能启动对话
        try:
            rospy.Subscriber("/amcl_pose", PoseWithCovarianceStamped,
                             self._amcl_cb, queue_size=1)
            self.topic_ok["amcl"] = True
        except Exception as e:
            log("订阅 /amcl_pose 失败: %s" % e)
        try:
            rospy.Subscriber("/odom", Odometry, self._odom_cb, queue_size=1)
            self.topic_ok["odom"] = True
        except Exception as e:
            log("订阅 /odom 失败: %s" % e)
        if car_data is not None:
            try:
                rospy.Subscriber("/car_data", car_data, self._car_cb,
                                 queue_size=1)
                self.topic_ok["car"] = True
            except Exception as e:
                log("订阅 /car_data 失败: %s" % e)

    def _amcl_cb(self, msg):
        p = msg.pose.pose
        with self.lock:
            self.amcl = self._pose_dict(p.position.x, p.position.y,
                                        p.orientation)
            self.amcl_time = time.time()

    def _odom_cb(self, msg):
        p = msg.pose.pose
        with self.lock:
            self.odom = self._pose_dict(p.position.x, p.position.y,
                                        p.orientation)
            self.odom_time = time.time()

    def _car_cb(self, msg):
        with self.lock:
            self.car = msg
            self.car_time = time.time()

    @staticmethod
    def _pose_dict(x, y, orientation):
        q = orientation
        siny = 2.0 * (q.w * q.z + q.x * q.y)
        cosy = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        return {"x": float(x), "y": float(y),
                "yaw": math.atan2(siny, cosy)}

    def best_pose(self, max_age=10.0):
        now = time.time()
        with self.lock:
            if self.amcl is not None and now - self.amcl_time <= max_age:
                d = dict(self.amcl)
                d["localized"] = True
                d["frame"] = "map"
                return d
            if self.odom is not None and now - self.odom_time <= max_age:
                d = dict(self.odom)
                d["localized"] = False
                d["frame"] = "odom"
                return d
        return None

    def car_status(self):
        with self.lock:
            if self.car is None or time.time() - self.car_time > 10.0:
                return None
            try:
                voltage = float(self.car.power_voltage)
                if voltage > 100:
                    voltage /= 10.0
                temperature = float(self.car.tempareture)
                humidity = float(self.car.humidity)
                return {"voltage": voltage, "temperature": temperature,
                        "humidity": humidity}
            except Exception:
                return None


class Speaker(object):
    def __init__(self, play_device="default", speak=True):
        self.lock = threading.Lock()
        self.speak_enabled = speak
        self.play_device = play_device
        self.tts = None
        if speak:
            try:
                rospy.wait_for_service("tts", timeout=5.0)
                self.tts = rospy.ServiceProxy("tts", ss_server)
                log("语音合成服务 /tts 已连接")
            except Exception as e:
                log("语音合成服务不可用，将只输出文字: %s" % e)

    def say(self, text):
        text = to_unicode(text)
        log(u"[元宝] " + text)
        if not self.speak_enabled or self.tts is None:
            return
        with self.lock:
            try:
                resp = self.tts(to_utf8(text))
                path = resolve_audio_path(to_unicode(resp.voice_file))
                if not path or not os.path.isfile(path):
                    log("合成音频不存在: %s" % path)
                    return
                cmd = ["aplay", "-q"]
                if self.play_device:
                    cmd += ["-D", self.play_device]
                cmd.append(path)
                ret = subprocess.call(cmd)
                if ret != 0 and self.play_device:
                    subprocess.call(["aplay", "-q", path])
            except Exception as e:
                log("语音播放失败: %s" % e)


class Navigator(object):
    def __init__(self, state, speaker, nlg):
        self.state = state
        self.speaker = speaker
        self.nlg = nlg
        self.client = actionlib.SimpleActionClient("move_base",
                                                   MoveBaseAction)
        self.available = False
        self.target = None
        self.cancel_pub = rospy.Publisher("/move_base/cancel", GoalID,
                                          queue_size=1)
        self.refresh()

    def refresh(self):
        try:
            self.available = self.client.wait_for_server(rospy.Duration(1.0))
        except Exception:
            self.available = False
        return self.available

    def is_active(self):
        if self.target is None:
            return False
        try:
            state = self.client.get_state()
            return state in [actionlib.GoalStatus.PENDING,
                             actionlib.GoalStatus.ACTIVE,
                             actionlib.GoalStatus.PREEMPTING]
        except Exception:
            return False

    def _done(self, status, result):
        target = self.target
        self.target = None
        if target is None:
            return
        if status == actionlib.GoalStatus.SUCCEEDED:
            self.speaker.say(self.nlg.nav_arrived(target["name"]))
        elif status in (actionlib.GoalStatus.ABORTED,
                        actionlib.GoalStatus.REJECTED,
                        actionlib.GoalStatus.LOST):
            self.speaker.say(self.nlg.nav_failed(target["name"]))
        elif status in (actionlib.GoalStatus.PREEMPTED,
                        actionlib.GoalStatus.RECALLED):
            pass  # 取消时已经播报

    def go(self, place):
        if not self.refresh():
            return False
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = "map"
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose.position.x = float(place.get("x", 0.0))
        goal.target_pose.pose.position.y = float(place.get("y", 0.0))
        goal.target_pose.pose.orientation = quaternion_from_yaw(
            float(place.get("yaw", 0.0)))
        self.target = place
        self.client.send_goal(goal, done_cb=self._done)
        return True

    def cancel(self):
        cancelled = False
        try:
            if self.is_active():
                self.client.cancel_all_goals()
                cancelled = True
        except Exception:
            pass
        try:
            self.cancel_pub.publish(GoalID())
        except Exception:
            pass
        self.target = None
        return cancelled


class AsrClient(object):
    def __init__(self):
        self.proxy = None
        self._connect()

    def _connect(self):
        try:
            rospy.wait_for_service("aiui", timeout=5.0)
            self.proxy = rospy.ServiceProxy("aiui", aiui_server)
            log("语音识别服务 /aiui 已连接")
            return True
        except Exception as e:
            log("语音识别服务不可用: %s" % e)
            self.proxy = None
            return False

    def recognize(self, wav_path):
        if self.proxy is None and not self._connect():
            return u"", u""
        try:
            resp = self.proxy(to_utf8(os.path.abspath(wav_path)))
            return to_unicode(resp.iat_str), to_unicode(resp.nlp_str)
        except Exception as e:
            log("调用 /aiui 失败: %s" % e)
            self.proxy = None
            return u"", u""


class WakeClient(object):
    """调用机器人已有的 /awake 离线唤醒服务。"""

    def __init__(self):
        self.proxy = None
        self.available = False
        self._connect()

    def _connect(self):
        try:
            rospy.wait_for_service("awake", timeout=5.0)
            self.proxy = rospy.ServiceProxy("awake", AwakeSrv)
            self.available = True
            log("唤醒服务 /awake 已连接")
            return True
        except Exception as e:
            log("唤醒服务不可用，将尝试从识别文本中判断唤醒词: %s" % e)
            self.proxy = None
            self.available = False
            return False

    def detect(self, wav_path):
        if self.proxy is None and not self._connect():
            return None
        try:
            resp = self.proxy(to_utf8(os.path.abspath(wav_path)))
            return bool(resp.awake_flag)
        except Exception as e:
            log("调用 /awake 失败: %s" % e)
            self.proxy = None
            self.available = False
            return None


class DialogNode(object):
    def __init__(self, args):
        self.args = args
        self.nlu = NLU()
        self.nlg = NLG()
        self.state = RobotState()
        self.speaker = Speaker(args.play_device, speak=not args.no_speak)
        self.nav = Navigator(self.state, self.speaker, self.nlg)
        self.asr = AsrClient() if not args.text else None
        self.wake = WakeClient() if not args.text else None
        self.recorder = None
        if not args.text:
            self.recorder = AudioRecorder(device=args.audio_device,
                                          threshold=args.mic_threshold)
        self.control_pub = rospy.Publisher("/cmd_vel", Twist, queue_size=1)
        self.mode = "chat"
        self.last_place = None
        self.awake_until = 0.0
        self.require_wake = (not args.no_wake) and (not args.text)
        self.followup = args.followup
        self.control_stop = threading.Event()
        self.control_thread = None
        self._last_wake_prompt = 0.0
        if not os.path.isdir(TMP_AUDIO):
            os.makedirs(TMP_AUDIO)

    # ---------------- 播报 ----------------
    def say(self, text):
        self.speaker.say(text)

    # ---------------- 唤醒与主处理 ----------------
    def process_text(self, text, aiui_answer=None, from_voice=False,
                     already_awake=False):
        text = normalize(text)
        if not text:
            if from_voice:
                self.say(self.nlg.did_not_hear())
            return None

        wake, rest = self.nlu.split_wake(text)
        now = time.time()
        if wake:
            self.awake_until = now + self.followup
            if not rest:
                self.say(self.nlg.wake_ack())
                return {"intent": "wake_only"}
            text = rest
        elif (self.require_wake and not already_awake and
              now > self.awake_until):
            log(u"[系统] 未检测到唤醒词，忽略: " + text)
            if now - self._last_wake_prompt > 20.0:
                self._last_wake_prompt = now
                self.say(self.nlg.wake_prompt())
            return {"intent": "not_awake"}

        self.awake_until = time.time() + self.followup
        parsed = self.nlu.parse(
            text, mode=self.mode, context={"last_place": self.last_place})
        intent = parsed["intent"]
        log(u"[用户] " + text)
        log(u"[意图] " + intent)
        self._dispatch(parsed, aiui_answer)
        return parsed

    def _dispatch(self, parsed, aiui_answer=None):
        intent = parsed["intent"]
        place = parsed.get("place")

        if intent in ("empty", "wake_only"):
            if intent == "wake_only":
                self.say(self.nlg.wake_ack())
            return

        if intent == "greet":
            self.say(self.nlg.greeting())
        elif intent == "identity":
            self.say(self.nlg.identity())
        elif intent == "capability":
            self.say(self.nlg.capability())
        elif intent == "location_query":
            self._answer_location()
        elif intent == "navigate":
            self._handle_navigate(parsed)
        elif intent == "nav_status":
            self._answer_nav_status()
        elif intent == "cancel_nav":
            self._handle_cancel_nav()
        elif intent == "place_info":
            self._handle_place_info(parsed)
        elif intent == "distance_query":
            self._handle_distance(parsed)
        elif intent == "service_query":
            self.say(self.nlg.service_list(self.nlu.services))
        elif intent == "service_detail":
            if parsed.get("service"):
                self.say(self.nlg.service_detail(parsed["service"]))
            else:
                names = u"、".join(s["name"] for s in self.nlu.services)
                self.say(self.nlg.service_unknown(names))
        elif intent == "mode_switch":
            self.say(self.nlg.mode_prompt())
        elif intent == "mode_set":
            self.mode = parsed.get("mode", "chat")
            self.say(self.nlg.mode_set(self.mode))
        elif intent == "robot_control":
            self._handle_control(parsed.get("command"))
        elif intent == "control_stop":
            self._stop_control()
            self.say(self.nlg.stopped())
        elif intent == "status":
            car = self.state.car_status() or {}
            self.say(self.nlg.status(car.get("voltage"),
                                     car.get("temperature"),
                                     car.get("humidity"), self.mode))
        elif intent == "time":
            self.say(self.nlg.time_now())
        elif intent == "thanks":
            self.say(self.nlg.thanks())
        elif intent == "goodbye":
            self._stop_control()
            self.require_wake = True
            self.awake_until = 0.0
            self.say(self.nlg.goodbye())
        else:
            answer = self._clean_aiui_answer(aiui_answer)
            self.say(self.nlg.fallback(answer))

    @staticmethod
    def _clean_aiui_answer(answer):
        answer = to_unicode(answer).strip()
        if not answer:
            return None
        for bad in (u"没听懂", u"不知道你在说什么", u"无法回答", u"没听清"):
            if bad in answer and len(answer) < 30:
                return None
        return answer

    # ---------------- 位置 ----------------
    def _rank_places(self, pose):
        ranked = []
        for p in self.nlu.positions:
            dx = float(p.get("x", 0.0)) - pose["x"]
            dy = float(p.get("y", 0.0)) - pose["y"]
            ranked.append((math.hypot(dx, dy), p))
        ranked.sort(key=lambda x: x[0])
        return ranked

    def _answer_location(self):
        pose = self.state.best_pose()
        if pose is None:
            self.say(self.nlg.location_unknown())
            return
        if pose.get("localized"):
            ranked = self._rank_places(pose)
            nearest_dist, nearest = ranked[0]
            if nearest_dist <= 1.2:
                self.say(self.nlg.location(True, pose,
                                            near_place=nearest["name"]))
            elif len(ranked) >= 2:
                self.say(self.nlg.location(True, pose,
                                            between=(ranked[0][1]["name"],
                                                     ranked[1][1]["name"])))
            else:
                self.say(self.nlg.location(True, pose))
        else:
            self.say(self.nlg.location(False, pose))

    def _distance_to(self, place):
        pose = self.state.best_pose()
        if pose is None or not pose.get("localized"):
            return None
        dx = float(place.get("x", 0.0)) - pose["x"]
        dy = float(place.get("y", 0.0)) - pose["y"]
        return math.hypot(dx, dy)

    # ---------------- 导航 ----------------
    def _handle_navigate(self, parsed):
        place = parsed.get("place")
        if place is None:
            names = u"、".join(p["name"] for p in self.nlu.positions)
            self.say(self.nlg.nav_unknown(parsed.get("candidate"), names))
            return
        self.last_place = place
        dist = self._distance_to(place)
        if dist is not None and dist < 0.8:
            self.say(self.nlg.already_there(place["name"]))
            return
        if not self.nav.go(place):
            self.say(self.nlg.nav_unavailable(place["name"]))
            return
        self.say(self.nlg.navigate_ack(place["name"]))

    def _answer_nav_status(self):
        if self.nav.is_active() and self.nav.target:
            self.say(self.nlg.nav_status(self.nav.target["name"], True))
        else:
            self.say(self.nlg.nav_status(active=False))

    def _handle_cancel_nav(self):
        if self.nav.cancel():
            self.say(self.nlg.nav_cancelled())
        else:
            self.say(self.nlg.nav_none_cancel())

    def _handle_place_info(self, parsed):
        place = parsed.get("place")
        if place is None:
            self.say(self.nlg.fallback())
            return
        self.last_place = place
        self.say(self.nlg.place_info(place, self._distance_to(place)))

    def _handle_distance(self, parsed):
        place = parsed.get("place") or self.last_place
        if place is None:
            self.say(self.nlg.nav_unknown(None,
                                          u"、".join(p["name"] for p in
                                                    self.nlu.positions)))
            return
        self.last_place = place
        self.say(self.nlg.distance(place["name"], self._distance_to(place)))

    # ---------------- 底盘控制 ----------------
    def _handle_control(self, command):
        if not command:
            return
        if self.nav.is_active():
            self.say(self.nlg.nav_control_warning())
            return
        self._stop_control()
        self.control_stop.clear()
        self.control_thread = threading.Thread(
            target=self._control_loop, args=(command,))
        self.control_thread.daemon = True
        self.control_thread.start()
        self.say(self.nlg.control_ack(command))

    def _control_loop(self, command):
        duration = 1.0
        linear = 0.0
        angular = 0.0
        if command == u"前进":
            linear = 0.2
            duration = 2.0
        elif command == u"后退":
            linear = -0.15
            duration = 2.0
        elif command == u"左转":
            angular = 0.6
            duration = 1.0
        elif command == u"右转":
            angular = -0.6
            duration = 1.0
        rate = rospy.Rate(10)
        start = time.time()
        while not rospy.is_shutdown() and not self.control_stop.is_set():
            if time.time() - start > duration:
                break
            twist = Twist()
            twist.linear.x = linear
            twist.angular.z = angular
            self.control_pub.publish(twist)
            try:
                rate.sleep()
            except rospy.ROSInterruptException:
                break
        self.control_pub.publish(Twist())

    def _stop_control(self):
        self.control_stop.set()
        self.control_pub.publish(Twist())

    # ---------------- 主循环 ----------------
    def _check_wake_for_audio(self, wav_path):
        """返回 (是否允许继续, 是否已由 /awake 确认唤醒)。"""
        if not self.require_wake or time.time() <= self.awake_until:
            return True, False
        if self.wake is not None and self.wake.available:
            result = self.wake.detect(wav_path)
            if result is True:
                self.awake_until = time.time() + self.followup
                log("[系统] 唤醒成功")
                return True, True
            if result is False:
                return False, False
        # 唤醒服务不可用时，交给识别文本判断
        return True, False

    def _prompt_wake_if_needed(self):
        now = time.time()
        if now - self._last_wake_prompt > 20.0:
            self._last_wake_prompt = now
            self.say(self.nlg.wake_prompt())

    def run_voice(self):
        if self.args.audio_file:
            self._process_audio_file(self.args.audio_file)
            return
        log("语音对话已启动，请先说“元宝”唤醒我。按 Ctrl+C 退出。")
        if not self.args.no_intro:
            self.say(self.nlg.welcome_intro())
        while not rospy.is_shutdown():
            log("等待语音 ...")
            wav = os.path.join(TMP_AUDIO,
                               "input_%s.wav" % time.strftime("%H%M%S"))
            try:
                got = self.recorder.record(wav, max_seconds=10.0,
                                           silence_seconds=0.8,
                                           should_stop=rospy.is_shutdown)
            except KeyboardInterrupt:
                break
            except Exception as e:
                log("录音失败: %s，2 秒后重试" % e)
                time.sleep(2.0)
                continue
            if not got:
                time.sleep(0.3)
                continue
            log("录音完成: %s" % wav)
            allowed, already_awake = self._check_wake_for_audio(wav)
            if not allowed:
                log("[系统] 唤醒词未命中，忽略这段语音")
                self._prompt_wake_if_needed()
                continue
            text, answer = self.asr.recognize(wav)
            log(u"[识别] " + text)
            if not text.strip():
                self.say(self.nlg.did_not_hear())
                continue
            self.process_text(text, answer, from_voice=True,
                              already_awake=already_awake)

    def _process_audio_file(self, path):
        allowed, already_awake = self._check_wake_for_audio(path)
        if not allowed:
            log("[系统] 这段音频没有检测到唤醒词；可加 --no-wake 直接测试")
            self._prompt_wake_if_needed()
            return
        text, answer = self.asr.recognize(path)
        log(u"[识别] " + text)
        if not text.strip():
            self.say(self.nlg.did_not_hear())
            return
        self.process_text(text, answer, from_voice=True,
                          already_awake=already_awake)

    def run_text(self):
        log("键盘对话模式，输入 q 退出。")
        while not rospy.is_shutdown():
            try:
                line = raw_input(b"you> ")
            except (EOFError, KeyboardInterrupt):
                break
            line = to_unicode(line).strip()
            if line.lower() in ("q", "quit", "exit", "退出"):
                break
            if not line:
                continue
            self.process_text(line, aiui_answer=None, from_voice=False)


def parse_args():
    argv = rospy.myargv(argv=sys.argv)[1:] if "rospy" in sys.modules else \
        sys.argv[1:]
    parser = argparse.ArgumentParser(description="元宝语音对话系统")
    parser.add_argument("--text", action="store_true", help="键盘输入测试")
    parser.add_argument("--no-speak", action="store_true", help="不调用 TTS/不播放")
    parser.add_argument("--no-wake", action="store_true", help="不需要唤醒词")
    parser.add_argument("--no-intro", action="store_true", help="不播放开场白")
    parser.add_argument("--followup", type=float, default=15.0,
                        help="唤醒后免唤醒追问时间(秒)")
    parser.add_argument("--audio-device", default="default",
                        help="arecord 设备, 默认 default")
    parser.add_argument("--play-device", default="default",
                        help="aplay 设备, 默认 default")
    parser.add_argument("--mic-threshold", type=float, default=None,
                        help="固定麦克风能量阈值, 默认自动校准")
    parser.add_argument("--audio-file", default="",
                        help="直接处理一个 wav 文件后退出")
    parser.add_argument("--once", default="",
                        help="离线解析一句文本(不启动 ROS 服务)")
    return parser.parse_args(argv)


def offline_once(text):
    nlu = NLU()
    nlg = NLG(seed=1)
    wake, rest = nlu.split_wake(text)
    parsed = nlu.parse(rest if wake else text)
    log(u"识别文本: " + text)
    log(u"命中意图: " + parsed["intent"])
    if parsed.get("place"):
        log(u"地点: " + parsed["place"]["name"])
    if parsed.get("service"):
        log(u"服务: " + parsed["service"]["name"])
    if parsed["intent"] == "navigate" and parsed.get("place"):
        reply = nlg.navigate_ack(parsed["place"]["name"])
    elif parsed.get("service"):
        reply = nlg.service_detail(parsed["service"])
    else:
        reply = nlg.fallback()
    log(u"示例回复: " + reply)
    return 0


def main():
    args = parse_args()
    args.once = to_unicode(args.once)
    args.audio_file = to_unicode(args.audio_file)
    args.audio_device = to_unicode(args.audio_device)
    args.play_device = to_unicode(args.play_device)
    if args.once:
        return offline_once(args.once)

    rospy.init_node("voice_dialog", anonymous=False)
    node = DialogNode(args)
    try:
        if args.text:
            node.run_text()
        else:
            node.run_voice()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node._stop_control()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
