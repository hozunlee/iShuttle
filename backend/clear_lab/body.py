"""라켓을 든 선수의 골격. 코트 위치와 골반 기준 상대 관절 좌표를 구분한다."""

import cv2
import numpy as np


def attach_bodies(path, shots, fps, pitch):
    if not shots:
        return
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    from pipeline.pose import _get_model_path

    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=_get_model_path())
    )
    cap = cv2.VideoCapture(str(path))
    try:
        with vision.PoseLandmarker.create_from_options(options) as model:
            for shot in shots:
                shot["body"] = []
                if not shot["foot"]:
                    continue
                poses = [
                    (t, k) for t, k, _ in shot["pose"] if abs(t - shot["t"]) <= 0.55
                ]
                cursor = round(poses[0][0] * fps)
                cap.set(cv2.CAP_PROP_POS_FRAMES, cursor)
                for t, k in poses:
                    while cursor < round(t * fps):
                        cap.grab()
                        cursor += 1
                    ok, frame = cap.read()
                    cursor += 1
                    if not ok:
                        break
                    pose = estimate(model, mp, frame, np.array(k), pitch)
                    if pose is not None:
                        shot["body"].append([t, pose])
    finally:
        cap.release()


def estimate(model, mp, frame, k, pitch):
    h, w = frame.shape[:2]
    points = k[k[:, 2] > 0.5, :2] * [w, h]
    center = (points.max(0) + points.min(0)) / 2
    radius = max(np.ptp(points, axis=0)) * 0.73
    x, y = np.maximum(0, center - radius).astype(int)
    x1, y1 = (center + radius).astype(int)
    crop = frame[y:y1, x:x1]
    if min(crop.shape[:2]) < 32:
        return
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    pred = model.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    if not pred.pose_world_landmarks:
        return
    # COCO-compatible order (nose, shoulders through ankles).
    ids = [0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]
    lm = [pred.pose_landmarks[0][i] for i in ids]
    if min(lm[i].visibility for i in [1, 2, 7, 8, 11, 12]) < 0.5:
        return
    match = np.array([[p.x, p.y] for p in lm]) * [crop.shape[1], crop.shape[0]] + [x, y]
    if (
        np.median(np.linalg.norm(match - k[[0, *range(5, 17)], :2] * [w, h], axis=1))
        > radius * 0.22
    ):
        return
    world = [pred.pose_world_landmarks[0][i] for i in ids]
    c, s = np.cos(pitch), np.sin(pitch)
    body = np.array([[p.x, p.z * c - p.y * s, -p.y * c - p.z * s] for p in world])
    body[:, 2] += 0.05 - min(body[-2:, 2])
    return body.round(3).tolist()
