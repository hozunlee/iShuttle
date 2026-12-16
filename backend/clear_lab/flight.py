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


def baselines(w, h, corners):
    points = np.array(corners)
    if points[1, 0] <= points[0, 0] or points[2, 1] <= points[0, 1]:
        raise ValueError("먼 쪽부터 왼쪽, 오른쪽 순으로 코트 모서리를 맞추세요.")
    cam = Camera.__new__(Camera)
    cam.cx, cam.cy = points[:, 0].mean(), h / 2
    world = np.array(
        [[-3.05, 6.7, 0], [3.05, 6.7, 0], [-3.05, -6.7, 0], [3.05, -6.7, 0]]
    )

    def residual(a):
        cam.f, cam.dist, cam.height, cam.pitch = a
        return (cam.project(world) - points).ravel()

    fit = least_squares(
        residual,
        [w, 15, 5, 0.28],
        bounds=([w * 0.38, 6.8, 0.4, -0.3], [w * 3, 45, 20, 1.1]),
    )
    if np.max(np.abs(residual(fit.x))) > h * 0.022:
        raise ValueError("후면 중앙에서 촬영한 코트의 네 모서리를 확인해 주세요.")
    return cam


def target_angle(start, speed, target):
    """고정 초속, 목표의 엔드라인까지 도달하는 높은 해. 바람과 회전 제외."""
    distance = math.hypot(target - start[0], 6.7 - start[1])
    angles = np.arange(12, 76, 0.25)
    v = speed * np.stack(
        [np.cos(np.radians(angles)), np.sin(np.radians(angles))], axis=1
    )
    pos = np.tile([0.0, start[2]], (len(angles), 1))
    ranges = np.zeros(len(angles))
    net = np.zeros(len(angles))
    net_at = -start[1] * distance / (6.7 - start[1])
    dt = 0.005

    def acc(u):
        return -0.205 * np.linalg.norm(u, axis=1)[:, None] * u - [0, 9.81]

    for _ in range(850):
        mid = v + acc(v) * (0.5 * dt)
        prev = pos
        pos = pos + mid * dt
        v += acc(mid) * dt
        cross = (prev[:, 1] > 0) & (pos[:, 1] <= 0)
        ranges[cross] = prev[cross, 0] - mid[cross, 0] * prev[cross, 1] / mid[cross, 1]
        over = (prev[:, 0] <= net_at) & (pos[:, 0] >= net_at)
        net[over] = (
            prev[over, 1] + (net_at - prev[over, 0]) * mid[over, 1] / mid[over, 0]
        )
        if ranges.min() > 0:
            break
    feasible = np.where((ranges >= distance) & (net > 1.55))[0]
    if (
        len(feasible)
        and feasible[-1] < len(angles) - 1
        and ranges[feasible[-1] + 1] < distance
    ):
        j = feasible[-1]
        fraction = (ranges[j] - distance) / (ranges[j] - ranges[j + 1])
        return float(angles[j] + fraction * (angles[j + 1] - angles[j]))


def reversal(track, fps):
    # A return changes the direction of travel near the far player.
    valid = np.where(np.isfinite(track[:, 0]))[0]
    if len(valid) < 9:
        return
    for j in valid:
        if j < fps * 0.48:
            continue
        before = valid[(valid < j) & (valid >= j - 8)]
        after = valid[(valid > j) & (valid <= j + 8)]
        if len(before) < 3 or len(after) < 3:
            continue
        a = (track[j] - track[before[0]]) / (j - before[0])
        b = (track[after[-1]] - track[j]) / (after[-1] - j)
        if a[1] < 2 or np.linalg.norm(a - b) < 5:
            continue
        if (
            b[1] < -1
            or (b[1] - a[1] > 6 and a[1] > 4 and abs(a[0] - b[0]) > 1.5)
            or (a[0] * b[0] < 0 and abs(a[0] - b[0]) > 4)
        ):
            return int(j)


def reconstruct(cam, track, fps, foot, opponent, w=960, h=540):
    idx = np.where(np.isfinite(track[:, 0]))[0]
    if len(idx) < 9 or idx[0] > fps * 0.21 or foot is None or foot[1] > -0.5:
        return
    turn = reversal(track, fps)
    if turn:
        idx = idx[idx <= turn]
    if len(idx) < 9 or idx[-1] < fps * 0.48:
        return
    times = idx / fps
    obs = track[idx]
    # Anchor the return only to an independently seen far player.
    if turn and opponent:
        expected = cam.project([opponent[0], opponent[1], 2.1])
        if np.linalg.norm(expected - obs[-1]) > w * 0.13:
            return
    x, y = foot

    def error(a):
        xyz = flight(a[:3], times, a[3:])
        prior = [(a[3] - x) * 5, (a[4] - y) * 10, (a[5] - 2.65) * 9]
        if turn and opponent:
            prior.extend(
                [(xyz[-1, 1] - opponent[1]) * 15, (xyz[-1, 0] - opponent[0]) * 5]
            )
        return np.r_[(cam.project(xyz) - obs).ravel(), prior]

    a = least_squares(
        error,
        [0, 30, 15, x, y, 2.65],
        bounds=(
            [-24, 7, -2, x - 1.55, y - 1, 2.0],
            [24, 70, 45, x + 1.55, y + 1, 3.55],
        ),
        loss="soft_l1",
        f_scale=5,
        max_nfev=26,
    ).x
    v = a[:3]
    start = a[3:]
    ok = np.linalg.norm(cam.project(flight(v, times, start)) - obs, axis=1) < w * 0.013
    if (
        ok.sum() < max(8, len(idx) * 0.68)
        or times[ok][0] > 0.21
        or times[ok][-1] < 0.48
        or np.ptp(obs[ok, 1]) < h * 0.07
    ):
        return
    ts = np.arange(0, 4.01, 0.025)
    path = flight(v, ts, start)
    if turn:
        end = round(turn / fps / 0.025)
        if not (
            opponent
            and 0.55 < path[end, 2] < 3.7
            and abs(path[end, 1] - opponent[1]) < 1.45
        ):
            return
    else:
        ground = np.where(path[:, 2] <= 0)[0]
        if not len(ground):
            return
        end = ground[0]
        if not -0.09 <= ts[end] - times[ok][-1] <= 0.22:
            return
        path[end, 2] = 0
    path = path[: end + 1]
    peak = float(path[:, 2].max())
    if (
        not 0 < path[-1, 1] < 9
        or abs(path[-1, 0]) > 4.5
        or peak > 12
        or start[2] <= 2.01
        or start[2] >= 3.54
    ):
        return
    return {
        "path": path.round(3).tolist(),
        "observed": round(float(times[ok][-1]), 3),
        "dots": np.round(np.c_[times[ok], obs[ok] / [w, h]], 4).tolist(),
        "peak": round(peak, 2),
        "duration": round(float(ts[end]), 3),
        "returned": bool(turn),
        "launch": round(math.degrees(math.atan2(v[2], math.hypot(*v[:2]))), 1),
        "speed": round(float(np.linalg.norm(v)), 2),
    }
