"""고정 후면 카메라. x는 오른쪽, y는 상대 코트 방향, z는 위쪽 (m)."""

import math

import cv2
import numpy as np
from scipy.optimize import least_squares

# iShuttle pipeline/court.py
WIDTH, LENGTH = 6.1, 13.4


class Camera:
    def __init__(self, w, h, marks):
        left, right, top, service = np.array(marks) * [w, h]
        middle = (left + right) / 2
        span = right[0] - left[0]
        if span < 0.12 * w or service[1] < middle[1] + 3 or top[1] > middle[1] - 10:
            raise ValueError(
                "기둥 밑점, 네트 위, 내 쪽 서비스선 순서와 위치를 확인하세요."
            )
        self.cx, self.cy = middle[0], h / 2

        def error(params):
            self.f, self.dist, self.height, self.pitch = params
            projected = self.project(
                np.array([[WIDTH / 2, 0, 0], [0, 0, 0], [0, 0, 1.55], [0, -1.98, 0]])
            )
            return [
                projected[0, 0] - self.cx - span / 2,
                projected[1, 1] - middle[1],
                projected[2, 1] - top[1],
                projected[3, 1] - service[1],
                (self.f / w - 0.9) * w * 0.012,
            ]

        fit = least_squares(
            error,
            [w, 11, 1.5, 0.05],
            bounds=([0.38 * w, 6.8, 0.35, -0.6], [3 * w, 35, 16, 1]),
        )
        residual = error(fit.x)
        if max(map(abs, residual[:4])) > h * 0.035:
            raise ValueError(
                "네트 높이와 서비스선이 맞지 않습니다. 기준점을 다시 맞춰 주세요."
            )

    def project(self, xyz):
        x, y, z = np.asarray(xyz).T
        c, s = math.cos(self.pitch), math.sin(self.pitch)
        d, v = y + self.dist, self.height - z
        scale = self.f / np.maximum(0.1, d * c + v * s)
        return np.stack(
            [self.cx + x * scale, self.cy + (v * c - d * s) * scale], axis=-1
        )

    def floor(self, x, y):
        c, s = math.cos(self.pitch), math.sin(self.pitch)
        r = (y - self.cy) / self.f
        depth = self.height / max(0.001, s + r * c)
        return np.array(
            [(x - self.cx) * depth / self.f, depth * (c - r * s) - self.dist]
        )


def candidates(before, frame, after):
    # 밝은 물체의 이동만 남겨 조명과 고정된 코트 선을 제외한다.
    diff = cv2.subtract(frame, cv2.max(before, after))
    mask = ((diff > 21) & (frame > 105)).astype("uint8")
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    best = []
    for (x, y, w, h, n), (u, v) in zip(stats[1:].tolist(), centers[1:].tolist()):
        if 2 <= n <= 155 and w <= 20 and h <= 26:
            best.append((float(diff[y : y + h, x : x + w].max()) * min(n, 7), u, v))
    return [p[1:] for p in sorted(best, reverse=True)[:65]]


def flight(v, t, start):
    # quadratic drag, midpoint integration
    dt = 0.025
    p = np.array(start, dtype=float)
    v = np.array(v, dtype=float)
    result = [p]

    def acc(a):
        return np.array([0, 0, -9.81]) - 0.205 * math.sqrt(a @ a) * a

    for _ in range(math.ceil(max(t) / dt)):
        mid = v + acc(v) * (0.5 * dt)
        p = p + mid * dt
        v = v + acc(mid) * dt
        result.append(p)
    return np.array(
        [np.interp(t, np.arange(len(result)) * dt, a) for a in np.array(result).T]
    ).T


def predict(cam, frames, hit, foot, wrist, w, h):
    # Cut off observations at 650 ms. Never use the return to estimate landing.
    seq = [
        (t - hit, np.asarray(pts))
        for t, pts in frames
        if 0.015 < t - hit <= 0.65 and pts
    ]
    if len(seq) < 5 or foot[1] > -0.4 or foot[1] < -8:
        return
    x, y = foot
    offset = (wrist[0] - cam.project([x, y, 2])[0]) * (cam.dist + y) / cam.f
    start = [x + np.clip(offset * 1.25, -1.1, 1.1), y + 0.25, 2.65]
    times = np.array([t for t, _ in seq])
    # Multiple launch hypotheses. Match moving points to a plausible projected path.
    speed = np.array(
        [
            [vx, vy, vz]
            for vy in (16, 26, 40)
            for vz in (3, 10, 18, 27)
            for vx in (-10, -5, 0, 5, 10)
        ],
        float,
    )
    guesses = speed.copy()
    pos = np.tile(start, (len(speed), 1))
    paths = [pos]
    for _ in range(34):
        a = -0.205 * speed * np.linalg.norm(speed, axis=1)[:, None]
        a[:, 2] -= 9.81
        pos = pos + 0.02 * (speed + 0.01 * a)
        speed += 0.02 * a
        paths.append(pos)
    pixels = cam.project(
        np.array(paths)[np.rint(times / 0.02).astype(int)].reshape(-1, 3)
    ).reshape(len(seq), -1, 2)
    distances = np.array(
        [
            np.linalg.norm(a[:, None] - pts, axis=2).min(1)
            for a, (_, pts) in zip(pixels, seq)
        ]
    )
    v = guesses[np.exp(-((distances / (w * 0.035)) ** 2)).sum(0).argmax()]
    initial = np.array(start)
    a = np.r_[v, initial[[0, 2]]]
    for radius in (0.06, 0.034, 0.021, 0.013):
        pred = cam.project(flight(v, times, start))
        obs = np.array(
            [
                pts[np.linalg.norm(pts - p, axis=1).argmin()]
                for p, (_, pts) in zip(pred, seq)
            ]
        )
        ok = np.linalg.norm(obs - pred, axis=1) < w * radius
        if ok.sum() < 5 or np.ptp(times[ok]) < 0.20:
            return

        def error(a, ok=ok, obs=obs):
            launch = [a[3], initial[1], a[4]]
            return np.r_[
                (cam.project(flight(a[:3], times[ok], launch)) - obs[ok]).ravel(),
                (a[3:] - initial[[0, 2]]) * 12,
            ]

        a = least_squares(
            error,
            a,
            bounds=(
                [-22, 7, -3, initial[0] - 0.8, 2.05],
                [22, 65, 42, initial[0] + 0.8, 3.45],
            ),
            loss="soft_l1",
            f_scale=w * 0.006,
            max_nfev=16,
        ).x
        v = a[:3]
        start = [a[3], initial[1], a[4]]
    # A late first sighting leaves height and distance ambiguous. A fitted
    # launch at the allowed height limit also indicates an unstable solution.
    if times[ok][0] > 0.20 or not 2.051 < start[2] < 3.449:
        return
    if np.ptp(obs[ok, 1]) < h * 0.065 or ok.sum() < max(5, len(seq) * 0.35):
        return
    ts = np.arange(0, 3.51, 0.025)
    xyz = flight(v, ts, start)
    ground = np.where(xyz[:, 2] <= 0)[0]
    if not len(ground):
        return
    i = ground[0]
    xyz = xyz[: i + 1]
    xyz[-1, 2] = 0
    if abs(xyz[-1, 0]) > 5 or not 0 < xyz[-1, 1] < 10 or xyz[:, 2].max() > 12:
        return
    return {
        "path": np.round(xyz, 3).tolist(),
        "observed": round(times[ok][-1], 3),
        "dots": np.round(np.c_[times[ok], obs[ok] / [w, h]], 4).tolist(),
        "peak": round(float(xyz[:, 2].max()), 2),
        "duration": round(float(ts[i]), 3),
    }
