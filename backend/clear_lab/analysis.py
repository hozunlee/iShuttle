import logging
from pathlib import Path

import cv2
import numpy as np

from pipeline.pose import VISIBILITY_THRESHOLD, _calc_knee_bend, _calc_spine_tilt

from .body import attach_bodies
from .flight import Camera, candidates, predict


def pick(people, lane, cam, w, h):
    near, far = [], []
    for k in people:
        if min(k[[5, 6, 11, 12], 2]) < VISIBILITY_THRESHOLD:
            continue
        chest = k[[5, 6], :2].mean(0)
        hip = k[[11, 12], :2].mean(0)
        size = np.linalg.norm(hip - chest)
        if size < h * 0.024 or abs(hip[0] - cam.cx) > 0.46 * w:
            continue
        feet = k[[15, 16], :2].mean(0)
        if min(k[[15, 16], 2]) < 0.45:
            feet = hip + [0, 1.65 * size]
        ground = cam.floor(*feet)
        if abs(ground[0]) > 4.4:
            continue
        if ground[1] < 0:
            if (lane == "left" and hip[0] > cam.cx + 0.04 * w) or (
                lane == "right" and hip[0] < cam.cx - 0.04 * w
            ):
                continue
            near.append((size / (1 + abs(ground[0]) * 0.08), k))
        elif ground[1] < 9:
            far.append((size / (1 + abs(ground[0]) * 0.15), k))
    return tuple(
        max(group, key=lambda r: r[0])[1] if group else None for group in (near, far)
    )


def arm(k, side):
    if k is None:
        return
    shoulder, elbow, wrist = k[[5 + side, 7 + side, 9 + side]]
    if min(shoulder[2], wrist[2]) < VISIBILITY_THRESHOLD:
        return
    neck = k[[5, 6], :2].mean(0)
    hip = k[[11, 12], :2].mean(0)
    scale = np.linalg.norm(neck - hip)
    if scale < 1:
        return
    angle = None
    if (
        elbow[2] >= VISIBILITY_THRESHOLD
        and min(
            np.linalg.norm(shoulder[:2] - elbow[:2]),
            np.linalg.norm(wrist[:2] - elbow[:2]),
        )
        > scale * 0.12
    ):
        angle = round(_calc_knee_bend(shoulder[:2], elbow[:2], wrist[:2]))
    return {
        "lift": round(float((shoulder[1] - wrist[1]) / scale), 2),
        "angle": angle,
        "lean": round(_calc_spine_tilt(neck, hip)),
    }


def contacts(records, side):
    peaks = []
    for t, k, _ in records:
        data = arm(k, side)
        if data is None or not 0.46 <= data["lift"] <= 2.45:
            continue
        # Suppress repeated peaks in the preparation and follow-through.
        if peaks and t - peaks[-1][0] < 1.05:
            if data["lift"] <= peaks[-1][2]["lift"]:
                continue
            peaks.pop()
        peaks.append((t, k, data))
    return peaks


def grade(flight):
    if not flight:
        return "판정 보류", None
    x, y, _ = flight["path"][-1]
    peak = flight["peak"]
    if y < 3.35:
        kind = "짧은 타구"
    elif peak >= 4.5:
        kind = "하이클리어"
    elif peak <= 3.9:
        kind = "드리븐 클리어"
    else:
        kind = "경계 구간"
    height = np.clip((peak - 2.65) / 3.35, 0, 1)
    depth = np.clip((y - 1) / 5, 0, 1)
    if y > 6.7 or abs(x) > 3.05:
        kind = "아웃 예상"
        depth = 0
    return kind, round(50 * height + 50 * depth)


def location(cam, k):
    if k is None or min(k[[15, 16], 2]) < 0.45:
        return
    xy = cam.floor(*k[[15, 16], :2].mean(0))
    if abs(xy[0]) < 4 and abs(xy[1]) < 8:
        return xy.round(2).tolist()


def outside_player(frame, k):
    if k is None or not frame:
        return frame
    # The racket-side wrist and jersey can create plausible bright tracks.
    shoulder = k[[5, 6], :2].mean(0)
    hip = k[[11, 12], :2].mean(0)
    torso = np.linalg.norm(shoulder - hip)
    points = np.asarray(frame)
    keep = np.ones(len(frame), dtype=bool)
    for i, j, r in [
        (5, 7, 0.3),
        (7, 9, 0.3),
        (6, 8, 0.3),
        (8, 10, 0.3),
        (5, 11, 0.48),
        (6, 12, 0.48),
        (5, 6, 0.52),
        (0, 0, 0.35),
    ]:
        if min(k[i, 2], k[j, 2]) < 0.35:
            continue
        a = k[i, :2]
        v = k[j, :2] - a
        t = np.clip((points - a) @ v / max(1, v @ v), 0, 1)
        keep &= np.linalg.norm(points - a - t[:, None] * v, axis=1) > r * torso
    return [p for p, ok in zip(frame, keep) if ok]


def shots(records, points, cam, w, h, duration, side):
    out = []
    clean = []
    cursor = 0
    for at, frame in points:
        while cursor + 1 < len(records) and records[cursor + 1][0] <= at + 0.001:
            cursor += 1
        for _, person, opponent in records[cursor : cursor + 2]:
            frame = outside_player(outside_player(frame, person), opponent)
        clean.append((at, frame))
    for t, k, data in contacts(records, side):
        t0, t1 = max(0, t - 0.85), min(duration, t + 2.35)
        history = []
        positions = []
        for at, person, other in records:
            if at < t0 or at > t1:
                continue
            a = arm(person, side)
            if person is not None:
                coords = np.round(person / [w, h, 1], 4).tolist()
                history.append([at, coords, a])
            p = location(cam, person)
            if p and p[1] < 0 and -0.27 < at - t < 0.18:
                positions.append(p)
        foot = np.median(positions, axis=0).round(2).tolist() if positions else None
        opponent = location(cam, min(records, key=lambda r: abs(r[0] - t))[2])
        result = predict(cam, clean, t, foot, k[9 + side, :2], w, h) if foot else None
        label, score = grade(result)
        out.append(
            dict(
                t=t,
                start=round(t0, 3),
                end=round(t1, 3),
                foot=foot,
                opponent=opponent,
                flight=result,
                kind=label,
                score=score,
                pose=history,
                side=side,
                **data,
            )
        )
    return out


def analyze(path, marks, lane, side, progress):
    import torch
    from ultralytics import YOLO

    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not cap.isOpened() or not fps or total < 2 or total / fps > 61:
        cap.release()
        raise ValueError("60초 이하의 읽을 수 있는 동영상을 선택하세요.")
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(4)
    model = YOLO(str(Path("yolov8n-pose.pt").resolve()))
    records, points, buffer = [], [], []
    step = max(1, round(fps / 15))
    try:
        for i in range(total):
            read, frame = cap.read()
            if not read:
                break
            if i == 0:
                h0, w0 = frame.shape[:2]
                w = 960
                h = round(h0 * w / w0)
                cam = Camera(w, h, marks)
            frame = cv2.resize(frame, (w, h))
            buffer.append(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
            if len(buffer) == 3:
                points.append(((i - 1) / fps, candidates(*buffer)))
                buffer.pop(0)
            if i % step == step // 2:
                result = model(
                    frame, imgsz=640, device=device, verbose=False, conf=0.33
                )[0]
                people = result.keypoints.data.cpu().numpy().astype(float)
                records.append((round(i / fps, 4), *pick(people, lane, cam, w, h)))
                progress(int(90 * i / total))
    finally:
        cap.release()
    if not records:
        raise ValueError("영상에서 읽을 수 있는 프레임이 없습니다.")
    progress(92)
    items = shots(records, points, cam, w, h, total / fps, side)
    progress(96)
    try:
        attach_bodies(path, items, fps, cam.pitch)
    except (RuntimeError, ImportError, OSError) as exc:
        logging.getLogger(__name__).warning(
            "3D 자세를 불러오지 못해 위치만 표시합니다. %s", exc
        )
    ranked = [
        i
        for i, s in enumerate(items)
        if s["kind"] in ("하이클리어", "드리븐 클리어", "경계 구간")
    ]
    best = max(ranked, key=lambda i: items[i]["score"], default=None)
    return {
        "shots": items,
        "best": best,
        "device": device,
        "duration": round(total / fps, 2),
    }
