"""후방 고정 카메라에서 복식 코트 외곽과 내부 선을 함께 확인한다."""

import cv2
import numpy as np


def detect(frame):
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    ridge = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, np.ones((9, 1), np.uint8))
    mask = cv2.dilate((ridge > 29).astype("uint8"), np.ones((3, 1), np.uint8))
    sums = mask.sum(1)
    lines = []
    for j in np.flatnonzero(sums > w * 0.18):
        if j < 0.15 * h or j + 4 >= h or sums[j] < max(sums[j - 4 : j + 5]):
            continue
        closed = cv2.morphologyEx(
            mask[j : j + 1], cv2.MORPH_CLOSE, np.ones((1, 47), np.uint8)
        )
        for l, r in np.flatnonzero(np.diff(np.pad(closed[0], 1))).reshape(-1, 2):
            if (
                r - l > w * 0.19
                and abs(l + r - w) < 0.20 * w
                and mask[j, l:r].mean() > 0.60
            ):
                lines.append((int(j), int(l), int(r - 1)))
    best = None
    score = 0
    for a, l, r in lines:
        for b, m, n in lines:
            if b - a < 0.24 * h or b < h * 0.65 or abs(l + r - m - n) > 0.04 * w:
                continue
            ratio = (n - m) / (r - l)
            if not 1.23 < ratio < 3.8:
                continue
            # 원근 보정: denominator is proportional to inverse projected width.
            support = []
            for distance in (0.76, 4.72, 8.68, 12.64):
                t = distance / (distance + (13.4 - distance) * ratio)
                row = round(a + t * (b - a))
                start, end = round(l + t * (m - l)), round(r + t * (n - r))
                support.append(float(mask[row - 4 : row + 5, start:end].mean(1).max()))
            if sum(v > 0.42 for v in support) < 3:
                continue
            strength = sum(support) + 0.5 * (b - a) / h
            if strength > score:
                score = strength
                best = (
                    (np.array([[l, a], [r, a], [m, b], [n, b]]) / [w, h])
                    .round(5)
                    .tolist()
                )
    return best


def calibrate(path):
    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        for i in range(48):
            if not cap.grab():
                break
            if i % 6 == 5:
                ok, frame = cap.retrieve()
                if ok:
                    h, w = frame.shape[:2]
                    frames.append(cv2.resize(frame, (960, round(h * 960 / w))))
    finally:
        cap.release()
    if frames:
        return detect(np.median(frames, axis=0).astype("uint8"))
