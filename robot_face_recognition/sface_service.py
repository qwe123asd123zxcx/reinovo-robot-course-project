#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SFace 本地识别服务（Python3 + 项目内置 OpenCV 4.2）
供 Python2/PyQt5 界面通过 HTTP 调用，避免跨 Python 版本传 OpenCV 对象。

启动: python3 sface_service.py
接口:
  GET  /health
  POST /recognize  {"image": "/tmp/frame.jpg", "threshold": 0.363}
  POST /rebuild
"""
from __future__ import print_function

import json
import os
import sys
import threading
import traceback

from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import sface_engine as se

SFACE_MODEL = os.path.join(BASE_DIR, "face_recognition_sface_2021dec.onnx")
PORT = int(os.environ.get("SFACE_PORT", "8765"))


class Engine(object):
    def __init__(self):
        self.lock = threading.Lock()
        self.net = None
        self.aligner = None
        self.detector = None
        self.names = []
        self.protos = []
        self.counts = {}
        self.error = None
        self._load()

    def _load(self):
        try:
            print("加载 SFace 模型 ...", flush=True)
            self.net = se.load_sface()
            self.aligner = se.EyeAligner()
            self.detector = se.load_detector()
            self.rebuild()
            print("SFace 服务就绪", flush=True)
        except Exception as exc:
            self.error = str(exc)
            print("SFace 初始化失败: %s" % exc, flush=True)
            traceback.print_exc()

    def rebuild(self, force=False):
        if self.net is None:
            raise RuntimeError("SFace 模型未加载")
        print("重建人脸特征库 ...", flush=True)
        names, protos, counts = se.build_database(
            self.net, self.aligner, rebuild=force)
        with self.lock:
            self.names = names
            self.protos = protos
            self.counts = counts
        print("特征库完成: %s" % ", ".join(
            "%s(%d)" % (n, counts.get(n, 0)) for n in names), flush=True)
        return names, counts

    def recognize(self, image_path, threshold=0.363):
        if self.net is None:
            raise RuntimeError(self.error or "SFace 模型未加载")
        image = se.cv2.imread(image_path)
        if image is None:
            raise IOError("无法读取图片: %s" % image_path)
        rects = se.detect_faces(image, self.detector)
        faces = []
        for rect in rects:
            face = se.crop_face(image, rect)
            if face is None:
                continue
            vec, eye_ok = se.embedding(self.net, self.aligner, face)
            with self.lock:
                names = list(self.names)
                protos = self.protos
            name, score = se.match_face(protos, names, vec, threshold)
            faces.append({
                "name": name,
                "score": round(float(score), 6),
                "eye_aligned": bool(eye_ok),
                "box": [int(v) for v in rect],
            })
        return faces


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    engine = None

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            ok = self.engine is not None and self.engine.error is None
            self._json(200 if ok else 500, {
                "ok": ok,
                "error": self.engine.error if self.engine else "not ready",
                "people": len(self.engine.names) if self.engine else 0,
            })
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            req = json.loads(raw.decode("utf-8")) if raw else {}
            if self.path == "/recognize":
                faces = self.engine.recognize(
                    req["image"], float(req.get("threshold", 0.363)))
                self._json(200, {"faces": faces})
            elif self.path == "/rebuild":
                names, counts = self.engine.rebuild(force=True)
                self._json(200, {
                    "ok": True,
                    "people": len(names),
                    "counts": counts,
                })
            else:
                self._json(404, {"error": "not found"})
        except Exception as exc:
            traceback.print_exc()
            self._json(500, {"error": str(exc)})

    def log_message(self, fmt, *args):
        pass


def main():
    engine = Engine()
    Handler.engine = engine
    server = ThreadedHTTPServer(("127.0.0.1", PORT), Handler)
    print("SFace HTTP 服务监听 127.0.0.1:%d" % PORT, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
