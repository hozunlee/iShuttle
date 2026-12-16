import itertools
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn


def patches(images):
    before, frame, after = images
    # Keep tiny moving highlights including blurred shuttles.
    diff = cv2.subtract(frame, cv2.min(before, after))
    response = cv2.GaussianBlur(diff, (3, 3), 0.65)
    high = cv2.dilate(response, np.ones((9, 9), np.uint8))
    yy, xx = np.nonzero((response == high) & (response >= 10) & (frame > 85))
    top = np.argsort(-response[yy, xx].astype(int))[:56]
    x, y = xx[top], yy[top]
    offsets = np.arange(20)
    stack = np.pad(np.stack(images), ((0, 0), (10, 10), (10, 10)), mode="edge")
    region = stack[
        :, y[:, None, None] + offsets[None, :, None], x[:, None, None] + offsets
    ].transpose(1, 0, 2, 3)
    return np.stack([x, y], axis=1), region


def network():
    return nn.Sequential(
        nn.Conv2d(3, 12, 3, padding=1),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Conv2d(12, 20, 3, padding=1),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Conv2d(20, 24, 3),
        nn.ReLU(),
        nn.Flatten(),
        nn.Linear(216, 32),
        nn.ReLU(),
        nn.Linear(32, 1),
        nn.Flatten(0),
    )


def decode(count, ids, xy, z):
    """Bidirectional association on the image plane, leaving unsupported gaps empty."""
    top = np.full(count, -np.inf)
    np.maximum.at(top, ids, z)
    seed = np.zeros((count, 2))
    dominant = z == top[ids]
    seed[ids[dominant]] = xy[dominant]
    pts = xy.astype(float)
    score = np.clip(z, -10, 8).astype(float)
    for sign in (-1, 1):
        support = np.zeros(len(ids))
        for lag in range(1, 5):
            j = np.clip(ids + lag * sign, 0, count - 1)
            d = np.linalg.norm(pts - seed[j], axis=1)
            weight = np.clip((top[j] + 2) / 6, 0, 1) * (j != ids)
            support += weight * np.exp(-0.5 * (d / (22 * lag)) ** 2) / lag
        score += np.minimum(1.5, support) * 2.8
    top.fill(-np.inf)
    np.maximum.at(top, ids, score)
    chosen = (top[ids] == score) & (score > 6.1) & (z > -1.6)
    result = np.full((count, 2), np.nan)
    result[ids[chosen]] = pts[chosen]
    # Reject isolated peaks and unsupported jumps.
    valid = np.where(np.isfinite(result[:, 0]))[0]
    for i in valid:
        a = valid[(valid < i) & (valid >= i - 4)]
        b = valid[(valid > i) & (valid <= i + 4)]
        if not len(a) + len(b):
            result[i] = np.nan
        elif len(a) and len(b):
            j, k = a[-1], b[0]
            expected = result[j] + (result[k] - result[j]) * (i - j) / (k - j)
            if np.linalg.norm(result[i] - expected) > max(
                23, 6 * (k - j)
            ) and np.linalg.norm(result[k] - result[j]) < 36 * (k - j):
                result[i] = np.nan
    return result


def bridge(points):
    result = points.copy()
    valid = np.where(np.isfinite(result[:, 0]))[0]
    for i, j in itertools.pairwise(valid):
        if not 1 < j - i <= 5:
            continue
        v = (points[j] - points[i]) / (j - i)
        if np.linalg.norm(v) > 32:
            continue
        if (
            i
            and np.isfinite(points[i - 1, 0])
            and np.linalg.norm(v - points[i] + points[i - 1]) > 14
        ):
            continue
        if (
            j + 1 < len(points)
            and np.isfinite(points[j + 1, 0])
            and np.linalg.norm(v - points[j + 1] + points[j]) > 14
        ):
            continue
        result[i + 1 : j] = points[i] + np.arange(1, j - i)[:, None] * v
    return result


class Tracker:
    def __init__(self, device):
        self.model = network()
        with np.load(Path(__file__).with_name("shuttle.npz")) as weights:
            self.model.load_state_dict(
                {k: torch.from_numpy(v) for k, v in weights.items()}
            )
        self.device = device
        self.model.to(device).eval()
        self.frames = []
        self.batch = []
        self.xy = []
        self.indices = []
        self.logits = []

    def push(self, i, img):
        self.frames.append(img)
        if len(self.frames) < 5:
            return
        p, x = patches(self.frames[::2])
        self.frames.pop(0)
        if len(p):
            self.xy.append(p)
            self.batch.append(x)
            self.indices.extend([i - 2] * len(x))
        if len(self.batch) >= 12:
            self.flush()

    @torch.inference_mode()
    def flush(self):
        if not self.batch:
            return
        x = torch.from_numpy(np.concatenate(self.batch)).to(self.device).float()
        self.logits.append(self.model((x - 128) / 80).cpu().numpy())
        self.batch.clear()

    def finish(self, count):
        self.flush()
        if not self.xy:
            return np.full((count, 2), np.nan)
        return decode(
            count,
            np.asarray(self.indices),
            np.concatenate(self.xy),
            np.concatenate(self.logits),
        )
