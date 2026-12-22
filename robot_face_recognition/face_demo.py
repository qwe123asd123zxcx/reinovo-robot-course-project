#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
实时人脸识别演示: 调用摄像头, 标出人脸框和可信度
绿框 = 已识别的人, 红框 = 陌生人, 橙框 = 还没有训练模型

用法:
    python face_demo.py                     # 弹出窗口实时显示, q 退出
    python face_demo.py --display :0        # 强制在机器人本机屏幕弹窗
    python face_demo.py --threshold 60      # 更严格 (更容易判为陌生人)
    python face_demo.py --no-window         # 无桌面: 不弹窗, 结束后保存截图
    python face_demo.py --duration 10       # 运行 10 秒后自动结束
"""
from __future__ import print_function

import os
import sys
import time
import argparse

import robot_face as rf  # 先导入, 确保使用 ROS OpenCV 3.3
import cv2

WINDOW_TITLE = "Robot Face Recognition - press q to quit"


def log(msg):
    """立即输出, 避免重定向/IDE 终端里看不到进度。"""
    print(msg)
    sys.stdout.flush()


def parse_args():
    parser = argparse.ArgumentParser(description="摄像头实时人脸识别")
    parser.add_argument("--camera", type=int, default=rf.DEFAULT_CAMERA,
                        help="摄像头编号, 默认 0")
    parser.add_argument("--threshold", type=float,
                        default=rf.DISTANCE_THRESHOLD,
                        help="LBPH 距离阈值, 越小越严格, 默认 65")
    parser.add_argument("--display", default="",
                        help="指定显示, 机器人本机屏幕用 :0")
    parser.add_argument("--no-window", action="store_true",
                        help="不显示窗口 (SSH/无桌面), 退出时保存截图")
    parser.add_argument("--duration", type=float, default=0,
                        help="运行秒数, 0 表示一直运行")
    parser.add_argument("--output", default="",
                        help="无窗口模式下截图保存路径")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.display:
        os.environ["DISPLAY"] = args.display

    rf.ensure_dirs()
    cascade = rf.load_cascade()
    recognizer, labels = rf.load_recognizer()
    if recognizer is None:
        log("未找到模型, 只显示人脸框。请先 python enroll.py 姓名 + python train.py")
    else:
        log("已加载模型, 人脸库: %s" %
            ", ".join(labels[k] for k in sorted(labels)))

    show = not args.no_window
    if show:
        show = rf.ensure_display(args.display)
        if show:
            log("窗口模式, DISPLAY=%s" % os.environ.get("DISPLAY"))
        else:
            log("未找到图形显示, 使用无窗口模式 (结束时会保存截图)")
    else:
        log("无窗口模式")

    cap = rf.open_camera(args.camera)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    log("摄像头已打开: /dev/video%d  %dx%d" % (args.camera, width, height))

    window_name = WINDOW_TITLE
    window_ready = False
    if show:
        try:
            cv2.namedWindow(window_name, cv2.WINDOW_AUTOSIZE)
            cv2.moveWindow(window_name, 30, 30)
        except cv2.error as e:
            log("创建窗口失败: %s, 转为无窗口模式" % e)
            show = False

    start = time.time()
    last_frame = None
    last_result = []
    frame_count = 0
    fail_count = 0
    last_print = 0.0
    try:
        while True:
            frame = rf.read_frame(cap)
            if frame is None:
                fail_count += 1
                if fail_count == 1:
                    log("读取画面失败, 重试中... (摄像头可能被其他程序占用)")
                if fail_count >= 20:
                    log("连续 20 次读取失败, 退出。请关闭占用 /dev/video0 的 ROS 节点/程序")
                    break
                time.sleep(0.1)
                continue
            fail_count = 0
            frame_count += 1
            now = time.time()
            fps = frame_count / max(now - start, 1e-6)

            gray, rects = rf.detect_faces(frame, cascade)
            last_result = []
            for rect in rects:
                face = rf.crop_face(frame, rect)
                if face is None:
                    continue
                if recognizer is not None:
                    name, conf, dist = rf.recognize_face(
                        recognizer, labels, face, threshold=args.threshold)
                    rf.draw_face_box(frame, rect, name, conf, trained=True)
                    last_result.append((name or "Unknown", conf, dist))
                else:
                    rf.draw_face_box(frame, rect, trained=False)
                    last_result.append(("Face", None, None))

            status = ["Faces: %d  FPS: %.1f" % (len(rects), fps)]
            if recognizer is None:
                status.append("No model: run enroll.py + train.py")
            rf.put_status(frame, status)
            last_frame = frame

            if show:
                try:
                    cv2.imshow(window_name, frame)
                    if not window_ready:
                        key = cv2.waitKey(30) & 0xFF
                        window_ready = True
                        log("识别窗口已打开, 按 q 退出")
                    else:
                        key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), 27):
                        break
                    if key == ord("s"):
                        path = rf.save_snapshot(frame)
                        log("截图已保存: %s" % path)
                except cv2.error as e:
                    log("窗口显示失败: %s, 转为无窗口模式" % e)
                    show = False
                    try:
                        cv2.destroyAllWindows()
                    except Exception:
                        pass

            if not show and (now - last_print) >= 3.0:
                if last_result:
                    for name, conf, dist in last_result:
                        log("  %-12s confidence=%s distance=%s" %
                            (name,
                             "%.1f%%" % conf if conf is not None else "-",
                             "%.1f" % dist if dist is not None else "-"))
                else:
                    log("运行中... 未检测到人脸 (FPS %.1f)" % fps)
                last_print = now

            if args.duration > 0 and (now - start) >= args.duration:
                break
            if not show:
                time.sleep(0.03)
    except KeyboardInterrupt:
        log("\n已中断")
    finally:
        cap.release()
        if window_ready:
            cv2.destroyAllWindows()

    if not show and last_frame is not None:
        output = args.output or os.path.join(
            rf.CAPTURE_DIR, "demo_%s.jpg" % time.strftime("%Y%m%d_%H%M%S"))
        if cv2.imwrite(output, last_frame):
            log("识别结果截图已保存: %s" % output)
        else:
            log("截图保存失败: %s" % output)
    log("结束, 共处理 %d 帧" % frame_count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
