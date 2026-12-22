#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SFace 深度学习人脸识别演示（Python 3 + 内置 OpenCV 4.2）
绿框 = 识别成功, 红框 = 陌生人, 橙框 = 人脸库为空
框上方显示: 姓名 + 余弦相似度百分比

用法:
    python3 face_demo_sface.py                  # 实时弹窗识别, q 退出
    python3 face_demo_sface.py --display :0     # 强制机器人本机屏幕
    python3 face_demo_sface.py --threshold 0.4  # 更严格
    python3 face_demo_sface.py --no-window --duration 10
    python3 face_demo_sface.py --rebuild        # 强制重新提取人脸特征
"""
from __future__ import print_function

import os
import sys
import time
import argparse

import sface_engine as se

WINDOW_TITLE = "SFace Recognition - press q to quit"


def parse_args():
    parser = argparse.ArgumentParser(description="SFace 深度学习人脸识别")
    parser.add_argument("--camera", type=int, default=0, help="摄像头编号")
    parser.add_argument("--threshold", type=float,
                        default=se.DEFAULT_THRESHOLD,
                        help="余弦相似度阈值, 默认 0.363, 越大越严格")
    parser.add_argument("--display", default="",
                        help="指定显示, 机器人本机屏幕用 :0")
    parser.add_argument("--no-window", action="store_true",
                        help="不显示窗口, 结束时保存截图")
    parser.add_argument("--duration", type=float, default=0,
                        help="运行秒数, 0 表示一直运行")
    parser.add_argument("--output", default="",
                        help="无窗口模式截图路径")
    parser.add_argument("--rebuild", action="store_true",
                        help="强制重新提取 face_data 的特征")
    return parser.parse_args()


def main():
    args = parse_args()
    se.ensure_dirs()

    # 先加载模型和特征库, 避免窗口先出现后卡住
    se.log("加载 SFace 模型: %s" % os.path.basename(se.SFACE_MODEL))
    net = se.load_sface()
    aligner = se.EyeAligner()
    detector = se.load_detector()
    names, protos, counts = se.build_database(net, aligner,
                                              rebuild=args.rebuild)
    if not names:
        se.log("人脸库为空, 请先用 Python2 录入: python enroll.py 姓名")
    else:
        se.log("人脸库: %s" % ", ".join(
            "%s(%d张)" % (n, counts.get(n, 0)) for n in names))

    show = not args.no_window
    if show:
        show = se.ensure_display(args.display)
        if show:
            se.log("窗口模式, DISPLAY=%s" % os.environ.get("DISPLAY"))
        else:
            se.log("未找到图形显示, 使用无窗口模式")
    else:
        se.log("无窗口模式")

    cap = se.open_camera(args.camera)
    width = int(cap.get(se.cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(se.cv2.CAP_PROP_FRAME_HEIGHT))
    se.log("摄像头已打开: /dev/video%d  %dx%d" % (args.camera, width, height))

    window_ready = False
    if show:
        try:
            se.cv2.namedWindow(WINDOW_TITLE, se.cv2.WINDOW_AUTOSIZE)
            se.cv2.moveWindow(WINDOW_TITLE, 30, 30)
        except se.cv2.error as e:
            se.log("创建窗口失败: %s, 转为无窗口模式" % e)
            show = False

    started = time.time()
    last_frame = None
    last_results = []
    last_print = 0.0
    frame_count = 0
    fail_count = 0

    try:
        while True:
            frame = se.read_frame(cap)
            if frame is None:
                fail_count += 1
                if fail_count == 1:
                    se.log("读取画面失败, 重试中... (摄像头可能被占用)")
                if fail_count >= 20:
                    se.log("连续读取失败, 退出")
                    break
                time.sleep(0.1)
                continue
            fail_count = 0
            frame_count += 1
            now = time.time()
            fps = frame_count / max(now - started, 1e-6)

            rects = se.detect_faces(frame, detector)
            last_results = []
            for rect in rects:
                face = se.crop_face(frame, rect)
                if face is None:
                    continue
                if names:
                    vec, eye_ok = se.embedding(net, aligner, face)
                    name, score = se.match_face(protos, names, vec,
                                               threshold=args.threshold)
                    se.draw_face_box(frame, rect, name, score, trained=True)
                    last_results.append((name or "Unknown", score, eye_ok))
                else:
                    se.draw_face_box(frame, rect, trained=False)
                    last_results.append(("Face", 0.0, False))

            status = ["SFace  Faces: %d  FPS: %.1f" % (len(rects), fps),
                      "threshold: %.3f" % args.threshold]
            if not names:
                status.append("No database: run enroll.py first")
            se.put_status(frame, status)
            last_frame = frame

            if show:
                try:
                    se.cv2.imshow(WINDOW_TITLE, frame)
                    if not window_ready:
                        key = se.cv2.waitKey(30) & 0xFF
                        window_ready = True
                        se.log("识别窗口已打开, 按 q 退出")
                    else:
                        key = se.cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), 27):
                        break
                    if key == ord("s"):
                        path = se.save_snapshot(frame)
                        se.log("截图已保存: %s" % path)
                except se.cv2.error as e:
                    se.log("窗口显示失败: %s, 转为无窗口模式" % e)
                    show = False
                    try:
                        se.cv2.destroyAllWindows()
                    except Exception:
                        pass

            if not show and (now - last_print) >= 3.0:
                if last_results:
                    for name, score, eye_ok in last_results:
                        se.log("  %-12s similarity=%.3f  aligned=%s" %
                               (name, score, eye_ok))
                else:
                    se.log("运行中... 未检测到人脸 (FPS %.1f)" % fps)
                last_print = now

            if args.duration > 0 and (now - started) >= args.duration:
                break
            if not show:
                time.sleep(0.03)
    except KeyboardInterrupt:
        se.log("\n已中断")
    finally:
        cap.release()
        if window_ready:
            se.cv2.destroyAllWindows()

    if not show and last_frame is not None:
        output = args.output or os.path.join(
            se.CAPTURE_DIR, "sface_%s.jpg" % time.strftime("%Y%m%d_%H%M%S"))
        if se.cv2.imwrite(output, last_frame):
            se.log("识别结果截图已保存: %s" % output)
    se.log("结束, 共处理 %d 帧" % frame_count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
