#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
中文自然语言生成（NLG）模块
- 根据意图、地点、服务、机器人状态生成通顺自然的中文回复
- 同一意图准备多种说法，避免每次回答都一样
"""
from __future__ import unicode_literals, print_function

import random
import time

WEEKDAYS = [u"星期一", u"星期二", u"星期三", u"星期四", u"星期五",
            u"星期六", u"星期日"]


class NLG(object):
    def __init__(self, seed=None):
        self.random = random.Random(seed)

    def pick(self, *choices):
        return self.random.choice(choices)

    def greeting(self):
        hour = time.localtime().tm_hour
        if 5 <= hour < 11:
            period = u"早上好"
        elif 11 <= hour < 14:
            period = u"中午好"
        elif 14 <= hour < 18:
            period = u"下午好"
        else:
            period = u"晚上好"
        return self.pick(
            u"{period}，我是服务机器人元宝。很高兴见到您，有什么可以帮您？".format(period=period),
            u"{period}呀，我是元宝。您可以直接告诉我想去哪里，或者想了解什么服务。".format(period=period),
            u"{period}，元宝在呢。需要我带路、介绍服务，还是陪您聊一会儿？".format(period=period),
        )

    def wake_ack(self):
        return self.pick(
            u"我在呢，请讲。",
            u"哎，我听着呢，您说。",
            u"元宝在，您想做什么？",
        )

    def identity(self):
        return self.pick(
            u"我叫元宝，是实验室里的服务机器人。我可以陪您聊天、回答位置问题、带您去指定地点，也可以介绍我的服务项目。",
            u"我是元宝，一台会说话、会带路的服务机器人。您可以把问题交给我，我会尽量帮您办好。",
        )

    def capability(self):
        return self.pick(
            u"我可以帮您查询当前位置、导航到前门、后门、洗手台等地点，介绍服务项目，也能陪您聊天。您想先试试哪一项？",
            u"我目前会做几件事：告诉您我在哪里、带您去地图上的地点、介绍我的服务，还能和您聊聊天。需要我为您做什么？",
        )

    def location(self, localized, pose, near_place=None, between=None):
        if pose is None:
            return self.pick(
                u"我暂时读不到自己的位置。可能是导航或底盘还没有启动，您可以先检查一下定位系统。",
                u"不好意思，我现在没有位置数据。等导航定位启动以后，我就能告诉您具体在哪里了。",
            )
        x, y = pose.get("x", 0.0), pose.get("y", 0.0)
        if near_place is not None:
            return self.pick(
                u"我现在在{near}附近，地图坐标大约是 x={x:.1f}，y={y:.1f}。".format(
                    near=near_place, x=x, y=y),
                u"我就在{near}这一带。需要我带您去别的地方吗？".format(near=near_place),
            )
        if between:
            return u"我现在位于{a}和{b}之间，地图坐标大约是 x={x:.1f}，y={y:.1f}。".format(
                a=between[0], b=between[1], x=x, y=y)
        if not localized:
            return u"导航定位还没有启动，我只能报告里程计位置：x={x:.1f}，y={y:.1f}。等定位启动后，我就能说出具体区域了。".format(
                x=x, y=y)
        return u"我现在的位置大约是 x={x:.1f}，y={y:.1f}。".format(x=x, y=y)

    def location_unknown(self):
        return self.pick(
            u"我还没有收到定位数据，暂时不知道自己在哪里。请先启动导航定位，我再帮您查询。",
            u"现在还没有地图定位信息，所以我只能等定位系统启动后再回答您。",
        )

    def navigate_ack(self, place_name):
        return self.pick(
            u"好的，正在为您规划前往{place}的路线。请跟紧我，路上注意安全。".format(place=place_name),
            u"没问题，我们这就出发去{place}。请跟我来。".format(place=place_name),
            u"好的，目标{place}，已经开始导航。请小心脚下。".format(place=place_name),
        )

    def already_there(self, place_name):
        return self.pick(
            u"您现在已经在{place}附近了，还需要我带您去别的地方吗？".format(place=place_name),
            u"我们就在{place}旁边，不用再走啦。您还想去哪里？".format(place=place_name),
        )

    def nav_unavailable(self, place_name):
        return self.pick(
            u"我知道{place}的位置，但导航系统还没有启动。请先启动导航，我就能带您过去。".format(place=place_name),
            u"{place}的位置我已经记下了，不过现在导航功能没有连接上。等导航启动后，我马上带您去。".format(place=place_name),
        )

    def nav_unknown(self, candidate, names):
        if candidate:
            return u"我还不认识“{cand}”这个地方。我目前能去的有：{names}。您想改去哪里？".format(
                cand=candidate, names=names)
        return u"我还不确定您想去哪里。我目前能去的有：{names}。您可以再说一次地点名。".format(
            names=names)

    def nav_arrived(self, place_name):
        return self.pick(
            u"我们到{place}了，请小心。还需要我为您做什么吗？".format(place=place_name),
            u"{place}到了。如果还需要去别的地方，随时告诉我。".format(place=place_name),
        )

    def nav_failed(self, place_name):
        return self.pick(
            u"抱歉，前往{place}的导航没有成功。可能是路线被挡住了，您可以让我再试一次。".format(place=place_name),
            u"不好意思，这次没能到达{place}。您可以检查一下前方通道，或者换一个目的地。".format(place=place_name),
        )

    def nav_cancelled(self):
        return self.pick(
            u"好的，已经取消导航，我停下来了。",
            u"导航已取消。需要去别的地方再叫我。",
        )

    def nav_status(self, target=None, active=False):
        if active and target:
            return self.pick(
                u"我正在前往{place}，请稍等。".format(place=target),
                u"现在还在去{place}的路上，快到了。".format(place=target),
            )
        return self.pick(
            u"当前没有正在进行的导航任务。您想去哪里，我可以带您过去。",
            u"我现在没有在导航。告诉我目的地，我就出发。",
        )

    def nav_none_cancel(self):
        return u"当前没有正在进行的导航，不需要取消。需要我带您去哪里吗？"

    def distance(self, place_name, meters=None, seconds=None):
        if meters is None:
            return u"我现在还没有定位，暂时算不出到{place}的距离。".format(place=place_name)
        if seconds is None:
            seconds = max(1, int(meters / 0.3))
        return self.pick(
            u"{place}离这里大约 {meters:.1f} 米，走过去大概需要 {seconds} 秒。".format(
                place=place_name, meters=meters, seconds=seconds),
            u"从这里到{place}差不多 {meters:.1f} 米，不远。需要我现在带您过去吗？".format(
                place=place_name, meters=meters),
        )

    def place_info(self, place, meters=None):
        base = place.get("description") or u"这里是{place}。".format(place=place["name"])
        if meters is not None:
            base += u"它离我现在大约 {meters:.1f} 米。".format(meters=meters)
        return base + self.pick(
            u"需要我带您过去看看吗？",
            u"如果您想去，我可以现在带路。",
            u"想过去的话，跟我说一声就行。",
        )

    def service_list(self, services):
        names = u"、".join(s["name"] for s in services)
        return self.pick(
            u"我目前可以提供{names}等服务。您想了解哪一项？".format(names=names),
            u"我能提供的服务有：{names}。您对哪一项感兴趣？".format(names=names),
        )

    def service_detail(self, service):
        text = u"{name}：{desc}".format(name=service["name"],
                                       desc=service.get("description", u""))
        price = service.get("price")
        if price:
            text += u" 收费情况是：{price}。".format(price=price)
        usage = service.get("usage")
        if usage:
            text += u" 使用方法是：{usage}".format(usage=usage)
        return text

    def service_unknown(self, names):
        return u"我暂时没有这项服务。我目前能提供的是：{names}。您可以换个说法再问我。".format(
            names=names)

    def mode_prompt(self):
        return self.pick(
            u"好的，请说要进入哪种模式：闲聊模式、控制模式，还是导航模式？",
            u"没问题，您想切换到闲聊模式、控制模式，还是导航模式？",
        )

    def mode_set(self, mode):
        if mode == u"control":
            return u"已切换到控制模式。您可以说前进、后退、左转、右转或者停下。"
        if mode == u"navigation":
            return u"已切换到导航模式。您直接说出地点名，我就带您过去，比如前门、后门或者洗手台。"
        return u"已切换到闲聊模式。有什么想聊的，或者需要我帮忙的，直接说就好。"

    def control_ack(self, command):
        return self.pick(
            u"好的，{cmd}。".format(cmd=command),
            u"收到，正在{cmd}。".format(cmd=command),
            u"明白，{cmd}。".format(cmd=command),
        )

    def stopped(self):
        return self.pick(
            u"好的，我已经停下来了。",
            u"停好了。还需要我做什么？",
        )

    def nav_control_warning(self):
        return u"我现在正在导航中，手动控制可能会和导航冲突。请您先说“取消导航”，再控制我移动。"

    def status(self, voltage=None, temperature=None, humidity=None, mode=u"chat"):
        parts = []
        if voltage is not None:
            parts.append(u"电池电压大约 {v:.1f} 伏".format(v=voltage))
        if temperature is not None and temperature > -50:
            parts.append(u"环境温度 {t:.1f} 摄氏度".format(t=temperature))
        if humidity is not None and 0 <= humidity <= 100:
            parts.append(u"湿度 {h:.0f}%".format(h=humidity))
        mode_names = {u"chat": u"闲聊模式", u"control": u"控制模式",
                      u"navigation": u"导航模式"}
        parts.append(u"当前处于{mode}".format(mode=mode_names.get(mode, u"闲聊模式")))
        if not parts:
            return u"我的语音和对话程序运行正常。底盘状态还没有上报，暂时读不到电量。"
        return u"我现在的状态是：" + u"，".join(parts) + u"。一切正常。"

    def time_now(self):
        now = time.localtime()
        date = u"{y}年{m}月{d}日".format(y=now.tm_year, m=now.tm_mon,
                                        d=now.tm_mday)
        return u"现在是{date}，{week}，{h:02d}点{m:02d}分。".format(
            date=date, week=WEEKDAYS[now.tm_wday], h=now.tm_hour,
            m=now.tm_min)

    def thanks(self):
        return self.pick(
            u"不客气，能帮到您我很开心。",
            u"不用谢，这是我应该做的。还有别的需要吗？",
        )

    def goodbye(self):
        return self.pick(
            u"好的，我先休息了。需要我的时候，再叫我元宝就行。",
            u"再见，祝您一切顺利。记得叫我元宝，我随时回来。",
        )

    def did_not_hear(self):
        return self.pick(
            u"不好意思，我没有听清，您可以再说一遍吗？",
            u"刚才有点吵，我没听清楚，麻烦您再说一次。",
        )

    def wake_prompt(self):
        return self.pick(
            u"请先说“元宝”唤醒我，然后再告诉我您的需求。",
            u"我还在待机呢，叫一声“元宝”就可以唤醒我。",
        )

    def welcome_intro(self):
        return (u"您好，我是服务机器人元宝。您可以说“元宝”，唤醒我之后，"
                u"再告诉我您想去哪里，或者想了解什么服务。")

    def fallback(self, aiui_answer=None):
        if aiui_answer:
            return aiui_answer
        return self.pick(
            u"这个问题我还在学习中。您可以问我当前位置、让我带您去某个地点，或者了解我的服务项目。",
            u"我暂时还回答不好这个问题。不过我可以帮您查位置、做导航，也可以介绍服务，您想试试吗？",
        )
