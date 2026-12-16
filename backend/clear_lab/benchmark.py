"""학습에 쓰지 않은 raw_data2의 보이는 셔틀과 예측 1개를 비교한다."""

from pathlib import Path

import cv2
import numpy as np
import torch

from .flight import candidates
from .shuttle import Tracker, bridge


def measure(path):
    gt = np.genfromtxt(path.with_suffix(".csv"), delimiter=",", skip_header=1)
    visible = gt[:, 1] == 1
    xy = gt[:, 2:] * [960, 540]
    cap = cv2.VideoCapture(str(path))
    tracker = Tracker("cuda" if torch.cuda.is_available() else "cpu")
    window = []
    pool = 0
    try:
        for i in range(len(gt)):
            ok, bgr = cap.read()
            if not ok:
                raise ValueError(f"{path} {i}")
            img = cv2.cvtColor(cv2.resize(bgr, (960, 540)), cv2.COLOR_BGR2GRAY)
            window.append(img)
            tracker.push(i, img)
            if len(window) == 5:
                if visible[i - 2] and any(
                    np.linalg.norm(xy[i - 2] - p) < 7.5
                    for p in candidates(*window[1:4])
                ):
                    pool += 1
                window.pop(0)
    finally:
        cap.release()
    pred = tracker.finish(len(gt))
    counts = [len(gt), visible.sum(), pool]
    for values in (pred, bridge(pred)):
        hits = np.linalg.norm(values - xy, axis=1) <= 7.5
        counts.extend([np.isfinite(values[:, 0]).sum(), (hits & visible).sum()])
    return np.array(counts)


if __name__ == "__main__":
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    total = np.zeros(7, int)
    print("frames visible old_pool predictions hits with_bridges hits_with_bridges")
    for path in sorted(Path("models/TrackNetV3/raw_data2").glob("*.mp4")):
        counts = measure(path)
        print(path.name, counts, flush=True)
        total += counts
    print("total", total)
