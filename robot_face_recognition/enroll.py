#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
录入人脸: 调用摄像头, 自动采集某个人的多张人脸照片, 保存到 face_data/姓名/

用法:
    python enroll.py zhangsan              # 有桌面: 弹窗采集, 按 q 提前结束
    python enroll.py zhangsan --count 30   # 采集 30 张
    python enroll.py zhangsan --display :0 # 强制在机器人本机屏幕弹窗
    python enroll.py zhangsan --auto       # 无桌面/SSH: 自动采集, 不弹窗
"""
from __future__ import print_function

import os
import re
import sys
import time
import argparse

import robot_face as rf  # 先导入, 确保使用 ROS OpenCV 3.3
import cv2

WINDOW_TITLE = "Enroll - press q to stop"


def log(msg):
    print(msg)
    sys.stdout.flush()


def parse_args():
    parser = argparse.ArgumentParser(description="录入人脸照片")
    parser.add_argument("name", help="姓名/标签, 建议用英文或拼音, 如 zhangsan")
    parser.add_argument("--count", type=int, default=30, help="采集张数, 默认 30")
    parser.add_argument("--camera", type=int, default=rf.DEFAULT_CAMERA,
                        help="摄像头编号, 默认 0")
    parser.add_argument("--interval", type=float, default=0.3,
                        help="采集间隔秒, 默认 0.3")
    parser.add_argument("--display", default="",
                        help="指定显示, 机器人本机屏幕用 :0")
    parser.add_argument("--auto", action="store_true",
                        help="自动采集, 不显示窗口 (SSH/无桌面时使用)")
    return parser.parse_args()


def valid_name(name):
    return re.match(r"^[A-Za-z][A-Za-z0-9_\-]{0,19}$", name) is not None


def main():
    args = parse_args()
    if not valid_name(args.name):
        log("姓名只能由字母/数字/下划线/横线组成, 且以字母开头, 如 zhangsan")
        return 1
    args.count = max(5, args.count)

    rf.ensure_dirs()
    person_dir = os.path.join(rf.DATA_DIR, args.name)
    if not os.path.isdir(person_dir):
        os.makedirs(person_dir)
    start_index = len([f for f in os.listdir(person_dir)
                       if f.lower().endswith(".jpg")]) + 1

    show = not args.auto
    if show:
        show = rf.ensure_display(args.display)
        if show:
            log("窗口模式, DISPLAY=%s" % os.environ.get("DISPLAY"))
        else:
            log("未找到图形显示, 使用无窗口模式, 照片会自动保存")
    else:
        log("无窗口模式")

    cascade = rf.load_cascade()
    cap = rf.open_camera(args.camera)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    log("摄像头已打开: /dev/video%d  %dx%d" % (args.camera, width, height))
    log("开始采集 '%s' 的人脸 (%d 张), 请正对摄像头 ..." % (args.name, args.count))

    window_ready = False
    if show:
        try:
            cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_AUTOSIZE)
            cv2.moveWindow(WINDOW_TITLE, 30, 30)
        except cv2.error as e:
            log("创建窗口失败: %s, 转为无窗口模式" % e)
            show = False

    saved = 0
    last_save = 0.0
    last_notice = 0.0
    frame_count = 0
    fail_count = 0
    try:
        while saved < args.count:
            frame = rf.read_frame(cap)
            if frame is None:
                fail_count += 1
                if fail_count == 1:
                    log("读取画面失败, 重试中... (摄像头可能被其他程序占用)")
                if fail_count >= 20:
                    log("连续 20 次读取失败, 退出")
                    break
                time.sleep(0.1)
                continue
            fail_count = 0
            frame_count += 1
            _, rects = rf.detect_faces(frame, cascade)

            if rects:
                rect = rects[0]
                x, y, w, h = rect
                face = rf.crop_face(frame, rect)
                now = time.time()
                if face is not None and (now - last_save) >= args.interval:
                    filename = "%s_%04d.jpg" % (args.name, start_index + saved)
                    if cv2.imwrite(os.path.join(person_dir, filename), face):
                        saved += 1
                        last_save = now
                        log("  已保存 %d/%d  %s" % (saved, args.count, filename))
                    else:
                        log("  保存失败: %s" % filename)
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 0), 2)
                cv2.putText(frame, "%d/%d" % (saved, args.count),
                            (x + 4, max(y - 8, 20)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 0), 2)
            else:
                rf.put_status(frame, ["No face - please look at the camera"],
                              (0, 0, 255))
                if (time.time() - last_notice) >= 3.0:
                    log("未检测到人脸, 请正对摄像头并保持光线充足 ...")
                    last_notice = time.time()

            rf.put_status(frame, ["Enroll: %s  saved %d/%d" %
                                  (args.name, saved, args.count)])

            if show:
                try:
                    cv2.imshow(WINDOW_TITLE, frame)
                    if not window_ready:
                        key = cv2.waitKey(30) & 0xFF
                        window_ready = True
                        log("采集窗口已打开, 按 q 可提前结束")
                    else:
                        key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), 27):
                        break
                except cv2.error as e:
                    log("窗口显示失败: %s, 转为无窗口模式" % e)
                    show = False
                    try:
                        cv2.destroyAllWindows()
                    except Exception:
                        pass
            elif frame_count % 10 == 1:
                cv2.imwrite(os.path.join(rf.CAPTURE_DIR,
                                         "enroll_preview.jpg"), frame)
            time.sleep(0.03)
    except KeyboardInterrupt:
        log("\n采集被中断")
    finally:
        cap.release()
        if window_ready:
            cv2.destroyAllWindows()

    log("采集完成: %d 张, 保存在 %s" % (saved, person_dir))
    if saved >= 2:
        log("下一步: python train.py 训练模型, 然后 python face_demo.py")
    else:
        log("照片太少, 请重新采集 (建议至少 5 张)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
