#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
麦克风录音 + 简单 VAD（端点检测）
使用系统 arecord，无需额外 Python 音频库。
"""
from __future__ import unicode_literals, print_function

import os
import sys
import time
import wave
import audioop
import subprocess


class AudioRecorder(object):
    def __init__(self, device="default", rate=16000, channels=1,
                 chunk_ms=50, threshold=None):
        self.device = device
        self.rate = rate
        self.channels = channels
        self.chunk_ms = chunk_ms
        self.chunk_bytes = int(rate * channels * 2 * chunk_ms / 1000)
        self.fixed_threshold = threshold

    def _open(self):
        cmd = [
            "arecord", "-q", "-D", self.device,
            "-f", "S16_LE", "-r", str(self.rate),
            "-c", str(self.channels), "-t", "raw",
        ]
        return subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, bufsize=0)

    def record(self, out_path, max_seconds=10.0, silence_seconds=0.8,
               start_timeout=0.0, should_stop=None):
        """
        等待说话 -> 录音 -> 静音结束。
        返回 True 表示录到了一段语音。
        start_timeout=0 表示一直等待有人说话。
        """
        proc = self._open()
        pre_roll = []
        frames = []
        noise_values = []
        threshold = self.fixed_threshold or 300.0
        calibrated = False
        speech_started = False
        voiced_run = 0
        silence_run = 0.0
        total = 0.0
        speech_total = 0.0
        chunk_sec = self.chunk_ms / 1000.0

        try:
            while True:
                if should_stop is not None and should_stop():
                    return False
                data = proc.stdout.read(self.chunk_bytes)
                if not data:
                    return False
                if len(data) < self.chunk_bytes:
                    data += b"\x00" * (self.chunk_bytes - len(data))
                total += chunk_sec
                rms = float(audioop.rms(data, 2))

                if not calibrated:
                    noise_values.append(rms)
                    if len(noise_values) >= 8:  # 约 0.4 秒环境噪声
                        noise_values.sort()
                        noise = noise_values[len(noise_values) // 2]
                        threshold = self.fixed_threshold or max(
                            280.0, noise * 3.0)
                        calibrated = True
                    pre_roll.append(data)
                    pre_roll = pre_roll[-8:]
                    if len(pre_roll) >= 8 and not speech_started:
                        # 校准期间如果已经出现明显人声，直接开始
                        if rms > threshold * 1.5:
                            voiced_run += 1
                        else:
                            voiced_run = 0
                    continue

                if not speech_started:
                    if rms > threshold:
                        voiced_run += 1
                    else:
                        voiced_run = 0
                    pre_roll.append(data)
                    pre_roll = pre_roll[-8:]
                    if voiced_run >= 3:
                        speech_started = True
                        frames = list(pre_roll)
                        speech_total = 0.0
                    if start_timeout > 0 and total > start_timeout:
                        return False
                    continue

                frames.append(data)
                speech_total += chunk_sec
                if rms < threshold * 0.75:
                    silence_run += chunk_sec
                else:
                    silence_run = 0.0

                if speech_total >= max_seconds:
                    break
                if speech_total > 0.4 and silence_run >= silence_seconds:
                    break
        finally:
            try:
                proc.terminate()
                time.sleep(0.1)
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
            except Exception:
                pass
            try:
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()
            except Exception:
                pass

        if not speech_started or not frames:
            return False
        try:
            handle = wave.open(out_path, "wb")
            handle.setnchannels(self.channels)
            handle.setsampwidth(2)
            handle.setframerate(self.rate)
            handle.writeframes(b"".join(frames))
            handle.close()
            return True
        except Exception as e:
            print("保存录音失败: %s" % e)
            return False

    def close(self):
        pass
