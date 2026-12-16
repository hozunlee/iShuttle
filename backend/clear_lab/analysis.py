import logging
from pathlib import Path

import cv2
import numpy as np

from pipeline.pose import VISIBILITY_THRESHOLD, _calc_knee_bend, _calc_spine_tilt

from .body import attach_bodies
from .flight import Camera, baselines, reconstruct, reversal, target_angle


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


def grade(flight, target=None):
    if not flight:
        return "판정 보류", None
    x, y, _ = flight["path"][-1]
    peak = flight["peak"]
    if len(flight["path"]) > 1 and flight["path"][0][1] > -1.98:
        return "전위 타구", None
    if not flight.get("returned") and (y > 6.7 or abs(x) > 3.05):
        flight["points"] = {"depth": 0, "height": 0, "aim": 0}
        return "아웃 예상", 0
    if y < 3.35:
        kind = "짧은 타구"
    elif peak >= 4.5 and y >= 5.94:
        kind = "하이클리어"
    elif peak <= 3.9:
        kind = "드리븐 클리어"
    else:
        kind = "경계 구간"
    parts = {
        "depth": round(50 * np.clip((y - 2.0) / 3.94, 0, 1)),
        "height": round(30 * np.clip((peak - 3) / 3, 0, 1)),
        "aim": round(20 * np.clip((2.5 - abs(x - (target or 0))) / 2, 0, 1)),
    }
    flight["points"] = parts
    return kind, sum(parts.values())


def best_clear(items):
    return max(
        (
            i
            for i, s in enumerate(items)
            if s["kind"] == "하이클리어" and s["score"] is not None
        ),
        key=lambda i: items[i]["score"],
        default=None,
    )


def reel_index(items, best):
    if best is not None:
        return best
    return max(
        range(len(items)),
        key=lambda i: (
            items[i]["score"] is not None,
            items[i]["score"] or 0,
            items[i]["lift"] or 0,
        ),
        default=None,
    )


def contact_verdict(wrist, delta):
    if len(wrist) >= 2 and delta is not None and np.ptp(wrist) < 0.22:
        if delta < -0.22 and max(wrist) < -0.10:
            return "머리 뒤 · 밀림 추정"
        if delta > 0.22 and min(wrist) > 0.10:
            return "머리 앞 · 안 밀림 추정"
        if abs(delta) < 0.12 and max(map(abs, wrist)) < 0.12:
            return "머리 위 · 안 밀림 추정"
    return "타점 판정 보류"


def contact(shot):
    # Compare two independent cues. Rear view cannot resolve racket-face rotation.
    wrist = []
    head = []
    for at, body in shot.get("body", []):
        if abs(at - shot["t"]) > 0.09:
            continue
        point = body[5 + shot["side"]]
        if point[2] < body[0][2] - 0.05:
            continue
        wrist.append(point[1] - body[0][1])
        head.append(body[0][1] - np.mean([p[1] for p in body[-2:]]))
    f = shot["flight"]
    delta = None
    if head and f and f["dots"][0][0] <= 0.14 and np.ptp(head) < 0.18:
        delta = f["path"][0][1] - shot["foot"][1] - np.median(head)
    return contact_verdict(wrist, delta)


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


def shots(records, points, cam, w, h, duration, side, fps=30, target=0):
    out = []
    clean = []
    cursor = 0
    for at, frame in points:
        while cursor + 1 < len(records) and records[cursor + 1][0] <= at + 0.001:
            cursor += 1
        for _, person, opponent in records[cursor : cursor + 2]:
            frame = outside_player(outside_player(frame, person), opponent)
        clean.append((at, frame))
    # Only tracker detections, never fill missing flight observations with interpolation.
    track = np.full((round(duration * fps), 2), np.nan)
    for at, frame in clean:
        if frame:
            track[round(at * fps)] = frame[0]
    locations = [
        (at, location(cam, k), location(cam, other)) for at, k, other in records
    ]

    def smooth(t, person, radius=0.14):
        pts = [
            row[person]
            for row in locations
            if abs(row[0] - t) < radius
            and row[person]
            and (row[person][1] < 0) == (person == 1)
        ]
        if pts:
            return np.median(pts, axis=0).round(2).tolist()

    for t, k, data in contacts(records, side):
        foot = smooth(t, 1, 0.32)
        opponent = smooth(t, 2)
        result = None
        if foot:
            # Wrist apex is sampled at 15 Hz. Recover neighbouring impact frames
            # with a plausible start height and a continuous outgoing arc.
            best = np.inf
            center = round(t * fps)
            for i in range(max(0, center - 4), center + 9):
                sample = track[i : i + round(2.5 * fps)]
                valid = np.flatnonzero(np.isfinite(sample[:, 0]))
                if len(valid) < 9 or valid[0] > fps * 0.21:
                    continue
                if min(sample[valid[:5], 1]) >= sample[valid[0], 1] and valid[0] > 1:
                    continue
                turn = reversal(sample, fps)
                receiver = smooth((i + turn) / fps, 2, 0.36) if turn else None
                if turn and not receiver:
                    receiver = smooth((i + turn) / fps, 2, 0.54)
                if turn and not receiver:
                    continue
                f = reconstruct(cam, sample, fps, foot, receiver, w, h)
                if not f:
                    continue
                x, y, z = f["path"][0]
                hand = k[9 + side, :2]
                discrepancy = np.linalg.norm(cam.project([x, y, z]) - hand)
                if discrepancy > max(95, np.linalg.norm(k[5, :2] - k[11, :2]) * 1.9):
                    continue
                quality = abs(z - 2.7) + 0.035 * abs(i - center) + 0.002 * discrepancy
                if quality < best:
                    best = quality
                    t = round(i / fps, 4)
                    result = f
        t0, t1 = max(0, t - 0.85), min(duration, t + 2.35)
        history = []
        movement = []
        for at, person, other in records:
            if at < t0 or at > t1:
                continue
            movement.append([round(at - t, 3), smooth(at, 1), smooth(at, 2)])
            a = arm(person, side)
            if person is not None:
                coords = np.round(person / [w, h, 1], 4).tolist()
                history.append([at, coords, a])
        closest = min(history, key=lambda row: abs(row[0] - t))
        if result:
            data = (
                closest[2]
                if abs(closest[0] - t) < 0.09 and closest[2]
                else {"angle": None, "lift": None, "lean": None}
            )
        label, score = grade(result, target)
        angles = []
        if score is not None:
            for scale in (0.95, 1, 1.05):
                goal = target_angle(result["path"][0], result["speed"] * scale, target)
                angles.append(round(goal, 1) if goal is not None else None)
        out.append(
            dict(
                t=t,
                start=round(t0, 3),
                end=round(t1, 3),
                foot=foot,
                opponent=opponent,
                movement=movement,
                targetX=target,
                targetAngle=angles[1] if angles else None,
                targetSensitivity=angles,
                flight=result,
                kind=label,
                score=score,
                pose=history,
                side=side,
                **data,
            )
        )
    return out


def analyze(path, marks, lane, side, progress, corners=False, target=0):
    import torch
    from ultralytics import YOLO

    from .shuttle import Tracker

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
    records = []
    tracker = Tracker(device)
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
                cam = (
                    baselines(w, h, np.array(marks) * [w, h])
                    if corners
                    else Camera(w, h, marks)
                )
            frame = cv2.resize(frame, (w, h))
            tracker.push(i, cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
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
    track = tracker.finish(total)
    points = [(i / fps, [p]) for i, p in enumerate(track) if np.isfinite(p[0])]
    items = shots(records, points, cam, w, h, total / fps, side, fps, target)
    progress(96)
    try:
        attach_bodies(path, items, fps, cam.pitch)
    except (RuntimeError, ImportError, OSError) as exc:
        logging.getLogger(__name__).warning(
            "3D 자세를 불러오지 못해 위치만 표시합니다. %s", exc
        )
    for item in items:
        item["contact"] = contact(item)
    best = best_clear(items)
    return {
        "shots": items,
        "best": best,
        "reel": reel_index(items, best),
        "device": device,
        "duration": round(total / fps, 2),
    }
