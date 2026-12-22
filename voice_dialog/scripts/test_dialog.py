#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""离线测试 NLU/NLG，不需要 ROS 和麦克风。运行: python test_dialog.py"""
from __future__ import unicode_literals, print_function

import sys

from dialog_nlu import NLU
from dialog_nlg import NLG


def out(*args):
    parts = []
    for arg in args:
        if isinstance(arg, bytes):
            parts.append(arg)
        elif isinstance(arg, unicode):
            parts.append(arg.encode("utf-8"))
        else:
            parts.append(str(arg))
    sys.stdout.write(b" ".join(parts) + b"\n")


CASES = [
    # (输入, 上下文, 期望意图, 期望地点/服务)
    ("元宝，导航到前门", {}, "navigate", "前门"),
    ("带我去洗手间", {}, "navigate", "洗手台"),
    ("请带我到后门", {}, "navigate", "后门"),
    ("前门怎么走", {}, "navigate", "前门"),
    ("去火星", {}, "navigate", None),
    ("你现在在哪里", {}, "location_query", None),
    ("当前位置", {}, "location_query", None),
    ("这是哪里", {}, "location_query", None),
    ("有什么服务", {}, "service_query", None),
    ("介绍一下人脸识别", {}, "service_detail", "人脸识别"),
    ("导览讲解收费吗", {}, "service_detail", "导览讲解"),
    ("前门在哪", {}, "place_info", "前门"),
    ("后门呢", {"last_place": "前门"}, "distance_query", "后门"),
    ("带我去那里", {"last_place": "后门"}, "navigate", "后门"),
    ("切换模式", {}, "mode_switch", None),
    ("进入导航模式", {}, "mode_set", None),
    ("闲聊模式", {}, "mode_set", None),
    ("前进", {}, "robot_control", None),
    ("停下", {}, "control_stop", None),
    ("取消导航", {}, "cancel_nav", None),
    ("现在几点", {}, "time", None),
    ("电量还有多少", {}, "status", None),
    ("谢谢", {}, "thanks", None),
    ("你好", {}, "greet", None),
    ("你是谁", {}, "identity", None),
    ("你能做什么", {}, "capability", None),
    ("你好呀", {}, "greet", None),
    ("今天天气怎么样", {}, "chat", None),
]


def main():
    nlu = NLU()
    nlg = NLG(seed=7)
    failed = 0
    out("地点库: %s" % "、".join(p["name"] for p in nlu.positions))
    out("服务库: %s" % "、".join(s["name"] for s in nlu.services))
    out("-" * 60)
    for text, ctx, expected, entity in CASES:
        result = nlu.parse(text, mode=ctx.get("mode", "chat"), context=ctx)
        ok = result["intent"] == expected
        actual_entity = None
        if result.get("place"):
            actual_entity = result["place"]["name"]
        elif result.get("service"):
            actual_entity = result["service"]["name"]
        if entity is not None and actual_entity != entity:
            ok = False
        failed += 0 if ok else 1
        out("%s  %-26s -> %-14s %s" % (
            "OK " if ok else "FAIL", text, result["intent"],
            actual_entity or result.get("candidate") or ""))
        if not ok:
            out("      期望: %s / %s, 实际: %s / %s" % (
                expected, entity, result["intent"], actual_entity))

    out("-" * 60)
    out("示例回复:")
    out("  问候:", nlg.greeting())
    out("  导航:", nlg.navigate_ack("前门"))
    out("  服务:", nlg.service_list(nlu.services))
    out("  闲聊兜底:", nlg.fallback())
    out("-" * 60)
    out("通过 %d/%d" % (len(CASES) - failed, len(CASES)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
