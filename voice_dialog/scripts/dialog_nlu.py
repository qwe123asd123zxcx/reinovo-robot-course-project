#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
中文指令理解（NLU）模块
- 规则 + 同义词 + 上下文（last_place、当前模式）
- 输入输出统一使用 unicode，方便 Python2/Python3
- 不依赖 ROS，可单独测试
"""
from __future__ import unicode_literals, print_function

import os
import re
import difflib
import io

try:
    import yaml
except ImportError:
    yaml = None

_FILE = os.path.abspath(__file__)
if isinstance(_FILE, bytes):
    _FILE = _FILE.decode("utf-8")
BASE_DIR = os.path.dirname(os.path.dirname(_FILE))
CONFIG_DIR = os.path.join(BASE_DIR, "config")

PUNCTUATION = u"，。！？、；：,.!?;: \t\r\n“”‘’\"'（）()【】[]"
try:
    text_type = unicode
except NameError:
    text_type = str
STOP_WORDS = [u"停", u"停下", u"停止", u"别动", u"不要动", u"停一下"]
CONTROL_WORDS = [
    (u"前进", [u"前进", u"向前", u"往前走", u"往前", u"向前走"]),
    (u"后退", [u"后退", u"向后", u"往后退", u"往后", u"向后退"]),
    (u"左转", [u"左转", u"向左转", u"往左转", u"往左"]),
    (u"右转", [u"右转", u"向右转", u"往右转", u"往右"]),
]
NAV_VERBS = [u"导航到", u"导航去", u"带我去", u"领我去", u"前往",
             u"怎么走", u"怎么去", u"如何去", u"去", u"到"]
INFO_WORDS = [u"在哪", u"在哪里", u"在哪儿", u"介绍", u"是什么", u"有什么",
              u"远吗", u"多远", u"怎么走", u"怎么去", u"如何走"]
LOCATION_WORDS = [u"你在哪", u"你现在在哪", u"你当前在哪", u"当前位置",
                  u"现在位置", u"你的位置", u"这是哪里", u"这是哪儿",
                  u"我在哪", u"在什么地方", u"定位", u"你现在在哪里"]
TIME_WORDS = [u"几点", u"时间", u"日期", u"几号", u"星期几", u"礼拜几",
              u"今天几", u"现在几"]
STATUS_WORDS = [u"电量", u"电池", u"电压", u"状态", u"还好吗", u"累不累",
                u"温度", u"湿度", u"你怎么样", u"身体"]
THANKS_WORDS = [u"谢谢", u"感谢", u"辛苦了", u"多谢"]
GOODBYE_WORDS = [u"再见", u"拜拜", u"休息", u"休眠", u"睡吧", u"退下", u"结束"]
CAPABILITY_WORDS = [u"能做什么", u"会做什么", u"有什么功能", u"能干嘛",
                    u"会什么", u"帮助", u"怎么用", u"能帮我", u"你会什么"]
SERVICE_QUERY_WORDS = [u"服务项目", u"有什么服务", u"哪些服务", u"能提供什么",
                       u"可以提供什么", u"有什么可以", u"收费", u"价格",
                       u"业务", u"服务"]
SERVICE_INFO_WORDS = [u"介绍", u"是什么", u"怎么用", u"多少钱", u"价格",
                      u"收费", u"免费", u"详情", u"有什么", u"说明"]


def _utf8(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    return value


def load_yaml(name):
    path = os.path.join(CONFIG_DIR, name)
    if yaml is None:
        raise RuntimeError("需要安装 PyYAML: sudo apt-get install python-yaml")
    with io.open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_positions():
    data = load_yaml("positions.yaml")
    positions = data.get("positions", []) or []
    for p in positions:
        p["name"] = _utf8(p.get("name", u""))
        p["description"] = _utf8(p.get("description", u""))
        p["aliases"] = [_utf8(a) for a in (p.get("aliases") or [])]
        if p["name"] and p["name"] not in p["aliases"]:
            p["aliases"].insert(0, p["name"])
    return positions


def load_services():
    data = load_yaml("services.yaml")
    services = data.get("services", []) or []
    for s in services:
        s["name"] = _utf8(s.get("name", u""))
        s["description"] = _utf8(s.get("description", u""))
        s["price"] = _utf8(s.get("price", u"免费"))
        s["usage"] = _utf8(s.get("usage", u""))
        s["aliases"] = [_utf8(a) for a in (s.get("aliases") or [])]
        if s["name"] and s["name"] not in s["aliases"]:
            s["aliases"].insert(0, s["name"])
    return services


def normalize(text):
    text = _utf8(text or u"").strip()
    for ch in PUNCTUATION:
        text = text.replace(ch, u" ")
    text = re.sub(u"\\s+", u" ", text).strip()
    return text


def has_wake(text, wake_words):
    norm = normalize(text)
    for word in sorted(wake_words, key=len, reverse=True):
        if word and word in norm:
            rest = norm.replace(word, u" ", 1)
            return True, normalize(rest)
    return False, norm


class NLU(object):
    def __init__(self, positions=None, services=None, wake_words=None):
        self.positions = positions if positions is not None else load_positions()
        self.services = services if services is not None else load_services()
        self.wake_words = wake_words or [u"元宝", u"小元", u"元宝元宝"]

        self.position_aliases = []
        for pos in self.positions:
            for alias in pos.get("aliases", []):
                if alias:
                    self.position_aliases.append((alias, pos))
        self.position_aliases.sort(key=lambda x: len(x[0]), reverse=True)

        self.service_aliases = []
        for svc in self.services:
            for alias in svc.get("aliases", []):
                if alias:
                    self.service_aliases.append((alias, svc))
        self.service_aliases.sort(key=lambda x: len(x[0]), reverse=True)

    def split_wake(self, text):
        return has_wake(text, self.wake_words)

    def find_position(self, text):
        for alias, pos in self.position_aliases:
            if alias in text:
                return pos, alias
        return None, None

    def find_position_by_name(self, name):
        if isinstance(name, (text_type, bytes)):
            name = _utf8(name)
            for p in self.positions:
                if p.get("name") == name:
                    return p
            for alias, p in self.position_aliases:
                if alias == name:
                    return p
        return None

    def find_service(self, text):
        for alias, svc in self.service_aliases:
            if alias in text:
                return svc, alias
        # 允许轻微口误，例如“人脸识別”
        best = None
        best_score = 0.0
        for alias, svc in self.service_aliases:
            if len(alias) < 2:
                continue
            score = difflib.SequenceMatcher(None, alias, text).ratio()
            if score > best_score:
                best, best_score = svc, score
        if best is not None and best_score >= 0.72:
            return best, None
        return None, None

    def _result(self, intent, text, place=None, service=None, candidate=None,
                extra=None):
        result = {
            "intent": intent,
            "raw": text,
            "place": place,
            "service": service,
            "candidate": candidate,
        }
        if extra:
            result.update(extra)
        return result

    def parse(self, text, mode=u"chat", context=None):
        context = context or {}
        norm = normalize(text)
        if not norm:
            return self._result("empty", norm)

        wake, rest = self.split_wake(norm)
        if wake:
            norm = rest
            if not norm:
                return self._result("wake_only", u"")
        if not norm:
            return self._result("wake_only", u"")

        last_place = context.get("last_place")
        if isinstance(last_place, (text_type, bytes)):
            last_place = self.find_position_by_name(last_place)
        place, alias = self.find_position(norm)

        # ---- 导航状态 / 取消 ----
        if any(k in norm for k in [u"到了吗", u"到了没有", u"还有多久",
                                   u"还有多远", u"导航状态", u"快到了吗"]):
            return self._result("nav_status", norm, place=place)

        if any(k in norm for k in [u"取消导航", u"停止导航", u"别导航了",
                                   u"不去了", u"取消"]):
            if u"取消" in norm or u"导航" in norm:
                return self._result("cancel_nav", norm)

        # ---- 模式切换 ----
        if any(k in norm for k in [u"切换模式", u"换模式", u"模式选择",
                                   u"选择模式"]):
            return self._result("mode_switch", norm)
        if u"闲聊模式" in norm or u"聊天模式" in norm:
            return self._result("mode_set", norm, extra={"mode": u"chat"})
        if u"控制模式" in norm:
            return self._result("mode_set", norm, extra={"mode": u"control"})
        if u"导航模式" in norm:
            return self._result("mode_set", norm, extra={"mode": u"navigation"})

        # ---- 休眠 / 告别 ----
        if any(k in norm for k in GOODBYE_WORDS):
            return self._result("goodbye", norm)

        # ---- 底盘控制 ----
        for command, words in CONTROL_WORDS:
            if any(w in norm for w in words):
                return self._result("robot_control", norm,
                                    extra={"command": command})
        if any(w == norm or w in norm for w in STOP_WORDS):
            return self._result("control_stop", norm)

        # ---- 服务详情 / 地点详情 ----
        service, svc_alias = self.find_service(norm)
        if service is not None:
            if any(w in norm for w in SERVICE_INFO_WORDS) or norm == service["name"]:
                return self._result("service_detail", norm, service=service)

        if place is not None:
            if any(w in norm for w in [u"远吗", u"多远", u"还有多远"]):
                return self._result("distance_query", norm, place=place)
            if any(w in norm for w in [u"怎么走", u"怎么去", u"如何去"]):
                return self._result("navigate", norm, place=place)
            if any(w in norm for w in [u"在哪", u"在哪里", u"在哪儿", u"介绍",
                                       u"是什么", u"有什么"]):
                return self._result("place_info", norm, place=place)
            if u"呢" in norm and len(norm) <= len(place["name"]) + 2:
                return self._result("distance_query", norm, place=place)
            if mode == u"navigation":
                return self._result("navigate", norm, place=place)
            if not any(v in norm for v in NAV_VERBS):
                return self._result("place_info", norm, place=place)

        # ---- 机器人当前位置 ----
        if any(w in norm for w in LOCATION_WORDS):
            return self._result("location_query", norm)

        # ---- 导航 / 地点 ----
        if any(v in norm for v in NAV_VERBS) or mode == u"navigation":
            if place is not None:
                return self._result("navigate", norm, place=place)
            if any(w in norm for w in [u"那里", u"刚才", u"那儿"]):
                if last_place is not None:
                    return self._result("navigate", norm, place=last_place)
            candidate = None
            m = re.search(u"(?:导航到|导航去|带我去|领我去|前往|去|到)"
                          u"([\\u4e00-\\u9fa5A-Za-z0-9]{1,12})", norm)
            if m:
                candidate = m.group(1)
                for suffix in [u"吧", u"呢", u"啊", u"了", u"可以吗", u"好吗"]:
                    if candidate.endswith(suffix):
                        candidate = candidate[:-len(suffix)]
            return self._result("navigate", norm, candidate=candidate)

        # ---- 服务项目 ----
        if any(w in norm for w in SERVICE_QUERY_WORDS):
            return self._result("service_query", norm)

        # ---- 自我介绍 / 能力 ----
        if any(w in norm for w in [u"你是谁", u"你叫什么", u"你的名字",
                                   u"介绍一下你", u"你是什么机器人"]):
            return self._result("identity", norm)
        if any(w in norm for w in CAPABILITY_WORDS):
            return self._result("capability", norm)

        # ---- 时间 / 状态 / 感谢 / 问候 ----
        if any(w in norm for w in TIME_WORDS):
            return self._result("time", norm)
        if any(w in norm for w in STATUS_WORDS):
            return self._result("status", norm)
        if any(w in norm for w in THANKS_WORDS):
            return self._result("thanks", norm)
        if any(w in norm for w in [u"你好", u"您好", u"哈喽", u"嗨",
                                   u"在吗", u"早上好", u"下午好", u"晚上好"]):
            return self._result("greet", norm)

        # ---- 口语里只说了地点名 ----
        if place is not None:
            return self._result("place_info", norm, place=place)

        # ---- 距离追问 ----
        if any(w in norm for w in [u"远吗", u"多远", u"还有多远"]):
            return self._result("distance_query", norm, place=last_place)

        # ---- 开放闲聊 ----
        return self._result("chat", norm)


def make_nlu():
    return NLU()
