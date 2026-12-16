import numpy as np
import pytest

from clear_lab import analysis
from clear_lab.flight import Camera, flight, predict


def test_forearm_reflections_are_not_shuttles():
    k = np.zeros((17, 3))
    k[6], k[8], k[10] = [410, 135, 1], [456, 89, 1], [418, 39, 1]
    k[5], k[11], k[12] = [390, 135, 1], [411, 220, 1], [431, 220, 1]
    frame = [(446, 91), (439, 70), (420, 40), (274, 80)]
    assert analysis.outside_player(frame, k) == [(274, 80)]


def test_camera_roundtrip_without_baseline():
    cam = Camera(960, 540, [[0.204, 0.66], [0.738, 0.66], [0.47, 0.46], [0.47, 0.715]])
    for x, y in [(-2, -4), (1, 5), (0, 0)]:
        np.testing.assert_allclose(
            cam.floor(*cam.project([x, y, 0])), [x, y], atol=0.001
        )


def test_calibration_rejects_reversed_posts():
    with pytest.raises(ValueError):
        Camera(960, 540, [[0.8, 0.6], [0.3, 0.6], [0.5, 0.4], [0.5, 0.7]])


def test_no_trajectory_no_grade():
    assert analysis.grade(None) == ("판정 보류", None)
    assert predict(None, [], 0, None, None, 960, 540) is None


def test_classification_needs_height_and_depth():
    def test_shot(h, y):
        return analysis.grade({"path": [[0, y, 0]], "peak": h})

    assert test_shot(6, 6) == ("하이클리어", 100)
    assert test_shot(3.6, 6)[0] == "드리븐 클리어"
    assert test_shot(4.2, 6)[0] == "경계 구간"
    assert test_shot(6, 2)[0] == "짧은 타구"
    assert test_shot(6, 8)[0] == "아웃 예상"


def test_early_prediction_independent_of_future():
    cam = Camera(960, 540, [[0.303, 0.58], [0.705, 0.58], [0.5, 0.405], [0.5, 0.66]])
    ts = np.arange(1, 20) / 30
    xy = cam.project(flight([0, 26, 18], ts, [0, -4.75, 2.65]))
    points = [(t, [p]) for t, p in zip(ts, xy)]

    def run(seq):
        return predict(cam, seq, 0, [0, -5], [cam.cx, 300], 960, 540)

    result = run(points)
    assert result and result["observed"] <= 0.65
    assert result == run(points + [(0.7, [(999, 999)])])


def test_left_hand_peak_and_missing_elbow():
    k = np.zeros((17, 3))
    k[[5, 6]] = [10, 30, 1]
    k[[11, 12]] = [10, 60, 1]
    k[9] = [10, 5, 1]
    seq = [(t, k, None) for t in (0.1, 0.2, 2.1)]
    assert analysis.contacts(seq, 1) == []
    hits = analysis.contacts(seq, 0)
    assert len(hits) == 2 and hits[0][2]["angle"] is None


def test_ignore_return_player_during_early_tracking(monkeypatch):
    from unittest.mock import Mock

    k = np.zeros((17, 3))
    k[5] = [180, 120, 1]
    k[6] = [210, 120, 1]
    k[11] = [180, 160, 1]
    k[12] = [210, 160, 1]
    f = Mock(side_effect=analysis.outside_player)
    monkeypatch.setattr(analysis, "outside_player", f)
    analysis.shots([(0, None, k)], [(0, [(185, 121)])], None, 960, 540, 1, 1)
    assert any(call.args[1] is k for call in f.call_args_list)


def test_missing_initial_flight_must_not_get_a_grade():
    cam = Camera(960, 540, [[0.303, 0.58], [0.705, 0.58], [0.5, 0.405], [0.5, 0.66]])
    ts = np.arange(7, 20) / 30
    pixels = cam.project(flight([0, 26, 18], ts, [0, -4.75, 2.65]))
    frames = [(t, [p]) for t, p in zip(ts, pixels)]
    assert predict(cam, frames, 0, [0, -5], [cam.cx, 300], 960, 540) is None
