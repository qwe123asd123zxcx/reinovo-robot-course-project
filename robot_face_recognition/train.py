#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
训练人脸识别模型 (LBPH)
读取 face_data/姓名/ 下的人脸照片, 生成 models/face_lbph.yml 和 labels.json

用法:
    python train.py
"""
from __future__ import print_function

import os
import sys
import json

import robot_face as rf  # 先导入, 确保使用 ROS OpenCV 3.3
import cv2
import numpy as np


def collect_dataset():
    """读取数据集, 返回 faces, ids, names, 每人样本数。"""
    names = sorted([d for d in os.listdir(rf.DATA_DIR)
                    if os.path.isdir(os.path.join(rf.DATA_DIR, d))])
    faces = []
    ids = []
    per_person = {}

    for label_id, name in enumerate(names):
        person_dir = os.path.join(rf.DATA_DIR, name)
        files = sorted([f for f in os.listdir(person_dir)
                        if f.lower().endswith((".jpg", ".jpeg", ".png"))])
        count = 0
        for filename in files:
            path = os.path.join(person_dir, filename)
            image = cv2.imread(path)
            if image is None:
                print("跳过无法读取的文件:", path)
                continue
            # 录入时保存的就是人脸特写, 直接使用, 保证与识别时的裁剪方式一致
            faces.append(rf.preprocess_face(image))
            ids.append(label_id)
            count += 1
        if count:
            per_person[name] = count
            print("  %-20s %d 张" % (name, count))

    # 重排 id, 去掉没有有效照片的人
    used = [i for i in range(len(names)) if names[i] in per_person]
    remap = dict((old, new) for new, old in enumerate(used))
    ids = [remap[i] for i in ids]
    new_labels = dict((remap[i], names[i]) for i in used)
    return faces, np.array(ids, dtype=np.int32), new_labels, per_person


def main():
    rf.ensure_dirs()
    if not os.path.isdir(rf.DATA_DIR) or not os.listdir(rf.DATA_DIR):
        print("face_data/ 为空, 请先运行: python enroll.py 姓名")
        return 1

    print("读取人脸库:", rf.DATA_DIR)
    faces, ids, labels, per_person = collect_dataset()
    print("共 %d 人, %d 张人脸" % (len(per_person), len(faces)))
    if len(faces) < 2:
        print("有效人脸照片不足 (至少 2 张), 请先录入")
        return 1
    if len(per_person) == 1:
        print("提示: 目前只有 1 个人, 识别结果只在这一个人和陌生人之间判断")

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.train(faces, ids)
    recognizer.save(rf.MODEL_PATH)
    with open(rf.LABELS_PATH, "w") as f:
        json.dump(dict((str(k), v) for k, v in labels.items()), f,
                  ensure_ascii=False, indent=2)

    print("训练完成, 模型: %s" % rf.MODEL_PATH)
    print("姓名映射: %s" % rf.LABELS_PATH)
    print("运行识别: python face_demo.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
