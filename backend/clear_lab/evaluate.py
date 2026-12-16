"""실제 모델을 실행해 저장소 예시 영상의 셔틀 좌표를 CSV와 대조한다."""

from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .analysis import analyze
from .court import calibrate


def evaluate():
    path = Path("models/TrackNetV3/raw_data/00005.mp4")
    marks = calibrate(path)
    start = perf_counter()
    data = analyze(path, marks, "solo", 1, lambda _: None, corners=True, target=-2.35)
    print(data["device"], round(perf_counter() - start, 1), "s")
    video = cv2.VideoCapture(str(path))
    size = np.array(
        [video.get(cv2.CAP_PROP_FRAME_WIDTH), video.get(cv2.CAP_PROP_FRAME_HEIGHT)]
    )
    fps = video.get(cv2.CAP_PROP_FPS)
    video.release()
    labels = np.genfromtxt(path.with_suffix(".csv"), delimiter=",", skip_header=1)
    errors = []
    for shot in data["shots"]:
        distances = []
        for dt, x, y in (shot["flight"] or {}).get("dots", []):
            idx = round((shot["t"] + dt) * fps)
            if idx < len(labels) and labels[idx, 1] == 1:
                distances.append(
                    np.linalg.norm((np.array([x, y]) - labels[idx, 2:]) * size)
                )
        errors.extend(distances)
        print(
            shot["t"],
            shot["kind"],
            shot["score"],
            "matched frames",
            len(distances),
            "body frames",
            len(shot.get("body", [])),
        )
    if errors:
        print(
            "median px",
            round(float(np.median(errors)), 2),
            "within 10 px",
            sum(e <= 10 for e in errors),
            "/",
            len(errors),
        )
    return data


if __name__ == "__main__":
    evaluate()
